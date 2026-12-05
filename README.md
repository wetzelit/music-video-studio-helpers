# Music Video Studio helpers

Free, local check scripts for the Music Video Studio bot template. A template can only carry skill text, so these scripts live here. On first run, clone or download this repository, install the packages below, and download the face model. If a named script cannot be run, that check is **NOT RUN**, never PASS.

- Repository: https://github.com/wetzelit/music-video-studio-helpers
- Clone: `git clone https://github.com/wetzelit/music-video-studio-helpers.git`
- Zip: https://github.com/wetzelit/music-video-studio-helpers/archive/refs/heads/main.zip

This repository has no personal project files, no API keys, and no face-model binary.

## What each script checks

| Path | What it does |
|---|---|
| `qa/gates.py <gate> '<json>'` | Runnable gates: `mouth_to_vocal`, `lipsync_quality`, `pause_check`, `balance_check`, `cut_pace`, `light_continuity`. Thresholds live in `qa/tolerances.json`. Prints a JSON verdict; exit 0 is PASS or N/A, exit 1 is FAIL, exit 3 is NOT RUN or EAR-CHECK (never a pass). JSON keys are the gate's argument names; see the examples printed by `python3 qa/gates.py`. The mouth-opening measure used by `mouth_to_vocal` is MAR (mouth opening divided by mouth width) from face landmarks, usually produced by `qa/face_track.py`. |
| `qa/hair_lock.py <clip.mp4> [--start S --end E] [--json out.json]` | Hair-lock drift on moving footage (FAIL when max/min curl texture is 1.35 or more). Measures a band around the head, not a braid. Run once per shot with that shot's start and end in seconds. A FAIL that looks fine by eye is a human-override case, logged as such, never as a PASS. |
| `qa/cuts.py <clip.mp4>` | Cut count that masks a static HUD and ignores a fade to or from black (use when there is no cut sheet). |
| `qa/zoom_trend.py <clip> [--start S --end E] [--expect push-in]` | Fails when one picture shot is not one continuous camera move: a push-in that restarts wider, a move that bobs or reverses, a hidden cut, or repeating footage. Measures the camera, not the subject. A FAIL is fixed by choosing a different span, not excused. `--self-test` plants a restart, a bob, a loop and a hidden cut, plus two clean controls. |
| `qa/adjacent_shots.py <shots.json>` | Fails when two adjacent picture shots have the same camera move and the same framing. Title and end cards are skipped. If a middle shot is dropped, re-run it on the current list. `--self-test` plants one fail and two clean controls. |
| `qa/face_track.py <clip.mp4> <out.json>` | Per-frame mouth opening (MAR) and face landmarks. Used by the mouth-to-vocal gate. Needs the face landmarker model. |
| `qa/hair_feat.py` | Per-frame hair features, used by `hair_lock.py`. Needs the face landmarker model. |
| `qa/lint_wording.py <skills folder> [--hub FILE]` | Wording lint for the skills themselves (no extra packages). `--hub` names the file that holds the canonical H5, spend and retry-cap definitions (default: `video-bot.md`), so it runs on this pack's layout. Fails (exit 1) if a sentence about posting, sharing, publishing or uploading is neither the exact hub H5 text nor a bare pointer; if a regenerate/retake sentence does not point to the hub's one retry cap; or if spend wording promises an exact figure instead of a shown estimate. |
| `scripts/flat-emotion-check.sh <file>...` | Engagement wording gate. Exit 0 if clean, 1 if banned flat-emotion wording is found (serious neutral, no smile, stoic, blank, deadpan, expressionless, and similar). A line marked `owner-asked-flat` is ignored. Negated phrases are ignored. "Lips closed" on non-singing shots is mouth control and is allowed. |
| `audio/align_lyrics.py` | Optional local adapter for `align_words`: forced lyric alignment with WhisperX. Needs its own virtualenv (whisperx, faster-whisper). See the script's `--help`. |
| `audio/generate_song-notes.md` | Vendor how-to notes for `generate_song` and `split_stems` (example: Suno). Menu labels change; never give click-by-click steps that have not been checked against the owner's live screen. |
| `vendor/` | Setup notes: capability list, adapter pattern, pricing guidance, and `vendors.example.yaml`. Copy the example to `vendors.yaml` in the owner's chosen save location (not this repository) and keep a memory note of that path. |
| `qa/validate.py` | The one shared input check every script uses: finite numbers, no negative times, end after start, spans inside the media, BPM above 0, real true/false flags, de-duplicated word onsets, references that cover and are not silent, a hub with an H5 definition. Any invalid input raises, and the script prints NOT RUN and exits 3. Not run on its own. |
| `qa/probe_invalid.py [--seed N --n N --python PATH]` | Self-check for the exit contract: builds valid inputs (exit 0 or 1) and then feeds every gate and script invalid ones (negative, NaN, infinity, reversed, out of range, wrong type, silent or short references, broken files, manifests and hubs), asserting NOT RUN with exit 3. Exit 0 means every case behaved. Pass `--python` with an interpreter that has mediapipe to cover `hair_lock.py` and `face_track.py`. Needs ffmpeg and numpy. |
| `run_regression.py` | Runs the gates against a regression manifest you supply (your own rejected shots and accepted controls). This repo does not ship a regression set. |

