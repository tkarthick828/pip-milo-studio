# Pip & Milo Studio — Project Rules

## Section 13: Master Video-Production Standards

All projects in `pip-milo-studio` are orchestrated by `py core\pipeline.py` and must comply with the following rules:

### 13.1 Python Command & Orchestrator
- Always use **`py`** (Python 3.14) on this machine—never `python`.
- Never create standalone `build_*.py` or `render_*.ps1` scripts inside `projects/<id>/`. Route all steps through `py core\pipeline.py`.

### 13.2 Keyframe-First Prompt Rules & Director's-Cut Pacing
- **Keyframes (`KF_01`, `KF_02`, ...):** Use the full locked character descriptions from `config/characters.json` (hair, outfit, colors, relative heights) to anchor the look cleanly.
- **Video Clips WITH a Keyframe Image (`ingredients` non-empty):** Keep prompts **SHORT and action-first**. Do **NOT** prepend the 120-word character registry wall before the action—Veo already locks outfits/appearance from the uploaded keyframe, and verbose repetition triggers retries and prop hallucinations. Reference characters by name + at most 1 brief visual anchor if needed.
- **Standard Duration:** Every clip is generated as an `8s` **Veo 3.1 - Fast** clip (`target_duration_sec: 8`, 1080p upscaled).
- **Two-Beat Split:** Every clip prompt must explicitly contain both a **`0-4 seconds`** beat and a **`4-8 seconds`** beat (director's-cut structure).
- **Varied Camera Moves:** Choose camera progressions from `config/camera_moves.json`. **No two consecutive clips may share the exact same camera move label.**
- **Performance & Tone:** Include cute, warm reactions and gentle toddler-safe humor in every clip.
- **No Brand Logos or Text:** Never include trademarked brand names or text labels inside image or video prompts (e.g., use `"backhoe loader digger"` instead of `"JCB"`).

### 13.3 Audio Transcription & Timeline Continuity (`core/transcribe.py`)
- Always run `faster-whisper` with:
  - `vad_filter=False` (so upbeat sung vocals over music are not dropped)
  - `condition_on_previous_text=False` (so instrumental breaks do not loop text)
  - FFmpeg 16 kHz mono float32 decoding (avoids PyAV `metadata_errors` bugs on Python 3.14)
- Output files:
  - `projects/<project_id>/subtitles/<audio_stem>.srt`
  - `projects/<project_id>/subtitles/segments.json`
- **Manual Proofreading Gate:** Proofread misheard sung lyrics and remove trailing-silence hallucinations before locking the `.srt`.
- Map every clip into `timeline_slots` inside `prompts.json` with exact `start` / `end` timestamps: zero gaps (`<= 0.05s`), zero overlaps, full coverage from `0.00` to `total_duration_sec`.

### 13.4 Reusable Chorus Lock
- Every clip with `"type": "chorus_reusable"` MUST include the exact facial-expression lock:
  - `CLOSED-MOUTH WARM SMILES ONLY (NO singing, NO lip-syncing)`
- Reusable chorus clips may use optional `zoom` and `hflip` flags in `timeline_slots` for visual variety when repeated.

### 13.5 Rendering Rules (`core/render_ffmpeg.py`)
- **Output Format:** `1920x1080`, `30 fps`, H.264 (`libx264`), `yuv420p`.
- **Watermark Removal (Mandatory):** Always apply a top-left anchored crop:
  `crop=iw*0.93:ih*0.93:0:0,scale=1920:1080:flags=lanczos`
  This cleanly cuts the bottom-right Veo sparkle/watermark while keeping headroom intact.
- **Burned-In Subtitles (Default ON):** Automatically locate the cleaned `.srt` in `subtitles/` and burn it in using a bold white sans-serif font, dark outline (`Outline=3,Shadow=1`), bottom-center (`Alignment=2,MarginV=45`), readable toddler sizing. Only skip with an explicit `--no-subs` flag.
- **Pacing & Tail Rules:**
  - **One-way actions (`zone_intro`, `egg_reveal`, `routine`, `finale`):** Use gentle `setpts` slow-mo and/or soft last-frame hold (`tpad=stop_mode=clone`) ONLY—**NEVER** reverse/boomerang.
  - **Loopable clips (`chorus_reusable`, `outro`):** Only these two clip types may use ping-pong/reverse tail fill when a slot exceeds the raw clip duration.
- **Ending Fade:** Apply a smooth `2.0s` fade-out to black at the end of every rendered master video.

### 13.6 Mandatory Post-Render Packaging
Every render MUST automatically generate **`projects/<id>/output/youtube_metadata.md`** containing:
1. **SEO YouTube Title**
2. **Chaptered Description** (auto-built from `timeline_slots`)
3. **Comma-separated Tags**
4. **Ready-to-use 16:9 Thumbnail Prompt** (high-contrast, clear focal subjects, open space for title text, no text/logos/watermarks)

Never mark a project complete until both the final MP4 (watermark cropped + subtitles burned in) and `youtube_metadata.md` are verified.

### 13.7 Anti-Hallucination Credit-Saver Rules (Proven in `11_Freeze_Dance`)
1. **Positive Home-Spot Lock (NO Negative Character Nouns):** Anchor each character's left/center/right home position matching the keyframe. **NEVER** write `"no duplicate <Name>"` — Veo inverts negative nouns into clones.
2. **Steady Medium-Wide Framing for 4–5 Character Groups:** Avoid `Tight Close-Up Pull-Back`, `Overhead High-Angle Swoop`, and aggressive `Slow Arc Orbit` on 4–5 character keyframes; keep all characters continuously visible in their home spots (no conga lines, no hopping onto another animal's back).
3. **Explicit Tiny Scale Lock for Small Animals (Pip / Milo):** Always state exact color + size relative to a human limb: `tiny ankle-high bright-yellow duckling Pip (smaller than Milo, reaching only up to Zoe's ankles)` so Pip never inflates into a giant white bird.
4. **Empty Corner / Background Floor Anchor:** Explicitly describe empty deck/floor corners around the cast so Veo doesn't fill empty space with hallucinated extras.
5. **Air-Clarity Guardrail:** Avoid vague lighting phrases like `"studio-like"` that trigger volumetric haze. Specify `crystal-clear air with zero smoke, zero steam, zero mist, zero dust` (omit `"no floating particles"` only on deliberate confetti/snow scenes).
