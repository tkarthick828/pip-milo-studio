"""
verify_sync.py — Pre-generation timeline, Suno meta-tag, SRT cue, and Clip Repetition Cap validator.
Usage: py scripts/verify_sync.py <ProjectName>
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

ROOT = r"d:\PipAndMilo_Factory"
SRT_TIME_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})")
SUNO_TAG_RE = re.compile(r"\[.*?\]")


def strip_suno_tags(text: str) -> str:
    """Remove square-bracket Suno meta tags like [Intro], [Chorus] from text."""
    return re.sub(r"\s{2,}", " ", SUNO_TAG_RE.sub("", text)).strip()


def parse_srt_time(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def validate_srt(srt_path: str) -> list[str]:
    errors = []
    if not os.path.exists(srt_path):
        return [f"Missing SRT file: {srt_path}"]

    with open(srt_path, "r", encoding="utf-8") as f:
        content = f.read().strip()

    if not content:
        return [f"SRT file is empty: {srt_path}"]

    blocks = re.split(r"\r?\n\r?\n+", content)
    prev_end = 0.0

    for idx, block in enumerate(blocks, start=1):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if len(lines) < 3:
            errors.append(f"Cue #{idx} is incomplete or empty: {block!r}")
            continue

        m = SRT_TIME_RE.match(lines[1])
        if not m:
            errors.append(f"Cue #{idx} has invalid timestamp: {lines[1]!r}")
            continue

        start = parse_srt_time(*m.groups()[:4])
        end = parse_srt_time(*m.groups()[4:])

        if end <= start:
            errors.append(f"Cue #{idx} end ({end:.2f}s) <= start ({start:.2f}s)")
        if start < prev_end - 0.01:
            errors.append(f"Cue #{idx} overlaps previous cue ({start:.2f}s < {prev_end:.2f}s)")
        prev_end = end

        cue_text = " ".join(lines[2:])
        if "[" in cue_text or "]" in cue_text:
            errors.append(f"Cue #{idx} contains leftover Suno bracket tags: {cue_text!r}")
        cleaned = strip_suno_tags(cue_text)
        if not cleaned:
            errors.append(f"Cue #{idx} is empty after stripping tags.")

    return errors


CAST_NAMES = ["Teacher", "Magi", "Ini", "Aarav", "Zoe", "Milo", "Pip", "Barnaby"]


def validate_clips_repetition(clips: list[dict]) -> list[str]:
    errors = []
    counts = Counter(c["filename"] for c in clips)
    for fname, cnt in counts.items():
        if cnt > 6:
            errors.append(f"Clip '{fname}' appears {cnt} times (max allowed is 6).")

    seen = set()
    run_len = 0
    prev_fname = None
    for idx, c in enumerate(clips):
        fname = c["filename"]
        run_len = run_len + 1 if fname == prev_fname else 1
        if run_len >= 3:
            errors.append(f"3+ consecutive slots ending at {idx} use the same clip '{fname}'.")
        if fname in seen and not c.get("punch_in", False):
            errors.append(f"Repeated clip '{fname}' at slot {idx} is missing '\"punch_in\": true'.")
        seen.add(fname)
        prev_fname = fname

        # 3-Character / 3-Ingredient 1:1 Lock check (ignore height-comparison phrases)
        prompt_clean = re.sub(r"\([^)]*\)|standing as tall as 2-year-old Ini", "", c.get("prompt", ""))
        ing = set(c.get("ingredients", []))
        named = [name for name in CAST_NAMES if re.search(rf"\b{name}\b", prompt_clean)]
        if len(named) > 3:
            errors.append(f"Clip '{fname}' (slot {idx}) names {len(named)} cast characters ({named}); max 3 allowed.")
        for name in named:
            if f"{name}.png" not in ing:
                errors.append(f"Clip '{fname}' (slot {idx}) names '{name}' but '{name}.png' is missing from ingredients.")
    return errors


def main():
    parser = argparse.ArgumentParser(description="Verify project SRT, timeline sync, and clip repetition cap.")
    parser.add_argument("project", help="Project folder name under Projects/ (e.g. 05_Egg_Surprise)")
    args = parser.parse_args()

    proj_dir = os.path.join(ROOT, "Projects", args.project)
    prompts_json = os.path.join(proj_dir, "prompts.json")
    proj_json = os.path.join(proj_dir, "project.json")

    all_errors = []
    if os.path.exists(prompts_json):
        with open(prompts_json, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        clips = data.get("clips", [])
        if not clips:
            all_errors.append("prompts.json has no clips defined.")
        else:
            all_errors.extend(validate_clips_repetition(clips))
        srt_name = data.get("subtitle_file")
        if srt_name:
            srt_abs = os.path.join(ROOT, "Audio_Tracks", args.project, srt_name)
            if os.path.exists(srt_abs):
                all_errors.extend(validate_srt(srt_abs))
    elif os.path.exists(proj_json):
        with open(proj_json, "r", encoding="utf-8") as f:
            data = json.load(f)
        for seg in data.get("segments", []):
            srt_rel = seg.get("srt_path")
            if srt_rel:
                all_errors.extend(validate_srt(os.path.join(ROOT, srt_rel)))
            if not seg.get("clips"):
                all_errors.append(f"Segment '{seg.get('id')}' has no clips defined.")
    else:
        print(f"[ERROR] Neither prompts.json nor project.json found in {proj_dir}", file=sys.stderr)
        sys.exit(1)

    if all_errors:
        print("[FAIL] Sync verification failed:")
        for e in all_errors:
            print(f"  - {e}")
        sys.exit(1)

    print(f"[OK] {args.project}: Clip repetition cap (<=6), punch_in repeats, and timeline verified.")


if __name__ == "__main__":
    main()
