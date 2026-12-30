#!/usr/bin/env python3
"""
Lightweight, 8 GB RAM friendly FFmpeg assembly script for 14_Egg_Surprise_Fruits.
Reads 14_Egg_Surprise_Fruits_fixed.json + rendered clips from clips/ and outputs
output/14_Egg_Surprise_Fruits_final.mp4 synced to egg_surprise_fruits_combined.mp3
with YouTube -14 LUFS loudnorm.

Key features:
- Processes one slot at a time into _temp_segments/ (low RAM footprint).
- Never stretches any clip slower than 0.75x speed (max 1.33x duration).
- Special playback policies:
    * CLIP_10 (10s -> 21.54s): forward 10s -> reverse 10s (1.08x zoom-cut) -> forward 1.54s.
    * CLIP_18 (10s -> 18.58s) & CLIP_04 (8s -> 15.14s): slow ONLY egg-wobble intro (1.25x),
      then seamlessly ping-pong/loop the dancing reveal portion at 1.0x speed.
    * CLIP_24 fallback: if MP4 is missing and clips/24_317s_finale_hero_plate.(png|jpg) exists,
      renders a smooth Ken Burns pullback (1.06x -> 1.00x) hero finale plate.
- Strips native Veo/Gemini audio (-an) on every clip before concatenation.
- Supports --draft (640x360, ultrafast) for quick sync preview and --no-srt to skip subtitles.
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

PROJ_DIR = Path(__file__).resolve().parent
PIP_ROOT = PROJ_DIR.parent.parent  # d:\PipAndMilo_Factory\Pip & Milo
JSON_PATH = PROJ_DIR / "14_Egg_Surprise_Fruits_fixed.json"
CLIPS_DIR = PROJ_DIR / "clips"
OUTPUT_DIR = PROJ_DIR / "output"
TEMP_DIR = PROJ_DIR / "_temp_segments"
SRT_PATH = PROJ_DIR / "14_egg_surprise_fruits.srt"
BADGES_DIR = PROJ_DIR / "badges"
WATERMARK_PATH = PIP_ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"
FINALE_STILL_CANDIDATES = [
    CLIPS_DIR / "24_317s_finale_hero_plate.png",
    CLIPS_DIR / "24_317s_finale_hero_plate.jpg",
    PROJ_DIR / "keyframes" / "kf_05_rainbow_dance_stage.png",
]


def find_badge_for_clip(clip_id: str) -> Path | None:
    if not BADGES_DIR.is_dir():
        return None
    matches = sorted(BADGES_DIR.glob(f"{clip_id}_*.png"))
    return matches[0] if matches else None


def overlay_badge_on_segment(seg_path: Path, badge_path: Path, slot_dur: float, w: int, h: int, fps: int, draft: bool) -> None:
    """Overlay a crisp 3D colorful fruit name badge smoothly during the reveal portion."""
    tmp_out = seg_path.with_name(seg_path.stem + "_badge.mp4")
    # Show badge right after the egg crack (~5.4s in reveal clip) through end - 0.4s
    show_start = min(5.4, max(2.0, slot_dur * 0.36))
    show_end = max(show_start + 2.0, slot_dur - 0.35)
    fade_d = 0.35
    badge_h = 54 if draft else 155
    top_y = 14 if draft else 36

    fc = (
        f"[1:v]scale=-1:{badge_h},format=rgba,"
        f"fade=t=in:st={show_start:.2f}:d={fade_d}:alpha=1,"
        f"fade=t=out:st={max(show_start + fade_d, show_end - fade_d):.2f}:d={fade_d}:alpha=1[bdg];"
        f"[0:v][bdg]overlay=x=(W-w)/2:y={top_y}:enable='between(t,{show_start:.2f},{show_end:.2f})'[vout]"
    )
    preset = "ultrafast" if draft else "fast"
    crf = "28" if draft else "18"
    run_cmd(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(seg_path),
            "-loop", "1", "-t", f"{slot_dur:.3f}", "-i", str(badge_path),
            "-filter_complex", fc,
            "-map", "[vout]", "-an",
            "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-pix_fmt", "yuv420p", "-r", str(fps),
            str(tmp_out),
        ],
        f"overlay_badge {badge_path.name} -> {seg_path.name}",
    )
    tmp_out.replace(seg_path)


def run_cmd(cmd: list[str], desc: str) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        print(f"\n[ERROR] {desc} failed!", file=sys.stderr)
        print("CMD:", " ".join(cmd), file=sys.stderr)
        print(proc.stderr[-1500:], file=sys.stderr)
        raise RuntimeError(f"{desc} failed with code {proc.returncode}")


def probe_duration(path: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        capture_output=True, text=True, check=True,
    )
    return float(proc.stdout.strip())


def video_scale_filter(w: int, h: int, fps: int, zoom: float = 1.0, draft: bool = False) -> str:
    if zoom > 1.001:
        zw = int(round(w * zoom / 2) * 2)
        zh = int(round(h * zoom / 2) * 2)
        base = f"scale={zw}:{zh}:flags=lanczos,crop={w}:{h}"
    else:
        base = f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}"
    if draft:
        return f"{base},fps={fps},format=yuv420p"
    return (
        f"{base},"
        "unsharp=5:5:0.6:5:5:0.0,"
        "eq=saturation=1.12:contrast=1.04:brightness=0.02,"
        f"fps={fps},format=yuv420p"
    )


def encode_subclip(
    src: Path,
    out: Path,
    w: int,
    h: int,
    fps: int,
    draft: bool,
    trim_start: float | None = None,
    trim_dur: float | None = None,
    reverse: bool = False,
    stretch: float = 1.0,
    zoom: float = 1.0,
) -> None:
    """Encode one normalized, silent subclip using low-memory FFmpeg settings."""
    vfilters: list[str] = []
    if reverse:
        vfilters.append("reverse")
    if abs(stretch - 1.0) > 0.001:
        # Clamp strictly so speed never drops below 0.75x (stretch <= 1.333)
        safe_stretch = min(stretch, 1.333)
        vfilters.append(f"setpts={safe_stretch:.5f}*PTS")
    vfilters.append(video_scale_filter(w, h, fps, zoom=zoom, draft=draft))

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if trim_start is not None:
        cmd += ["-ss", f"{trim_start:.3f}"]
    cmd += ["-i", str(src)]
    if trim_dur is not None:
        cmd += ["-t", f"{trim_dur:.3f}"]

    preset = "ultrafast" if draft else "fast"
    crf = "28" if draft else "18"
    cmd += [
        "-an",
        "-vf", ",".join(vfilters),
        "-c:v", "libx264", "-preset", preset, "-crf", crf,
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-movflags", "+faststart",
        str(out),
    ]
    run_cmd(cmd, f"encode_subclip {out.name}")


def concat_files(parts: list[Path], out: Path) -> None:
    list_file = out.with_suffix(".concat.txt")
    lines = [f"file '{p.resolve().as_posix()}'" for p in parts]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    run_cmd(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", str(out),
        ],
        f"concat {out.name}",
    )
    list_file.unlink(missing_ok=True)


def render_pingpong_loop(
    src: Path,
    seg_out: Path,
    loop_start: float,
    loop_end: float,
    target_dur: float,
    w: int,
    h: int,
    fps: int,
    draft: bool,
    tag: str,
    prefix_part: Path | None = None,
    alt_zoom: float = 1.0,
) -> None:
    """Seamlessly fill target_dur by alternating forward/reverse passes at 1.0x speed."""
    loop_len = max(0.5, loop_end - loop_start)
    parts: list[Path] = []
    if prefix_part is not None:
        parts.append(prefix_part)

    remaining = target_dur
    pass_idx = 0
    while remaining > 0.04:
        take = min(remaining, loop_len)
        is_rev = (pass_idx % 2 == 1)
        zoom = alt_zoom if is_rev else 1.0
        part = TEMP_DIR / f"{tag}_p{pass_idx:02d}.mp4"
        if is_rev:
            # Take from end of loop segment when reversing so frame joins smoothly
            t_start = max(loop_start, loop_end - take)
        else:
            t_start = loop_start
        encode_subclip(
            src, part, w, h, fps, draft,
            trim_start=t_start, trim_dur=take,
            reverse=is_rev, stretch=1.0, zoom=zoom,
        )
        parts.append(part)
        remaining -= take
        pass_idx += 1

    concat_files(parts, seg_out)
    for p in parts:
        p.unlink(missing_ok=True)


def render_ken_burns_still(still: Path, seg_out: Path, target_dur: float, w: int, h: int, fps: int, draft: bool) -> None:
    """Fallback finale renderer: subtle Ken Burns pullback (1.06x -> 1.00x) from a hero still plate."""
    frames = max(1, int(round(target_dur * fps)))
    # Smooth zoompan pullback on a 2x canvas for crisp motion
    z_expr = f"max(1.00,1.06-0.06*(on/{frames}))"
    vf = (
        f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={w*2}:{h*2},"
        f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={w}x{h}:fps={fps},"
        "eq=saturation=1.10:contrast=1.03:brightness=0.02,"
        "format=yuv420p"
    )
    preset = "ultrafast" if draft else "fast"
    crf = "28" if draft else "18"
    run_cmd(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-i", str(still),
            "-t", f"{target_dur:.3f}",
            "-an", "-vf", vf,
            "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-pix_fmt", "yuv420p", "-r", str(fps),
            str(seg_out),
        ],
        f"ken_burns {seg_out.name}",
    )


def build_slot(
    clip_meta: dict,
    slot_meta: dict,
    w: int,
    h: int,
    fps: int,
    draft: bool,
) -> Path:
    cid = clip_meta["id"]
    fname = clip_meta["filename"]
    slot_dur = round(float(slot_meta["end"]) - float(slot_meta["start"]), 3)
    src = CLIPS_DIR / fname
    seg_out = TEMP_DIR / f"seg_{slot_meta['slot']:02d}_{cid}.mp4"
    policy = clip_meta.get("playback_policy", {})
    mode = policy.get("mode", "auto")

    # Handle CLIP_24 hero still fallback if MP4 is missing
    if not src.is_file():
        if cid == "CLIP_24":
            for cand in FINALE_STILL_CANDIDATES:
                if cand.is_file():
                    print(f"  [{cid}] MP4 not found — using hero still fallback: {cand.name} ({slot_dur:.2f}s)")
                    render_ken_burns_still(cand, seg_out, slot_dur, w, h, fps, draft)
                    return seg_out
        raise FileNotFoundError(f"Missing rendered clip for {cid}: {src}")

    src_dur = probe_duration(src)
    print(f"  [{cid}] {fname} | src={src_dur:.2f}s -> slot={slot_dur:.2f}s | mode={mode}")

    if mode == "pingpong_zoomcut":
        # CLIP_10: forward -> reverse (1.08x zoom-cut) -> forward tail at 1.0x speed
        render_pingpong_loop(
            src, seg_out,
            loop_start=0.0, loop_end=src_dur, target_dur=slot_dur,
            w=w, h=h, fps=fps, draft=draft, tag=cid,
            prefix_part=None, alt_zoom=1.08,
        )
    elif mode == "intro_slow_then_loop_dance":
        # CLIP_18 & CLIP_04: slow ONLY egg-wobble intro (max 1.25x), then loop dance reveal at 1.0x
        intro_split = min(float(policy.get("intro_split_sec", src_dur / 2.0)), src_dur * 0.6)
        intro_stretch = min(float(policy.get("intro_stretch", 1.25)), 1.25)
        intro_out_dur = intro_split * intro_stretch
        prefix = TEMP_DIR / f"{cid}_intro.mp4"
        encode_subclip(
            src, prefix, w, h, fps, draft,
            trim_start=0.0, trim_dur=intro_split,
            reverse=False, stretch=intro_stretch, zoom=1.0,
        )
        dance_rem = max(0.0, slot_dur - intro_out_dur)
        render_pingpong_loop(
            src, seg_out,
            loop_start=intro_split, loop_end=src_dur, target_dur=dance_rem,
            w=w, h=h, fps=fps, draft=draft, tag=cid,
            prefix_part=prefix, alt_zoom=1.04,
        )
    else:
        # Default safe rule: NEVER slower than 0.75x (stretch <= 1.28 preferred)
        ratio = slot_dur / max(src_dur, 0.1)
        if ratio <= 1.02:
            # Trim or play straight
            encode_subclip(
                src, seg_out, w, h, fps, draft,
                trim_start=0.0, trim_dur=min(src_dur, slot_dur), stretch=1.0,
            )
        elif ratio <= 1.28:
            encode_subclip(
                src, seg_out, w, h, fps, draft,
                trim_start=0.0, trim_dur=src_dur, stretch=ratio,
            )
        else:
            # Gentle 1.20x slow-mo on forward pass + ping-pong tail at 1.0x speed
            prefix = TEMP_DIR / f"{cid}_fwd.mp4"
            fwd_out_dur = src_dur * 1.20
            encode_subclip(
                src, prefix, w, h, fps, draft,
                trim_start=0.0, trim_dur=src_dur, stretch=1.20,
            )
            tail_rem = max(0.0, slot_dur - fwd_out_dur)
            if tail_rem > 0.05:
                render_pingpong_loop(
                    src, seg_out,
                    loop_start=max(0.0, src_dur * 0.45), loop_end=src_dur,
                    target_dur=tail_rem, w=w, h=h, fps=fps, draft=draft, tag=cid,
                    prefix_part=prefix, alt_zoom=1.05,
                )
            else:
                prefix.replace(seg_out)

    # Overlay crisp 3D colorful fruit name badge on reveal clips
    badge = find_badge_for_clip(cid)
    if badge is not None:
        print(f"    + 3D badge: {badge.name}")
        overlay_badge_on_segment(seg_out, badge, slot_dur, w, h, fps, draft)

    return seg_out


def ffmpeg_escape_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace(":", "\\:")


def main() -> int:
    parser = argparse.ArgumentParser(description="Assemble 14_Egg_Surprise_Fruits (8 GB RAM safe).")
    parser.add_argument("--draft", action="store_true", help="Fast 640x360 draft preview")
    parser.add_argument("--no-srt", action="store_true", help="Do not burn subtitles")
    parser.add_argument("--no-watermark", action="store_true", help="Do not overlay Pip & Milo logo watermark")
    parser.add_argument("--check-only", action="store_true", help="Verify JSON, audio, and clips without rendering")
    args = parser.parse_args()

    if not JSON_PATH.is_file():
        print(f"[ERROR] Missing JSON manifest: {JSON_PATH}", file=sys.stderr)
        return 1

    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))
    audio_path = PIP_ROOT / data["audio_file"]
    if not audio_path.is_file():
        print(f"[ERROR] Missing master audio: {audio_path}", file=sys.stderr)
        return 1

    clip_map = {c["id"]: c for c in data["clips"]}
    slots = data["timeline_slots"]

    # Pre-flight check
    missing = []
    for s in slots:
        c = clip_map[s["clip_id"]]
        p = CLIPS_DIR / c["filename"]
        if not p.is_file():
            if c["id"] == "CLIP_24" and any(x.is_file() for x in FINALE_STILL_CANDIDATES):
                continue
            missing.append(f"{c['id']}: {c['filename']}")

    print(f"Project: {data['project_id']} | Slots: {len(slots)} | Total target: {data['total_duration_sec']:.2f}s")
    print(f"Audio: {audio_path.name} ({probe_duration(audio_path):.2f}s)")
    if missing:
        print(f"\nMissing {len(missing)} clip(s) in {CLIPS_DIR}:")
        for m in missing:
            print("  -", m)
        if args.check_only:
            return 0
        print("\nRender aborted until missing clips are placed in clips/.", file=sys.stderr)
        return 1

    if args.check_only:
        print("All clips and audio verified! Ready to assemble.")
        return 0

    w, h = (640, 360) if args.draft else (1920, 1080)
    fps = int(data.get("fps", 30))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    print(f"\nStep 1/3: Building {len(slots)} normalized segments ({w}x{h} @ {fps}fps)...")
    seg_files: list[Path] = []
    for s in slots:
        c = clip_map[s["clip_id"]]
        seg_files.append(build_slot(c, s, w, h, fps, args.draft))

    print("\nStep 2/3: Concatenating video track (stream copy, low RAM)...")
    silent_concat = TEMP_DIR / "video_concat_silent.mp4"
    concat_files(seg_files, silent_concat)

    out_name = "14_Egg_Surprise_Fruits_DRAFT.mp4" if args.draft else "14_Egg_Surprise_Fruits_final.mp4"
    final_out = OUTPUT_DIR / out_name

    print(f"\nStep 3/3: Muxing master audio (-14 LUFS loudnorm) -> {final_out.name}...")
    inputs = ["-i", str(silent_concat), "-i", str(audio_path)]
    filter_parts = []
    v_label = "[0:v]"

    use_wm = (not args.no_watermark) and WATERMARK_PATH.is_file()
    if use_wm:
        inputs += ["-i", str(WATERMARK_PATH)]
        wm_w = 70 if args.draft else 140
        wm_x = 85 if args.draft else 170
        wm_y = 15 if args.draft else 30
        filter_parts.append(f"[2:v]scale={wm_w}:-1,format=rgba,colorchannelmixer=aa=0.88[wm]")
        filter_parts.append(f"{v_label}[wm]overlay=W-{wm_x}:{wm_y}[vwm]")
        v_label = "[vwm]"

    use_srt = (not args.no_srt) and SRT_PATH.is_file()
    if use_srt:
        esc_srt = ffmpeg_escape_path(SRT_PATH)
        fs = 14 if args.draft else 16
        mv = 16 if args.draft else 28
        style = (
            f"FontName=Fredoka Bold,FontSize={fs},"
            "PrimaryColour=&H00FFFFFF,OutlineColour=&H001A1A1A,"
            f"BorderStyle=1,Outline=2,Shadow=1,MarginV={mv},Alignment=2"
        )
        filter_parts.append(f"{v_label}subtitles='{esc_srt}':force_style='{style}'[vsub]")
        v_label = "[vsub]"

    # Gentle 1.5s fade-out to black at the very end
    total_dur = float(data["total_duration_sec"])
    fade_start = max(0.0, total_dur - 1.5)
    filter_parts.append(f"{v_label}fade=t=out:st={fade_start:.2f}:d=1.5[vout]")

    # YouTube -14 LUFS loudness normalization
    filter_parts.append("[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

    preset = "ultrafast" if args.draft else "slow"
    crf = "28" if args.draft else "17"

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]", "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-c:v", "libx264", "-preset", preset, "-crf", crf,
        "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
        "-movflags", "+faststart",
        str(final_out),
    ]
    run_cmd(cmd, "final mux & master")

    # Verify output
    out_dur = probe_duration(final_out)
    out_mb = final_out.stat().st_size / (1024 * 1024)
    print(f"\nBUILD COMPLETE: {final_out}")
    print(f"  Resolution: {w}x{h} @ {fps}fps | Duration: {out_dur:.2f}s | Size: {out_mb:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
