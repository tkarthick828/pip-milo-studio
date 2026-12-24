# pip-milo-studio — Root AI Rules (GEMINI.md)

Follow these rules strictly on every task in this repository:

1. **NEVER** create standalone `build_*.py` or `render_*.ps1` scripts inside `projects/<id>/`.
2. **ALL** project creation, transcription, prompt validation, launcher generation, and FFmpeg rendering **MUST** go through `python core/pipeline.py`.
3. **NEVER** rewrite character outfits, hairstyles, colors, or heights manually—always reference character IDs from `config/characters.json` via the `"cast"` array in `prompts.json`.
4. Before finalizing any `prompts.json`, run `python core/pipeline.py build-prompts <project_id>` and fix every validation error.
5. Follow `projectrules.md` (Section 13): `8s` Veo 3.1 Fast clips, `0–4s` / `4–8s` director's-cut splits, varied camera angles (zoom in/out, tracking, low-angle, arc/orbit) with no back-to-back repeats, cute reactions + gentle humor in every clip, closed-mouth smiles ONLY on reusable chorus clips, and NO reverse/boomerang on one-way actions (cracks, reveals, intros).
6. **Anti-Hallucination Credit-Saver Rules (MANDATORY on EVERY prompt — Section 13.7):**
   - **Positive Home-Spot Lock (NO Negative Character Nouns):** State each character's exact count and left/center/right home position matching the keyframe. **NEVER** write `"no duplicate <Name>"` — Veo inverts negative nouns into clones.
   - **Steady Medium-Wide Framing for 4–5 Characters:** Avoid `Tight Close-Up Pull-Back`, `Overhead High-Angle Swoop`, and fast `Slow Arc Orbit` on 4–5 character groups; keep everyone in frame in their home spots.
   - **Explicit Tiny Scale Anchor for Pip:** Always write `tiny ankle-high bright-yellow duckling Pip (smaller than Milo, reaching only up to <Kid>'s ankles)` so Pip never inflates.
   - **Empty Corner Anchor & Air Clarity:** Keep open deck/floor corners anchored (`clear empty floor/deck around them`) and avoid `"studio-like"` lighting buzzwords (`crystal-clear air with zero smoke, steam, mist, or dust`).
7. **Git Sync:** After making verified changes in `pip-milo-studio`, commit and push them to `origin/main` (keeping `.gitignore`-excluded media files untracked).
