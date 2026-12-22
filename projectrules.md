# Pip & Milo Studio — Project Rules

## Section 13: Master Video-Production Standards

All projects in `pip-milo-studio` are orchestrated by `core/pipeline.py` and must comply with the following rules:

### 13.1 Output Format & Mastering
- **Resolution & Frame Rate:** `1920x1080`, `30 fps`, H.264 (`libx264`), `yuv420p`.
- **Watermark Clearance:** Apply a subtle 2–3% zoom/crop (`scale=1978:1112,crop=1920:1080`) on every clip to remove bottom-right keyframe/generation watermarks.
- **Ending Fade:** Apply a smooth `2.0s` fade-out to black on the ending of every rendered master video.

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