Exit codes used by the Python QA scripts: **0** PASS, SKIP (a readable clip with too few usable faces), or N/A (a valid input the gate cannot judge); **1** FAIL; **2** error; **3** NOT RUN (a missing package, model, or input, or any invalid value: negative, NaN or infinite times, a reversed or out-of-range span, a wrong type, a silent or too-short reference). A NOT RUN is never a PASS. `python3 qa/probe_invalid.py` checks this contract.

## Install

1. ffmpeg and ffprobe on your `PATH`.
2. Python 3, then from this repository root (only with the owner's yes, if you are a bot):

   ```bash
   python3 -m pip install -r requirements.txt
   ```

3. Download MediaPipe's face landmarker model (about 4 MB) from Google's official public storage (this URL returns HTTP 200):

   ```bash
   mkdir -p qa/models
   curl -L -o qa/models/face_landmarker.task \
     https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task
   ```

   Or put the file anywhere and set `FACE_LANDMARKER_TASK` to its path. Without the file, face scripts print **NOT RUN** and exit 3. `cuts.py` and the audio and cut-pace gates in `gates.py` do not need it.

4. Optional, in a separate virtualenv, for lyric alignment: `pip install whisperx faster-whisper`, then run `audio/align_lyrics.py` with that environment's Python.

## Usage examples

```bash
# Clone on first run
git clone https://github.com/wetzelit/music-video-studio-helpers.git
cd music-video-studio-helpers
python3 -m pip install -r requirements.txt

# Or unzip the latest main branch
# curl -L -o helpers.zip https://github.com/wetzelit/music-video-studio-helpers/archive/refs/heads/main.zip

python3 qa/gates.py
python3 qa/gates.py mouth_to_vocal @face_and_audio.json
python3 qa/hair_lock.py shot.mp4 --start 12 --end 16 --json hair.json
python3 qa/cuts.py edit.mp4
python3 qa/zoom_trend.py shot.mp4 --start 0 --end 4 --expect push-in
python3 qa/zoom_trend.py --self-test
python3 qa/adjacent_shots.py shots.json
python3 qa/adjacent_shots.py --self-test
python3 qa/face_track.py shot.mp4 shot_face.json
bash scripts/flat-emotion-check.sh prompt.txt lock-sheet.md
python3 qa/lint_wording.py path/to/skills --hub video-bot.md

# Lyric alignment (separate virtualenv)
python3 audio/align_lyrics.py --audio vocal.wav --lyrics lyrics.txt --out-json words.json --out-srt words.srt

# Your own regression set (manifest path is required)
python3 run_regression.py --manifest path/to/manifest.json
```

## Tuning

The numbers in `qa/tolerances.json` are starting values from a small labelled set. Build your own regression set from your own rejected shots (each with the defect it shows) and accepted controls, and re-run every gate after changing any number. Every failure must still FAIL and every control must still PASS. This repository does not ship a regression set.

## Licence

MIT. See `LICENSE`. The optional lyric-alignment script is glue around WhisperX (BSD-2) and faster-whisper (MIT); those projects keep their own licences. Remotion, Blender, and vendor tools used by the bot pack have their own licences too.
