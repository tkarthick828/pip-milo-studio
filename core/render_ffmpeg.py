"""Single reusable FFmpeg renderer driven by projects/<project_id>/prompts.json.

Includes:
- Complete Veo watermark removal (clean 8% zoom/crop, zero blur patch)
- Burned-in sing-along UTF-8 SRT subtitles
- Automated post-render release gate: thumbnail + metadata + 9:16 Short
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"
BRAND_WATERMARK_CANDIDATES = [
    STUDIO_ROOT / "assets" / "Pip_Milo_Watermark.png",
    STUDIO_ROOT.parent / "Brand_Assets" / "Pip_Milo_Watermark.png",
]

TARGET_W = 1920
TARGET_H = 1080
TARGET_FPS = 30
# Top-left anchored 93% crop preserves headroom while cutting the bottom-right Veo watermark.
WATERMARK_CROP = "crop=iw*0.93:ih*0.93:0:0,scale=1920:1080:flags=lanczos"
PING_PONG_ALLOWED_TYPES = {"chorus_reusable", "outro"}
END_FADE_SEC = 2.0
SUBTITLE_STYLE = (
    "FontName=Arial Rounded MT Bold,FontSize=18,"
    "PrimaryColour=&H00FFFFFF,OutlineColour=&H001A1A1A,"
    "BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=45"
)


def _require_tool(name: str) -> None:
    if not shutil.which(name):
        raise RuntimeError(f"Required system tool '{name}' not found on PATH.")


def _probe_duration(media_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def _find_audio(project_dir: Path) -> Path:
    audio_dir = project_dir / "audio"
    mp3s = sorted(audio_dir.glob("*.mp3"))
    if not mp3s:
        raise FileNotFoundError(f"No .mp3 file found inside {audio_dir}")
    return mp3s[0]


def _find_srt(project_dir: Path) -> Path | None:
    sub_dir = project_dir / "subtitles"
    if not sub_dir.is_dir():
        return None
    srts = sorted(sub_dir.glob("*.srt"))
    return srts[0] if srts else None


def _find_brand_watermark() -> Path | None:
    for p in BRAND_WATERMARK_CANDIDATES:
        if p.is_file():
            return p
    return None


def _ffmpeg_escape_path(path: Path) -> str:
    """Escape a Windows or POSIX path for FFmpeg's subtitles/drawtext filters."""
    s = path.resolve().as_posix()
    # Escape colon after drive letter (e.g. D:/... -> D\:/...)
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def _ffmpeg_escape_text(text: str) -> str:
    """Escape special characters for FFmpeg drawtext text= values."""
    return (
        text.replace("\\", "\\\\")
        .replace(":", "\\:")
        .replace("'", "\\'")
        .replace("%", "\\%")
    )


