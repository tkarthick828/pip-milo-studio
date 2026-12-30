import glob
import os
import subprocess

raw_dir = r"d:\PipAndMilo_Factory\Raw_Clips\04_Farm_Friends"
clips = sorted(glob.glob(os.path.join(raw_dir, "*.mp4")))
assert len(clips) == 32, f"Expected 32 clips, got {len(clips)}"

concat_list = r"d:\PipAndMilo_Factory\Projects\04_Farm_Friends\concat_list.txt"
with open(concat_list, "w", encoding="utf-8") as f:
    for c in clips:
        safe = c.replace("\\", "/")
        f.write(f"file '{safe}'\n")

main_body = r"d:\PipAndMilo_Factory\Projects\04_Farm_Friends\main_body.mp4"
audio = r"D:\PipAndMilo_Factory\Audio_Tracks\Farm Friends\farm_friends_prepped.mp3"
wm = r"d:\PipAndMilo_Factory\Brand_Assets\Pip_Milo_Watermark.png"
srt = "d\\:/PipAndMilo_Factory/Projects/04_Farm_Friends/subtitles.srt"

cmd1 = [
    "ffmpeg", "-y",
    "-f", "concat", "-safe", "0", "-i", concat_list,
    "-i", audio,
    "-i", wm,
    "-filter_complex",
    f"[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,"
    f"subtitles='{srt}':force_style='FontName=Arial,FontSize=24,PrimaryColour=&H0000FFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=3,Shadow=1,MarginV=35'[vsub];"
    f"[2:v]scale=160:-1,format=rgba,colorchannelmixer=aa=0.80[wm];"
    f"[vsub][wm]overlay=W-w-24:H-h-24[vout];"
    f"[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]",
    "-map", "[vout]", "-map", "[aout]",
    "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k", "-shortest",
    main_body,
]
subprocess.run(cmd1, check=True)
print("[OK] Main body assembled:", main_body)
