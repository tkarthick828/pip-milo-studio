#!/usr/bin/env python3
"""
Pip & Milo — Deterministic Python + FFmpeg Video Assembly Engine
================================================================

Assembles a complete YouTube-ready nursery rhyme compilation MP4 from a
`project.json` manifest:
  1. Prepends the reusable 4s Channel Intro Bumper synced with Intro_Jingle.mp3.
  2. Joins 8s rhyme clips with 0.5s smooth crossfades (xfade + acrossfade).
  3. Non-consecutively repeats chorus clips with a subtle 1.05x slow zoom-in
     (zoompan) whenever a Suno audio track is longer than the unique raw clips.
  4. Inserts 4-6s transition bridges + voiceovers between rhymes.
  5. Appends the selected rotating Animal Outro Bumper (Outro_01..04).
  6. Overlays Pip_Milo_Watermark.png in the bottom-right corner at 80% opacity.
  7. Burns toddler-friendly sing-along SRT subtitles (yellow/white, dark outline).
  8. Exports 1080p or 4K, 30fps, H.264 MP4 + YouTube SEO metadata & thumbnail brief.

Also includes `--make-watermark` to convert `Brand_Assets/Pip_Milo_Profile_Logo.png`
into a transparent `Brand_Assets/Pip_Milo_Watermark.png`.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent.parent
CROSSFADE_SEC = 0.5
DEFAULT_CLIP_SEC = 8.0
WATERMARK_OPACITY = 0.80


@dataclass
class PlannedClip:
    """Represents one clip placement inside a rhyme segment timeline."""

    source_path: Path
    duration: float
    is_repeat: bool
    apply_zoom: bool
    clip_id: str


def resolve_path(path_str: str, project_dir: Path) -> Path:
    """Resolve a path relative to the factory root or project directory."""
    p = Path(path_str)
    if p.is_absolute():
        return p
    root_candidate = ROOT_DIR / p
    if root_candidate.exists():
        return root_candidate
    proj_candidate = project_dir / p
    if proj_candidate.exists():
        return proj_candidate
    return root_candidate


def check_binary(name: str) -> str | None:
    """Return full path to executable if available on PATH."""
    return shutil.which(name)


def run_cmd(cmd: list[str], label: str) -> None:
    """Execute a subprocess command and raise a clear error on failure."""
    print(f"\n[{label}] $ {' '.join(cmd)}")
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{label} failed (exit {proc.returncode}):\n{proc.stdout}")


def probe_media(ffprobe_bin: str, media_path: Path) -> dict[str, Any]:
    """Return duration and stream presence info via ffprobe."""
    cmd = [
        ffprobe_bin,
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_type,width,height",
        "-of",
        "json",
        str(media_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {media_path}: {proc.stderr}")
    data = json.loads(proc.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0))
    streams = data.get("streams", [])
    has_video = any(s.get("codec_type") == "video" for s in streams)
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    return {"duration": duration, "has_video": has_video, "has_audio": has_audio}


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a Windows or POSIX file path for FFmpeg filter arguments."""
    posix = path.resolve().as_posix()
    # Escape drive colon (e.g. D:/... -> D\:/...) and single quotes
    return posix.replace(":", r"\:").replace("'", r"\'")


