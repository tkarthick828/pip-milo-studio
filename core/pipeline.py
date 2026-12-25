"""Unified CLI orchestrator for pip-milo-studio."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

from core.build_launcher import build_launcher
from core.build_metadata import build_metadata
from core.init_project import PROJECTS_DIR, init_project
from core.render_ffmpeg import render_project
from core.transcribe import transcribe_project
from core.validate_prompts import validate_project_prompts


def cmd_new(args: argparse.Namespace) -> int:
    init_project(args.project_id, theme=args.theme, bpm=args.bpm, title=args.title)
    return 0


def cmd_prep(args: argparse.Namespace) -> int:
    transcribe_project(args.project_id, model_size=args.model, language=args.language)
    return 0


def cmd_build_prompts(args: argparse.Namespace) -> int:
    ok = validate_project_prompts(args.project_id, warn_only=args.warn_only)
    if not ok:
        print("[pipeline] Skipping launcher generation because validation failed.")
        return 1
    build_launcher(args.project_id)
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    render_project(args.project_id, burn_subs=not args.no_subs)
    return 0


def cmd_package(args: argparse.Namespace) -> int:
    build_metadata(args.project_id)
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    project_id = args.project_id
    project_dir = PROJECTS_DIR / project_id

    if not project_dir.is_dir():
        init_project(project_id)

    subtitles_dir = project_dir / "subtitles"
    audio_dir = project_dir / "audio"
    segments_json = subtitles_dir / "segments.json"

    if not segments_json.is_file():
        if list(audio_dir.glob("*.mp3")):
            transcribe_project(project_id)
        else:
            print(f"[pipeline] Waiting for an .mp3 in {audio_dir}. Stopping after init.")
            return 0

    prompts_json = project_dir / "prompts.json"
    launcher_html = project_dir / "promptlauncher.html"
    if prompts_json.is_file() and not launcher_html.is_file():
        if not validate_project_prompts(project_id):
            print("[pipeline] Fix prompts.json validation errors before rendering.")
            return 1
        build_launcher(project_id)

    final_mp4 = project_dir / "output" / f"{project_id}_final.mp4"
    if not final_mp4.is_file():
        clips_dir = project_dir / "clips"
        if list(clips_dir.glob("*.mp4")):
            render_project(project_id)
        else:
            print(f"[pipeline] Waiting for generated .mp4 clips in {clips_dir}.")
            return 0
    else:
        print(f"[pipeline] Final render already exists: {final_mp4}")

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline.py",
        description="pip-milo-studio — Unified Video Production Orchestrator",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="Create a new project scaffold")
    p_new.add_argument("project_id")
    p_new.add_argument("--theme", default="General Kids Rhyme")
    p_new.add_argument("--bpm", type=int, default=95)
    p_new.add_argument("--title", default=None)
    p_new.set_defaults(func=cmd_new)

    p_prep = sub.add_parser("prep", help="Transcribe project .mp3 audio via faster-whisper")
    p_prep.add_argument("project_id")
    p_prep.add_argument("--model", default="base", help="Whisper model size (default: base)")
    p_prep.add_argument("--language", default=None, help="Optional language code (e.g., en)")
    p_prep.set_defaults(func=cmd_prep)

    p_bp = sub.add_parser(
        "build-prompts",
        help="Validate prompts.json and generate promptlauncher.html on pass",
    )
    p_bp.add_argument("project_id")
    p_bp.add_argument(
        "--warn-only",
        action="store_true",
        help="Downgrade keyframe-variety checks to warnings (for legacy projects)",
    )
    p_bp.set_defaults(func=cmd_build_prompts)

    p_render = sub.add_parser("render", help="Render final 1080p MP4 via FFmpeg")
    p_render.add_argument("project_id")
    p_render.add_argument(
        "--no-subs",
        action="store_true",
        help="Skip burning subtitles into the rendered video",
    )
    p_render.set_defaults(func=cmd_render)

    p_pkg = sub.add_parser(
        "package",
        help="Generate projects/<id>/output/youtube_metadata.md",
    )
    p_pkg.add_argument("project_id")
    p_pkg.set_defaults(func=cmd_package)

    p_run = sub.add_parser("run", help="Check existing files and run missing steps in order")
    p_run.add_argument("project_id")
    p_run.set_defaults(func=cmd_run)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
