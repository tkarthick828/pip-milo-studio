"""Transcribe project audio into SRT subtitles and segments.json using faster-whisper."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"


def _format_srt_timestamp(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis == 1000:
        millis = 0
        secs += 1
        if secs == 60:
            secs = 0
            minutes += 1
            if minutes == 60:
                minutes = 0
                hours += 1
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _probe_duration(audio_path: Path) -> float | None:
    if not shutil.which("ffprobe"):
        return None
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        try:
            return round(float(res.stdout.strip()), 3)
        except ValueError:
            return None
    return None


def find_project_audio(project_dir: Path) -> Path:
    audio_dir = project_dir / "audio"
    if not audio_dir.is_dir():
        raise FileNotFoundError(f"Audio directory not found: {audio_dir}")
    mp3s = sorted(audio_dir.glob("*.mp3"))
    if not mp3s:
        raise FileNotFoundError(f"No .mp3 file found inside {audio_dir}")
    if len(mp3s) > 1:
        print(f"[transcribe] Warning: multiple .mp3 files found; using {mp3s[0].name}")
    return mp3s[0]


def _decode_audio_ffmpeg(audio_path: Path, sample_rate: int = 16000):
    """Decode audio to mono float32 PCM via ffmpeg to avoid PyAV metadata_errors bugs."""
    import numpy as np

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-threads",
        "0",
        "-i",
        str(audio_path),
        "-f",
        "s16le",
        "-ac",
        "1",
        "-acodec",
        "pcm_s16le",
        "-ar",
        str(sample_rate),
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(res.stdout, np.int16).flatten().astype(np.float32) / 32768.0


def transcribe_project(
    project_id: str,
    model_size: str = "base",
    language: str | None = None,
) -> tuple[Path, Path, float]:
    project_dir = PROJECTS_DIR / project_id
    audio_path = find_project_audio(project_dir)
    subtitles_dir = project_dir / "subtitles"
    subtitles_dir.mkdir(parents=True, exist_ok=True)

    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. Run: pip install -r requirements.txt"
        ) from exc

    print(f"[transcribe] Loading faster-whisper model '{model_size}'...")
    model = WhisperModel(model_size, device="auto", compute_type="int8")

    audio_input: object = str(audio_path)
    if shutil.which("ffmpeg"):
        audio_input = _decode_audio_ffmpeg(audio_path)

    print(f"[transcribe] Transcribing {audio_path.name}...")
    segments_iter, info = model.transcribe(
        audio_input,
        language=language,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
    )

    segments_data: list[dict] = []
    srt_lines: list[str] = []
    for idx, seg in enumerate(segments_iter, start=1):
        start = round(float(seg.start), 3)
        end = round(float(seg.end), 3)
        duration = round(max(0.0, end - start), 3)
        text = (seg.text or "").strip()
        segments_data.append(
            {
                "id": idx,
                "start": start,
                "end": end,
                "duration": duration,
                "text": text,
            }
        )
        srt_lines.extend(
            [
                str(idx),
                f"{_format_srt_timestamp(start)} --> {_format_srt_timestamp(end)}",
                text,
                "",
            ]
        )

    srt_path = subtitles_dir / f"{audio_path.stem}.srt"
    segments_path = subtitles_dir / "segments.json"

    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    segments_path.write_text(json.dumps(segments_data, indent=2) + "\n", encoding="utf-8")

    total_duration = round(float(info.duration), 3) if info.duration else (_probe_duration(audio_path) or 0.0)

    print(f"[transcribe] Wrote {srt_path.relative_to(STUDIO_ROOT)}")
    print(f"[transcribe] Wrote {segments_path.relative_to(STUDIO_ROOT)}")
    print(f"[transcribe] Total audio duration: {total_duration:.2f} sec")
    return srt_path, segments_path, total_duration


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python core/transcribe.py <project_id> [model_size]")
        return 1
    project_id = sys.argv[1]
    model_size = sys.argv[2] if len(sys.argv) >= 3 else "base"
    transcribe_project(project_id, model_size=model_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