def make_transparent_watermark(
    logo_path: Path,
    watermark_path: Path,
    white_threshold: int = 242,
) -> None:
    """
    Create a transparent-background PNG watermark from the solid-white logo.
    Uses `rembg` if installed, otherwise falls back to Pillow border flood-fill
    with soft edge feathering so interior whites (like eyes/teeth) stay intact.
    """
    if not logo_path.exists():
        raise FileNotFoundError(f"Logo file not found: {logo_path}")

    watermark_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        from rembg import remove  # type: ignore

        print("Using `rembg` for high-precision background removal...")
        raw_bytes = logo_path.read_bytes()
        out_bytes = remove(raw_bytes)
        watermark_path.write_bytes(out_bytes)
        print(f"Saved transparent watermark: {watermark_path}")
        return
    except ImportError:
        pass

    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Neither `rembg` nor `Pillow` is installed. Install Pillow via:\n"
            "  py -m pip install pillow"
        ) from exc

    print("`rembg` not found; using Pillow exterior flood-fill background removal...")
    img = Image.open(logo_path).convert("RGBA")
    width, height = img.size
    pixels = img.load()

    def is_bg_white(r: int, g: int, b: int) -> bool:
        return r >= white_threshold and g >= white_threshold and b >= white_threshold

    visited = [[False] * width for _ in range(height)]
    queue: deque[tuple[int, int]] = deque()

    # Seed flood fill from all four edges
    for x in range(width):
        for y in (0, height - 1):
            r, g, b, _ = pixels[x, y]
            if is_bg_white(r, g, b):
                visited[y][x] = True
                queue.append((x, y))
    for y in range(height):
        for x in (0, width - 1):
            if not visited[y][x]:
                r, g, b, _ = pixels[x, y]
                if is_bg_white(r, g, b):
                    visited[y][x] = True
                    queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        pixels[cx, cy] = (255, 255, 255, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < width and 0 <= ny < height and not visited[ny][nx]:
                r, g, b, _ = pixels[nx, ny]
                if is_bg_white(r, g, b):
                    visited[ny][nx] = True
                    queue.append((nx, ny))

    # Soften 1px anti-aliased fringe adjacent to transparent pixels
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            touches_transparent = any(
                pixels[nx, ny][3] == 0
                for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
            )
            if touches_transparent and r > 215 and g > 215 and b > 215:
                pixels[x, y] = (r, g, b, 110)

    img.save(watermark_path, "PNG")
    print(f"Saved transparent watermark: {watermark_path}")


def plan_segment_timeline(
    clips_meta: list[dict[str, Any]],
    clip_durations: list[float],
    target_audio_duration: float,
    crossfade_sec: float = CROSSFADE_SEC,
) -> list[PlannedClip]:
    """
    Build a clip timeline that covers `target_audio_duration` accounting for
    `crossfade_sec` overlaps. Repeats `is_chorus` clips non-consecutively
    with 1.05x slow zoom when audio exceeds the unique clip timeline.
    """
    if not clips_meta:
        raise ValueError("Segment has no clips configured.")

    plan: list[PlannedClip] = []
    for idx, meta in enumerate(clips_meta):
        plan.append(
            PlannedClip(
                source_path=meta["resolved_path"],
                duration=clip_durations[idx],
                is_repeat=False,
                apply_zoom=False,
                clip_id=meta.get("id", f"clip_{idx + 1:02d}"),
            )
        )

    def effective_duration(items: list[PlannedClip]) -> float:
        if not items:
            return 0.0
        return sum(c.duration for c in items) - crossfade_sec * max(0, len(items) - 1)

    chorus_indices = [i for i, m in enumerate(clips_meta) if m.get("is_chorus", False)]
    fallback_indices = list(range(len(clips_meta)))
    pool = chorus_indices if chorus_indices else fallback_indices

    last_used_idx = len(clips_meta) - 1
    pool_cursor = 0
    safety_counter = 0

    while effective_duration(plan) < target_audio_duration and safety_counter < 100:
        safety_counter += 1
        chosen_idx = pool[pool_cursor % len(pool)]
        pool_cursor += 1

        # Enforce non-consecutive repeat rule whenever more than 1 candidate exists
        if chosen_idx == last_used_idx and len(fallback_indices) > 1:
            alt_candidates = [i for i in pool if i != last_used_idx]
            if not alt_candidates:
                alt_candidates = [i for i in fallback_indices if i != last_used_idx]
            chosen_idx = alt_candidates[safety_counter % len(alt_candidates)]

        meta = clips_meta[chosen_idx]
        plan.append(
            PlannedClip(
                source_path=meta["resolved_path"],
                duration=clip_durations[chosen_idx],
                is_repeat=True,
                apply_zoom=True,
                clip_id=f"{meta.get('id', f'clip_{chosen_idx + 1:02d}')}_zoom",
            )
        )
        last_used_idx = chosen_idx

    return plan


def normalize_clip(
    ffmpeg_bin: str,
    src_video: Path,
    dst_video: Path,
    width: int,
    height: int,
    fps: int,
    apply_zoom: bool,
    duration: float,
    trim_sec: float | None = None,
) -> None:
    """
    Normalize a video clip to exact width x height, fps, yuv420p, and optionally
    apply a smooth 1.05x slow zoom-in (`zoompan`) for repeated chorus clips.
    """
    target_dur = trim_sec if trim_sec is not None else duration
    total_frames = max(1, int(round(target_dur * fps)))

    base_scale = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1"
    )
    if apply_zoom:
        # Pre-scale moderately so zoompan subpixel motion stays crisp without heavy RAM
        upscale_factor = 1.25 if width >= 3840 else 1.5
        up_w = int(width * upscale_factor)
        up_h = int(height * upscale_factor)
        vf = (
            f"{base_scale},"
            f"scale={up_w}:{up_h},"
            f"zoompan=z='min(1.05,1+0.05*on/{total_frames})':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={width}x{height}:fps={fps},format=yuv420p"
        )
    else:
        vf = f"{base_scale},fps={fps},format=yuv420p"

    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(src_video),
        "-t",
        f"{target_dur:.3f}",
        "-vf",
        vf,
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        str(dst_video),
    ]
    run_cmd(cmd, f"Normalize {'+Zoom ' if apply_zoom else ''}{src_video.name}")