def _find_letter_overlay_font() -> Path | None:
    candidates = [
        Path(r"C:\Windows\Fonts\ARLRDBD.TTF"),
        Path(r"C:\Windows\Fonts\comicbd.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ]
    for p in candidates:
        if p.is_file():
            return p
    return None


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def _generate_letter_badge_pngs(project_dir: Path) -> list[tuple[Path, float, float]]:
    """Pre-render crisp rounded mixed-color A-Z sticker badge PNGs via Pillow."""
    overlays_path = project_dir / "letter_overlays.json"
    if not overlays_path.is_file():
        return []
    entries = json.loads(overlays_path.read_text(encoding="utf-8"))
    if not isinstance(entries, list) or not entries:
        return []

    from PIL import Image, ImageDraw, ImageFont

    badges_dir = project_dir / "badges"
    badges_dir.mkdir(parents=True, exist_ok=True)

    font_path = _find_letter_overlay_font()
    font_letter = ImageFont.truetype(str(font_path), 116) if font_path else ImageFont.load_default()
    font_word = ImageFont.truetype(str(font_path), 56) if font_path else ImageFont.load_default()
    emoji_font_path = Path(r"C:\Windows\Fonts\seguiemj.ttf")
    font_emoji = ImageFont.truetype(str(emoji_font_path), 96) if emoji_font_path.is_file() else None

    results: list[tuple[Path, float, float]] = []
    for item in entries:
        letter = str(item.get("letter", "")).strip().upper()
        word = str(item.get("word", "")).strip()
        icon = str(item.get("icon", "")).strip()
        if not letter:
            continue
        start = float(item.get("start", 0.0))
        end = float(item.get("end", start))
        if end <= start:
            continue

        box_rgba = _hex_to_rgba(str(item.get("box_color", "#2563EB")), 242)
        letter_rgba = _hex_to_rgba(str(item.get("letter_color", "#FFE033")), 255)
        word_rgba = _hex_to_rgba(str(item.get("word_color", "#FFFFFF")), 255)
        border_rgba = _hex_to_rgba(str(item.get("border_color", "#1E293B")), 255)

        # Render icon crop cleanly first (full-color Segoe UI Emoji)
        icon_img = None
        if icon and font_emoji:
            tmp_icon = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            ImageDraw.Draw(tmp_icon).text((20, 20), icon, font=font_emoji, embedded_color=True)
            bb = tmp_icon.getbbox()
            if bb:
                cropped = tmp_icon.crop(bb)
                cropped.thumbnail((104, 104), Image.Resampling.LANCZOS)
                icon_img = cropped

        # Measure layout
        probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        lb = probe.textbbox((0, 0), letter, font=font_letter, stroke_width=7)
        lw = lb[2] - lb[0]
        wb = probe.textbbox((0, 0), word, font=font_word, stroke_width=5) if word else (0, 0, 0, 0)
        ww = wb[2] - wb[0]

        card_h = 156
        letter_tile_w = max(132, lw + 44)
        icon_slot_w = (icon_img.width + 26) if icon_img else 0
        word_slot_w = (ww + 36) if word else 0
        card_w = letter_tile_w + icon_slot_w + word_slot_w + 26
        pad = 14

        canvas = Image.new("RGBA", (card_w + pad * 2, card_h + pad * 2), (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)

        # Soft drop shadow + main rounded pill card
        draw.rounded_rectangle(
            (pad + 5, pad + 7, pad + card_w + 5, pad + card_h + 7),
            radius=34,
            fill=(0, 0, 0, 110),
        )
        draw.rounded_rectangle(
            (pad, pad, pad + card_w, pad + card_h),
            radius=34,
            fill=(255, 255, 255, 238),
            outline=border_rgba,
            width=6,
        )
        # Vibrant mixed-color square tile for the big letter
        draw.rounded_rectangle(
            (pad + 10, pad + 10, pad + letter_tile_w - 2, pad + card_h - 10),
            radius=26,
            fill=box_rgba,
            outline=border_rgba,
            width=5,
        )
        # Big letter centered inside the colored tile
        cx = pad + (letter_tile_w + 8) // 2
        cy = pad + card_h // 2
        draw.text(
            (cx, cy),
            letter,
            font=font_letter,
            fill=letter_rgba,
            stroke_width=7,
            stroke_fill=border_rgba,
            anchor="mm",
        )

        # Paste cute cartoon sticker icon
        x_cursor = pad + letter_tile_w + 14
        if icon_img:
            iy = pad + (card_h - icon_img.height) // 2
            canvas.alpha_composite(icon_img, (x_cursor, iy))
            x_cursor += icon_img.width + 18

        # Word label in complementary mixed color pill
        if word:
            wy = pad + card_h // 2
            draw.rounded_rectangle(
                (x_cursor - 6, pad + 32, x_cursor + ww + 22, pad + card_h - 32),
                radius=22,
                fill=border_rgba,
            )
            draw.text(
                (x_cursor + 8, wy),
                word,
                font=font_word,
                fill=word_rgba,
                stroke_width=2,
                stroke_fill=border_rgba,
                anchor="lm",
            )

        out_path = badges_dir / f"{letter}.png"
        canvas.save(out_path)
        results.append((out_path, start, end))

    print(f"[render] Generated {len(results)} A-Z sticker badge PNG(s) in {badges_dir}")
    return results


def _build_base_vf(slot: dict) -> str:
    filters = [WATERMARK_CROP]
    zoom = slot.get("zoom")
    if zoom and float(zoom) > 1.0:
        z = float(zoom)
        zw = int(round(TARGET_W * z))
        zh = int(round(TARGET_H * z))
        zw += zw % 2
        zh += zh % 2
        filters.append(f"scale={zw}:{zh}:flags=lanczos,crop={TARGET_W}:{TARGET_H}")
    if slot.get("hflip"):
        filters.append("hflip")
    filters.append(f"fps={TARGET_FPS}")
    filters.append("format=yuv420p")
    return ",".join(filters)


def _render_segment(
    src_clip: Path,
    out_seg: Path,
    slot_duration: float,
    clip_type: str,
    slot: dict,
) -> None:
    src_dur = _probe_duration(src_clip)
    base_vf = _build_base_vf(slot)

    if src_dur >= slot_duration - 0.02:
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_clip),
            "-t",
            f"{slot_duration:.3f}",
            "-vf",
            base_vf,
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(out_seg),
        ]
        subprocess.run(cmd, check=True)
        return

    if clip_type in PING_PONG_ALLOWED_TYPES:
        fc = (
            f"[0:v]{base_vf},split=2[fwd][rev_in];"
            f"[rev_in]reverse[rev];"
            f"[fwd][rev]concat=n=2:v=1:a=0[pp]"
        )
        cmd = [
            "ffmpeg",
            "-y",
            "-i",
            str(src_clip),
            "-filter_complex",
            fc,
            "-map",
            "[pp]",
            "-t",
            f"{slot_duration:.3f}",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(out_seg),
        ]
        subprocess.run(cmd, check=True)
        return

    ratio = slot_duration / max(src_dur, 0.1)
    slow_factor = min(ratio, 1.25)
    stretched_dur = src_dur * slow_factor
    pad_dur = max(0.0, slot_duration - stretched_dur)

    vf = f"{base_vf},setpts={slow_factor:.4f}*PTS"
    if pad_dur > 0.01:
        vf += f",tpad=stop_mode=clone:stop_duration={pad_dur:.3f}"

    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(src_clip),
        "-t",
        f"{slot_duration:.3f}",
        "-vf",
        vf,
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        str(out_seg),
    ]
    subprocess.run(cmd, check=True)


