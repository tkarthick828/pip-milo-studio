#!/usr/bin/env python3
"""
Build script for 10_Egg_Surprise_Vehicles ("4-World Surprise Egg Vehicles | Pip & Milo").
Reads Projects/10_Egg_Surprise_Vehicles/prompts.json (31 zero-gap timeline_slots,
0.00s -> 329.80s), checks for missing MP4s in Projects/10_Egg_Surprise_Vehicles/clips/,
and renders Projects/10_Egg_Surprise_Vehicles/output/10_Egg_Surprise_Vehicles_final.mp4.

Key safety rules enforced:
- Reverse / ping-pong tail fill is ALLOWED ONLY on "chorus_reusable" and "outro" clips
  (CLIP 02, 08, 13, 18, 23).
- All one-way story clips ("egg_reveal", "zone_intro", "finale") use gentle setpts
  slow-mo (up to 1.38x) and, for longer slots (e.g. CLIP 12 at 14.46s, CLIP 15 at 12.98s),
  a soft cloned last-frame hold — NEVER reverse/boomerang, so eggs never un-crack and
  vehicles never roll backward.
- Applies delogo + a subtle 3% zoom/crop (1.03x) on all clips to cleanly remove the
  bottom-right Veo watermark while keeping 1920x1080, 30 fps.
- Strips native Veo audio (-an), mixes egg_surprise_vehicles_combined.mp3 at exact
  329.80s sync (-14 LUFS loudnorm), overlays Pip_Milo_Watermark.png in the bottom-right
  corner, burns 10_egg_surprise_vehicles.srt (if present), and adds a soft 2.0s fade-out.
- Automatically generates YouTube metadata (catchy title starting with "Egg Surprise")
  and a colorful 1280x720 thumbnail with bold title text after the master render finishes.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\PipAndMilo_Factory")
PROJECT_DIR = ROOT / "Projects" / "10_Egg_Surprise_Vehicles"
PROMPTS_JSON = PROJECT_DIR / "prompts.json"
CLIPS_DIR = PROJECT_DIR / "clips"
OUTPUT_DIR = PROJECT_DIR / "output"
TEMP_DIR = PROJECT_DIR / "_temp_segments"
DEFAULT_AUDIO = ROOT / "Audio_Tracks" / "10_Egg_Surprise_Vehicles" / "egg_surprise_vehicles_combined.mp3"
SRT_PATH = PROJECT_DIR / "10_egg_surprise_vehicles.srt"
LYRICS_PATH = PROJECT_DIR / "10_master_lyrics_audited.txt"
WATERMARK_PATH = ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"
OUTPUT_MP4 = OUTPUT_DIR / "10_Egg_Surprise_Vehicles_final.mp4"
THUMBNAIL_BASE = PROJECT_DIR / "thumbnail_base.png"
OUTPUT_THUMBNAIL = OUTPUT_DIR / "10_Egg_Surprise_Vehicles_thumbnail.png"
OUTPUT_METADATA = OUTPUT_DIR / "10_Egg_Surprise_Vehicles_metadata.txt"

YOUTUBE_TITLE = "Egg Surprise! 12 Fun Vehicles for Kids (Fire Truck, JCB, Bus & More) | Pip & Milo"

WIDTH = 1920
HEIGHT = 1080
FPS = 30
FADE_OUT_SEC = 2.0
BASE_WATERMARK_ZOOM = 1.03  # 3% zoom/crop for clean edges
MAX_STORY_SLOWMO = 1.38     # max gentle slow-mo for one-way clips (no reverse!)
BOOMERANG_TYPES = {"chorus_reusable", "outro"}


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


def load_project():
    data = json.loads(PROMPTS_JSON.read_text(encoding="utf-8"))
    clip_meta = {c["file"]: c for c in data.get("clips", [])}
    timeline = []
    for slot in data.get("timeline_slots", []):
        fname = slot["clip"]
        meta = clip_meta[fname]
        start = float(slot["start"])
        end = float(slot["end"])
        timeline.append({
            "clip_id": meta["id"],
            "clip_file": fname,
            "clip_type": meta.get("type", "egg_reveal"),
            "label": slot.get("label", meta["id"]),
            "start": start,
            "end": end,
            "dur": round(end - start, 3),
            "hflip": bool(slot.get("hflip", False)),
            "zoom": float(slot.get("zoom_factor", 1.06 if slot.get("zoom") else 1.0)),
        })
    return data, timeline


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

    seen = set()
    missing = []
    for e in timeline:
        if e["clip_file"] not in seen:
            seen.add(e["clip_file"])
            p = CLIPS_DIR / e["clip_file"]
            if p.exists() and p.stat().st_size > 0:
                print(f"  [OK]      {e['clip_id']} ({e['clip_type']}) -> {e['clip_file']}")
            else:
                print(f"  [MISSING] {e['clip_id']} ({e['clip_type']}) -> {p}")
                missing.append((e["clip_id"], p))

    print("\n=== TIMELINE PLAN (31 slots, 0.00s -> 329.80s) ===")
    for idx, e in enumerate(timeline, 1):
        mode = "boomerang-allowed" if e["clip_type"] in BOOMERANG_TYPES else "forward-only (slow-mo/hold)"
        fx = []
        if e["hflip"]:
            fx.append("hflip")
        total_zoom = BASE_WATERMARK_ZOOM * e["zoom"]
        fx.append(f"zoom {total_zoom:.2f}x")
        print(
            f"  {idx:02d}. {e['start']:6.2f}s -> {e['end']:6.2f}s ({e['dur']:5.2f}s) "
            f"| {e['clip_id']} | {mode} | {', '.join(fx)} | {e['label']}"
        )
    print("==================================================\n")

    if missing:
        print(f"ABORTED: {len(missing)} clip file(s) missing in {CLIPS_DIR}")
        print("Place the missing .mp4 files above and re-run run_build.ps1.")
        sys.exit(1)


def build_post_vf(entry: dict) -> list:
    total_zoom = BASE_WATERMARK_ZOOM * entry["zoom"]
    zw = int(round(WIDTH * total_zoom))
    zh = int(round(HEIGHT * total_zoom))
    # Force even dimensions for libx264/yuv420p
    zw += zw % 2
    zh += zh % 2

    vf = [
        "delogo=x=1840:y=1020:w=74:h=54",
        f"scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos",
        f"crop={WIDTH}:{HEIGHT}",
    ]
    if entry["hflip"]:
        vf.append("hflip")
    vf.extend([f"fps={FPS}", "format=yuv420p"])
    return vf


def render_segment(idx: int, entry: dict) -> Path:
    src = CLIPS_DIR / entry["clip_file"]
    out = TEMP_DIR / f"seg_{idx:02d}.mp4"
    target_dur = entry["dur"]
    src_dur = probe_duration(src)
    post_vf = build_post_vf(entry)
    allow_boomerang = entry["clip_type"] in BOOMERANG_TYPES

    ratio = target_dur / src_dur if src_dur > 0 else 1.0

    if not allow_boomerang:
        # ONE-WAY STORY CLIP: gentle setpts slow-mo (capped) + soft last-frame hold.
        # NEVER reverse or boomerang!
        slow_factor = min(max(ratio, 1.0), MAX_STORY_SLOWMO)
        slowed_dur = src_dur * slow_factor
        hold_sec = max(0.0, target_dur - slowed_dur)

        vf_parts = [f"setpts={slow_factor:.6f}*PTS"]
        if hold_sec > 0.01:
            vf_parts.append(f"tpad=stop_mode=clone:stop_duration={hold_sec + 0.1:.3f}")
        vf_parts.extend(post_vf)
        vf_chain = ",".join(vf_parts)

        mode_note = f"forward-only pts={slow_factor:.2f}x" + (f" + hold={hold_sec:.2f}s" if hold_sec > 0.01 else "")
        cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(src),
            "-vf", vf_chain,
            "-t", f"{target_dur:.3f}",
            "-an",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-pix_fmt", "yuv420p",
            str(out),
        ]
    else:
        # REUSABLE CHORUS / OUTRO CLIP: boomerang / ping-pong tail allowed
        if ratio <= 1.28:
            vf_chain = f"setpts={ratio:.6f}*PTS," + ",".join(post_vf)
            mode_note = f"chorus/outro pts={ratio:.2f}x"
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(src),
                "-vf", vf_chain,
                "-t", f"{target_dur:.3f}",
                "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-pix_fmt", "yuv420p",
                str(out),
            ]
        else:
            slow_factor = 1.20
            fc = (
                f"[0:v]setpts={slow_factor:.6f}*PTS,split=3[vf0][vr0][vf1];"
                f"[vr0]reverse[vr1];"
                f"[vf0][vr1][vf1]concat=n=3:v=1:a=0,{','.join(post_vf)}[vout]"
            )
            mode_note = f"chorus/outro boomerang (pts={slow_factor:.2f}x)"
            cmd = [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(src),
                "-filter_complex", fc,
                "-map", "[vout]",
                "-t", f"{target_dur:.3f}",
                "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-pix_fmt", "yuv420p",
                str(out),
            ]

    print(f"  Rendering seg_{idx:02d} ({entry['clip_id']} | {entry['dur']:.2f}s | {mode_note})")
    subprocess.run(cmd, check=True)
    return out


def escape_srt_path(path: Path) -> str:
    # FFmpeg subtitles filter escaping on Windows
    return str(path).replace("\\", "/").replace(":", "\\:")


def assemble_final(segment_paths, total_dur: float, audio_path: Path, draft: bool = False):
    concat_file = TEMP_DIR / "concat_list.txt"
    concat_lines = [f"file '{p.as_posix()}'" for p in segment_paths]
    concat_file.write_text("\n".join(concat_lines), encoding="utf-8")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    fade_start = max(0.0, total_dur - FADE_OUT_SEC)
    has_watermark = WATERMARK_PATH.exists()
    has_srt = SRT_PATH.exists()

    inputs = [
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-i", str(audio_path),
    ]
    wm_idx = None
    if has_watermark:
        inputs.extend(["-i", str(WATERMARK_PATH)])
        wm_idx = 2

    v_filters = [
        f"scale={'640:360' if draft else f'{WIDTH}:{HEIGHT}'}:flags=lanczos",
        "eq=saturation=1.10:contrast=1.03:brightness=0.01",
    ]
    if not draft:
        v_filters.append("unsharp=5:5:0.5:5:5:0.0")
    if has_srt and not draft:
        srt_esc = escape_srt_path(SRT_PATH)
        v_filters.append(
            f"subtitles='{srt_esc}':force_style='FontName=Fredoka Bold,FontSize=16,"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H001A1A1A,Outline=2,Shadow=1,MarginV=28'"
        )
    v_filters.append(f"fade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}")

    if wm_idx is not None and not draft:
        fc = (
            f"[0:v]{','.join(v_filters)}[base];"
            f"[{wm_idx}:v]scale=148:-1,format=rgba,colorchannelmixer=aa=0.88[wm];"
            f"[base][wm]overlay=W-w-4:H-h-4:enable='between(t,0,{fade_start:.3f})'[vout];"
            f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}[aout]"
        )
    else:
        fc = (
            f"[0:v]{','.join(v_filters)}[vout];"
            f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=out:st={fade_start:.3f}:d={FADE_OUT_SEC:.3f}[aout]"
        )

    out_file = OUTPUT_DIR / ("10_Egg_Surprise_Vehicles_draft.mp4" if draft else OUTPUT_MP4.name)
    preset = "ultrafast" if draft else "slow"
    crf = "28" if draft else "17"

    cmd = [
        "ffmpeg", "-y", "-v", "error",
        *inputs,
        "-filter_complex", fc,
        "-map", "[vout]",
        "-map", "[aout]",
        "-t", f"{total_dur:.3f}",
        "-c:v", "libx264", "-preset", preset, "-crf", crf,
        "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "256k", "-ar", "44100",
        "-movflags", "+faststart",
        str(out_file),
    ]
    print(f"\n=== ASSEMBLING FINAL VIDEO ({'DRAFT' if draft else 'MASTER 1080p'}) ===")
    subprocess.run(cmd, check=True)
    size_mb = out_file.stat().st_size / (1024 * 1024)
    print(f"SUCCESS: {out_file} ({size_mb:.1f} MB | target {total_dur:.2f}s)")


def load_clean_lyrics() -> str:
    if not LYRICS_PATH.exists():
        return ""
    import re
    lines = []
    for raw in LYRICS_PATH.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw or raw.startswith("#"):
            continue
        cleaned = re.sub(r"\[[^\]]*\]\s*", "", raw).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def generate_metadata():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    lyrics = load_clean_lyrics()
    chapters = (
        "00:00 Egg Surprise! Opening & Conveyor Ramp\n"
        "00:22 Red Egg - Fire Truck\n"
        "00:42 Yellow Egg - School Bus\n"
        "01:02 Blue Egg - Police Car\n"
        "01:22 White Egg - Ambulance\n"
        "01:32 Zone 2: Sunny Farm!\n"
        "01:52 Green Egg - Tractor\n"
        "02:12 Orange Egg - Dump Truck\n"
        "02:31 Gold Egg - Yellow JCB Digger\n"
        "02:42 Zone 3: Harbor Boardwalk!\n"
        "03:09 Purple Egg - Shiny Train\n"
        "03:31 Pink Egg - Little Scooter\n"
        "03:54 Teal Egg - Bicycle\n"
        "04:04 Zone 4: Cloudtop Sky!\n"
        "04:24 Sky Blue Egg - Airplane\n"
        "04:44 Silver Egg - Helicopter\n"
        "04:54 Finale Party & Bye-Bye Wave!"
    )
    tags = (
        "egg surprise, egg surprise vehicles, surprise eggs for toddlers, "
        "learn vehicles for kids, fire truck, school bus, police car, ambulance, "
        "tractor, dump truck, jcb, digger, train, scooter, bicycle, airplane, "
        "helicopter, pip and milo, kids nursery rhymes, counting 1 to 12"
    )
    text = (
        f"TITLE:\n{YOUTUBE_TITLE}\n\n"
        f"AUDIENCE SETTING:\nYes, it's made for kids (COPPA Compliant)\n\n"
        f"DESCRIPTION:\n"
        f"Egg Surprise! Come join our cheerful 4-world outdoor vehicle adventure on Pip & Milo!\n"
        f"Tap, tap, crack! Open 12 colorful giant surprise eggs across the Sunny City Road, "
        f"Farm Track, Harbor Boardwalk, and Cloudtop Sky to discover amazing vehicles, fun sounds, "
        f"and playful giggles!\n\n"
        f"CHAPTERS:\n{chapters}\n\n"
        f"SING-ALONG LYRICS:\n{lyrics}\n\n"
        f"See you next time on Pip & Milo!\n\n"
        f"TAGS:\n{tags}\n"
    )
    OUTPUT_METADATA.write_text(text, encoding="utf-8")
    print(f"  [OK] Metadata saved: {OUTPUT_METADATA}")


def _find_bold_font(size: int):
    from PIL import ImageFont
    candidates = [
        r"C:\Windows\Fonts\Fredoka-Bold.ttf",
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\COMICBD.TTF",
        r"C:\Windows\Fonts\calibrib.ttf",
    ]
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def generate_thumbnail(video_path: Path):
    try:
        from PIL import Image, ImageDraw, ImageEnhance
    except ImportError:
        print("  [WARN] Pillow (PIL) not installed; skipping auto thumbnail. Install with: pip install pillow")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tmp_frame = TEMP_DIR / "thumb_src.png"
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    if THUMBNAIL_BASE.exists():
        img = Image.open(THUMBNAIL_BASE).convert("RGBA")
    else:
        # Extract clean raw Fire Truck reveal frame (ZERO burned subtitles!)
        raw_hero = CLIPS_DIR / "03_022s_egg01_red_fire_truck.mp4"
        hero_src = raw_hero if raw_hero.exists() else video_path
        hero_ss = "6.8" if raw_hero.exists() else "28.5"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", hero_ss,
                "-i", str(hero_src),
                "-frames:v", "1",
                str(tmp_frame),
            ],
            check=True,
        )
        img = Image.open(tmp_frame).convert("RGBA")

    # Crop subtle 4% edge to remove raw clip bottom-right Veo watermark
    w0, h0 = img.size
    cx = int(w0 * 0.04)
    cy = int(h0 * 0.04)
    img = img.crop((0, 0, w0 - cx, h0 - cy)).resize((1280, 720), Image.Resampling.LANCZOS)
    # Pop colors for a bright, attractive kids thumbnail
    rgb = img.convert("RGB")
    rgb = ImageEnhance.Color(rgb).enhance(1.28)
    rgb = ImageEnhance.Contrast(rgb).enhance(1.10)
    rgb = ImageEnhance.Brightness(rgb).enhance(1.06)
    img = rgb.convert("RGBA")

    # Subtle bottom-left / top gradient overlay so bold title reads cleanly
    grad = Image.new("RGBA", img.size, (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(250):
        alpha = int(125 * (1 - y / 250))
        gdraw.line([(0, y), (1280, y)], fill=(12, 20, 48, alpha))
    img = Image.alpha_composite(img, grad)

    draw = ImageDraw.Draw(img)
    title_font = _find_bold_font(112)
    sub_font = _find_bold_font(62)

    title_text = "EGG SURPRISE!"
    sub_text = "12 FUN VEHICLES!"

    # Center horizontally at top with thick dark outline + drop shadow
    tb = draw.textbbox((0, 0), title_text, font=title_font)
    tx = (1280 - (tb[2] - tb[0])) // 2
    ty = 26
    draw.text((tx + 6, ty + 8), title_text, font=title_font, fill=(10, 10, 20, 220))
    draw.text(
        (tx, ty), title_text, font=title_font,
        fill=(255, 232, 40, 255), stroke_width=10, stroke_fill=(20, 25, 65, 255)
    )

    sb = draw.textbbox((0, 0), sub_text, font=sub_font)
    sx = (1280 - (sb[2] - sb[0])) // 2
    sy = ty + (tb[3] - tb[1]) + 16
    draw.text((sx + 5, sy + 6), sub_text, font=sub_font, fill=(10, 10, 20, 210))
    draw.text(
        (sx, sy), sub_text, font=sub_font,
        fill=(255, 255, 255, 255), stroke_width=8, stroke_fill=(220, 38, 82, 255)
    )

    # Bottom-right Pip & Milo badge
    if WATERMARK_PATH.exists():
        wm = Image.open(WATERMARK_PATH).convert("RGBA")
        wm_w = 165
        wm_h = int(wm.height * (wm_w / wm.width))
        wm = wm.resize((wm_w, wm_h), Image.Resampling.LANCZOS)
        img.alpha_composite(wm, (1280 - wm_w - 4, 720 - wm_h - 4))

    img.convert("RGB").save(OUTPUT_THUMBNAIL, "PNG", optimize=True)
    print(f"  [OK] Thumbnail saved: {OUTPUT_THUMBNAIL}")


def finalize_release_package(video_path: Path):
    print("\n=== GENERATING YOUTUBE METADATA & THUMBNAIL ===")
    generate_metadata()
    generate_thumbnail(video_path)


def main():
    parser = argparse.ArgumentParser(description="Build 10_Egg_Surprise_Vehicles final video")
    parser.add_argument("--draft", action="store_true", help="Fast 640x360 preview render")
    parser.add_argument("--audio", type=Path, default=DEFAULT_AUDIO, help="Override master audio MP3")
    args = parser.parse_args()

    data, timeline = load_project()
    total_dur = float(data.get("total_duration_sec", 329.80))
    check_prerequisites(timeline, args.audio)

    if TEMP_DIR.exists():
        shutil.rmtree(TEMP_DIR)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    segment_paths = []
    for idx, entry in enumerate(timeline, 1):
        segment_paths.append(render_segment(idx, entry))

    assemble_final(segment_paths, total_dur, args.audio, draft=args.draft)
    if not args.draft:
        finalize_release_package(OUTPUT_MP4)

    shutil.rmtree(TEMP_DIR, ignore_errors=True)
    print("BUILD COMPLETE")


if __name__ == "__main__":
    main()
