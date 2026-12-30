#!/usr/bin/env python3
"""
batch_metadata.py — Generates youtube_upload_sheet.md from episodes.json
with SEO-friendly titles, kid-safe COPPA descriptions, hashtags, sound cues,
and playlist assignments for every Pip & Milo puzzle Short.

Usage (Windows PowerShell):
  py batch_metadata.py
  py batch_metadata.py --category fruits
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

SCRIPT_DIR = Path(__file__).resolve().parent
EPISODES_JSON = SCRIPT_DIR / "episodes.json"
DEFAULT_OUT = SCRIPT_DIR / "output" / "youtube_upload_sheet.md"


def load_manifest() -> Dict:
    with EPISODES_JSON.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def format_episode_block(ep: Dict, playlist: Dict, index: int) -> str:
    hashtags = list(playlist.get("hashtags", ["#Shorts", "#KidsPuzzles", "#PipAndMilo"]))
    item_tag = "#" + "".join(ch for ch in ep["target_item"].title() if ch.isalnum())
    if item_tag not in hashtags:
        hashtags.insert(2, item_tag)
    hashtag_line = " ".join(hashtags)

    seo_title = f"{ep['title']} | Guess the {ep['target_item']}? #Shorts"
    if len(seo_title) > 100:
        seo_title = f"{ep['title']} #Shorts"

    description = (
        f"{playlist.get('description_intro', 'Guess the surprise with Pip & Milo!')}\n\n"
        f"Puzzle Clue: {ep['clue_vo']}\n"
        f"Color Hint: {ep['color_hint']} ({ep.get('egg_theme', 'Surprise Egg')})\n"
        f"Sound Cue: {ep['sound_cue']}\n\n"
        f"Play along, count 3-2-1, and shout out your guess before Pip & Milo reveal the surprise!\n"
        f"Made for toddlers, preschoolers, and early learners.\n\n"
        f"{hashtag_line}"
    )

    filename = f"{ep['episode_id']}_short.mp4"

    return (
        f"## {index:02d}. {ep['episode_id']} — {ep['target_item']}\n\n"
        f"- **File:** `output/{filename}`\n"
        f"- **Playlist:** {playlist.get('playlist_title', 'Pip & Milo Puzzles')}\n"
        f"- **Audience Setting:** `Yes, it's made for kids` (COPPA compliant)\n"
        f"- **Category:** Education / Kids\n"
        f"- **Color Theme:** `{ep['color_hint']}` (`{ep.get('theme_hex', '')}` / bg `{ep.get('bg_hex', '')}`)\n\n"
        f"### YouTube Title\n"
        f"```text\n{seo_title}\n```\n\n"
        f"### Description\n"
        f"```text\n{description}\n```\n\n"
        f"### Voiceover Script (Quick Reference)\n"
        f"- **Hook (0–4s):** {ep['hook_vo']}\n"
        f"- **Clue (4–10s):** {ep['clue_vo']}\n"
        f"- **Countdown ({ep.get('countdown_seconds', 3)}s):** 3... 2... 1...\n"
        f"- **Reveal (13–19s):** {ep['reveal_vo']}\n"
        f"- **Outro (19–22s):** {ep['outro_vo']}\n\n"
        f"---\n"
    )


def generate_sheet(manifest: Dict, out_path: Path, category: str | None = None) -> int:
    playlists = manifest.get("playlists", {})
    episodes: List[Dict] = manifest.get("episodes", [])
    if category:
        episodes = [e for e in episodes if e.get("category") == category]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# Pip & Milo — YouTube Shorts Upload Sheet",
        "",
        f"> Generated: {generated_at} | Total Episodes: **{len(episodes)}** | Channel: **Pip & Milo** (English, Global)",
        "> **Mandatory YouTube Setting:** Set **Audience** → `Yes, it's made for kids` on every Short.",
        "",
        "## Quick Checklist",
        "",
        "| # | Episode ID | Item | Color Hint | Playlist | Output File |",
        "|---|---|---|---|---|---|",
    ]

    for idx, ep in enumerate(episodes, start=1):
        pl = playlists.get(ep["category"], {})
        lines.append(
            f"| {idx:02d} | `{ep['episode_id']}` | {ep['target_item']} | {ep['color_hint']} | "
            f"{pl.get('category_label', ep['category'])} | `{ep['episode_id']}_short.mp4` |"
        )

    lines.extend(["", "---", ""])

    for idx, ep in enumerate(episodes, start=1):
        pl = playlists.get(ep["category"], {})
        lines.append(format_episode_block(ep, pl, idx))

    # Summarize upcoming starter templates so the sheet shows the full roadmap
    templates = manifest.get("starter_templates", {})
    if templates:
        lines.extend([
            "## Upcoming Starter Categories (Templates in `episodes.json`)",
            "",
        ])
        for key, tmpl in templates.items():
            lineup = ", ".join(tmpl.get("suggested_lineup", []))
            lines.append(f"- **`{key}`** ({tmpl.get('planned_episode_count', 12)} planned): {lineup}")
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[OK] Wrote upload sheet ({len(episodes)} episodes): {out_path}")
    return len(episodes)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate youtube_upload_sheet.md from episodes.json."
    )
    parser.add_argument("--category", help="Optional category filter (e.g. fruits)")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Output markdown path")
    args = parser.parse_args()

    manifest = load_manifest()
    generate_sheet(manifest, Path(args.out), category=args.category)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
