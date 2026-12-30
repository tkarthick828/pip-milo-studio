#!/usr/bin/env python3
"""
Build script for 09_Good_Habits ("Good Habits | Growing Up Happy | Pip & Milo").
Reads Projects/09_Good_Habits/prompts.json, maps every time_slots entry
(0.00 -> 181.42s) to its clip in Projects/09_Good_Habits/clips/, checks for
missing MP4s with a clear checklist, stretches/slows clips smoothly for 80 BPM
(with gentle last-frame hold when needed, e.g. CLIP 11 at 16.36s), adds subtle
zoom/horizontal-flip variation on reused chorus slots (CLIP 03 & CLIP 05),
mixes Growing_Up_Happy.mp3, adds a soft 2-second fade-out to black, and exports
Projects/09_Good_Habits/output/09_Good_Habits_final.mp4 (1920x1080, 30 fps).
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\PipAndMilo_Factory")
PROJECT_DIR = ROOT / "Projects" / "09_Good_Habits"
PROMPTS_JSON = PROJECT_DIR / "prompts.json"
CLIPS_DIR = PROJECT_DIR / "clips"
OUTPUT_DIR = PROJECT_DIR / "output"
TEMP_DIR = PROJECT_DIR / "_temp_segments"
DEFAULT_AUDIO = ROOT / "Audio_Tracks" / "09_Good_Habits" / "Growing_Up_Happy.mp3"
WATERMARK_PATH = ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"
OUTPUT_MP4 = OUTPUT_DIR / "09_Good_Habits_final.mp4"

WIDTH = 1920
HEIGHT = 1080
FPS = 30
FADE_OUT_SEC = 2.0
XFADE_10_11_SEC = 0.5
OUTRO_START_SEC = 165.06


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
        ],
        text=True,
    ).strip()
    return float(out)


def parse_slot(slot_str: str):
    start_s, end_s = slot_str.split("-", 1)
    return float(start_s.strip()), float(end_s.strip())


def load_timeline(prompts_data: dict):
    """Expand every clip's time_slots into a chronologically sorted timeline."""
    entries = []
    for clip in prompts_data.get("clips", []):
        clip_id = clip["id"]
        clip_file = clip["file"]
        for slot_idx, slot in enumerate(clip.get("time_slots", [])):
            start, end = parse_slot(slot)
            entries.append({
                "clip_id": clip_id,
                "clip_file": clip_file,
                "start": start,
                "end": end,
                "dur": round(end - start, 3),
                "repeat_num": slot_idx + 1,
            })

    entries.sort(key=lambda e: (e["start"], e["end"]))

    # Assign fresh variation on reused chorus slots (CLIP 03 & CLIP 05)
    for e in entries:
        e["hflip"] = False
        e["zoom"] = 1.0
        if e["clip_id"] in ("CLIP 03", "CLIP 05"):
            if e["repeat_num"] == 2:
                e["zoom"] = 1.06
            elif e["repeat_num"] == 3:
                e["hflip"] = True
                e["zoom"] = 1.04
    return entries


def check_prerequisites(timeline, audio_path: Path):
    print("\n=== CHECKING TOOLS & INPUTS ===")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"ERROR: '{tool}' not found on PATH. Install FFmpeg and retry.")
            sys.exit(1)
    print("  [OK] ffmpeg & ffprobe found")

    if not audio_path.exists():
        print(f"  [MISSING AUDIO] {audio_path}")
        sys.exit(1)
    print(f"  [OK] Audio: {audio_path}")

    seen = []
    missing = []
    for e in timeline:
        if e["clip_file"] not in seen:
            seen.append(e["clip_file"])
            p = CLIPS_DIR / e["clip_file"]
            if p.exists() and p.stat().st_size > 0:
                print(f"  [OK]      {e['clip_id']} -> {e['clip_file']}")
            else:
                print(f"  [MISSING] {e['clip_id']} -> {p}")
                missing.append((e["clip_id"], p))

    print("\n=== TIMELINE PLAN (from prompts.json) ===")
    for idx, e in enumerate(timeline, 1):
        fx = []
        if e["hflip"]:
            fx.append("hflip")
        if e["zoom"] > 1.0:
            fx.append(f"zoom {e['zoom']:.2f}x")
        fx_str = f" [{', '.join(fx)}]" if fx else ""
        print(f"  {idx:02d}. {e['start']:6.2f}s -> {e['end']:6.2f}s ({e['dur']:5.2f}s) | {e['clip_id']} | {e['clip_file']}{fx_str}")
    print("=========================================\n")

    if missing:
        print(f"ABORTED: {len(missing)} clip file(s) missing in {CLIPS_DIR}")
        print("Place the missing .mp4 files above and re-run run_build.ps1.")
        sys.exit(1)


