#!/usr/bin/env python3
"""
assemble_short.py — Lightweight, memory-safe Python + FFmpeg assembler
for Pip & Milo vertical YouTube Shorts puzzle episodes (1080x1920, 30fps, H.264).

Designed for Windows 11 laptops with 8 GB RAM:
- Uses FFmpeg directly (no heavy local video diffusion / large Python frame buffers).
- Single-pass filter_complex with bounded thread count (-threads 2).
- Supports single-episode testing, batch rendering all episodes in a category,
  and optional helper flags to scaffold folders or preview exact FFmpeg commands.

Expected per-episode folder layout:
  episodes/<episode_id>/
      silhouette.png   (required)
      reveal.png       (required)
      voiceover.mp3    (required)
      bgm.mp3          (optional; falls back to assets/bgm/default_bgm.mp3 if present)

Usage (Windows PowerShell):
  py assemble_short.py --id fruits_01_apple
  py assemble_short.py --all --category fruits
  py assemble_short.py --scaffold
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
EPISODES_JSON = SCRIPT_DIR / "episodes.json"
EPISODES_ROOT = SCRIPT_DIR / "episodes"
OUTPUT_ROOT = SCRIPT_DIR / "output"
DEFAULT_BGM_PATH = SCRIPT_DIR / "assets" / "bgm" / "default_bgm.mp3"

# YouTube Shorts 9:16 canvas & UI-safe margins (in pixels on 1080x1920)
# Top ~220px keeps clear of Shorts header/search/sound pill
# Bottom ~380px keeps clear of channel handle, caption, and Subscribe button
WIDTH = 1080
HEIGHT = 1920
FPS = 30
SAFE_BOTTOM_Y = 1360  # bottom-third reveal word sits comfortably above Shorts UI
COUNTDOWN_BAR_Y = 1430


def find_font_file() -> str:
    """Return an escaped Windows-friendly fontfile path guaranteed to exist."""
    candidates = [
        Path("C:/Windows/Fonts/Fredoka-Bold.ttf"),
        Path("C:/Windows/Fonts/comicz.ttf"),       # Comic Sans MS Bold (playful kids feel)
        Path("C:/Windows/Fonts/arialbd.ttf"),      # Arial Bold (universally available)
        Path("C:/Windows/Fonts/segoeuib.ttf"),     # Segoe UI Bold
    ]
    for path in candidates:
        if path.exists():
            # FFmpeg drawtext filter on Windows needs forward slashes and escaped ':'
            return str(path).replace("\\", "/").replace(":", "\\:")
    raise FileNotFoundError(
        "No bold TrueType font found in C:\\Windows\\Fonts "
        "(checked Fredoka-Bold, comicz, arialbd, segoeuib)."
    )


def escape_drawtext(text: str) -> str:
    """Escape text safely for FFmpeg drawtext filter."""
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\u2019")
        .replace("%", "\\%")
    )


def hex_to_ffmpeg(hex_color: str, alpha: str = "1.0") -> str:
    """Convert #RRGGBB to FFmpeg color syntax 0xRRGGBB@alpha."""
    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        cleaned = "FFD54F"
    return f"0x{cleaned}@{alpha}"


def probe_duration_sec(media_path: Path) -> float:
    """Read exact audio duration using ffprobe."""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(1.0, float(result.stdout.strip()))


