"""Initialize a new pip-milo-studio project scaffold."""

from __future__ import annotations

import json
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"

SUBFOLDERS = (
    "audio",
    "subtitles",
    "keyframes",
    "clips",
    "raw_clips",
    "output",
)


def _human_title(project_id: str) -> str:
    return project_id.replace("_", " ").replace("-", " ").title()


def init_project(
    project_id: str,
    theme: str = "General Kids Rhyme",
    bpm: int = 95,
    title: str | None = None,
) -> Path:
    project_dir = PROJECTS_DIR / project_id
    project_dir.mkdir(parents=True, exist_ok=True)

    for folder in SUBFOLDERS:
        (project_dir / folder).mkdir(parents=True, exist_ok=True)

    config_path = project_dir / "config.json"
    if not config_path.exists():
        config = {
            "project_id": project_id,
            "title": title or _human_title(project_id),
            "theme": theme,
            "bpm": bpm,
            "resolution": "1920x1080",
            "fps": 30,
            "generation_mode": "Veo 3.1 - Fast (8s, 1080p Upscaled, 10 credits/clip)",
        }
        config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        print(f"[init] Created {config_path.relative_to(STUDIO_ROOT)}")
    else:
        print(f"[init] Exists, skipped: {config_path.relative_to(STUDIO_ROOT)}")

    prompts_path = project_dir / "prompts.json"
    if not prompts_path.exists():
        prompts_skeleton = {
            "project_id": project_id,
            "total_duration_sec": 0.0,
            "keyframes": [],
            "clips": [],
            "timeline_slots": [],
        }
        prompts_path.write_text(
            json.dumps(prompts_skeleton, indent=2) + "\n", encoding="utf-8"
        )
        print(f"[init] Created {prompts_path.relative_to(STUDIO_ROOT)}")
    else:
        print(f"[init] Exists, skipped: {prompts_path.relative_to(STUDIO_ROOT)}")

    print(f"[init] Project scaffold ready: {project_dir}")
    return project_dir


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python core/init_project.py <project_id> [theme] [bpm]")
        return 1
    project_id = sys.argv[1]
    theme = sys.argv[2] if len(sys.argv) >= 3 else "General Kids Rhyme"
    bpm = int(sys.argv[3]) if len(sys.argv) >= 4 else 95
    init_project(project_id, theme=theme, bpm=bpm)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
