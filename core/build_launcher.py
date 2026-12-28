"""Generate projects/<project_id>/promptlauncher.html from validated prompts.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

STUDIO_ROOT = Path(__file__).resolve().parent.parent
PROJECTS_DIR = STUDIO_ROOT / "projects"
TEMPLATE_PATH = STUDIO_ROOT / "templates" / "launcher_template.html"
CREDITS_PER_CLIP = 10


def build_launcher(project_id: str) -> Path:
    project_dir = PROJECTS_DIR / project_id
    prompts_path = project_dir / "prompts.json"
    config_path = project_dir / "config.json"

    if not prompts_path.is_file():
        raise FileNotFoundError(f"prompts.json not found: {prompts_path}")
    if not TEMPLATE_PATH.is_file():
        raise FileNotFoundError(f"Launcher template not found: {TEMPLATE_PATH}")

    prompts_data = json.loads(prompts_path.read_text(encoding="utf-8"))
    config_data = (
        json.loads(config_path.read_text(encoding="utf-8"))
        if config_path.is_file()
        else {}
    )

    title = config_data.get("title") or project_id
    keyframes = prompts_data.get("keyframes", [])
    clips = prompts_data.get("clips", [])
    timeline_slots = prompts_data.get("timeline_slots", [])
    total_duration_sec = float(prompts_data.get("total_duration_sec", 0.0) or 0.0)

    slot_map: dict[str, list[str]] = {}
    for slot in timeline_slots:
        cid = slot.get("clip_id")
        if cid:
            label = f"{float(slot.get('start', 0)):.2f}s–{float(slot.get('end', 0)):.2f}s"
            slot_map.setdefault(cid, []).append(label)

    items: list[dict] = []
    keyframes_dir = project_dir / "keyframes"
    clips_dir = project_dir / "clips"
    passed_count = 0
    regen_count = 0
    remaining_kf = 0
    remaining_clips = 0

    for kf in keyframes:
        kf_id = kf.get("id", "KF")
        fname = kf.get("filename", "")
        raw_prompt = kf.get("expanded_prompt") or kf.get("prompt", "")
        is_passed = (bool(fname) and (keyframes_dir / fname).is_file()) or raw_prompt.strip().upper().startswith("DONE")
        if is_passed:
            passed_count += 1
        else:
            remaining_kf += 1
        items.append(
            {
                "storage_id": f"kf_{kf_id}",
                "id": kf_id,
                "kind": "keyframe",
                "type": "keyframe",
                "filename": fname,
                "slot_label": "",
                "camera_move": "",
                "ingredients": kf.get("ingredients", kf.get("cast", [])),
                "prompt": raw_prompt,
                "passed": is_passed,
            }
        )

    for clip in clips:
        cid = clip.get("id", "CLIP")
        fname = clip.get("filename", "")
        raw_prompt = clip.get("expanded_prompt") or clip.get("prompt", "")
        is_regen = bool(clip.get("regen", False))
        regen_reason = str(clip.get("regen_reason", "")).strip()
        is_passed = (not is_regen) and ((bool(fname) and (clips_dir / fname).is_file()) or raw_prompt.strip().upper().startswith("DONE"))
        if is_regen:
            regen_count += 1
        elif is_passed:
            passed_count += 1
        else:
            remaining_clips += 1
        items.append(
            {
                "storage_id": f"clip_{cid}",
                "id": cid,
                "kind": "clip",
                "type": clip.get("type", "routine"),
                "filename": fname,
                "slot_label": ", ".join(slot_map.get(cid, [])),
                "camera_move": clip.get("camera_move", ""),
                "ingredients": clip.get("ingredients", clip.get("cast", [])),
                "prompt": raw_prompt,
                "passed": is_passed,
                "regen": is_regen,
                "regen_reason": regen_reason,
            }
        )

    payload = {
        "project_id": project_id,
        "title": title,
        "clip_count": len(clips),
        "keyframe_count": len(keyframes),
        "passed_count": passed_count,
        "regen_count": regen_count,
        "remaining_kf_count": remaining_kf,
        "remaining_clip_count": remaining_clips,
        "estimated_credits": len(clips) * CREDITS_PER_CLIP,
        "total_duration_sec": total_duration_sec,
        "items": items,
    }

    safe_json = json.dumps(payload, indent=2).replace("</script>", "<\\/script>")
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    html = template.replace("__TITLE__", title).replace("__DATA_JSON__", safe_json)

    out_path = project_dir / "promptlauncher.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"[launcher] Wrote {out_path.relative_to(STUDIO_ROOT)} ({len(items)} cards)")
    return out_path


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python core/build_launcher.py <project_id>")
        return 1
    build_launcher(sys.argv[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
