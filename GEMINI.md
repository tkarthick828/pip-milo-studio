# pip-milo-studio — Root AI Rules (GEMINI.md)

Follow these mandatory rules strictly for ALL future projects in this repository:

1. **Python Command & Orchestrator**
   - Always use **`py`** (Python 3.14) on this machine—never `python`.
   - **NEVER** create standalone `build_*.py` or `render_*.ps1` scripts inside `projects/<id>/`.
   - ALL project creation, transcription, prompt validation, launcher generation, and FFmpeg rendering **MUST** go through `py core\pipeline.py`.

2. **Keyframe-First Prompt Rules (Stop Wasting Credits)**
   - **Keyframes (`KF_01`, `KF_02`, ...):** Use full locked character descriptions from `config/characters.json` (hair, outfit, colors, relative heights) to anchor the look.
   - **Video clips WITH a keyframe image (`ingredients` non-empty):** Keep prompts **SHORT and action-first**. Do **NOT** prepend the 120-word character registry wall before the action—Veo already locks outfits/appearance from the uploaded keyframe, and verbose repetition triggers retries and prop hallucinations. Reference characters by name + only 1 brief visual anchor if needed.
   - Before finalizing any `prompts.json`, run `py core\pipeline.py build-prompts <project_id>` and fix every validation error.
   - Every 8s clip must use explicit `0-4 seconds` / `4-8 seconds` director's-cut splits, varied camera moves (no back-to-back repeats), cute reactions + gentle humor, and zero brand logos/text.
   - Reusable chorus clips (`chorus_reusable`) must include `CLOSED-MOUTH WARM SMILES ONLY (NO singing, NO lip-syncing)`.
   - Follow `projectrules.md` Section 13.7 for anti-hallucination safety (positive home-spot anchors, NO negative character nouns like `"no duplicate <Name>"`, steady medium-wide framing on 4–5 character shots, explicit tiny scale lock for Pip, empty corner anchor, crystal-clear air).

3. **Audio Transcription (`core/transcribe.py`)**
   - Always run `faster-whisper` with `vad_filter=False` and `condition_on_previous_text=False` (decodes via FFmpeg 16 kHz mono float32 to avoid PyAV errors on Python 3.14).
   - Manually proofread misheard lyrics and remove trailing-silence hallucinations before locking the `.srt`.

4. **Rendering Rules (`core/render_ffmpeg.py`)**
   - **Watermark removal (mandatory):** Always apply a top-left anchored crop (`crop=iw*0.93:ih*0.93:0:0,scale=1920:1080:flags=lanczos`) to cleanly cut the bottom-right Veo sparkle/watermark while keeping headroom.
   - **Burned-in subtitles (default ON):** Automatically locate the cleaned `.srt` in `subtitles/` and burn it in using a bold white sans-serif font, dark outline (`Outline=3,Shadow=1`), bottom-center (`Alignment=2,MarginV=45`), readable toddler sizing. Only skip with an explicit `--no-subs` flag.
   - **Pacing & tail rules:** NEVER reverse/boomerang one-way actions (`zone_intro`, `egg_reveal`, `routine`, `finale`); use gentle `setpts` slow-mo or last-frame hold only. Ping-pong/reverse tail fill is allowed ONLY on `chorus_reusable` and `outro`. Add a `2.0s` fade-out to black at the end.

5. **Mandatory Post-Render Packaging & Git Sync**
   - Every render **MUST** automatically generate `projects/<id>/output/youtube_metadata.md` (SEO YouTube Title, chaptered Description auto-built from `timeline_slots`, comma-separated Tags, and a ready-to-use 16:9 Thumbnail Prompt with open space for title text and no text/logos/watermarks).
   - Never mark a project complete until the final MP4 (watermark cropped + subtitles burned in) and `youtube_metadata.md` are both verified.
   - After verified changes in `pip-milo-studio`, commit and push to `origin/main` (keeping `.gitignore`-excluded media files untracked).

6. **Visual Retention & Keyframe Variety (MANDATORY — Section 13.8)**
   - **Max 4 Clips per Keyframe:** Every 2:30–3:00 video must use **at least 4–6 distinct keyframes** (visual reset every 16–24s / every 2–3 clips). Never assign more than **4 clips** to a single keyframe, and never split into disconnected mini-casts without a clear story link.
   - **Vary Framing Inside Keyframes:** Mix wide establishing, side/3-4 angle, low-angle heroic, tight pet close-up (Milo & Pip), and dynamic lighting/location shifts.
   - **One Visual Hook / Surprise Per Section:** Every 3–4 clip block must introduce a visible change or surprise prop/gag (balloons, bubbles, confetti, freeze-ice sparkle, silly animal guest, or prop mishap).
