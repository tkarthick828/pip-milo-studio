"""Build the Pip & Milo 8-Song Mega Compilation (1080p, 30fps, 48kHz, -14 LUFS).

Outputs inside D:\\PipAndMilo_Factory\\Final_Videos\\:
  - Pip_and_Milo_8_Song_Compilation.mp4
  - Pip_and_Milo_8_Song_Compilation_thumbnail.png
  - Pip_and_Milo_8_Song_Compilation_metadata.txt

Enforces the Zero-Orphan Rule: removes all temporary segment files after build.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\PipAndMilo_Factory")
OUT_DIR = ROOT / "Final_Videos"
TMP_DIR = OUT_DIR / "_tmp_8song_comp"
WATERMARK = ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"

OUT_MP4 = OUT_DIR / "Pip_and_Milo_8_Song_Compilation.mp4"
OUT_THUMB = OUT_DIR / "Pip_and_Milo_8_Song_Compilation_thumbnail.png"
OUT_META = OUT_DIR / "Pip_and_Milo_8_Song_Compilation_metadata.txt"

# (chapter_label, file_path, start_sec, end_sec_or_None)
SEGMENTS: list[tuple[str, Path, float, float | None]] = [
    (
        "Eating a Rainbow! Yummy Veggies Market Song",
        ROOT / "pip-milo-studio" / "projects" / "12_Veggies" / "output" / "12_Veggies_final.mp4",
        0.0,
        None,
    ),
    (
        "Good Habits Song",
        ROOT / "Projects" / "09_Good_Habits" / "output" / "09_Good_Habits_final.mp4",
        0.0,
        None,
    ),
    (
        "Farm Animals Song - Playing on the Sunny Farm",
        ROOT / "Final_Videos" / "Playing_on_the_Sunny_Farm_FINAL_CLEAN.mp4",
        0.0,
        None,
    ),
    (
        "Jingle Bells",
        ROOT / "Final_Videos" / "03_Jingle_Bells_final.mp4",
        0.0,
        None,
    ),
    (
        "Five Little Monkeys Jumping on the Bed",
        ROOT / "Final_Videos" / "Five_Little_Monkeys.mp4",
        0.0,
        None,
    ),
    (
        "Rolly Polly",
        ROOT / "Final_Videos" / "07_Rolly_Polly_final_v4.mp4",
        0.0,
        None,
    ),
    (
        "The Wheels on the Bus",
        ROOT / "Output_Videos" / "01_Bus_Farm_Stars_final.mp4",
        4.533333,
        164.066667,
    ),
    (
        "Freeze Dance!",
        ROOT / "pip-milo-studio" / "projects" / "11_Freeze_Dance" / "output" / "11_Freeze_Dance_final.mp4",
        0.0,
        None,
    ),
]


def run(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return res.stdout


def probe_duration(path: Path) -> float:
    out = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    ).strip()
    return float(out)


def fmt_ts(sec: float) -> str:
    total = int(round(sec))
    m, s = divmod(total, 60)
    return f"{m:02d}:{s:02d}"


def preflight() -> None:
    print("=== Pre-Flight Check ===")
    for label, path, start, end in SEGMENTS:
        if not path.exists() or path.stat().st_size == 0:
            sys.exit(f"ERROR: Missing or empty source file for '{label}': {path}")
        full_dur = probe_duration(path)
        seg_dur = (end if end is not None else full_dur) - start
        print(f"  OK  {seg_dur:6.2f}s  {label} ({path.name})")
    if not WATERMARK.exists():
        print(f"  WARN Watermark not found at {WATERMARK}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def normalize_segment(idx: int, label: str, src: Path, start: float, end: float | None) -> tuple[Path, float]:
    full_dur = probe_duration(src)
    dur = (end if end is not None else full_dur) - start
    out_seg = TMP_DIR / f"seg_{idx:02d}.mp4"

    fade_in = 0.40
    fade_out = 0.50
    fade_out_start = max(0.0, dur - fade_out)

    vf = (
        f"scale=1920:1080:flags=lanczos,"
        f"fps=30,format=yuv420p,"
        f"fade=t=in:st=0:d={fade_in},"
        f"fade=t=out:st={fade_out_start:.3f}:d={fade_out}"
    )
    af = (
        f"aresample=48000,"
        f"aformat=sample_fmts=fltp:channel_layouts=stereo,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11,"
        f"afade=t=in:st=0:d={fade_in},"
        f"afade=t=out:st={fade_out_start:.3f}:d={fade_out}"
    )

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "warning"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(src), "-t", f"{dur:.3f}"]
    cmd += [
        "-vf", vf,
        "-af", af,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-r", "30",
        "-c:a", "aac",
        "-b:a", "192k",
        "-ar", "48000",
        "-ac", "2",
        str(out_seg),
    ]
    print(f"[{idx}/{len(SEGMENTS)}] Normalizing '{label}' ({dur:.1f}s)...")
    subprocess.run(cmd, check=True)
    actual_dur = probe_duration(out_seg)
    return out_seg, actual_dur


def concat_segments(seg_files: list[Path]) -> None:
    list_file = TMP_DIR / "concat.txt"
    lines = []
    for f in seg_files:
        escaped = str(f).replace("'", "'\\''")
        lines.append(f"file '{escaped}'")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Concatenating {len(seg_files)} segments into {OUT_MP4.name}...")
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(OUT_MP4),
    ]
    subprocess.run(cmd, check=True)


def make_thumbnail(seg_files: list[Path]) -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        print("WARN: Pillow not installed, skipping thumbnail generation.")
        return

    print("Generating 1280x720 compilation thumbnail...")
    # Pick 4 bright, recognizable songs for a 2x2 grid:
    # Veggies (0), Good Habits (1), Farm Animals (2), Jingle Bells (3)
    picks = [(0, 20.0), (1, 18.0), (2, 18.0), (3, 20.0)]
    tiles: list[Image.Image] = []
    for seg_idx, ts in picks:
        frame_path = TMP_DIR / f"thumb_{seg_idx}.jpg"
        subprocess.run(
            [
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{ts:.1f}",
                "-i", str(seg_files[seg_idx]),
                "-frames:v", "1",
                "-q:v", "2",
                str(frame_path),
            ],
            check=True,
        )
        im = Image.open(frame_path).convert("RGB").resize((640, 360), Image.Resampling.LANCZOS)
        tiles.append(im)

    canvas = Image.new("RGB", (1280, 720), (255, 255, 255))
    canvas.paste(tiles[0], (0, 0))
    canvas.paste(tiles[1], (640, 0))
    canvas.paste(tiles[2], (0, 360))
    canvas.paste(tiles[3], (640, 360))

    draw = ImageDraw.Draw(canvas)
    # Crisp white grid dividers
    draw.rectangle([636, 0, 644, 720], fill=(255, 255, 255))
    draw.rectangle([0, 356, 1280, 364], fill=(255, 255, 255))

    # Load bold font
    font_candidates = [
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
    ]
    font_path = next((p for p in font_candidates if os.path.exists(p)), None)
    font_big = ImageFont.truetype(font_path, 96) if font_path else ImageFont.load_default()
    font_sub = ImageFont.truetype(font_path, 48) if font_path else ImageFont.load_default()

    # Center pill banner for high CTR readability
    pill_box = [220, 265, 1060, 455]
    draw.rounded_rectangle(pill_box, radius=42, fill=(255, 71, 87), outline=(255, 255, 255), width=10)

    title_text = "8 KIDS SONGS!"
    bbox = draw.textbbox((0, 0), title_text, font=font_big)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (1280 - tw) // 2
    ty = 278
    draw.text((tx, ty), title_text, font=font_big, fill=(255, 234, 0), stroke_width=6, stroke_fill=(30, 30, 30))

    sub_text = "23 MIN SING-ALONG"
    sbbox = draw.textbbox((0, 0), sub_text, font=font_sub)
    sw, sh = sbbox[2] - sbbox[0], sbbox[3] - sbbox[1]
    sx = (1280 - sw) // 2
    sy = 385
    draw.text((sx, sy), sub_text, font=font_sub, fill=(255, 255, 255), stroke_width=4, stroke_fill=(30, 30, 30))

    # Overlay watermark badge top-right
    if WATERMARK.exists():
        wm = Image.open(WATERMARK).convert("RGBA")
        wm.thumbnail((170, 170), Image.Resampling.LANCZOS)
        canvas.paste(wm, (1280 - wm.width - 20, 18), wm)

    canvas.save(OUT_THUMB, "PNG", optimize=True)
    print(f"Saved thumbnail: {OUT_THUMB}")


def write_metadata(chapters: list[tuple[str, float]], total_dur: float) -> None:
    chap_lines = [f"{fmt_ts(start)} - {label}" for label, start in chapters]
    meta = f"""TITLE:
