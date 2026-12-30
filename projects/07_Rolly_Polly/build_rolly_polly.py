"""Build script for 07_Rolly_Polly (96.0s) with locked cuts, banners, SRT, and -12 LUFS mix."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\PipAndMilo_Factory")
AUDIO_PATH = ROOT / "Audio_Tracks" / "07_Rolly_Polly" / "07_rolly_polly_song.mp3"
RAW_DIR = ROOT / "Raw_Clips" / "07_Rolly_Polly"
PROJ_DIR = ROOT / "Projects" / "07_Rolly_Polly"
SRT_PATH = PROJ_DIR / "07_rolly_polly.srt"
TEMP_DIR = PROJ_DIR / "_temp_segments"
WATERMARK_PATH = ROOT / "Brand_Assets" / "Pip_Milo_Watermark.png"
SFX_DIR = ROOT / "Brand_Assets" / "SFX"
OUTPUT_PATH = ROOT / "Final_Videos" / "07_Rolly_Polly_final_v4.mp4"

SEGMENTS = [
    (0.0,  4.2,  "clip_01_intro_wave.mp4",   "ROLLY POLLY!",      "Let's roll our hands together! Ready?", False),
    (4.2,  9.6,  "clip_02_up.mp4",           "UP! UP! UP!",       "Rolly polly, rolly polly, up, up, up!", False),
    (9.6,  15.0, "clip_03_down.mp4",         "DOWN! DOWN! DOWN!", "Rolly polly, rolly polly, down, down, down!", False),
    (15.0, 20.4, "clip_04_out.mp4",          "OUT! OUT! OUT!",    "Rolly polly, rolly polly, out, out, out!", False),
    (20.4, 25.6, "clip_05_in.mp4",           "IN! IN! IN!",       "Rolly polly, rolly polly, in, in, in!", False),
    (25.6, 30.2, "clip_06_left.mp4",         "LEFT! LEFT! LEFT!", "Rolly polly, rolly polly, left, left, left!", False),
    (30.2, 34.8, "clip_07_right.mp4",        "RIGHT! RIGHT! RIGHT!","Rolly polly, rolly polly, right, right, right!", False),
    (34.8, 39.2, "clip_08_turn_around.mp4",  "TURN AROUND!",      "Rolly polly, rolly polly, turn around, turn around!", False),
    (39.2, 48.0, "clip_09_fast.mp4",         "FAST! FAST! FAST!", "Rolly polly, rolly polly, fast, fast, fast!", False),
    (48.0, 52.2, "clip_10_slow.mp4",         "SLOW! SLOW! SLOW!", "Rolly polly, rolly polly, slow, slow, slow!", False),
    (52.2, 56.4, "clip_11_clap.mp4",         "CLAP! CLAP! CLAP!", "Rolly polly, rolly polly, clap, clap, clap!", False),
    (56.4, 59.6, "clip_01_intro_wave.mp4",   "ONE MORE TIME!",    "Yay! Let's do it one more time!", True),
    (59.6, 64.2, "clip_02_up.mp4",           "UP! UP! UP!",       "Rolly polly, rolly polly, up, up, up!", True),
    (64.2, 68.8, "clip_03_down.mp4",         "DOWN! DOWN! DOWN!", "Rolly polly, rolly polly, down, down, down!", True),
    (68.8, 73.4, "clip_08_turn_around.mp4",  "TURN AROUND!",      "Rolly polly, rolly polly, turn around, turn around!", True),
    (73.4, 77.6, "clip_11_clap.mp4",         "CLAP! CLAP! CLAP!", "Rolly polly, rolly polly, clap, clap, clap!", True),
    (77.6, None, "clip_01_intro_wave.mp4",   "WAVE BYE-BYE!",     "Rolly polly, rolly polly, wave bye-bye!", False),
]


def get_audio_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    return float(out)


def fmt_srt_time(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    hrs, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def write_srt(path: Path, resolved_segments: list[tuple]) -> None:
    lines = []
    for idx, (start, end, _, _, text, _) in enumerate(resolved_segments, start=1):
        if not text:
            continue
        srt_end = min(end, 80.4) if idx == len(resolved_segments) else end
        lines.append(f"{idx}\n{fmt_srt_time(start)} --> {fmt_srt_time(srt_end)}\n{text}\n")
    path.write_text("\n".join(lines), encoding="utf-8")


def escape_drawtext(text: str) -> str:
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def run_ffmpeg(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def build_segment(idx: int, start: float, end: float, clip_name: str, banner: str, zoom: bool) -> Path:
    dur = end - start
    src = RAW_DIR / clip_name
    out = TEMP_DIR / f"seg_{idx:02d}.mp4"

    base_vf = "scale=1920:1080:flags=lanczos,unsharp=5:5:0.6:5:5:0.0,eq=saturation=1.12:contrast=1.04:brightness=0.02"
    if zoom:
        base_vf += ",scale=iw*1.06:ih*1.06,crop=1920:1080"

    banner_esc = escape_drawtext(banner)
    draw_vf = (
        f"drawtext=text='{banner_esc}':fontfile='C\\:/Windows/Fonts/arialbd.ttf':fontsize=54:fontcolor=white:"
        f"borderw=4:bordercolor=0x1A1A1A:box=1:boxcolor=0xFF6B35@0.85:boxborderw=14:"
        f"x=(w-text_w)/2:y=42"
    )

    vf = f"{base_vf},{draw_vf},fps=30,trim=0:{dur:.3f},setpts=PTS-STARTPTS"
    cmd = ["ffmpeg", "-y"]
    if dur > 8.0:
        cmd += ["-stream_loop", "-1"]
    cmd += [
        "-i", str(src), "-vf", vf,
        "-an", "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", str(out)
    ]
    run_ffmpeg(cmd)
    return out


def main() -> int:
    PROJ_DIR.mkdir(parents=True, exist_ok=True)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    audio_dur = get_audio_duration(AUDIO_PATH)
    resolved_segments = [
        (s, audio_dur if e is None else e, c, b, txt, z)
        for s, e, c, b, txt, z in SEGMENTS
    ]
    write_srt(SRT_PATH, resolved_segments)
    print(f"Wrote SRT: {SRT_PATH} (audio_dur={audio_dur:.3f}s)")

    missing = [str(AUDIO_PATH)] if not AUDIO_PATH.exists() else []
    for clip in sorted({row[2] for row in resolved_segments}):
        p = RAW_DIR / clip
        if not p.exists():
            missing.append(str(p))

    if missing:
        print("Missing required input files:")
        for m in missing:
            print(f"  - {m}")
        return 1

    seg_files = [
        build_segment(i, s, e, c, b, z)
        for i, (s, e, c, b, _, z) in enumerate(resolved_segments, start=1)
    ]

    concat_list = TEMP_DIR / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in seg_files),
        encoding="utf-8",
    )

    stitched_v = TEMP_DIR / "stitched_video.mp4"
    run_ffmpeg([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
        "-c", "copy", str(stitched_v)
    ])

    srt_esc = SRT_PATH.as_posix().replace(":", "\\:")
    sub_style = (
        "FontName=Fredoka Bold,FontSize=16,PrimaryColour=&H00FFFFFF,"
        "OutlineColour=&H001A1A1A,Outline=2,Shadow=1,MarginV=28"
    )

    inputs = ["-i", str(stitched_v), "-i", str(AUDIO_PATH)]
    v_chain = "[0:v]"
    if WATERMARK_PATH.exists():
        inputs += ["-i", str(WATERMARK_PATH)]
        v_filter = (
            f"[2:v]format=rgba,scale=140:-1,colorchannelmixer=aa=0.85[wm_small];"
            f"[2:v]format=rgba,scale=360:-1[wm_end];"
            f"[0:v][wm_small]overlay=W-170:30:enable='between(t,0,77.6)'[v1];"
            f"[v1][wm_end]overlay=W-w-40:60:enable='gte(t,77.6)',"
            f"subtitles='{srt_esc}':force_style='{sub_style}'[vout]"
        )
    else:
        v_filter = f"{v_chain}subtitles='{srt_esc}':force_style='{sub_style}'[vout]"

    sfx_hooks = [
        ("whoosh.mp3", [3.8, 38.8, 58.8]),
        ("sparkle.mp3", [0.2, 82.0, 88.0]),
        ("clap.mp3", [54.0, 77.0]),
    ]
    a_filters = [f"[1:a]atrim=0:{audio_dur:.3f},asetpts=PTS-STARTPTS[base]"]
    mix_labels = ["[base]"]
    next_idx = len(inputs) // 2

    for fname, times in sfx_hooks:
        sfx_path = SFX_DIR / fname
        if sfx_path.exists():
            for t in times:
                inputs += ["-i", str(sfx_path)]
                delay_ms = int(t * 1000)
                lbl = f"[sfx{next_idx}]"
                a_filters.append(f"[{next_idx}:a]adelay={delay_ms}|{delay_ms},volume=0.35{lbl}")
                mix_labels.append(lbl)
                next_idx += 1

    if len(mix_labels) > 1:
        a_filters.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,"
            f"loudnorm=I=-12:TP=-1.5:LRA=11[aout]"
        )
    else:
        a_filters.append("[base]loudnorm=I=-12:TP=-1.5:LRA=11[aout]")

    filter_complex = f"{v_filter};{';'.join(a_filters)}"
    run_ffmpeg([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "256k", "-t", f"{audio_dur:.3f}", str(OUTPUT_PATH)
    ])
    print(f"Exported: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
