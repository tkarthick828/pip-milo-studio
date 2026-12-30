"""Hybrid 3D Color-Shift + 25-Minute Compilation Pipeline for 06_Color_Vehicles_25min."""

import asyncio
import json
import random
import subprocess
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
FACTORY_DIR = PROJECT_DIR.parent.parent
RAW_CLIPS_DIR = PROJECT_DIR / "raw_clips"
COLORED_DIR = PROJECT_DIR / "colored_clips"
AUDIO_DIR = PROJECT_DIR / "audio"
FINAL_DIR = FACTORY_DIR / "Final_Videos"
OUTPUT_VIDEO = FINAL_DIR / "06_Color_Vehicles_25min_Master.mp4"

TARGET_DURATION_SEC = 1500.0  # 25 minutes
CLIP_DURATION_SEC = 10.4      # 4.0s @ 1.0x + 4.0s @ 1.6x slowdown = 10.4s


def run_ffmpeg(cmd: list[str]) -> None:
    """Run an FFmpeg command and raise on failure."""
    subprocess.run(cmd, check=True)


async def generate_tts_callouts(base_clips: list[dict], colors: list[dict]) -> None:
    """Synthesize energetic en-US-AnaNeural (+12Hz) callouts for all 25 combinations."""
    import edge_tts

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    voice = "en-US-AnaNeural"

    for base in base_clips:
        for col in colors:
            clip_id = f"{base['id']}_{col['name'].lower()}"
            out_mp3 = AUDIO_DIR / f"{clip_id}.mp3"
            if not out_mp3.exists():
                text = f"{col['name'].title()} {base['vehicle'].lower()}!"
                comm = edge_tts.Communicate(text, voice=voice, rate="+6%", pitch="+12Hz")
                await comm.save(str(out_mp3))


def generate_color_variant(base: dict, col: dict) -> Path:
    """Selectively hue-shift chroma-green pixels, apply 1.6x slowdown, and overlay title."""
    COLORED_DIR.mkdir(parents=True, exist_ok=True)
    src = RAW_CLIPS_DIR / base["filename"]
    dst = COLORED_DIR / f"{base['id']}_{col['name'].lower()}.mp4"
    if dst.exists():
        return dst

    title = f"{col['name']} {base['vehicle'].upper()}".replace("'", "\\'")
    hex_color = col["hex"].replace("#", "0x")
    hue_deg = col["hue_shift"]

    # 1. Selective hue-shift: isolate chroma-green via colorkey, hue-shift, overlay back
    # 2. Split at 4.0s: 0-4s @ 1.0x, 4-8s @ 1.6x slowdown
    # 3. Scale to 1920x1080 and draw bold top-center title from 4.0s-9.8s
    if hue_deg == 0:
        color_stage = "[0:v]null[colored]"
    else:
        color_stage = (
            "[0:v]split=2[bg][fg];"
            "[bg]colorkey=0x00FF00:0.32:0.15[bg_keyed];"
            f"[fg]hue=h={hue_deg}[fg_shifted];"
            "[fg_shifted][bg_keyed]overlay=shortest=1[colored]"
        )

    filter_complex = (
        f"{color_stage};"
        "[colored]split=2[v1][v2];"
        "[v1]trim=start=0:end=4,setpts=PTS-STARTPTS[v_pre];"
        "[v2]trim=start=4:end=8,setpts=1.6*(PTS-STARTPTS)[v_post];"
        "[v_pre][v_post]concat=n=2:v=1:a=0,"
        "scale=1920:1080:flags=lanczos,"
        f"drawtext=fontfile='C\\:/Windows/Fonts/ariblk.ttf':text='{title}':fontsize=84:"
        f"fontcolor={hex_color}:borderw=6:bordercolor=white:"
        "shadowcolor=black@0.8:shadowx=3:shadowy=3:"
        "x=(w-text_w)/2:y=60:enable='between(t,4.0,9.8)'[vout]"
    )

    run_ffmpeg([
        "ffmpeg", "-y", "-i", str(src),
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-an",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
        str(dst),
    ])
    return dst


def build_sequence(variants: list[Path]) -> list[Path]:
    """Sequence 5 chapters (25 clips) + shuffled 'All Colors Mix' to ~1,500s."""
    sequence = list(variants)
    rng = random.Random(42)
    while len(sequence) * CLIP_DURATION_SEC < TARGET_DURATION_SEC:
        shuffled = list(variants)
        rng.shuffle(shuffled)
        sequence.extend(shuffled)
    max_clips = int(TARGET_DURATION_SEC // CLIP_DURATION_SEC)
    return sequence[:max_clips]


def main() -> None:
    data = json.loads((PROJECT_DIR / "prompts.json").read_text(encoding="utf-8"))
    base_clips = data["base_clips"]
    colors = data["colors"]

    print("1. Generating en-US-AnaNeural (+12Hz) callouts...")
    asyncio.run(generate_tts_callouts(base_clips, colors))

    missing = [b["filename"] for b in base_clips if not (RAW_CLIPS_DIR / b["filename"]).exists()]
    if missing:
        print(f"Missing {len(missing)} base Veo clips in {RAW_CLIPS_DIR}: {missing}")
        print("Generate the 5 base clips via prompt_launcher.html first.")
        return

    print("2. Generating 25 hue-shifted 10.4s clips (5 base x 5 colors)...")
    variants = [generate_color_variant(b, c) for b in base_clips for c in colors]

    print("3. Assembling 25-minute master...")
    sequence = build_sequence(variants)
    concat_list = PROJECT_DIR / "concat_list.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in sequence),
        encoding="utf-8",
    )

    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    run_ffmpeg([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", str(concat_list),
        "-c:v", "copy",
        str(OUTPUT_VIDEO),
    ])
    print(f"25-minute master ready: {OUTPUT_VIDEO} ({len(sequence) * CLIP_DURATION_SEC:.1f}s)")


if __name__ == "__main__":
    main()