def load_manifest() -> Dict:
    if not EPISODES_JSON.exists():
        raise FileNotFoundError(f"Missing manifest: {EPISODES_JSON}")
    with EPISODES_JSON.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def scaffold_folders(manifest: Dict, category: Optional[str] = None) -> None:
    """Create empty episode input folders and drop a prompt_card.txt helper in each."""
    EPISODES_ROOT.mkdir(parents=True, exist_ok=True)
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    (SCRIPT_DIR / "assets" / "bgm").mkdir(parents=True, exist_ok=True)

    count = 0
    for ep in manifest.get("episodes", []):
        if category and ep.get("category") != category:
            continue
        ep_dir = EPISODES_ROOT / ep["episode_id"]
        ep_dir.mkdir(parents=True, exist_ok=True)
        card = ep_dir / "prompt_card.txt"
        vo_script = (
            f"{ep['hook_vo']}\n"
            f"{ep['clue_vo']}\n"
            f"3... 2... 1...\n"
            f"{ep['reveal_vo']}\n"
            f"{ep['outro_vo']}\n"
        )
        card.write_text(
            f"EPISODE: {ep['episode_id']} — {ep['title']}\n"
            f"TARGET: {ep['target_item']} | COLOR HINT: {ep['color_hint']} | EGG: {ep.get('egg_theme', '')}\n"
            f"SOUND CUE: {ep['sound_cue']}\n\n"
            f"=== PLACE THESE FILES IN THIS FOLDER ===\n"
            f"- silhouette.png  (required, 9:16 vertical)\n"
            f"- reveal.png      (required, 9:16 vertical)\n"
            f"- voiceover.mp3   (required, ~18-24s English VO)\n"
            f"- bgm.mp3         (optional light music bed)\n\n"
            f"=== SILHOUETTE IMAGE PROMPT ===\n{ep['silhouette_image_prompt']}\n\n"
            f"=== REVEAL IMAGE PROMPT ===\n{ep['reveal_image_prompt']}\n\n"
            f"=== VOICEOVER SCRIPT ===\n{vo_script}",
            encoding="utf-8",
        )
        count += 1
    print(f"[OK] Scaffolded {count} episode folders in: {EPISODES_ROOT}")


def compute_timeline(total_dur: float, countdown_sec: float) -> Tuple[float, float]:
    """
    Compute (countdown_start, reveal_time) inside the episode audio duration.

    Defaults match a ~22s Short:
      - 0s..10s: Hook + Clues on silhouette
      - 10s..13s: 3-2-1 visual countdown on silhouette
      - 13s..end: Pop/zoom reveal + bold bottom-third word + outro
    If voiceover.mp3 is shorter or longer, proportionally scales cleanly
    while guaranteeing at least 3.5s for the reveal screen.
    """
    reveal_time = min(max(total_dur * 0.58, countdown_sec + 3.0), total_dur - 3.5)
    countdown_start = max(1.0, reveal_time - countdown_sec)
    return round(countdown_start, 2), round(reveal_time, 2)


