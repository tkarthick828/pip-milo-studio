# pip-milo-studio

Unified, GitHub-ready master video-production pipeline for **Pip & Milo**.  
Every project runs through a single orchestrator: `core/pipeline.py`.

## Prerequisites
- **Python 3.10+**
- **FFmpeg & FFprobe** installed and available on your system `PATH`
- Python dependency:
  ```bash
  pip install -r requirements.txt
  ```

## Quick Start (4 Core Commands)

```bash
# 1. Create a new project scaffold
python core/pipeline.py new my_song --theme "Vehicles" --bpm 95

# 2. Place your .mp3 inside projects/my_song/audio/, then transcribe
python core/pipeline.py prep my_song

# 3. Validate prompts.json and generate promptlauncher.html
python core/pipeline.py build-prompts my_song

# 4. Place generated 8s .mp4 clips inside projects/my_song/clips/, then render
python core/pipeline.py render my_song
```

You can also run all missing steps automatically in sequence:
```bash
python core/pipeline.py run my_song
```

## Push to GitHub Cleanly
Media files (`*.mp4`, `*.mp3`, `*.wav`), `raw_clips/`, `clips/`, `output/`, and Python caches are ignored by `.gitignore`. Code, configs, JSON manifests, SRT subtitles, HTML launchers, and markdown rules stay tracked.

```bash
git init
git add .
git commit -m "Initial pip-milo-studio pipeline"
git branch -M main
git remote add origin https://github.com/<your-username>/pip-milo-studio.git
git push -u origin main
```

## Key Rules
- Read [`GEMINI.md`](GEMINI.md) and [`projectrules.md`](projectrules.md) before authoring any project prompts.
- Never create standalone `build_*.py` or `render_*.ps1` scripts inside `projects/<id>/`.
