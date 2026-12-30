# Project 14 — Egg Surprise Fruits Assembly Guide

Memory-safe (8 GB RAM friendly) Windows 11 assembly for **`14_Egg_Surprise_Fruits`** (`1920x1080`, `30fps`, `-14 LUFS` loudnorm).

## 1. Before Running
Place your **24 rendered clips** (8 × Gemini 10s + 16 × Veo 8s) into:

```text
d:\PipAndMilo_Factory\Pip & Milo\Projects\14_Egg_Surprise_Fruits\clips\
```

Using the exact filenames listed in `14_Egg_Surprise_Fruits_fixed.json` (`01_000s_intro_hook_orchard.mp4` … `24_317s_finale_12_fruits_byebye.mp4`).

> **Finale Fallback (`CLIP_24`):** If `24_317s_finale_12_fruits_byebye.mp4` is missing, drop a clean wide hero still plate named `24_317s_finale_hero_plate.png` (or `.jpg`) inside `clips\`. The script will automatically render a smooth Ken Burns pullback (`1.06x → 1.00x`).

## 2. Windows PowerShell Commands

### Pre-flight Check (no rendering)
```powershell
cd "d:\PipAndMilo_Factory\Pip & Milo\Projects\14_Egg_Surprise_Fruits"
py assemble_fruits_egg_surprise.py --check-only
```

### Fast Draft Preview (`640x360`, quick sync check)
```powershell
cd "d:\PipAndMilo_Factory\Pip & Milo\Projects\14_Egg_Surprise_Fruits"
py assemble_fruits_egg_surprise.py --draft
```
Output: `output\14_Egg_Surprise_Fruits_DRAFT.mp4`

### Final 1080p Broadcast Master (`1920x1080`, `-14 LUFS`)
```powershell
cd "d:\PipAndMilo_Factory\Pip & Milo\Projects\14_Egg_Surprise_Fruits"
py assemble_fruits_egg_surprise.py
```
Output: `output\14_Egg_Surprise_Fruits_final.mp4`

### Optional Flags
- `--no-srt` — skip burning `14_egg_surprise_fruits.srt`
- `--no-watermark` — skip top-right `Pip_Milo_Watermark.png` overlay

## 3. Built-In Timing Safeguards
- **No sluggish slow-motion:** Clips are never slowed below `0.75x` speed.
- **`CLIP_10` (`10s → 21.54s`):** Forward `10s` → Reverse `10s` (`1.08x` zoom-cut) → Forward tail `1.54s` at normal speed.
- **`CLIP_18` (`10s → 18.58s`) & `CLIP_04` (`8s → 15.14s`):** Slows **only** the egg-wobble intro (`1.25x`), then seamlessly ping-pongs the dancing reveal portion at `1.0x` speed.
- **Native clip audio stripped (`-an`)** and replaced with `egg_surprise_fruits_combined.mp3` normalized to **-14 LUFS**.