def build_ffmpeg_command(
    episode: Dict,
    silhouette_png: Path,
    reveal_png: Path,
    voiceover_mp3: Path,
    bgm_mp3: Optional[Path],
    output_mp4: Path,
    total_dur: float,
    reveal_override: Optional[float] = None,
    draft: bool = False,
) -> List[str]:
    fontfile = find_font_file()
    countdown_sec = float(episode.get("countdown_seconds", 3))
    theme_hex = episode.get("theme_hex", "#FF7043")
    accent_color = hex_to_ffmpeg(theme_hex, "1.0")
    display_word = escape_drawtext(episode.get("display_word", f"{episode['target_item'].upper()}!"))

    if reveal_override is not None:
        reveal_time = max(countdown_sec + 1.0, min(reveal_override, total_dur - 1.5))
        countdown_start = max(0.5, reveal_time - countdown_sec)
    else:
        countdown_start, reveal_time = compute_timeline(total_dur, countdown_sec)

    sil_dur = reveal_time
    rev_dur = max(1.5, total_dur - reveal_time)

    # Render size (fast preview in --draft mode for 8 GB RAM safety)
    out_w, out_h = (540, 960) if draft else (WIDTH, HEIGHT)
    scale_f = out_w / WIDTH
    sil_frames = max(1, int(round(sil_dur * FPS)))
    rev_frames = max(1, int(round(rev_dur * FPS)))

    # 1) Silhouette segment: Gentle Ken Burns zoom-in (1.00 -> 1.12)
    sil_filter = (
        f"[0:v]scale={int(out_w * 1.15)}:{int(out_h * 1.15)}:force_original_aspect_ratio=increase,"
        f"crop={int(out_w * 1.15)}:{int(out_h * 1.15)},"
        f"zoompan=z='min(1.0+0.12*(on/{sil_frames}),1.12)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={sil_frames}:s={out_w}x{out_h}:fps={FPS},"
        f"trim=duration={sil_dur:.3f},setpts=PTS-STARTPTS,"
        f"format=yuv420p"
    )

    # Add 3-2-1 visual countdown bar & glowing number during [countdown_start, reveal_time]
    bar_w = int(760 * scale_f)
    bar_h = int(40 * scale_f)
    bar_x = int((out_w - bar_w) / 2)
    bar_y = int(COUNTDOWN_BAR_Y * scale_f)
    num_size = int(170 * scale_f)
    num_y = int(1190 * scale_f)

    # Dark rounded-feel backdrop bar for contrast
    sil_filter += (
        f",drawbox=x={bar_x - 6}:y={bar_y - 6}:w={bar_w + 12}:h={bar_h + 12}:"
        f"color=0x1A1A1A@0.55:t=fill:"
        f"enable='between(t,{countdown_start:.2f},{sil_dur:.2f})'"
    )

    # Shrinking colored countdown bar (drawn in 3 crisp steps to avoid heavy per-frame eval overhead)
    c_int = max(1, int(round(countdown_sec)))
    for i in range(c_int):
        t0 = countdown_start + i
        t1 = min(sil_dur, countdown_start + i + 1)
        remaining_num = c_int - i
        frac = remaining_num / float(c_int)
        seg_w = max(10, int(bar_w * frac))
        sil_filter += (
            f",drawbox=x={bar_x}:y={bar_y}:w={seg_w}:h={bar_h}:"
            f"color={accent_color}:t=fill:"
            f"enable='between(t,{t0:.2f},{t1:.2f})'"
            f",drawtext=fontfile='{fontfile}':text='{remaining_num}':"
            f"fontsize={num_size}:fontcolor=white:"
            f"borderw={max(4, int(10 * scale_f))}:bordercolor=0x1A1A1A:"
            f"shadowx={max(2, int(4 * scale_f))}:shadowy={max(2, int(4 * scale_f))}:shadowcolor=0x000000@0.5:"
            f"x=(w-text_w)/2:y={num_y}:"
            f"enable='between(t,{t0:.2f},{t1:.2f})'"
        )
    sil_filter += "[vsil]"

    # 2) Reveal segment: Crisp pop/zoom transition on entry (1.18 -> 1.00 quick settle over 0.4s)
    # then gentle joyful breathing scale (1.00 -> 1.04) across the reveal hold.
    pop_frames = max(6, int(0.35 * FPS))
    rev_filter = (
        f"[1:v]scale={int(out_w * 1.20)}:{int(out_h * 1.20)}:force_original_aspect_ratio=increase,"
        f"crop={int(out_w * 1.20)}:{int(out_h * 1.20)},"
        f"zoompan=z='if(lt(on,{pop_frames}),1.18-0.18*(on/{pop_frames}),1.0+0.04*((on-{pop_frames})/{max(1, rev_frames)}))':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={rev_frames}:s={out_w}x{out_h}:fps={FPS},"
        f"trim=duration={rev_dur:.3f},setpts=PTS-STARTPTS,"
        f"format=yuv420p"
    )

    # Subtle bright flash burst on reveal frame (first 0.18s)
    rev_filter += (
        ",eq=brightness='if(lt(t,0.18),0.32*(1-t/0.18),0.02)':saturation=1.10:contrast=1.04"
    )

    # Bold bottom-third reveal word ONLY (safe above YouTube Shorts UI)
    word_size = int(112 * scale_f)
    word_y = int(SAFE_BOTTOM_Y * scale_f)
    pill_h = int(156 * scale_f)
    pill_w = int(880 * scale_f)
    pill_x = int((out_w - pill_w) / 2)
    pill_y = int(word_y - 24 * scale_f)

    rev_filter += (
        f",drawbox=x={pill_x}:y={pill_y}:w={pill_w}:h={pill_h}:"
        f"color={hex_to_ffmpeg(theme_hex, '0.90')}:t=fill:"
        f"enable='gte(t,0.08)'"
        f",drawbox=x={pill_x}:y={pill_y}:w={pill_w}:h={pill_h}:"
        f"color=0xFFFFFF@0.95:t={max(3, int(6 * scale_f))}:"
        f"enable='gte(t,0.08)'"
        f",drawtext=fontfile='{fontfile}':text='{display_word}':"
        f"fontsize={word_size}:fontcolor=white:"
        f"borderw={max(4, int(9 * scale_f))}:bordercolor=0x1A1A1A:"
        f"shadowx={max(2, int(4 * scale_f))}:shadowy={max(2, int(5 * scale_f))}:shadowcolor=0x000000@0.45:"
        f"x=(w-text_w)/2:y={pill_y + int((pill_h - word_size) / 2)}:"
        f"enable='gte(t,0.08)'"
        f"[vrev]"
    )

    # Concatenate silhouette + reveal seamlessly
    concat_filter = "[vsil][vrev]concat=n=2:v=1:a=0,format=yuv420p[vout]"

    # 3) Audio pipeline: loudnorm on voiceover + optional light ducked BGM
    if bgm_mp3 and bgm_mp3.exists():
        audio_filter = (
            f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[vo_norm];"
            f"[3:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"volume=0.22,aloop=loop=-1:size=2e+09,atrim=duration={total_dur:.3f},"
            f"afade=t=out:st={max(0.0, total_dur - 1.5):.2f}:d=1.5[bgm_bed];"
            f"[vo_norm]asplit=2[vo_main][vo_sc];"
            f"[bgm_bed][vo_sc]sidechaincompress=threshold=0.05:ratio=6:attack=40:release=350[bgm_ducked];"
            f"[vo_main][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
    else:
        audio_filter = (
            f"[2:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11,"
            f"afade=t=out:st={max(0.0, total_dur - 0.8):.2f}:d=0.8[aout]"
        )

    filter_complex = ";".join([sil_filter, rev_filter, concat_filter, audio_filter])

    cmd: List[str] = [
        "ffmpeg", "-y", "-hide_banner",
        "-threads", "2",
        "-loop", "1", "-t", f"{sil_dur:.3f}", "-i", str(silhouette_png),
        "-loop", "1", "-t", f"{rev_dur:.3f}", "-i", str(reveal_png),
        "-i", str(voiceover_mp3),
    ]
    if bgm_mp3 and bgm_mp3.exists():
        cmd += ["-i", str(bgm_mp3)]

    preset = "ultrafast" if draft else "medium"
    crf = "28" if draft else "19"

    cmd += [
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-r", str(FPS),
        "-c:v", "libx264",
        "-preset", preset,
        "-crf", crf,
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        str(output_mp4),
    ]
    return cmd


def render_episode(
    episode: Dict,
    reveal_override: Optional[float] = None,
    draft: bool = False,
    dry_run: bool = False,
) -> bool:
    ep_id = episode["episode_id"]
    ep_dir = EPISODES_ROOT / ep_id
    silhouette = ep_dir / "silhouette.png"
    reveal = ep_dir / "reveal.png"
    voiceover = ep_dir / "voiceover.mp3"
    local_bgm = ep_dir / "bgm.mp3"
    bgm = local_bgm if local_bgm.exists() else (DEFAULT_BGM_PATH if DEFAULT_BGM_PATH.exists() else None)

    missing = [p.name for p in (silhouette, reveal, voiceover) if not p.exists()]
    if missing:
        print(f"[SKIP] {ep_id}: missing {', '.join(missing)} in {ep_dir}")
        return False

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    suffix = "_draft" if draft else ""
    out_mp4 = OUTPUT_ROOT / f"{ep_id}_short{suffix}.mp4"

    total_dur = probe_duration_sec(voiceover)
    c_start, r_time = (
        (max(0.5, reveal_override - float(episode.get("countdown_seconds", 3))), reveal_override)
        if reveal_override is not None
        else compute_timeline(total_dur, float(episode.get("countdown_seconds", 3)))
    )

    print(
        f"\n[RENDER] {ep_id} ({episode['target_item']}) | "
        f"dur={total_dur:.2f}s | countdown={c_start:.2f}s->{r_time:.2f}s | "
        f"bgm={'yes' if bgm else 'no'} | mode={'DRAFT' if draft else '1080x1920'}"
    )

    cmd = build_ffmpeg_command(
        episode=episode,
        silhouette_png=silhouette,
        reveal_png=reveal,
        voiceover_mp3=voiceover,
        bgm_mp3=bgm,
        output_mp4=out_mp4,
        total_dur=total_dur,
        reveal_override=reveal_override,
        draft=draft,
    )

    if dry_run:
        print("[DRY-RUN] " + " ".join(f'"{c}"' if " " in c else c for c in cmd))
        return True

    proc = subprocess.run(cmd, check=False)
    if proc.returncode != 0 or not out_mp4.exists() or out_mp4.stat().st_size == 0:
        print(f"[ERROR] Failed rendering {ep_id} (exit={proc.returncode})")
        return False

    size_mb = out_mp4.stat().st_size / (1024 * 1024)
    print(f"[DONE] {out_mp4} ({size_mb:.2f} MB)")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Assemble Pip & Milo 1080x1920 YouTube Shorts puzzle episodes."
    )
    parser.add_argument("--id", dest="episode_id", help="Single episode_id to render (e.g. fruits_01_apple)")
    parser.add_argument("--all", action="store_true", help="Batch-render all episodes that have required input files")
    parser.add_argument("--category", help="Optional category filter (e.g. fruits)")
    parser.add_argument("--reveal-at", type=float, default=None, help="Override reveal timestamp in seconds")
    parser.add_argument("--draft", action="store_true", help="Fast 540x960 preview render for 8 GB RAM")
    parser.add_argument("--dry-run", action="store_true", help="Print FFmpeg command without encoding")
    parser.add_argument("--scaffold", action="store_true", help="Create episodes/<id>/ folders with prompt_card.txt")
    args = parser.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print("[ERROR] ffmpeg / ffprobe not found on PATH. Install FFmpeg and retry.", file=sys.stderr)
        return 1

    manifest = load_manifest()

    if args.scaffold:
        scaffold_folders(manifest, category=args.category)
        if not args.episode_id and not args.all:
            return 0

    episodes = manifest.get("episodes", [])
    if args.category:
        episodes = [e for e in episodes if e.get("category") == args.category]

    if args.episode_id:
        matches = [e for e in episodes if e["episode_id"] == args.episode_id]
        if not matches:
            print(f"[ERROR] episode_id '{args.episode_id}' not found in episodes.json", file=sys.stderr)
            return 1
        ok = render_episode(matches[0], reveal_override=args.reveal_at, draft=args.draft, dry_run=args.dry_run)
        return 0 if ok else 1

    if args.all:
        if not episodes:
            print("[WARN] No matching episodes found.")
            return 0
        rendered = 0
        skipped = 0
        for ep in episodes:
            if render_episode(ep, reveal_override=args.reveal_at, draft=args.draft, dry_run=args.dry_run):
                rendered += 1
            else:
                skipped += 1
        print(f"\n[BATCH SUMMARY] Rendered: {rendered} | Skipped/Failed: {skipped} | Output: {OUTPUT_ROOT}")
        return 0 if rendered > 0 else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