def build_rhyme_segment(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    segment: dict[str, Any],
    project_dir: Path,
    work_dir: Path,
    width: int,
    height: int,
    fps: int,
    out_mp4: Path,
) -> float:
    """Assemble one rhyme segment (crossfaded clips + audio + optional SRT)."""
    audio_path = resolve_path(segment["audio_path"], project_dir)
    audio_info = probe_media(ffprobe_bin, audio_path)
    audio_dur = audio_info["duration"]

    clips_meta = []
    clip_durations = []
    for c in segment["clips"]:
        c_path = resolve_path(c["video_path"], project_dir)
        c_info = probe_media(ffprobe_bin, c_path)
        clips_meta.append({**c, "resolved_path": c_path})
        clip_durations.append(c_info["duration"] or DEFAULT_CLIP_SEC)

    plan = plan_segment_timeline(clips_meta, clip_durations, audio_dur, CROSSFADE_SEC)

    norm_files: list[Path] = []
    for idx, item in enumerate(plan):
        norm_out = work_dir / f"{segment['id']}_clip_{idx:02d}.mp4"
        normalize_clip(
            ffmpeg_bin=ffmpeg_bin,
            src_video=item.source_path,
            dst_video=norm_out,
            width=width,
            height=height,
            fps=fps,
            apply_zoom=item.apply_zoom,
            duration=item.duration,
        )
        norm_files.append(norm_out)

    # Chain xfade transitions across normalized clips
    xfaded_video = work_dir / f"{segment['id']}_xfaded.mp4"
    if len(norm_files) == 1:
        shutil.copy2(norm_files[0], xfaded_video)
    else:
        inputs: list[str] = []
        for nf in norm_files:
            inputs.extend(["-i", str(nf)])

        filter_parts: list[str] = []
        offset = plan[0].duration - CROSSFADE_SEC
        prev_label = "[0:v]"
        for i in range(1, len(norm_files)):
            out_label = f"[v{i}]" if i < len(norm_files) - 1 else "[vout]"
            filter_parts.append(
                f"{prev_label}[{i}:v]xfade=transition=fade:"
                f"duration={CROSSFADE_SEC:.3f}:offset={offset:.3f}{out_label}"
            )
            prev_label = out_label
            offset += plan[i].duration - CROSSFADE_SEC

        cmd = [
            ffmpeg_bin,
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[vout]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-pix_fmt",
            "yuv420p",
            str(xfaded_video),
        ]
        run_cmd(cmd, f"Crossfade {segment['id']}")

    # Burn toddler-friendly sing-along SRT subtitles if provided
    srt_rel = segment.get("srt_path")
    sub_vf: list[str] = []
    if srt_rel:
        srt_path = resolve_path(srt_rel, project_dir)
        if srt_path.exists():
            escaped_srt = escape_ffmpeg_filter_path(srt_path)
            # Large rounded yellow-gold text with thick dark outline at bottom-center
            style = (
                "FontName=Arial Rounded MT Bold,FontSize=28,"
                "PrimaryColour=&H0047D9FF,OutlineColour=&H00181818,"
                "BackColour=&H66000000,Bold=1,BorderStyle=1,Outline=3,Shadow=1,"
                "Alignment=2,MarginV=42"
            )
            sub_vf = ["-vf", f"subtitles='{escaped_srt}':force_style='{style}'"]

    fade_out_start = max(0.0, audio_dur - 0.35)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(xfaded_video),
        "-i",
        str(audio_path),
        "-t",
        f"{audio_dur:.3f}",
        *sub_vf,
        "-af",
        f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_start:.3f}:d=0.35,aresample=48000",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        str(out_mp4),
    ]
    run_cmd(cmd, f"Mux + Subtitles {segment['id']}")
    return audio_dur


