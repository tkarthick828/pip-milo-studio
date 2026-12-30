import subprocess

intro = r"d:\PipAndMilo_Factory\Brand_Assets\Channel_Intro_Bumper_Clean.mp4"
body = r"d:\PipAndMilo_Factory\Projects\04_Farm_Friends\main_body.mp4"
outro = r"d:\PipAndMilo_Factory\Brand_Assets\Outro_02_Pip_Clean.mp4"
final_out = r"d:\PipAndMilo_Factory\Final_Videos\Playing on the Sunny Farm - Pip & Milo Kids Nursery Rhyme.mp4"
thumb_out = r"d:\PipAndMilo_Factory\Final_Videos\Playing on the Sunny Farm - Thumbnail.jpg"

subprocess.run([
    "ffmpeg", "-y", "-i", intro, "-i", body, "-i", outro,
    "-filter_complex",
    "[0:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1[v0];"
    "[1:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1[v1];"
    "[2:v]scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1[v2];"
    "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
    "[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a1];"
    "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a2];"
    "[v0][a0][v1][a1][v2][a2]concat=n=3:v=1:a=1[v][a]",
    "-map", "[v]", "-map", "[a]",
    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-b:a", "192k",
    final_out,
], check=True)

subprocess.run([
    "ffmpeg", "-y", "-ss", "00:00:22", "-i", body, "-vframes", "1",
    "-vf", "scale=1280:720,drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='FARM ANIMALS SONG!':fontcolor=yellow:fontsize=76:borderw=6:bordercolor=black:x=(w-text_w)/2:y=45",
    thumb_out,
], check=True)

print("[OK] Final video & thumbnail created!")
