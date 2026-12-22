# pip-milo-studio — Root AI Rules (GEMINI.md)

Follow these rules strictly on every task in this repository:

1. **NEVER** create standalone `build_*.py` or `render_*.ps1` scripts inside `projects/<id>/`.
2. **ALL** project creation, transcription, prompt validation, launcher generation, and FFmpeg rendering **MUST** go through `python core/pipeline.py`.
3. **NEVER** rewrite character outfits, hairstyles, colors, or heights manually—always reference character IDs from `config/characters.json` via the `"cast"` array in `prompts.json`.
4. Before finalizing any `prompts.json`, run `python core/pipeline.py build-prompts <project_id>` and fix every validation error.
5. Follow `projectrules.md` (Section 13): `8s` Veo 3.1 Fast clips, `0–4s` / `4–8s` director's-cut splits, varied camera angles (zoom in/out, tracking, low-angle, arc/orbit) with no back-to-back repeats, cute reactions + gentle humor in every clip, closed-mouth smiles ONLY on reusable chorus clips, and NO reverse/boomerang on one-way actions (cracks, reveals, intros).