def build_bumper_or_bridge(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    video_path: Path,
    audio_path: Path | None,
    width: int,
    height: int,
    fps: int,
    target_duration: float | None,
    out_mp4: Path,
    label: str,
) -> float:
    """Normalize a Channel Intro, Transition Bridge, or Animal Outro bumper."""
    v_info = probe_media(ffprobe_bin, video_path)
    dur = target_duration or v_info["duration"]
    if audio_path is not None:
        a_info = probe_media(ffprobe_bin, audio_path)
        if target_duration is None and a_info["duration"] > 0:
            dur = min(v_info["duration"], a_info["duration"]) if v_info["duration"] > 0 else a_info["duration"]

    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={fps},format=yuv420p"
    )

    if audio_path is not None:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_path),
            "-i",
            str(audio_path),
            "-t",
            f"{dur:.3f}",
            "-vf",
            vf,
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ]
    elif v_info["has_audio"]:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_path),
            "-t",
            f"{dur:.3f}",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ]
    else:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_path),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-t",
            f"{dur:.3f}",
            "-vf",
            vf,
            "-shortest",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "17",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            str(out_mp4),
        ]

    run_cmd(cmd, label)
    return dur


def format_timestamp(seconds: float) -> str:
    """Format seconds into YouTube chapter timestamp MM:SS."""
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def write_youtube_metadata(
    manifest: dict[str, Any],
    chapter_times: list[tuple[str, float]],
    out_txt: Path,
) -> None:
    """Write YouTube SEO metadata, COPPA notes, chapters, and 3-character thumbnail prompt."""
    yt = manifest.get("youtube", {})
    chapters_block = "\n".join(f"{format_timestamp(ts)} - {title}" for title, ts in chapter_times)

    content = (
        f"TITLE:\n{yt.get('seo_title', manifest.get('title', 'Pip & Milo Nursery Rhymes'))}\n\n"
        f"AUDIENCE SETTING (COPPA):\n"
        f"Yes, it's made for kids (Warm, child-safe, no aggressive subscribe/bell CTAs)\n\n"
        f"DESCRIPTION:\n{yt.get('description', '')}\n\n"
        f"CHAPTERS:\n{chapters_block}\n\n"
        f"TAGS:\n{', '.join(yt.get('tags', []))}\n\n"
        f"THUMBNAIL BRIEF (3-CHARACTER RULE):\n"
        f"Characters: {', '.join(yt.get('thumbnail_characters', []))}\n"
        f"Prompt:\n{yt.get('thumbnail_prompt', '')}\n"
    )
    out_txt.parent.mkdir(parents=True, exist_ok=True)
    out_txt.write_text(content, encoding="utf-8")
    print(f"Generated YouTube metadata brief: {out_txt}")


