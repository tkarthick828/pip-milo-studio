"""Generate projects/<project_id>/output/youtube_metadata.md automatically."""

from __future__ import annotations

import json
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"


def _fmt_mmss(seconds: float) -> str:
    secs = max(0, int(round(seconds)))
    m, s = divmod(secs, 60)
    return f"{m}:{s:02d}"


def _build_chapters(timeline_slots: list[dict], clips_by_id: dict[str, dict]) -> str:
    lines: list[str] = []
    for slot in timeline_slots:
        start = float(slot.get("start", 0.0))
        cid = str(slot.get("clip_id", ""))
        cmeta = clips_by_id.get(cid, {})
        ctype = str(cmeta.get("type", "scene")).replace("_", " ").title()
        fname = Path(str(cmeta.get("filename", cid))).stem
        # Strip leading numeric timestamp prefix like "01_000s_"
        parts = fname.split("_", 2)
        label = parts[2].replace("_", " ").title() if len(parts) >= 3 else ctype
        lines.append(f"- {_fmt_mmss(start)} {label}")
    return "\n".join(lines) if lines else "- 0:00 Intro"


def build_metadata(project_id: str) -> Path:
    project_dir = PROJECTS_DIR / project_id
    prompts_path = project_dir / "prompts.json"
    config_path = project_dir / "config.json"
    output_dir = project_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    prompts_data = (
        json.loads(prompts_path.read_text(encoding="utf-8"))
        if prompts_path.is_file()
        else {}
    )
    config_data = (
        json.loads(config_path.read_text(encoding="utf-8"))
        if config_path.is_file()
        else {}
    )

    title = (
        prompts_data.get("title")
        or config_data.get("title")
        or project_id.replace("_", " ").title()
    )
    theme = config_data.get("theme") or title
    clips = prompts_data.get("clips", [])
    clips_by_id = {c["id"]: c for c in clips if "id" in c}
    timeline_slots = prompts_data.get("timeline_slots", [])

    chapters = _build_chapters(timeline_slots, clips_by_id)

    lyrics_block = ""
    srt_files = sorted((project_dir / "subtitles").glob("*.srt")) if (project_dir / "subtitles").is_dir() else []
    if srt_files:
        raw_lines = srt_files[0].read_text(encoding="utf-8").splitlines()
        cleaned = [
            ln.strip()
            for ln in raw_lines
            if ln.strip() and not ln.strip().isdigit() and "-->" not in ln
        ]
        lyrics_block = "\n".join(cleaned)
    elif (project_dir / "subtitles" / "segments.json").is_file():
        segs = json.loads((project_dir / "subtitles" / "segments.json").read_text(encoding="utf-8"))
        lyrics_block = "\n".join(
            s.get("text", "").strip() for s in segs if s.get("text", "").strip()
        )

    theme_slug = theme.lower().replace("&", "and")
    tags = (
        f"{theme_slug}, kids songs, nursery rhymes, toddler dance, preschool music, "
        f"action song for kids, movement song, kindergarten brain break, 3d animation kids song, pip and milo"
    )

    outro_kf = ""
    kfs = prompts_data.get("keyframes", [])
    if kfs:
        outro_kf = kfs[-1].get("prompt", "")

    thumb_prompt = (
        f"Feature-film 3D animation, ultra-bright high-contrast 16:9 YouTube thumbnail for a kids song themed '{theme}'. "
        f"Clear joyful front-facing focal characters positioned slightly left-of-center waving and smiling warmly straight at the camera, "
        f"colorful pastel scene lighting, crisp shallow depth of field, vibrant saturated colors, "
        f"wide clean open upper-right sky area left completely empty for title text overlay. "
        f"No text, no letters, no logos, no watermarks."
    )
    if outro_kf:
        thumb_prompt += f" Scene reference: {outro_kf}"

    md = (
        f"# YouTube Release Package — {project_id}\n\n"
        f"## SEO YouTube Title\n"
        f"{title}\n\n"
        f"## Description\n"
        f"Sing, move, and play along with Pip & Milo in **{title}**!\n"
        f"Safe, joyful 3D animated kids music video crafted for toddlers, preschoolers, and family fun.\n\n"
        f"### Chapters\n"
        f"{chapters}\n\n"
        + (f"### Sing-Along Lyrics\n{lyrics_block}\n\n" if lyrics_block else "")
        + f"Made for Kids (COPPA Compliant) • Audience: **Yes, it's made for kids**\n\n"
        f"#KidsSongs #NurseryRhymes #PipAndMilo #ToddlerDance #PreschoolMusic\n\n"
        f"## Tags (comma-separated)\n"
        f"{tags}\n\n"
        f"## Ready-to-Use 16:9 Thumbnail Prompt\n"
        f"```text\n{thumb_prompt}\n```\n"
    )

    out_path = output_dir / "youtube_metadata.md"
    out_path.write_text(md, encoding="utf-8")
    print(f"[metadata] Wrote {out_path}")
    return out_path


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: py core/build_metadata.py <project_id>")
        return 1
    build_metadata(sys.argv[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
