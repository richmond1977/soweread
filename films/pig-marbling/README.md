# 好油花 (pig marbling) — explainer film

A ~97 s kawaii-style explainer for <https://soweread.com/pig-marbling-breeding-and-feed/>, rendered in Python (Pillow + numpy) and encoded with ffmpeg.

## Setup

- Python 3.14 venv: `python -m venv .venv` then `.venv/Scripts/pip install numpy pillow`
- ffmpeg on PATH
- Font: download `jf-openhuninn-2.1.ttf` (OFL) from <https://github.com/justfont/open-huninn-font/releases> into `fonts/`

## Build

1. `powershell -File tts.ps1` — narration from `narration.json` into `out/vo/` (Windows zh-TW voice)
2. `python sound2.py` — score and effects into `out/score2.wav`
3. `python render2.py workprint` (960×540) or `python render2.py master` (1920×1080)
4. `python stills2.py` — contact sheet at `out/sheet2.png`

`film.py`, `render.py`, `sound.py`, `stills.py` and `timeline.py` are the earlier 18 s short.
