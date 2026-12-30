import json, sys, time, shutil
from pathlib import Path

BASE_DIR = Path(r"D:\PipAndMilo_Factory")
project = sys.argv[1] if len(sys.argv) > 1 else "04_Farm_Friends"
prompts_path = BASE_DIR / "Projects" / project / "prompts.json"
raw_dir = BASE_DIR / "Raw_Clips" / project
raw_dir.mkdir(parents=True, exist_ok=True)
downloads_dir = Path.home() / "Downloads"

clips = json.loads(prompts_path.read_text(encoding="utf-8-sig"))["clips"]
total = len(clips)

# Ignore any .mp4 files already sitting in Downloads before we start
seen_files = {f for f in downloads_dir.glob("*.mp4")}

print(f"\n=== Ready! Download clips in order from 1 to {total} in Google Flow ===\n")

for idx, clip in enumerate(clips, 1):
    target = raw_dir / clip["filename"]
    if target.exists():
        print(f"[{idx:02d}/{total}] Already exists -> {clip['filename']} (skipping)")
        continue
    label = clip.get("lyric") or clip.get("section", "")
    print(f"[{idx:02d}/{total}] Waiting for download -> {clip['filename']} ({label})")
    while True:
        current = {f for f in downloads_dir.glob("*.mp4")}
        new_files = list(current - seen_files)
        if new_files:
            newest = max(new_files, key=lambda p: p.stat().st_mtime)
            prev_size = -1
            while True:
                if not newest.exists():
                    break
                size = newest.stat().st_size
                if size > 10000 and size == prev_size:
                    break
                prev_size = size
                time.sleep(1.0)
            if newest.exists():
                moved = False
                for _ in range(15):
                    try:
                        shutil.move(str(newest), str(target))
                        print(f"   [SAVED] {target.name}\n")
                        moved = True
                        break
                    except PermissionError:
                        time.sleep(1.0)
                if moved:
                    break
                seen_files.add(newest)
        time.sleep(1.0)

print(f"All {total} clips downloaded and renamed! Run: py scripts\\auto_assemble_song.py {project}")
