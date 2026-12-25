"""Validate prompts.json against projectrules.md (Section 13) and inject locked characters."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = STUDIO_ROOT / "config"
PROJECTS_DIR = STUDIO_ROOT / "projects"

BANNED_BRAND_PATTERNS = [
    (re.compile(r"\bJCB\b", re.IGNORECASE), 'Replace "JCB" with "backhoe loader digger".'),
]

BEAT_0_4_RE = re.compile(r"\b0\s*[-–—]\s*4\s*(?:s|sec|seconds)?\b", re.IGNORECASE)
BEAT_4_8_RE = re.compile(r"\b4\s*[-–—]\s*8\s*(?:s|sec|seconds)?\b", re.IGNORECASE)
CLOSED_MOUTH_RE = re.compile(r"closed[- ]mouth", re.IGNORECASE)
TIMELINE_TOLERANCE = 0.05
MAX_CLIPS_PER_KEYFRAME = 4
MIN_KEYFRAMES_LONG_VIDEO = 4
LONG_VIDEO_THRESHOLD_SEC = 120.0


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Required file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _expand_cast_prompt(base_prompt: str, cast_ids: list[str], characters: dict[str, str]) -> tuple[str, list[str]]:
    missing: list[str] = []
    descriptions: list[str] = []
    for char_id in cast_ids:
        desc = characters.get(char_id)
        if not desc:
            missing.append(char_id)
            continue
        if desc not in base_prompt:
            descriptions.append(desc)
    if descriptions:
        cast_block = "Characters: " + "; ".join(descriptions) + "."
        expanded = f"{cast_block} {base_prompt}".strip()
    else:
        expanded = base_prompt.strip()
    return expanded, missing


def validate_project_prompts(
    project_id: str,
    write_back: bool = True,
    warn_only: bool = False,
) -> bool:
    characters = _load_json(CONFIG_DIR / "characters.json")
    camera_cfg = _load_json(CONFIG_DIR / "camera_moves.json")
    approved_moves = {
        m["label"].strip().lower() for m in camera_cfg.get("camera_moves", []) if "label" in m
    }
    approved_move_ids = {
        m["id"].strip().lower() for m in camera_cfg.get("camera_moves", []) if "id" in m
    }

    prompts_path = PROJECTS_DIR / project_id / "prompts.json"
    data = _load_json(prompts_path)

    errors: list[str] = []
    warnings: list[str] = []

    keyframes: list[dict] = data.get("keyframes", [])
    clips: list[dict] = data.get("clips", [])
    timeline_slots: list[dict] = data.get("timeline_slots", [])
    total_duration_sec = float(data.get("total_duration_sec", 0.0) or 0.0)

    # Validate keyframes (cast expansion + banned brand check)
    for kf in keyframes:
        kf_id = kf.get("id", "<missing-id>")
        raw_prompt = str(kf.get("prompt", "")).strip()
        cast_ids = kf.get("cast", [])
        if cast_ids:
            expanded, missing_cast = _expand_cast_prompt(raw_prompt, cast_ids, characters)
            kf["expanded_prompt"] = expanded
            if missing_cast:
                errors.append(f"[Keyframe {kf_id}] Unknown cast ID(s): {', '.join(missing_cast)}")
        else:
            kf["expanded_prompt"] = raw_prompt

        for pattern, hint in BANNED_BRAND_PATTERNS:
            if pattern.search(raw_prompt):
                errors.append(f"[Keyframe {kf_id}] Banned brand text detected. {hint}")

    # Validate clips
    prev_camera_move: str | None = None
    prev_clip_id: str | None = None
    clip_ids: set[str] = set()
    keyframe_usage: dict[str, int] = {}

    for clip in clips:
        cid = clip.get("id", "<missing-id>")
        clip_ids.add(cid)
        kf_ref = str(clip.get("keyframe", "")).strip()
        if kf_ref:
            keyframe_usage[kf_ref] = keyframe_usage.get(kf_ref, 0) + 1
        ctype = str(clip.get("type", "")).strip().lower()
        raw_prompt = str(clip.get("prompt", "")).strip()
        cast_ids = clip.get("cast", [])

        # Inject locked character descriptions ONLY when clip has no keyframe image in ingredients
        has_keyframe_ingredient = bool(clip.get("ingredients"))
        if cast_ids:
            for char_id in cast_ids:
                if char_id not in characters:
                    errors.append(f"[Clip {cid}] Unknown cast ID: {char_id}")
            if has_keyframe_ingredient:
                clip["expanded_prompt"] = raw_prompt
            else:
                expanded, _ = _expand_cast_prompt(raw_prompt, cast_ids, characters)
                clip["expanded_prompt"] = expanded
        else:
            clip["expanded_prompt"] = raw_prompt

        # Target duration must be 8
        target_dur = clip.get("target_duration_sec")
        if target_dur != 8:
            errors.append(
                f"[Clip {cid}] target_duration_sec must be 8 (got {target_dur!r})."
            )

        # Director's-cut 0-4s and 4-8s beats
        if not BEAT_0_4_RE.search(raw_prompt):
            errors.append(f"[Clip {cid}] Missing '0-4s' / '0–4s' beat in prompt.")
        if not BEAT_4_8_RE.search(raw_prompt):
            errors.append(f"[Clip {cid}] Missing '4-8s' / '4–8s' beat in prompt.")

        # Consecutive camera move uniqueness
        cam_move = str(clip.get("camera_move", "")).strip()
        if not cam_move:
            warnings.append(f"[Clip {cid}] Missing 'camera_move' label.")
        else:
            cam_norm = cam_move.lower()
            if prev_camera_move and cam_norm == prev_camera_move:
                errors.append(
                    f"[Clip {cid}] Repeats consecutive camera_move '{cam_move}' from clip '{prev_clip_id}'."
                )
            if cam_norm not in approved_moves and cam_norm not in approved_move_ids:
                warnings.append(
                    f"[Clip {cid}] camera_move '{cam_move}' is not in config/camera_moves.json."
                )
            prev_camera_move = cam_norm
            prev_clip_id = cid

        # Closed-mouth lock for reusable chorus clips
        if ctype == "chorus_reusable" and not CLOSED_MOUTH_RE.search(raw_prompt):
            errors.append(
                f"[Clip {cid}] chorus_reusable clip MUST include 'CLOSED-MOUTH WARM SMILES ONLY (NO singing, NO lip-syncing)'."
            )

        # Banned brand text check
        for pattern, hint in BANNED_BRAND_PATTERNS:
            if pattern.search(raw_prompt):
                errors.append(f"[Clip {cid}] Banned brand text detected. {hint}")

    # Validate timeline_slots continuity
    if timeline_slots:
        cursor = 0.0
        for idx, slot in enumerate(timeline_slots):
            slot_clip_id = slot.get("clip_id", "<missing>")
            start = float(slot.get("start", -1))
            end = float(slot.get("end", -1))

            if slot_clip_id not in clip_ids:
                errors.append(
                    f"[Timeline slot #{idx}] References unknown clip_id '{slot_clip_id}'."
                )
            if end <= start:
                errors.append(
                    f"[Timeline slot #{idx}] Invalid range start={start:.2f} >= end={end:.2f}."
                )
            delta = start - cursor
            if delta > TIMELINE_TOLERANCE:
                errors.append(
                    f"[Timeline slot #{idx}] Gap of {delta:.3f}s before slot (expected {cursor:.2f}s, got {start:.2f}s)."
                )
            elif delta < -TIMELINE_TOLERANCE:
                errors.append(
                    f"[Timeline slot #{idx}] Overlap of {abs(delta):.3f}s before slot (expected {cursor:.2f}s, got {start:.2f}s)."
                )
            cursor = end

        if total_duration_sec > 0 and abs(cursor - total_duration_sec) > TIMELINE_TOLERANCE:
            errors.append(
                f"[Timeline] Ends at {cursor:.2f}s, expected total_duration_sec={total_duration_sec:.2f}s."
            )
    elif clips:
        warnings.append("timeline_slots is empty; continuity check skipped.")

    # Section 13.8 Visual Retention & Keyframe Variety checks
    variety_sink = warnings if warn_only else errors
    if total_duration_sec > LONG_VIDEO_THRESHOLD_SEC and len(keyframes) < MIN_KEYFRAMES_LONG_VIDEO:
        variety_sink.append(
            f"[Keyframe Variety] Project duration is {total_duration_sec:.2f}s (> {LONG_VIDEO_THRESHOLD_SEC:.0f}s) "
            f"but has only {len(keyframes)} keyframe(s); minimum required is {MIN_KEYFRAMES_LONG_VIDEO}."
        )
    for kf_id, count in sorted(keyframe_usage.items()):
        if count > MAX_CLIPS_PER_KEYFRAME:
            variety_sink.append(
                f"[Keyframe Variety] Keyframe '{kf_id}' is assigned to {count} clips "
                f"(max allowed is {MAX_CLIPS_PER_KEYFRAME} clips per keyframe)."
            )

    if write_back:
        prompts_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    # Summary output
    print(f"[validate] Project: {project_id} | Keyframes: {len(keyframes)} | Clips: {len(clips)} | Slots: {len(timeline_slots)}")
    if keyframe_usage:
        usage_str = ", ".join(f"{k}:{v}" for k, v in sorted(keyframe_usage.items()))
        print(f"[validate] Keyframe usage: {usage_str}")
    for w in warnings:
        print(f"  [WARN] {w}")
    if errors:
        for e in errors:
            print(f"  [FAIL] {e}")
        print(f"[validate] FAILED with {len(errors)} error(s).")
        return False

    print("[validate] PASS — all Section 13 checks succeeded.")
    return True


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--warn-only"]
    warn_only = "--warn-only" in sys.argv[1:]
    if not args:
        print("Usage: py core/validate_prompts.py <project_id> [--warn-only]")
        return 1
    ok = validate_project_prompts(args[0], warn_only=warn_only)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