def finalize_release_package(project_id: str, final_video: Path) -> None:
    """Automated post-render release gate: thumbnail, metadata, 9:16 Short."""
    project_dir = PROJECTS_DIR / project_id
    output_dir = project_dir / "output"
    prompts_path = project_dir / "prompts.json"
    config_path = project_dir / "config.json"

    prompts_data = json.loads(prompts_path.read_text(encoding="utf-8"))
    config_data = (
        json.loads(config_path.read_text(encoding="utf-8"))
        if config_path.is_file()
        else {}
    )

    title = prompts_data.get("title") or config_data.get("title") or project_id
    total_dur = _probe_duration(final_video)

    # 1. Auto-generate clean 1280x720 thumbnail from un-subtitled outro/finale clip (no Veo watermark, no subtitles)
    thumb_path = output_dir / f"{project_id}_thumbnail.png"
    base_frame = output_dir / "_thumb_base_tmp.png"
    thumb_src = final_video
    thumb_time = max(1.0, total_dur - 4.0)
    clips_dir = project_dir / "clips"
    # Prefer kf6.png (all characters + rainbow veggie cart + open upper-right sky) when present
    kf6 = project_dir / "keyframes" / "kf6.png"
    if kf6.is_file():
        thumb_src = kf6
        thumb_time = 0.0
    else:
        for preferred_type in ("outro", "finale", "chorus_reusable"):
            match = next(
                (c for c in prompts_data.get("clips", []) if c.get("type") == preferred_type),
                None,
            )
            if match:
                candidate = clips_dir / (match.get("filename") or f"{match['id']}.mp4")
                if candidate.is_file():
                    thumb_src = candidate
                    thumb_time = 6.2 if preferred_type == "outro" else 3.0
                    break
    ffmpeg_thumb_cmd = ["ffmpeg", "-y"]
    if thumb_src.suffix.lower() != ".png":
        ffmpeg_thumb_cmd += ["-ss", f"{thumb_time:.2f}"]
    ffmpeg_thumb_cmd += [
        "-i",
        str(thumb_src),
        "-frames:v",
        "1",
        "-vf",
        f"{WATERMARK_CROP},scale=1280:720:flags=lanczos,eq=saturation=1.14:contrast=1.05:brightness=0.02",
        str(base_frame),
    ]
    subprocess.run(ffmpeg_thumb_cmd, check=True)
    try:
        from PIL import Image, ImageDraw, ImageFont

        img = Image.open(base_frame).convert("RGBA")
        draw = ImageDraw.Draw(img)
        font_candidates = [
            r"C:\Windows\Fonts\ARLRDBD.TTF",
            r"C:\Windows\Fonts\comicbd.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
        ]
        font_file = next((f for f in font_candidates if Path(f).exists()), None)
        font_big = ImageFont.truetype(font_file, 88) if font_file else ImageFont.load_default()
        font_sub = ImageFont.truetype(font_file, 44) if font_file else ImageFont.load_default()
        short_headline = title.split("|")[0].split("!")[0].strip().upper()
        words = short_headline.split()
        if len(words) >= 3:
            line1 = " ".join(words[:2])
            line2 = " ".join(words[2:]) + "!"
        else:
            line1 = words[0] if words else project_id.upper()
            line2 = (" ".join(words[1:]) + "!") if len(words) > 1 else ""

        def _outlined(xy, txt, fill, fnt, stroke=10):
            x, y = xy
            draw.text((x + 5, y + 6), txt, font=fnt, fill=(0, 0, 0, 175), stroke_width=stroke, stroke_fill=(0, 0, 0, 175), anchor="ra")
            draw.text((x, y), txt, font=fnt, fill=fill, stroke_width=stroke, stroke_fill="#1E293B", anchor="ra")

        _outlined((1242, 34), line1, "#FFE033", font_big, stroke=10)
        if line2:
            _outlined((1242, 128), line2, "#FF5C8A", font_big, stroke=10)
        sub_part = title.split("!")[1].split("|")[0].strip() if "!" in title else ""
        if sub_part:
            _outlined((1242, 232), sub_part, "#FFFFFF", font_sub, stroke=7)

        wm_path = _find_brand_watermark()
        if wm_path:
            wm = Image.open(wm_path).convert("RGBA")
            wm.thumbnail((155, 155), Image.Resampling.LANCZOS)
            img.alpha_composite(wm, (24, 20))

        img.convert("RGB").save(thumb_path, quality=95)
    finally:
        base_frame.unlink(missing_ok=True)
    print(f"[release] Thumbnail -> {thumb_path}")

    # 2. Auto-generate youtube_metadata.md (title, chaptered description, tags, 16:9 thumbnail prompt)
    from core.build_metadata import build_metadata

    meta_path = build_metadata(project_id)

    # 3. Auto-generate 30s 9:16 vertical Short from chorus window
    short_path = output_dir / f"{project_id}_short.mp4"
    chorus_start = 48.0
    for slot in prompts_data.get("timeline_slots", []):
        cid = slot.get("clip_id", "")
        cmeta = next((c for c in prompts_data.get("clips", []) if c.get("id") == cid), None)
        if cmeta and cmeta.get("type") == "chorus_reusable":
            chorus_start = float(slot.get("start", 48.0))
            break
    short_dur = min(30.0, max(5.0, total_dur - chorus_start))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{chorus_start:.2f}",
            "-i",
            str(final_video),
            "-t",
            f"{short_dur:.2f}",
            "-vf",
            "crop=ih*9/16:ih,scale=1080:1920:flags=lanczos",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            str(short_path),
        ],
        check=True,
    )
    print(f"[release] Short     -> {short_path}")

    # Exit gate verification
    artifacts = [final_video, thumb_path, meta_path, short_path]
    for a in artifacts:
        if not a.is_file() or a.stat().st_size == 0:
            raise RuntimeError(f"Release gate failed: missing or empty artifact {a}")
    print("[release] RELEASE PACKAGE COMPLETE (all 4 artifacts verified).")