def render_segment(idx: int, entry: dict, extra_dur: float = 0.0) -> Path:
    src = CLIPS_DIR / entry["clip_file"]
    out = TEMP_DIR / f"seg_{idx:02d}.mp4"
    target_dur = round(entry["dur"] + extra_dur, 3)
    src_dur = probe_duration(src)

    # Smooth 80 BPM handling for 8s Veo 3.1 Fast clips filling 11s-16.36s slots:
    # - Up to 1.28x: gentle setpts slow-down (no looping needed).
    # - Above 1.28x: apply gentle 1.20x slow-down + seamless reverse tail (ping-pong)
    #   so motion stays natural with zero hard cuts and zero long freeze frames.
    MAX_SLOWMO = 1.28
    post_vf = [
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase:flags=lanczos",
        f"crop={WIDTH}:{HEIGHT}",
        "delogo=x=1858:y=1036:w=46:h=26",
    ]
    if entry["hflip"]:
        post_vf.append("hflip")
    if entry["zoom"] > 1.0:
        zw = int(round(WIDTH * entry["zoom"]))
        zh = int(round(HEIGHT * entry["zoom"]))
        post_vf.append(f"scale={zw}:{zh}:flags=lanczos")
        post_vf.append(f"crop={WIDTH}:{HEIGHT}")
    post_vf.extend([f"fps={FPS}", "format=yuv420p"])

    ratio = target_dur / src_dur if src_dur > 0 else 1.0
    if ratio <= MAX_SLOWMO:
        vf_chain = f"setpts={ratio:.6f}*PTS," + ",".join(post_vf)
        mode_note = f"pts={ratio:.2f}x"
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src),
            "-an",
            "-vf", vf_chain,
            "-t", f"{target_dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-r", str(FPS),
            "-pix_fmt", "yuv420p",
            str(out),
        ]
    else:
        # Gentle 1.20x slow-mo forward + reversed continuation for seamless boomerang fill
        slow_factor = 1.20
        single_dur = src_dur * slow_factor
        if target_dur <= single_dur * 2:
            # One forward + partial reverse
            filter_complex = (
                f"[0:v]setpts={slow_factor:.6f}*PTS,split[fwd][tmp];"
                f"[tmp]reverse[rev];"
                f"[fwd][rev]concat=n=2:v=1:a=0,{','.join(post_vf)}[vout]"
            )
            mode_note = f"boomerang pts={slow_factor:.2f}x"
        else:
            # Forward + reverse + forward (covers 16.36s from an 8s clip easily)
            filter_complex = (
                f"[0:v]setpts={slow_factor:.6f}*PTS,split=3[f1][tmp][f2];"
                f"[tmp]reverse[r1];"
                f"[f1][r1][f2]concat=n=3:v=1:a=0,{','.join(post_vf)}[vout]"
            )
            mode_note = f"boomerang-3x pts={slow_factor:.2f}x"

        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src),
            "-an",
            "-filter_complex", filter_complex,
            "-map", "[vout]",
            "-t", f"{target_dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18",
            "-r", str(FPS),
            "-pix_fmt", "yuv420p",
            str(out),
        ]

    if extra_dur > 0:
        mode_note += f", +{extra_dur:.2f}s xfade tail"
    print(f"Rendering seg {idx:02d}/{entry['clip_id']} ({target_dur:.2f}s, src {src_dur:.2f}s, {mode_note})...")

    subprocess.run(cmd, check=True)
    return out


