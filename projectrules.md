# Pip & Milo Studio — Project Rules

## Section 13: Master Video-Production Standards

All projects in `pip-milo-studio` are orchestrated by `core/pipeline.py` and must comply with the following rules:

### 13.1 Output Format & Mastering
- **Resolution & Frame Rate:** `1920x1080`, `30 fps`, H.264 (`libx264`), `yuv420p`.
- **Watermark Clearance:** Apply `scale=2080:1170:flags=lanczos,crop=1920:1080` on every clip to clear 100% of the bottom-right `Veo` text watermark with zero blur patch.
- **Burned-In Subtitles:** Auto-burn `projects/<project_id>/subtitles/*.srt` onto every final render using bold rounded white text with dark outline (`FontName=Arial Rounded MT Bold`, `Outline=3`, `MarginV=34`).
- **Ending Fade:** Apply a smooth `2.0s` fade-out to black on the ending of every rendered master video.
- **Automated Post-Render Release Gate:** Immediately after rendering `output/<project_id>_final.mp4`, `core/render_ffmpeg.py` automatically generates and verifies:
  1. `output/<project_id>_thumbnail.png` (`1280x720`, clean watermark-free frame + bold title + brand badge)
  2. `output/<project_id>_metadata.txt` (SEO title, description + cleaned sing-along lyrics, tags, `Yes, it's made for kids`)
  3. `output/<project_id>_short.mp4` (`1080x1920`, 30s vertical chorus highlight)

### 13.2 Clip Format & Director's-Cut Pacing
- **Standard Duration:** Every clip is generated as an `8s` **Veo 3.1 - Fast** clip (`target_duration_sec: 8`, 1080p upscaled).
- **Two-Beat Split:** Every clip prompt must explicitly contain both a **`0–4 seconds`** beat and a **`4–8 seconds`** beat (director's-cut structure).
- **Varied Camera Moves:** Choose camera progressions from `config/camera_moves.json` (wide establishing push-in, low-angle rise, diagonal tracking, side 3/4 glide, slow arc orbit, tight close-up pull-back, pet-level upward tilt, overhead/high-angle swoop, serene outro pull-back). **No two consecutive clips may share the exact same camera move label.**
- **Performance & Tone:** Include cute, warm reactions and gentle toddler-safe humor in every clip.

### 13.3 Audio Sync & Timeline Continuity
- Generate subtitles using `faster-whisper` via `python core/pipeline.py prep <project_id>` to produce:
  - `projects/<project_id>/subtitles/<audio_stem>.srt`
  - `projects/<project_id>/subtitles/segments.json`
- Map every clip into `timeline_slots` inside `prompts.json` with exact `start` / `end` timestamps:
  - Zero gaps (`<= 0.05s` tolerance).
  - Zero overlaps.
  - Full coverage from `0.00` to `total_duration_sec`.

### 13.4 Reusable Chorus Lock
- Every clip with `"type": "chorus_reusable"` MUST include the exact facial-expression lock:
  - `CLOSED-MOUTH WARM SMILES ONLY (NO singing, NO lip-syncing)`
- Reusable chorus clips may use optional `zoom` and `hflip` flags in `timeline_slots` for visual variety when repeated.

### 13.5 Tail-Fill & Reverse/Boomerang Rules
- **One-Way Story Clips (`egg_reveal`, `zone_intro`, `finale`, `routine`):**
  - Use gentle `setpts` slow-motion and/or soft last-frame hold (`tpad=stop_mode=clone`) ONLY.
  - **NEVER** apply reverse/boomerang to one-way actions (cracks, reveals, intros, routines, or finales).
- **Loopable Clips (`chorus_reusable`, `outro`):**
  - Only `"type": "chorus_reusable"` and `"type": "outro"` clips may use ping-pong/reverse tail fill when a timeline slot exceeds the raw clip duration.

### 13.6 Character Consistency & Brand Safety
- **Locked Cast:** Always list character IDs from `config/characters.json` in each clip's `"cast"` array. `core/validate_prompts.py` automatically injects the verbatim locked descriptions (outfits, hairstyles, colors, and relative heights).
- **No Brand Logos or Text:** Never include trademarked brand names or text labels inside image or video prompts (e.g., use `"backhoe loader digger"` instead of `"JCB"`).

### 13.7 Anti-Hallucination Credit-Saver Rules (Mandatory for ALL Video Prompts)
To avoid wasting Veo 3.1 credits on regenerated clips, EVERY clip prompt (especially 3- to 5-character keyframe animations) MUST follow all five guardrails proven in `11_Freeze_Dance`:
1. **Exact Positive Headcount + Home-Spot Lock (NO Negative Character Nouns):**
   - Explicitly declare the exact count and pixel-matched placement from the keyframe: e.g., `Teacher standing on the left, Aarav standing in the middle, Zoe standing on the right, small knee-high spotted puppy Milo directly in front of Aarav, and tiny ankle-high yellow duckling Pip near Zoe's feet.`
   - **CRITICAL — NEVER write negative phrases naming characters/clones** (e.g., do NOT write `"no duplicate Aarav"`, `"no duplicate ducklings"`, `"no duplicate puppies"`). Veo 3.1 often inverts negative nouns and spawns the exact duplicate/extra character you named! Use positive home-spot anchors only.
2. **Steady Medium-Wide Framing for 4–5 Character Groups:**
   - When 4–5 characters share a keyframe, **AVOID** `Tight Close-Up Pull-Back`, `Overhead High-Angle Swoop`, and aggressive `Slow Arc Orbit` moves — leaving the wide framing causes Veo to lose the cast layout and clone heads/teachers on pull-back.
   - Use gentle, anchored moves (`Wide Establishing Push-In`, subtle `Side 3/4 Glide`, gentle `Diagonal Left-to-Right Tracking`) keeping all characters continuously visible in their home spots (no conga lines, no hopping onto another animal's back).
3. **Explicit Tiny Scale Lock for Small Animals (Pip / Milo):**
   - Whenever Pip appears in a group shot, always state exact color + size relative to a human limb: `tiny ankle-high bright-yellow duckling Pip (smaller than Milo, reaching only up to Zoe's ankles)` so Veo never inflates Pip into a giant white bird.
4. **Empty Corner / Background Floor Anchor:**
   - Explicitly describe empty corners and deck/floor zones around the cast (especially bottom-right watermark corners): e.g., `Clear empty wooden deck around them` or `Empty colorful foam mat in the bottom-right corner.`
5. **Air-Clarity Guardrail:**
   - Avoid ambiguous lighting phrases like `"studio-like"` that trigger volumetric haze. Always specify: `crystal-clear air with zero smoke, zero steam, zero mist, zero dust, and no floating particles` *(only omit "no floating particles" on deliberate confetti/snow scenes)*.
