"""
Remove the static bottom-right 'Veo' watermark from 1920x1080 Google Flow MP4s
using FFmpeg's `delogo` filter while preserving audio streams (if any).

Usage:
  py scripts/remove_veo_watermark.py Brand_Assets/Outro_02_Pip_Clean.mp4 ...
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Verified bounding box of the 'Veo' watermark in 1920x1080 Google Flow exports:
# x=1865..1895, y=1042..1055 -> padded 5-7px for clean edge interpolation.
DEFAULT_DELOGO = "delogo=x=1858:y=1036:w=46:h=26"


def find_ffmpeg() -> str:
    """Locate ffmpeg executable on PATH or standard Windows WinGet install location."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_root = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        for candidate in winget_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"):
            return str(candidate)
    raise FileNotFoundError("ffmpeg executable not found on PATH.")


def clean_video(ffmpeg_bin: str, src: Path, dst: Path | None = None, delogo_expr: str = DEFAULT_DELOGO) -> None:
    """Apply FFmpeg delogo to `src`, writing atomically to `dst` (or replacing `src`)."""
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {src}")

    target = dst or src
    target.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=str(target.parent),
        prefix=f".{target.stem}_tmp_",
        suffix=".mp4",
        delete=False,
    ) as tmp_file:
        tmp_path = Path(tmp_file.name)

    try:
        cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(src),
            "-vf",
            delogo_expr,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-preset",
            "fast",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(tmp_path),
        ]
        subprocess.run(cmd, check=True)
        os.replace(tmp_path, target)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description="Remove Veo watermark from 1080p MP4 clips.")
    parser.add_argument("videos", nargs="+", type=Path, help="MP4 file(s) to clean in-place.")
    parser.add_argument("--delogo", default=DEFAULT_DELOGO, help="Custom FFmpeg delogo filter expression.")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    for video in args.videos:
        print(f"Removing Veo watermark: {video}")
        clean_video(ffmpeg_bin, video, delogo_expr=args.delogo)
        print(f"Done: {video}")


if __name__ == "__main__":
    main()