def render_project(project_id: str, burn_subs: bool = True) -> Path:
    _require_tool("ffmpeg")
    _require_tool("ffprobe")

    project_dir = PROJECTS_DIR / project_id
    prompts_path = project_dir / "prompts.json"
    clips_dir = project_dir / "clips"
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    if not prompts_path.is_file():
        raise FileNotFoundError(f"prompts.json not found: {prompts_path}")

    data = json.loads(prompts_path.read_text(encoding="utf-8"))
    clips_by_id = {c["id"]: c for c in data.get("clips", []) if "id" in c}
    timeline_slots = data.get("timeline_slots", [])
    if not timeline_slots:
        raise ValueError("prompts.json has no timeline_slots to render.")

    audio_path = _find_audio(project_dir)
    srt_path = _find_srt(project_dir)

    missing: list[str] = []
    for slot in timeline_slots:
        cid = slot.get("clip_id", "")
        clip_meta = clips_by_id.get(cid)
        if not clip_meta:
            missing.append(f"Unknown clip_id: {cid}")
            continue
        filename = clip_meta.get("filename") or f"{cid}.mp4"
        if not (clips_dir / filename).is_file():
            missing.append(str(filename))

    if missing:
        print("[render] Missing clip file(s) in clips/:")
        for m in sorted(set(missing)):
            print(f"  - {m}")
        raise FileNotFoundError(
            f"{len(set(missing))} missing clip(s); place them in {clips_dir} before rendering."
        )

    final_output = output_dir / f"{project_id}_final.mp4"

    with tempfile.TemporaryDirectory(prefix=f"pip_milo_{project_id}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        seg_paths: list[Path] = []

        for idx, slot in enumerate(timeline_slots):
            cid = slot["clip_id"]
            clip_meta = clips_by_id[cid]
            clip_type = str(clip_meta.get("type", "routine")).strip().lower()
            filename = clip_meta.get("filename") or f"{cid}.mp4"
            src_clip = clips_dir / filename
            slot_dur = max(0.05, float(slot["end"]) - float(slot["start"]))
            out_seg = tmp_path / f"seg_{idx:03d}_{cid}.mp4"
            print(
                f"[render] [{idx + 1}/{len(timeline_slots)}] {filename} "
                f"({clip_type}, {slot_dur:.2f}s)"
            )
            _render_segment(src_clip, out_seg, slot_dur, clip_type, slot)
            seg_paths.append(out_seg)

        concat_list = tmp_path / "concat.txt"
        concat_lines = [f"file '{p.as_posix()}'" for p in seg_paths]
        concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")

        merged_video = tmp_path / "merged.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(merged_video),
            ],
            check=True,
        )

        total_dur = float(data.get("total_duration_sec") or 0.0)
        if total_dur <= 0:
            total_dur = float(timeline_slots[-1]["end"])
        fade_start = max(0.0, total_dur - END_FADE_SEC)

        vf_parts: list[str] = ["eq=saturation=1.10:contrast=1.03:brightness=0.01"]
        if burn_subs and srt_path:
            escaped_srt = _ffmpeg_escape_path(srt_path)
            vf_parts.append(f"subtitles='{escaped_srt}':force_style='{SUBTITLE_STYLE}'")
            print(f"[render] Burning subtitles: {srt_path.name}")
        elif not burn_subs:
            print("[render] Subtitles skipped (--no-subs).")
        else:
            print("[render] Warning: No .srt found in subtitles/; rendering without subtitles.")

        badges = _generate_letter_badge_pngs(project_dir)
        wm_path = _find_brand_watermark()

        inputs: list[str] = ["-i", str(merged_video), "-i", str(audio_path)]
        next_idx = 2
        wm_idx = None
        if wm_path:
            print(f"[render] Overlaying brand watermark: {wm_path.name}")
            inputs.extend(["-i", str(wm_path)])
            wm_idx = next_idx
            next_idx += 1

        badge_inputs: list[tuple[int, float, float]] = []
        for bpath, bstart, bend in badges:
            inputs.extend(["-i", str(bpath)])
            badge_inputs.append((next_idx, bstart, bend))
            next_idx += 1

        fc_parts: list[str] = [f"[0:v]{','.join(vf_parts)}[vcur0]"]
        cur_label = "vcur0"
        step = 1
        if wm_idx is not None:
            fc_parts.append(f"[{wm_idx}:v]scale=145:-1,format=rgba,colorchannelmixer=aa=0.88[wm]")
            fc_parts.append(f"[{cur_label}][wm]overlay=W-w-28:26[vcur{step}]")
            cur_label = f"vcur{step}"
            step += 1
        for b_idx, bstart, bend in badge_inputs:
            fc_parts.append(
                f"[{cur_label}][{b_idx}:v]overlay=34:24:enable='between(t,{bstart:.2f},{bend:.2f})'[vcur{step}]"
            )
            cur_label = f"vcur{step}"
            step += 1
        fc_parts.append(f"[{cur_label}]fade=t=out:st={fade_start:.3f}:d={END_FADE_SEC:.3f}[vout]")

        cmd_final = [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(fc_parts),
            "-map",
            "[vout]",
            "-map",
            "1:a:0",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-r",
            str(TARGET_FPS),
            "-s",
            f"{TARGET_W}x{TARGET_H}",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "256k",
            "-shortest",
            str(final_output),
        ]
        subprocess.run(cmd_final, check=True)

    print(f"[render] DONE -> {final_output}")
    finalize_release_package(project_id, final_output)
    return final_output


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--no-subs"]
    burn_subs = "--no-subs" not in sys.argv[1:]
    if not args:
        print("Usage: py core/render_ffmpeg.py <project_id> [--no-subs]")
        return 1
    render_project(args[0], burn_subs=burn_subs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