def validate_manifest(manifest: dict[str, Any], project_dir: Path) -> list[str]:
    """Return a list of missing required media files for the project."""
    missing: list[str] = []

    def check_file(rel_or_abs: str | None, label: str) -> None:
        if not rel_or_abs:
            return
        resolved = resolve_path(rel_or_abs, project_dir)
        if not resolved.exists():
            missing.append(f"{label}: {resolved}")

    check_file(manifest.get("watermark_path", "Brand_Assets/Pip_Milo_Watermark.png"), "Watermark PNG")
    intro = manifest.get("intro", {})
    check_file(intro.get("video_path"), "Intro Bumper Video")
    check_file(intro.get("audio_path"), "Intro Jingle Audio")

    for seg in manifest.get("segments", []):
        seg_type = seg.get("type", "rhyme")
        if seg_type == "rhyme":
            check_file(seg.get("audio_path"), f"Rhyme Audio ({seg['id']})")
            for c in seg.get("clips", []):
                check_file(c.get("video_path"), f"Raw Clip ({seg['id']}/{c.get('id', '?')})")
        elif seg_type == "bridge":
            check_file(seg.get("video_path"), f"Bridge Video ({seg['id']})")
            check_file(seg.get("voiceover_path"), f"Bridge Voiceover ({seg['id']})")

    outro = manifest.get("outro", {})
    check_file(outro.get("video_path"), "Outro Bumper Video")
    check_file(outro.get("audio_path"), "Outro Voiceover Audio")

    return missing


def print_dry_run_summary(manifest: dict[str, Any], project_dir: Path) -> None:
    """Print storyboard, estimated credit cost, and file readiness without running FFmpeg."""
    print(f"=== DRY RUN: {manifest.get('project_id')} — {manifest.get('title')} ===")
    print(f"Output Resolution: {manifest.get('resolution', '1920x1080')} @ {manifest.get('fps', 30)} fps")

    total_clips = 0
    for seg in manifest.get("segments", []):
        if seg.get("type", "rhyme") == "rhyme":
            clips = seg.get("clips", [])
            total_clips += len(clips)
            chorus_count = sum(1 for c in clips if c.get("is_chorus"))
            print(f"  [Rhyme]  {seg['id']}: {seg['title']} | {len(clips)} clips ({chorus_count} chorus)")
            # Demonstrate non-consecutive repeat planner on an 88s sample track
            sample_meta = [{**c, "resolved_path": resolve_path(c["video_path"], project_dir)} for c in clips]
            sample_plan = plan_segment_timeline(sample_meta, [DEFAULT_CLIP_SEC] * len(clips), 88.0)
            seq_str = " -> ".join(p.clip_id for p in sample_plan)
            print(f"           88s sample pacing plan: {seq_str}")
        else:
            total_clips += 1 if seg.get("generate_clip", True) else 0
            print(f"  [Bridge] {seg['id']}: {seg.get('duration_sec', 5.0)}s")

    print(f"Estimated Veo 3.1 Fast Credits (20/clip): {total_clips * 20} credits")
    missing = validate_manifest(manifest, project_dir)
    if missing:
        print(f"\nPending assets ({len(missing)} not yet generated):")
        for item in missing:
            print(f"  - {item}")
    else:
        print("\nAll required media assets are present and ready to assemble!")