def render_xfade_pair(seg_a: Path, seg_b: Path, offset_sec: float, duration_sec: float, out_path: Path) -> Path:
    """Apply a gentle FFmpeg xfade transition between two rendered segments."""
    print(f"Applying {duration_sec:.2f}s xfade (offset={offset_sec:.2f}s) between CLIP 10 and CLIP 11...")
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(seg_a),
        "-i", str(seg_b),
        "-filter_complex",
        f"[0:v][1:v]xfade=transition=fade:duration={duration_sec:.3f}:offset={offset_sec:.3f},fps={FPS},format=yuv420p[vout]",
        "-map", "[vout]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-r", str(FPS),
        "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    subprocess.run(cmd, check=True)
    return out_path


def main():
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not PROMPTS_JSON.exists():
        print(f"ERROR: prompts.json not found at {PROMPTS_JSON}")
        sys.exit(1)

    prompts_data = json.loads(PROMPTS_JSON.read_text(encoding="utf-8"))
    audio_rel = prompts_data.get("audio_file")
    audio_path = (ROOT / audio_rel) if audio_rel else DEFAULT_AUDIO
    timeline = load_timeline(prompts_data)

    if not timeline:
        print("ERROR: No time_slots found in prompts.json.")
        sys.exit(1)

    check_prerequisites(timeline, audio_path)

    audio_dur = probe_duration(audio_path)
    total_video_dur = timeline[-1]["end"]
    fade_start = max(0.0, min(audio_dur, total_video_dur) - FADE_OUT_SEC)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    seg_files = []
    idx = 0
    while idx < len(timeline):
        entry = timeline[idx]
        # Pair CLIP 10 (152.80-165.06) and CLIP 11 (165.06-181.42) with a 0.5s xfade.
        # Extending CLIP 10 by +0.5s before xfade at offset=12.26s preserves exact 181.42s sync.
        if (
            entry["clip_id"] == "CLIP 10"
            and idx + 1 < len(timeline)
            and timeline[idx + 1]["clip_id"] == "CLIP 11"
        ):
            seg_10 = render_segment(idx + 1, entry, extra_dur=XFADE_10_11_SEC)
            seg_11 = render_segment(idx + 2, timeline[idx + 1])
            xfade_out = TEMP_DIR / "seg_10_11_xfade.mp4"
            render_xfade_pair(seg_10, seg_11, offset_sec=entry["dur"], duration_sec=XFADE_10_11_SEC, out_path=xfade_out)
            seg_files.append(xfade_out)
            idx += 2
        else:
            seg_files.append(render_segment(idx + 1, entry))
            idx += 1

    concat_txt = TEMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="utf-8")

    print(f"\nAssembling final video -> {OUTPUT_MP4} (audio {audio_dur:.2f}s, fade-out from {fade_start:.2f}s)...")
    if WATERMARK_PATH.exists():
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(WATERMARK_PATH),
            "-i", str(audio_path),
            "-filter_complex",
            (
                f"[1:v]scale=140:-1,format=rgba,colorchannelmixer=aa=0.85[wm_small];"
                f"[1:v]scale=280:-1,format=rgba[wm_large];"
                f"[0:v][wm_small]overlay=W-w-30:30:enable='between(t,0,{OUTRO_START_SEC})'[v1];"
                f"[v1][wm_large]overlay=W-w-40:(H-h)/2:enable='gte(t,{OUTRO_START_SEC})'[v2];"
                f"[v2]fade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}[vout];"
                f"[2:a]loudnorm=I=-12:TP=-1.5:LRA=11,afade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}[aout]"
            ),
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k",
            "-shortest",
            str(OUTPUT_MP4),
        ]
    else:
        print(f"Warning: watermark not found at {WATERMARK_PATH}; proceeding without watermark.")
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(audio_path),
            "-vf", f"fade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}",
            "-af", f"loudnorm=I=-12:TP=-1.5:LRA=11,afade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}",
            "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k",
            "-shortest",
            str(OUTPUT_MP4),
        ]
    subprocess.run(cmd, check=True)

    if not OUTPUT_MP4.exists() or OUTPUT_MP4.stat().st_size == 0:
        print("ERROR: Output video was not created or is empty.")
        sys.exit(1)

    size_mb = OUTPUT_MP4.stat().st_size / (1024 * 1024)
    print(f"\nBUILD COMPLETE: {OUTPUT_MP4} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
