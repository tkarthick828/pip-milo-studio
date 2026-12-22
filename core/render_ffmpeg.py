"""Single reusable FFmpeg renderer driven by projects/<project_id>/prompts.json."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"

TARGET_W = 1920
TARGET_H = 1080
TARGET_FPS = 30
# Subtle 2-3% zoom/crop clears bottom-right generation/keyframe watermarks.
WATERMARK_CROP = "scale=1978:1112:flags=lanczos,crop=1920:1080"
PING_PONG_ALLOWED_TYPES = {"chorus_reusable", "outro"}
END_FADE_SEC = 2.0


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


def _build_base_vf(slot: dict) -> str:
    filters = [WATERMARK_CROP]
    zoom = slot.get("zoom")
    if zoom and float(zoom) > 1.0:
        z = float(zoom)
        zw = int(round(TARGET_W * z))
        zh = int(round(TARGET_H * z))
        # Ensure even dimensions for yuv420p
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

    # Trim when clip is already long enough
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

    # Strictly allow ping-pong/reverse tail fill ONLY on chorus_reusable & outro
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

    # One-way story clips: gentle setpts slow-mo (capped at 1.25x) + last-frame hold only.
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


def render_project(project_id: str) -> Path:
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

    # Check all required clip files exist before rendering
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

        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(merged_video),
                "-i",
                str(audio_path),
                "-vf",
                f"fade=t=out:st={fade_start:.3f}:d={END_FADE_SEC:.3f}",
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
                "192k",
                "-shortest",
                str(final_output),
            ],
            check=True,
        )

    print(f"[render] DONE -> {final_output}")
    return final_output


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python core/render_ffmpeg.py <project_id>")
        return 1
    render_project(sys.argv[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
