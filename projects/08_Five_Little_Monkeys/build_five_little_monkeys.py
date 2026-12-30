#!/usr/bin/env python3
"""
Build script for 08_Five_Little_Monkeys.
Enforces pre-flight checks, ffprobe audio_dur, -an Veo audio stripping,
top-right watermark (0..125s) + larger right-side end-card badge (125s..end),
bold top action banners, karaoke .srt subtitles, -12 LUFS audio normalization,
--draft mode (640x360, ultrafast), and automatic finalize_release_package().
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\PipAndMilo_Factory")
PROJECT_DIR = ROOT / "Projects" / "08_Five_Little_Monkeys"
RAW_CLIPS_DIR = ROOT / "Raw_Clips" / "08_Monkey"
FINAL_DIR = ROOT / "Final_Videos"
AUDIO_PATH = ROOT / "Audio_Tracks" / "08_Five_Little_Monkeys" / "Five Little Monkeys - No More Monkeys Jumping on the Bed.mp3"
WATERMARK_PATH = ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"
SRT_PATH = PROJECT_DIR / "08_five_little_monkeys.srt"
TEMP_DIR = PROJECT_DIR / "_temp_segments"

SONG_TITLE = "Five Little Monkeys"
OUTRO_START = 125.0


def get_audio_duration(path: Path) -> float:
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


def build_segments(audio_dur: float):
    # (start_sec, end_sec, clip_file, top_banner, subtitle_text, zoom_mode)
    # zoom_mode: None | "zoom_106" | "zoom_108" | "bounce_02"
    return [
        (0.00, 11.00, "Clip 1.mp4", "5 LITTLE MONKEYS!", "Ooh, a-a-a! Let's count five little monkeys! 1, 2, 3, 4, 5!", None),
        (11.00, 15.00, "Clip 1.mp4", "5 MONKEYS!", "Five little monkeys jumping on the bed!", None),
        (15.00, 23.00, "Clip 2.mp4", "1 FELL DOWN!", "One bounced high and landed on a big soft pillow instead!", "bounce_02"),
        (23.00, 30.00, "Clip 3.mp4", "NO MORE MONKEYS!", "Mama called the doctor and the doctor said: No more monkeys jumping on the bed!", None),
        (30.00, 35.00, "Clip 4.mp4", "4 MONKEYS!", "Four little monkeys jumping on the bed!", None),
        (35.00, 43.00, "Clip 5.mp4", "1 FELL DOWN!", "One spun round, tickled his tummy and giggled on the floor!", "bounce_02"),
        (43.00, 51.00, "Clip 3.mp4", "NO MORE MONKEYS!", "Mama called the doctor and the doctor said: No more monkeys jumping on the bed!", "zoom_106"),
        (51.00, 55.00, "Clip 6.mp4", "3 MONKEYS!", "Three little monkeys jumping on the bed!", None),
        (55.00, 63.00, "Clip 7.mp4", "1 FELL DOWN!", "One wiggled his ears and shook his silly head!", "bounce_02"),
        (63.00, 70.00, "Clip 3.mp4", "NO MORE MONKEYS!", "Mama called the doctor and the doctor said: No more monkeys jumping on the bed!", None),
        (70.00, 86.00, "Clip 1.mp4", "JUMP & FREEZE!", "Hey friends, can you jump like a monkey? Jump, jump, jump! 1, 2, 3... FREEZE!", "zoom_108"),
        (86.00, 90.00, "Clip 8.mp4", "2 MONKEYS!", "Two little monkeys jumping on the bed!", None),
        (90.00, 98.00, "Clip 9.mp4", "1 FELL DOWN!", "One hopped down and rolled in a blanket, cozy and warm!", "bounce_02"),
        (98.00, 105.00, "Clip 3.mp4", "NO MORE MONKEYS!", "Mama called the doctor and the doctor said: No more monkeys jumping on the bed!", "zoom_106"),
        (105.00, 109.00, "Clip 10.mp4", "1 MONKEY!", "One little monkey jumping on the bed!", None),
        (109.00, 117.00, "Clip 11.mp4", "1 FELL DOWN!", "She bounced high, yawned big, and laid down her head!", "bounce_02"),
        (117.00, 125.00, "Clip 3.mp4", "NO MORE MONKEYS!", "Mama called the doctor and the doctor said: No more monkeys jumping on the bed!", None),
        (125.00, audio_dur, "Clip 12.mp4", "WAVE BYE-BYE!", "No little monkeys jumping on the bed! Tucked in tight! Bye-bye!", None),
    ]


def fmt_srt_time(sec: float) -> str:
    ms = int(round((sec % 1) * 1000))
    total_s = int(sec)
    s = total_s % 60
    m = (total_s // 60) % 60
    h = total_s // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(segments):
    lines = []
    for i, (start, end, _, _, sub, _) in enumerate(segments, 1):
        lines.append(f"{i}\n{fmt_srt_time(start)} --> {fmt_srt_time(end)}\n{sub}\n")
    SRT_PATH.write_text("\n".join(lines), encoding="utf-8")


def preflight_check(segments):
    missing = []
    if not AUDIO_PATH.exists():
        missing.append(str(AUDIO_PATH))
    if not WATERMARK_PATH.exists():
        missing.append(str(WATERMARK_PATH))
    for _, _, clip_file, _, _, _ in segments:
        p = RAW_CLIPS_DIR / clip_file
        if not p.exists():
            missing.append(str(p))

    print("\n=== PRE-FLIGHT SYNC TABLE ===")
    for start, end, clip_file, banner, _, zoom in segments:
        z_tag = " [1.06x ZOOM]" if zoom else ""
        print(f"  {start:6.2f}s -> {end:6.2f}s | {banner:<18} | {clip_file}{z_tag}")
    print("=============================\n")

    if missing:
        print("ERROR: Missing required files:")
        for m in sorted(set(missing)):
            print(f"  - {m}")
        sys.exit(1)


def render_segment(idx: int, start: float, end: float, clip_file: str, banner: str, zoom_mode, draft: bool) -> Path:
    dur = end - start
    src = RAW_CLIPS_DIR / clip_file
    out = TEMP_DIR / f"seg_{idx:02d}.mp4"

    w, h = (640, 360) if draft else (1920, 1080)
    fps = 30
    frames = max(1, int(round(dur * fps)))

    vf_parts = [f"scale={w}:{h}:flags=lanczos"]
    if zoom_mode == "zoom_106":
        vf_parts.append(f"zoompan=z='min(1.06,1+0.06*on/{frames})':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}")
    elif zoom_mode == "zoom_108":
        vf_parts.append(f"zoompan=z='1.08':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}")
    elif zoom_mode == "bounce_02":
        vf_parts.append(f"zoompan=z='if(lt(on,6),1.06-0.01*on,1.0)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps}")
    else:
        vf_parts.append(f"fps={fps}")

    fontsize = 22 if draft else 58
    y_pos = 14 if draft else 36
    safe_banner = banner.replace("'", "\\'").replace(":", "\\:")
    vf_parts.append(
        f"drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='{safe_banner}':fontcolor=yellow:fontsize={fontsize}:borderw=3:bordercolor=black:x=(w-text_w)/2:y={y_pos}"
    )

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-stream_loop", "-1", "-i", str(src),
        "-t", f"{dur:.3f}",
        "-an",
        "-vf", ",".join(vf_parts),
        "-c:v", "libx264",
        "-preset", "ultrafast" if draft else "medium",
        "-crf", "28" if draft else "18",
        "-pix_fmt", "yuv420p",
        str(out),
    ]
    subprocess.run(cmd, check=True)
    return out


def finalize_release_package(master_mp4: Path, segments):
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    thumb_out = FINAL_DIR / f"{SONG_TITLE.replace(' ', '_')}_thumbnail.png"
    meta_out = FINAL_DIR / f"{SONG_TITLE.replace(' ', '_')}_metadata.txt"
    short_out = FINAL_DIR / f"{SONG_TITLE.replace(' ', '_')}_short.mp4"

    # 1. Thumbnail (1280x720)
    thumb_base = PROJECT_DIR / "thumbnail_base.png"
    if not thumb_base.exists():
        thumb_base = TEMP_DIR / "thumb_frame.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "14.0", "-i", str(master_mp4), "-vframes", "1", str(thumb_base)], check=True)

    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.open(thumb_base).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
        wm = Image.open(WATERMARK_PATH).convert("RGBA")
        wm.thumbnail((160, 160), Image.Resampling.LANCZOS)
        img.paste(wm, (1280 - wm.width - 24, 24), wm)
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arialbd.ttf", 72)
        except Exception:
            font = ImageFont.load_default()
        title_txt = "FIVE LITTLE MONKEYS!"
        draw.text((64, 44), title_txt, font=font, fill="yellow", stroke_width=6, stroke_fill="black")
        img.convert("RGB").save(thumb_out)
    except Exception as e:
        print(f"Warning: Pillow thumbnail fallback ({e})")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(thumb_base), "-vf", "scale=1280:720", str(thumb_out)], check=True)

    # 2. Metadata
    lyrics_clean = "\n".join(sub for _, _, _, _, sub, _ in segments)
    meta_out.write_text(
        f"Title: Five Little Monkeys Jumping on the Bed | Pip & Milo Kids Nursery Rhyme\n"
        f"Audience: Yes, it's made for kids\n\n"
        f"Description:\nSing and jump along with Five Little Monkeys on Pip & Milo!\n\nLyrics:\n{lyrics_clean}\n\n"
        f"Tags: five little monkeys, nursery rhymes, kids songs, pip and milo, toddler counting song\n",
        encoding="utf-8",
    )

    # 3. 30s 9:16 Vertical Short (70.0s -> 100.0s: Jump & Freeze + 2 Monkeys)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", "70.0", "-t", "30.0", "-i", str(master_mp4),
        "-vf", "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
        "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        str(short_out),
    ], check=True)

    for artifact in [master_mp4, thumb_out, meta_out, short_out]:
        if not artifact.exists() or artifact.stat().st_size == 0:
            raise RuntimeError(f"Release artifact missing or empty: {artifact}")
    print("BUILD COMPLETE")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", action="store_true", help="Fast 640x360 ultrafast preview")
    args = parser.parse_args()

    audio_dur = get_audio_duration(AUDIO_PATH)
    segments = build_segments(audio_dur)
    preflight_check(segments)
    write_srt(segments)

    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    FINAL_DIR.mkdir(parents=True, exist_ok=True)

    seg_files = []
    for i, (start, end, clip_file, banner, _, zoom) in enumerate(segments, 1):
        seg_files.append(render_segment(i, start, end, clip_file, banner, zoom, args.draft))

    concat_txt = TEMP_DIR / "concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_files), encoding="utf-8")

    out_name = "Five_Little_Monkeys_DRAFT.mp4" if args.draft else "Five_Little_Monkeys.mp4"
    out_mp4 = FINAL_DIR / out_name
    srt_escaped = SRT_PATH.as_posix().replace(":", "\\:")

    if args.draft:
        vf_final = f"subtitles='{srt_escaped}':force_style='FontName=Arial,FontSize=16,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,Outline=2,MarginV=20'"
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(AUDIO_PATH),
            "-vf", vf_final,
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True)
        print(f"DRAFT COMPLETE: {out_mp4}")
    else:
        filter_complex = (
            f"[1:v]scale=140:-1,format=rgba,colorchannelmixer=aa=0.85[wm_small];"
            f"[1:v]scale=280:-1,format=rgba[wm_large];"
            f"[0:v][wm_small]overlay=W-w-30:30:enable='between(t,0,{OUTRO_START})'[v1];"
            f"[v1][wm_large]overlay=W-w-40:(H-h)/2:enable='gte(t,{OUTRO_START})'[v2];"
            f"[v2]subtitles='{srt_escaped}':force_style='FontName=Fredoka Bold,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H001A1A1A,Outline=2,Shadow=1,MarginV=28'[vout];"
            f"[2:a]loudnorm=I=-12:TP=-1.5:LRA=11[aout]"
        )
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-i", str(WATERMARK_PATH),
            "-i", str(AUDIO_PATH),
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k", "-shortest",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True)
        finalize_release_package(out_mp4, segments)


if __name__ == "__main__":
    main()
