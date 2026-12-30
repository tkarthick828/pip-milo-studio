import json, os, sys, time, shutil, subprocess, webbrowser
from pathlib import Path

BASE_DIR = Path(r"D:\PipAndMilo_Factory")

def copy_to_clipboard(text: str):
    subprocess.run(["clip"], input=text.encode("utf-16le"), check=True)

def wait_for_new_mp4(downloads_dir: Path, before_files: set, target_path: Path):
    print(f"   -> Waiting for downloaded .mp4 in {downloads_dir} ...")
    while True:
        current = {f for f in downloads_dir.glob("*.mp4")}
        new_files = list(current - before_files)
        if new_files:
            newest = max(new_files, key=lambda p: p.stat().st_mtime)
            prev_size = -1
            while True:
                size = newest.stat().st_size
                if size > 0 and size == prev_size:
                    break
                prev_size = size
                time.sleep(1.5)
            shutil.move(str(newest), str(target_path))
            print(f"   [SAVED] {target_path.name}")
            return
        time.sleep(2)

def main():
    if len(sys.argv) < 2:
        print("Usage: py scripts\\flow_batch_generator.py <ProjectName>")
        sys.exit(1)

    proj_name = sys.argv[1]
    prompts_path = BASE_DIR / "Projects" / proj_name / "prompts.json"
    raw_dir = BASE_DIR / "Raw_Clips" / proj_name
    raw_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir = Path.home() / "Downloads"

    data = json.loads(prompts_path.read_text(encoding="utf-8-sig"))
    anchor = data.get("character_anchor", "").strip()
    clips = data["clips"]

    pending = [c for c in clips if not (raw_dir / c["filename"]).exists()]
    print(f"\n=== {proj_name}: {len(clips) - len(pending)}/{len(clips)} clips ready | {len(pending)} remaining ===")
    if not pending:
        print("All clips are already generated! Run: py scripts\\auto_assemble_song.py " + proj_name)
        return

    webbrowser.open("https://labs.google/fx/tools/flow")
    batch_size = 4

    for b_idx in range(0, len(pending), batch_size):
        batch = pending[b_idx:b_idx + batch_size]
        print(f"\n================ BATCH {b_idx // batch_size + 1} ({len(batch)} clips) ================")
        for i, clip in enumerate(batch, 1):
            full_prompt = f"{anchor} {clip['prompt']}".strip()
            copy_to_clipboard(full_prompt)
            print(f"\n[{i}/{len(batch)}] {clip['filename']}")
            print(f"Lyric : {clip['lyric'].replace(chr(10), ' ')}")
            print("Prompt copied to CLIPBOARD! Paste (Ctrl+V) in Google Flow and click Generate.")
            if i < len(batch):
                input("Press ENTER after pasting to copy the next prompt in this batch...")

        print("\nNow download the 4 generated videos in order (1 to 4) from Google Flow.")
        for clip in batch:
            target = raw_dir / clip["filename"]
            before = {f for f in downloads_dir.glob("*.mp4")}
            print(f"Download clip for -> {clip['filename']}")
            wait_for_new_mp4(downloads_dir, before, target)

        if b_idx + batch_size < len(pending):
            ans = input("\nBatch complete! Press ENTER for next 4 clips (or type 'q' to pause): ")
            if ans.strip().lower() == "q":
                break

    print("\nDone! When all 26 clips are in Raw_Clips, run:")
    print(f"py scripts\\auto_assemble_song.py {proj_name}")

if __name__ == "__main__":
    main()
