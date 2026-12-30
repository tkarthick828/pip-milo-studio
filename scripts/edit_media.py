"""
Unified Python + FFmpeg media post-processing & voiceover utility for Pip & Milo.

Subcommands:
  clean-veo       Remove static bottom-right 'Veo' watermark in-place (delogo).
  outro-text      Burn rounded yellow 'Goodbye Friends! See You Next Time!' banner.
  mix-outro       Standardize Outro_01..04 audio with Outro_Goodbye_Jingle.mp3.
  tts             Generate warm child-friendly MP3 voiceover via edge-tts.
  check-audio     Verify MP3 exists (> 50 KB) and prints ffprobe duration.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

DEFAULT_DELOGO = "delogo=x=1858:y=1036:w=46:h=26"
OUTRO_DRAWTEXT = (
    "drawtext=fontfile='C\\:/Windows/Fonts/comicbd.ttf':"
    "text='Goodbye Friends! See You Next Time!':"
    "fontsize=58:fontcolor=#FFE135:"
    "borderw=5:bordercolor=0x1A1A2E@0.85:"
    "shadowcolor=0x000000@0.55:shadowx=2:shadowy=3:"
    "x=(w-text_w)/2:y=h-text_h-78:"
    "enable='gte(t,1.0)'"
)


def find_bin(name: str) -> str:
    """Locate ffmpeg/ffprobe on PATH or WinGet Gyan.FFmpeg packages."""
    found = shutil.which(name)
    if found:
        return found
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        for cand in (Path(local_app) / "Microsoft" / "WinGet" / "Packages").glob(f"Gyan.FFmpeg*/*/bin/{name}.exe"):
            return str(cand)
    raise FileNotFoundError(f"{name} not found on PATH.")


def atomic_ffmpeg_replace(ffmpeg_bin: str, src: Path, extra_args: list[str]) -> None:
    """Run FFmpeg writing to a temp MP4 in the same directory and atomically replace `src`."""
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {src}")
    with tempfile.NamedTemporaryFile(dir=str(src.parent), prefix=f".{src.stem}_tmp_", suffix=".mp4", delete=False) as tf:
        tmp = Path(tf.name)
    try:
        subprocess.run([ffmpeg_bin, "-y", "-i", str(src), *extra_args, "-movflags", "+faststart", str(tmp)], check=True)
        if not tmp.exists() or tmp.stat().st_size == 0:
            raise RuntimeError(f"FFmpeg produced empty file for {src}")
        os.replace(tmp, src)
    finally:
        if tmp.exists():
            tmp.unlink()


def probe_streams(ffprobe_bin: str, media: Path) -> tuple[float, bool]:
    """Return (duration_sec, has_audio) via ffprobe."""
    out = subprocess.check_output(
        [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-show_entries", "stream=codec_type", "-of", "default=noprint_wrappers=1", str(media)],
        text=True,
    )
    dur = 0.0
    has_audio = False
    for line in out.splitlines():
        if line.startswith("duration="):
            dur = float(line.split("=", 1)[1])
        elif line.strip() == "codec_type=audio":
            has_audio = True
    return dur, has_audio


def cmd_clean_veo(args: argparse.Namespace) -> None:
    ffmpeg = find_bin("ffmpeg")
    for p in args.files:
        atomic_ffmpeg_replace(
            ffmpeg,
            p,
            ["-vf", args.delogo, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast", "-c:a", "copy"],
        )
        print(f"Cleaned Veo watermark: {p} ({p.stat().st_size} bytes)")


def cmd_outro_text(args: argparse.Namespace) -> None:
    ffmpeg = find_bin("ffmpeg")
    for p in args.files:
        atomic_ffmpeg_replace(
            ffmpeg,
            p,
            ["-vf", OUTRO_DRAWTEXT, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "fast", "-c:a", "copy"],
        )
        print(f"Burned outro text: {p} ({p.stat().st_size} bytes)")


def cmd_mix_outro(args: argparse.Namespace) -> None:
    """Standardize Outro_01..04 audio with Outro_Goodbye_Jingle.mp3 while preserving video (-c:v copy)."""
    ffmpeg = find_bin("ffmpeg")
    ffprobe = find_bin("ffprobe")
    jingle = Path(args.jingle)
    if not jingle.exists() or jingle.stat().st_size == 0:
        raise FileNotFoundError(f"Jingle not found or empty: {jingle}")

    for p in args.files:
        dur, has_audio = probe_streams(ffprobe, p)
        fade_st = max(0.5, dur - 0.5)
        with tempfile.NamedTemporaryFile(dir=str(p.parent), prefix=f".{p.stem}_mix_", suffix=".mp4", delete=False) as tf:
            tmp = Path(tf.name)
        try:
            if not has_audio:
                fc = f"[1:a]atrim=0:{dur:.3f},afade=t=out:st={fade_st:.3f}:d=0.5[aout]"
            else:
                # Native SFX at full weight + jingle bed blended underneath (-6 dB for Milo/Pip, equal for Barnaby)
                jingle_vol = "0.85" if "Barnaby" in p.name else "0.50"
                fc = (
                    f"[1:a]atrim=0:{dur:.3f},volume={jingle_vol},afade=t=out:st={fade_st:.3f}:d=0.5[jin];"
                    f"[0:a][jin]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
                )
            subprocess.run(
                [
                    ffmpeg, "-y", "-i", str(p), "-i", str(jingle),
                    "-filter_complex", fc, "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                    "-shortest", "-movflags", "+faststart", str(tmp),
                ],
                check=True,
            )
            assert tmp.exists() and tmp.stat().st_size > 0
            os.replace(tmp, p)
            print(f"Standardized outro audio: {p} ({p.stat().st_size} bytes)")
        finally:
            if tmp.exists():
                tmp.unlink()


def cmd_tts(args: argparse.Namespace) -> None:
    import edge_tts  # type: ignore

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Remove any phonetic hyphenation cues only if passed, otherwise speak cleanly
    async def _run() -> None:
        comm = edge_tts.Communicate(args.text, args.voice, rate=args.rate, pitch=args.pitch)
        await comm.save(str(out))

    asyncio.run(_run())
    if not out.exists() or out.stat().st_size == 0:
        raise RuntimeError(f"TTS failed to create {out}")
    ffprobe = find_bin("ffprobe")
    dur, _ = probe_streams(ffprobe, out)
    print(f"Generated TTS MP3: {out} ({out.stat().st_size} bytes, {dur:.2f}s)")


def cmd_check_audio(args: argparse.Namespace) -> None:
    ffprobe = find_bin("ffprobe")
    ffmpeg = find_bin("ffmpeg") if getattr(args, "prep", False) else None
    for p in args.files:
        sz = p.stat().st_size
        dur, has_audio = probe_streams(ffprobe, p)
        status = "OK" if sz > 50_000 and has_audio and dur > 0 else "WARN"
        print(f"[{status}] {p}: {sz} bytes, {dur:.2f}s")
        if ffmpeg and status == "OK" and dur > 3.5:
            tmp = p.with_suffix(".prep.mp3")
            fade_st = max(0.0, dur - 3.0)
            af = f"silenceremove=start_periods=1:start_threshold=-50dB,afade=t=out:st={fade_st:.2f}:d=3"
            subprocess.run([ffmpeg, "-y", "-i", str(p), "-af", af, "-c:a", "libmp3lame", "-b:a", "192k", str(tmp)], check=True)
            if tmp.exists() and tmp.stat().st_size > 0:
                tmp.replace(p)
                new_dur, _ = probe_streams(ffprobe, p)
                print(f"[PREPPED] {p}: trimmed leading silence + 3s fade-out -> {new_dur:.2f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pip & Milo unified Python + FFmpeg media editor.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("clean-veo")
    p1.add_argument("files", nargs="+", type=Path)
    p1.add_argument("--delogo", default=DEFAULT_DELOGO)
    p1.set_defaults(func=cmd_clean_veo)

    p2 = sub.add_parser("outro-text")
    p2.add_argument("files", nargs="+", type=Path)
    p2.set_defaults(func=cmd_outro_text)

    p3 = sub.add_parser("mix-outro")
    p3.add_argument("--jingle", required=True, type=Path)
    p3.add_argument("files", nargs="+", type=Path)
    p3.set_defaults(func=cmd_mix_outro)

    p4 = sub.add_parser("tts")
    p4.add_argument("--text", required=True)
    p4.add_argument("--output", required=True, type=Path)
    p4.add_argument("--voice", default="en-US-AnaNeural")
    p4.add_argument("--rate", default="+4%")
    p4.add_argument("--pitch", default="+6Hz")
    p4.set_defaults(func=cmd_tts)

    p5 = sub.add_parser("check-audio")
    p5.add_argument("files", nargs="+", type=Path)
    p5.add_argument("--prep", action="store_true", help="Trim leading silence and apply 3s fade-out in-place")
    p5.set_defaults(func=cmd_check_audio)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