Yummy Veggies + Good Habits + Farm Animals + Jingle Bells + Five Little Monkeys + Rolly Polly + Wheels on the Bus + Freeze Dance | 23 Min Kids Songs Compilation | Pip & Milo

AUDIENCE SETTING (COPPA):
Yes, it's made for kids

RUNTIME:
{fmt_ts(total_dur)} ({total_dur:.1f} seconds)

DESCRIPTION:
Sing, dance, learn, and play along with Pip & Milo in this cheerful 23-minute 3D animated kids nursery rhyme compilation!

Includes 8 favorite toddler sing-along songs:
- Eating a Rainbow! Yummy Veggies Market Song
- Good Habits Song (Brush Teeth, Wash Hands & More)
- Farm Animals Song (Playing on the Sunny Farm)
- Jingle Bells
- Five Little Monkeys Jumping on the Bed
- Rolly Polly
- The Wheels on the Bus
- Freeze Dance! (Wiggle, Jump, March & Statue Pose)

Safe, gentle, joyful English sing-along fun for toddlers, preschool, and kindergarten learners.

CHAPTERS:
{chr(10).join(chap_lines)}

TAGS:
Pip and Milo, kids songs compilation, nursery rhymes for kids, yummy veggies song, eating a rainbow, good habits song, farm animals song, jingle bells, five little monkeys, rolly polly, wheels on the bus, freeze dance for kids, toddler sing along, preschool songs, 3D kids animation
"""
    OUT_META.write_text(meta, encoding="utf-8")
    print(f"Saved metadata: {OUT_META}")


def main() -> None:
    preflight()
    if TMP_DIR.exists():
        shutil.rmtree(TMP_DIR)
    TMP_DIR.mkdir(parents=True, exist_ok=True)

    seg_files: list[Path] = []
    chapters: list[tuple[str, float]] = []
    cursor = 0.0

    for idx, (label, path, start, end) in enumerate(SEGMENTS, start=1):
        out_seg, actual_dur = normalize_segment(idx, label, path, start, end)
        seg_files.append(out_seg)
        chapters.append((label, cursor))
        cursor += actual_dur

    concat_segments(seg_files)
    final_dur = probe_duration(OUT_MP4)
    make_thumbnail(seg_files)
    write_metadata(chapters, final_dur)

    # Zero-Orphan cleanup
    shutil.rmtree(TMP_DIR, ignore_errors=True)

    size_mb = OUT_MP4.stat().st_size / (1024 * 1024)
    print("\n=== BUILD COMPLETE ===")
    print(f"Video:     {OUT_MP4} ({size_mb:.1f} MB, {fmt_ts(final_dur)})")
    print(f"Thumbnail: {OUT_THUMB}")
    print(f"Metadata:  {OUT_META}")


if __name__ == "__main__":
    main()