def assemble_project(project_json_path: Path, dry_run: bool = False) -> None:
    """Main assembly entrypoint for a project.json manifest."""
    if not project_json_path.exists():
        raise FileNotFoundError(f"Manifest not found: {project_json_path}")

    project_dir = project_json_path.parent
    manifest = json.loads(project_json_path.read_text(encoding="utf-8"))

    if dry_run:
        print_dry_run_summary(manifest, project_dir)
        meta_out = resolve_path(
            manifest.get("output_metadata", f"Output_Videos/{manifest['project_id']}_youtube_metadata.txt"),
            project_dir,
        )
        # Estimate chapter offsets for dry-run metadata preview
        chapters = [("Intro - Pip & Milo", 0.0)]
        t_cursor = 4.0
        for seg in manifest.get("segments", []):
            if seg.get("type", "rhyme") == "rhyme":
                chapters.append((seg["title"], t_cursor))
                t_cursor += float(seg.get("estimated_duration_sec", 85.0))
            else:
                t_cursor += float(seg.get("duration_sec", 5.0))
        write_youtube_metadata(manifest, chapters, meta_out)
        return

    ffmpeg_bin = check_binary("ffmpeg")
    ffprobe_bin = check_binary("ffprobe")
    if not ffmpeg_bin or not ffprobe_bin:
        raise RuntimeError(
            "FFmpeg / ffprobe not found on PATH.\n"
            "Install on Windows via:\n"
            "  winget install --id Gyan.FFmpeg -e"
        )

    missing = validate_manifest(manifest, project_dir)
    if missing:
        formatted = "\n  - ".join(missing)
        raise FileNotFoundError(
            f"Cannot assemble yet; missing required media files:\n  - {formatted}"
        )

    res_str = manifest.get("resolution", "1920x1080")
    width, height = (int(x) for x in res_str.lower().split("x"))
    fps = int(manifest.get("fps", 30))

    out_video = resolve_path(
        manifest.get("output_video", f"Output_Videos/{manifest['project_id']}_final.mp4"),
        project_dir,
    )
    out_meta = resolve_path(
        manifest.get("output_metadata", f"Output_Videos/{manifest['project_id']}_youtube_metadata.txt"),
        project_dir,
    )
    out_video.parent.mkdir(parents=True, exist_ok=True)

    watermark_path = resolve_path(
        manifest.get("watermark_path", "Brand_Assets/Pip_Milo_Watermark.png"),
        project_dir,
    )

    with tempfile.TemporaryDirectory(prefix="pipmilo_build_") as tmp:
        work_dir = Path(tmp)
        part_files: list[Path] = []
        chapter_times: list[tuple[str, float]] = []
        timeline_cursor = 0.0

        # 1. Channel Intro Bumper
        intro = manifest["intro"]
        intro_mp4 = work_dir / "00_intro.mp4"
        chapter_times.append(("Intro - Pip & Milo", timeline_cursor))
        intro_dur = build_bumper_or_bridge(
            ffmpeg_bin=ffmpeg_bin,
            ffprobe_bin=ffprobe_bin,
            video_path=resolve_path(intro["video_path"], project_dir),
            audio_path=resolve_path(intro["audio_path"], project_dir) if intro.get("audio_path") else None,
            width=width,
            height=height,
            fps=fps,
            target_duration=intro.get("duration_sec"),
            out_mp4=intro_mp4,
            label="Build Intro Bumper",
        )
        part_files.append(intro_mp4)
        timeline_cursor += intro_dur

        # 2. Rhyme Segments & Transition Bridges
        for idx, seg in enumerate(manifest.get("segments", []), start=1):
            seg_type = seg.get("type", "rhyme")
            part_mp4 = work_dir / f"{idx:02d}_{seg['id']}.mp4"
            if seg_type == "rhyme":
                chapter_times.append((seg["title"], timeline_cursor))
                seg_dur = build_rhyme_segment(
                    ffmpeg_bin=ffmpeg_bin,
                    ffprobe_bin=ffprobe_bin,
                    segment=seg,
                    project_dir=project_dir,
                    work_dir=work_dir,
                    width=width,
                    height=height,
                    fps=fps,
                    out_mp4=part_mp4,
                )
            elif seg_type == "bridge":
                seg_dur = build_bumper_or_bridge(
                    ffmpeg_bin=ffmpeg_bin,
                    ffprobe_bin=ffprobe_bin,
                    video_path=resolve_path(seg["video_path"], project_dir),
                    audio_path=resolve_path(seg["voiceover_path"], project_dir)
                    if seg.get("voiceover_path")
                    else None,
                    width=width,
                    height=height,
                    fps=fps,
                    target_duration=float(seg.get("duration_sec", 5.0)),
                    out_mp4=part_mp4,
                    label=f"Build Bridge {seg['id']}",
                )
            else:
                raise ValueError(f"Unsupported segment type: {seg_type}")

            part_files.append(part_mp4)
            timeline_cursor += seg_dur

        # 3. Rotating Animal Outro Bumper
        outro = manifest["outro"]
        outro_mp4 = work_dir / "99_outro.mp4"
        chapter_times.append(("Goodbye Friends! - Pip & Milo", timeline_cursor))
        build_bumper_or_bridge(
            ffmpeg_bin=ffmpeg_bin,
            ffprobe_bin=ffprobe_bin,
            video_path=resolve_path(outro["video_path"], project_dir),
            audio_path=resolve_path(outro["audio_path"], project_dir) if outro.get("audio_path") else None,
            width=width,
            height=height,
            fps=fps,
            target_duration=outro.get("duration_sec"),
            out_mp4=outro_mp4,
            label="Build Outro Bumper",
        )
        part_files.append(outro_mp4)

        # 4. Concatenate all normalized segments
        concat_list = work_dir / "concat_list.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in part_files),
            encoding="utf-8",
        )
        merged_mp4 = work_dir / "merged_no_watermark.mp4"
        run_cmd(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                str(merged_mp4),
            ],
            "Concatenate Timeline",
        )

        # 5. Overlay Bottom-Right Watermark at 80% Opacity & Final Encode
        wm_width = int(width * 0.10)  # ~192px on 1080p, ~384px on 4K
        margin = int(width * 0.015)   # ~28px margin
        filter_complex = (
            f"[1:v]scale={wm_width}:-1,format=rgba,"
            f"colorchannelmixer=aa={WATERMARK_OPACITY:.2f}[wm];"
            f"[0:v][wm]overlay=W-w-{margin}:H-h-{margin}[vout]"
        )
        run_cmd(
            [
                ffmpeg_bin,
                "-y",
                "-i",
                str(merged_mp4),
                "-i",
                str(watermark_path),
                "-filter_complex",
                filter_complex,
                "-map",
                "[vout]",
                "-map",
                "0:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "slow",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                str(out_video),
            ],
            "Watermark & Final Export",
        )

    write_youtube_metadata(manifest, chapter_times, out_meta)
    print(f"\nSUCCESS: Final YouTube video exported to {out_video}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Pip & Milo deterministic FFmpeg nursery rhyme video assembler."
    )
    parser.add_argument(
        "--project",
        type=Path,
        help="Path to project.json manifest (e.g. Projects/01_Bus_Farm_Stars/project.json)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate manifest, preview timeline & credit budget, and generate metadata brief without running FFmpeg.",
    )
    parser.add_argument(
        "--make-watermark",
        action="store_true",
        help="Generate transparent Brand_Assets/Pip_Milo_Watermark.png from Pip_Milo_Profile_Logo.png.",
    )
    parser.add_argument(
        "--logo",
        type=Path,
        default=ROOT_DIR / "Brand_Assets" / "Pip_Milo_Profile_Logo.png",
        help="Source logo PNG for --make-watermark.",
    )
    parser.add_argument(
        "--watermark-out",
        type=Path,
        default=ROOT_DIR / "Brand_Assets" / "Pip_Milo_Watermark.png",
        help="Destination PNG for --make-watermark.",
    )

    args = parser.parse_args()
    if not args.make_watermark and not args.project:
        parser.print_help()
        return 1

    try:
        if args.make_watermark:
            make_transparent_watermark(args.logo, args.watermark_out)
        if args.project:
            assemble_project(args.project, dry_run=args.dry_run)
        return 0
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
