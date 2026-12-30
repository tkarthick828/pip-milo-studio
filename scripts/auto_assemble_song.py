"""
auto_assemble_song.py — Cocomelon-standard 1080p broadcast assembly for Pip & Milo.
Usage: py scripts/auto_assemble_song.py <ProjectName> [--punch-in] [--outro Outro_01_Milo_Clean.mp4] [--draft]
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(r"D:\PipAndMilo_Factory")
SUNO_TAG_RE = re.compile(r"\[.*?\]")
TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
DEFAULT_OUTRO = "Outro_01_Milo_Clean.mp4"


def clean_srt_file(srt_path: Path, out_path: Path) -> str:
    """Strip Suno [tags] from SRT cues and detect language font."""
    raw = srt_path.read_text(encoding="utf-8-sig")
    cleaned_lines = []
    for line in raw.splitlines():
        if "-->" in line or line.strip().isdigit() or not line.strip():
            cleaned_lines.append(line)
        else:
            cleaned = re.sub(r"\s{2,}", " ", SUNO_TAG_RE.sub("", line)).strip()
            cleaned_lines.append(cleaned)
    cleaned_text = "\n".join(cleaned_lines)
    out_path.write_text(cleaned_text, encoding="utf-8")
    return "Nirmala UI" if TAMIL_RE.search(cleaned_text) else "Fredoka Bold"


def _load_bold_font(size: int) -> ImageFont.FreeTypeFont:
    """Load a bold rounded/bubbly font for thumbnail titles."""
    candidates = [
        r"C:\Windows\Fonts\Fredoka-Bold.ttf",
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def _get_media_duration(media_path: Path) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)
    ], text=True).strip()
    return float(out)


def finalize_release_package(
    proj_name: str,
    proj_dir: Path,
    out_dir: Path,
    final_mp4: Path,
    cleaned_srt: Path,
    data: dict,
) -> None:
    """Automatically generate thumbnail, metadata, and 9:16 Short, then assert all 4 exist."""
    song_slug = data.get("song_title_slug", proj_name)
    display_title = data.get("title", proj_name.replace("_", " "))
    thumb_path = out_dir / f"{song_slug}_thumbnail.png"
    meta_path = out_dir / f"{song_slug}_metadata.txt"
    short_path = out_dir / f"{song_slug}_short.mp4"

    # 1. Auto-Generated Thumbnail (1280x720)
    base_thumb = proj_dir / "thumbnail_base.png"
    extracted_frame = proj_dir / "_thumb_frame.png"
    if base_thumb.exists():
        src_img_path = base_thumb
    else:
        dur = _get_media_duration(final_mp4)
        sample_ts = min(max(dur * 0.35, 5.0), max(dur - 2.0, 1.0))
        subprocess.run([
            "ffmpeg", "-y", "-ss", f"{sample_ts:.2f}", "-i", str(final_mp4),
            "-frames:v", "1", "-q:v", "2", str(extracted_frame)
        ], check=True)
        src_img_path = extracted_frame

    img = Image.open(src_img_path).convert("RGBA").resize((1280, 720), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(img)
    font = _load_bold_font(76)
    title_upper = display_title.upper()
    # Wrap title if long
    words = title_upper.split()
    lines_txt = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        if len(test) <= 18:
            cur = test
        else:
            if cur:
                lines_txt.append(cur)
            cur = w
    if cur:
        lines_txt.append(cur)

    y_pos = 36
    for line in lines_txt[:3]:
        draw.text(
            (48, y_pos), line, font=font,
            fill=(255, 230, 60, 255),
            stroke_width=8, stroke_fill=(26, 26, 26, 255)
        )
        y_pos += 86

    wm_path = BASE_DIR / "Brand_Assets" / "Pip_Milo_Watermark.png"
    if wm_path.exists():
        wm = Image.open(wm_path).convert("RGBA")
        wm_w = 180
        wm_h = int(wm.height * (wm_w / wm.width))
        wm = wm.resize((wm_w, wm_h), Image.Resampling.LANCZOS)
        img.alpha_composite(wm, (1280 - wm_w - 30, 30))

    img.convert("RGB").save(thumb_path, "PNG")
    if extracted_frame.exists():
        extracted_frame.unlink()
    print(f"[RELEASE] Thumbnail saved: {thumb_path}")

    # 2. Auto-Generated YouTube Metadata
    lyrics_lines = []
    if cleaned_srt.exists():
        for line in cleaned_srt.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.isdigit() or "-->" in s:
                continue
            lyrics_lines.append(SUNO_TAG_RE.sub("", s).strip())
    clean_lyrics = "\n".join(dict.fromkeys(lyrics_lines))

    seo_title = f"{display_title} | Pip & Milo Kids Nursery Rhymes & Songs"
    tags = ", ".join([
        display_title.lower(), "pip and milo", "nursery rhymes", "kids songs",
        "toddler songs", "baby songs", "3d animation", "sing along", "made for kids"
    ])
    meta_content = (
        f"Title: {seo_title}\n"
        f"Audience: Yes, it's made for kids\n\n"
        f"Description:\n"
        f"Sing along with Magi, Ini, Pip, and Milo in \"{display_title}\"! "
        f"A fun, gentle 3D animated nursery rhyme for toddlers and kids.\n\n"
        f"Lyrics:\n{clean_lyrics}\n\n"
        f"Tags:\n{tags}\n"
    )
    meta_path.write_text(meta_content, encoding="utf-8")
    print(f"[RELEASE] Metadata saved: {meta_path}")

    # 3. Auto-Generated 9:16 Vertical Short (25-35s chorus)
    short_start = float(data.get("short_start", 15.0))
    short_dur = float(data.get("short_duration", 30.0))
    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{short_start:.2f}", "-t", f"{short_dur:.2f}",
        "-i", str(final_mp4),
        "-vf", "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", str(short_path)
    ], check=True)
    print(f"[RELEASE] Vertical Short saved: {short_path}")

    # 4. Exit Gate: Assert all 4 release artifacts exist and are > 0 bytes
    artifacts = [final_mp4, thumb_path, meta_path, short_path]
    for art in artifacts:
        assert art.exists() and art.stat().st_size > 0, f"Release gate failed: missing or empty {art}"
    print("BUILD COMPLETE")


def main():
    parser = argparse.ArgumentParser(description="Assemble Pip & Milo song with Cocomelon broadcast mastering.")
    parser.add_argument("project", help="Project folder name under Projects/")
    parser.add_argument("--punch-in", action="store_true", help="Apply 4.0s mid-clip 1.0x -> 1.12x slow zoom-in")
    parser.add_argument("--outro", default=DEFAULT_OUTRO, help="Non-overlapping outro bumper in Brand_Assets/")
    parser.add_argument("--draft", action="store_true", help="Fast 640x360 draft preview (skips release package)")
    args = parser.parse_args()

    proj_name = args.project
    proj_dir = BASE_DIR / "Projects" / proj_name
    raw_dir = BASE_DIR / "Raw_Clips" / proj_name
    aud_dir = BASE_DIR / "Audio_Tracks" / proj_name
    out_dir = BASE_DIR / "Final_Videos"
    out_dir.mkdir(parents=True, exist_ok=True)

    data = json.loads((proj_dir / "prompts.json").read_text(encoding="utf-8-sig"))
    audio_file = aud_dir / data["audio_file"]
    srt_file = aud_dir / data.get("subtitle_file", f"{proj_name.lower()}.srt")

    missing = [c["filename"] for c in data["clips"] if not (raw_dir / c["filename"]).exists()]
    if missing:
        print(f"[ERROR] Missing {len(missing)} clips in {raw_dir}:")
        for m in missing:
            print(" -", m)
        sys.exit(1)

    norm_dir = raw_dir / "_normalized"
    norm_dir.mkdir(exist_ok=True)
    concat_list = norm_dir / "concat.txt"

    lines = []
    for c in data["clips"]:
        src = raw_dir / c["filename"]
        dst = norm_dir / c["filename"]
        use_punch = args.punch_in or c.get("punch_in", False)
        slowmo = c.get("post_hatch_slowmo")
        if not dst.exists():
            print(f"[NORMALIZE] {c['filename']} -> 1920x1080 30fps (punch_in={use_punch}, slowmo={slowmo})")
            if slowmo:
                # 0.0-4.0s at 1.0x; 4.0-8.0s slowed by slowmo (e.g. 1.6x -> 6.4s) with 1.0x->1.06x zoom-in
                vf_fc = (
                    f"[0:v]split=2[v1][v2];"
                    f"[v1]trim=0:4.0,setpts=PTS-STARTPTS,scale=1920:1080:flags=lanczos,fps=30[p1];"
                    f"[v2]trim=4.0:8.0,setpts={slowmo}*(PTS-STARTPTS),scale=1920:1080:flags=lanczos,fps=30,"
                    f"zoompan=z='1.0+0.009375*in_time':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30[p2];"
                    f"[p1][p2]concat=n=2:v=1:a=0[vout]"
                )
                subprocess.run([
                    "ffmpeg", "-y", "-i", str(src),
                    "-filter_complex", vf_fc, "-map", "[vout]",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an", str(dst)
                ], check=True)
            elif use_punch:
                vf = (
                    "scale=1920:1080:flags=lanczos,fps=30,"
                    "zoompan=z='if(lt(in_time,4.0),1.0,1.0+0.03*(in_time-4.0))':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30"
                )
                subprocess.run([
                    "ffmpeg", "-y", "-i", str(src),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an", str(dst)
                ], check=True)
            else:
                vf = "scale=1920:1080:flags=lanczos,fps=30"
                subprocess.run([
                    "ffmpeg", "-y", "-i", str(src),
                    "-vf", vf,
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an", str(dst)
                ], check=True)
        lines.append(f"file '{dst.as_posix()}'")

    # Append clean non-overlapping outro bumper if present
    outro_path = BASE_DIR / "Brand_Assets" / args.outro
    if outro_path.exists() and "overlap" not in args.outro.lower():
        outro_norm = norm_dir / args.outro
        if not outro_norm.exists():
            subprocess.run([
                "ffmpeg", "-y", "-i", str(outro_path),
                "-vf", "scale=1920:1080:flags=lanczos,fps=30",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-an", str(outro_norm)
            ], check=True)
        lines.append(f"file '{outro_norm.as_posix()}'")

    concat_list.write_text("\n".join(lines), encoding="utf-8")
    merged_video = norm_dir / "merged_no_audio.mp4"

    print("[CONCAT] Merging all clips (0.0s beat-matched hard cuts)...")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", str(merged_video)
    ], check=True)

    cleaned_srt = norm_dir / "cleaned_subtitles.srt"
    font_name = clean_srt_file(srt_file, cleaned_srt)
    srt_escaped = cleaned_srt.as_posix().replace(":", "\\:")

    song_slug = data.get("song_title_slug", proj_name)
    if args.draft:
        final_mp4 = out_dir / f"{song_slug}_draft.mp4"
        master_vf = (
            "scale=640:360,"
            f"subtitles='{srt_escaped}':charenc=UTF-8:force_style="
            f"'FontName={font_name},FontSize=16,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H001A1A1A,BorderStyle=1,Outline=2,Shadow=1,MarginV=28'"
        )
        print(f"[DRAFT] Fast 360p preview -> {final_mp4}...")
        subprocess.run([
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-i", str(audio_file),
            "-vf", master_vf,
            "-c:v", "libx264", "-crf", "28", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest", str(final_mp4)
        ], check=True)
        print(f"\n[SUCCESS] Draft preview ready: {final_mp4}")
    else:
        final_mp4 = out_dir / f"{song_slug}.mp4"
        master_vf = (
            "scale=1920:1080:flags=lanczos,unsharp=5:5:0.6:5:5:0.0,"
            "eq=saturation=1.12:contrast=1.04:brightness=0.02,"
            f"subtitles='{srt_escaped}':charenc=UTF-8:force_style="
            f"'FontName={font_name},FontSize=16,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H001A1A1A,BorderStyle=1,Outline=2,Shadow=1,MarginV=28'"
        )

        print(f"[FINAL] Broadcast mastering ({font_name}) -> {final_mp4}...")
        subprocess.run([
            "ffmpeg", "-y",
            "-i", str(merged_video),
            "-i", str(audio_file),
            "-vf", master_vf,
            "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k",
            "-shortest", str(final_mp4)
        ], check=True)

        print(f"\n[SUCCESS] Final video ready: {final_mp4}")
        finalize_release_package(proj_name, proj_dir, out_dir, final_mp4, cleaned_srt, data)


if __name__ == "__main__":
    main()
