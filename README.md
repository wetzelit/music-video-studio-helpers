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
| `qa/hair_lock.py <clip.mp4> [--start S --end E] [--drift-max D] [--json out.json]` | Hair-lock drift on moving footage (FAIL when max/min curl texture is `--drift-max` or more; the default is 1.35, and `--drift-max` may be set from 1.0 to 2.0 only, because on the test clips a good take reads 1.28 and the planted noise and blur read 2.33 and 7.2, so a higher value could let a known FAIL pass). Measures a band around the head, not a braid. Run once per shot with that shot's start and end in seconds. A FAIL that looks fine by eye is a human-override case, logged as such, never as a PASS. |
| `qa/cuts.py <clip.mp4>` | Cut count that masks a static HUD and ignores a fade to or from black (use when there is no cut sheet). |
| `qa/zoom_trend.py <clip> [--start S --end E] [--expect push-in]` | Fails when one picture shot is not one continuous camera move: a push-in that restarts wider, a move that bobs or reverses, a hidden cut, or repeating footage. Measures the camera, not the subject. A FAIL is fixed by choosing a different span, not excused. `--self-test` plants a restart, a bob, a loop and a hidden cut, plus two clean controls. |
| `qa/adjacent_shots.py <shots.json>` | Fails when two adjacent picture shots have the same camera move and the same framing; case, accents, spaces, hyphens and punctuation are ignored when comparing, so "push in", "push-in." and "Push-In" are one move. Title and end cards are skipped. If a middle shot is dropped, re-run it on the current list. `--self-test` plants one fail and two clean controls. |
| `qa/face_track.py <clip.mp4> <out.json>` | Per-frame mouth opening (MAR) and face landmarks. Used by the mouth-to-vocal gate. Needs the face landmarker model. |
| `qa/hair_feat.py` | Per-frame hair features, used by `hair_lock.py`. Needs the face landmarker model. |
| `qa/lint_wording.py <skills folder> [--hub FILE] [--notes PATH] [--skip TEXT]` | Wording lint for the skills themselves (no extra packages). It reads `.md`, `.markdown`, `.txt`, `.json`, `.yaml` and `.yml` files in any letter case, follows folder links, and gives NOT RUN (exit 3) for an unreadable folder, a link loop, a broken link, an empty or root `--skip`, a `--skip` that removes the hub or every file, or a repeated `--hub`. `--hub` names the file that holds the canonical H5, spend and retry-cap definitions (default: `video-bot.md`), so it runs on this pack's layout. The hub's H5 must be the exact full line (`- H5 <sentence>.`, with at most the words "This is the one posting rule." after it); a hub with no such exact line is NOT RUN, and a loosened H5 line beside an exact one is linted like any other text and fails. The `README.md` that sits next to the skills folder (a package README) is linted with it. The approved H5 sub-bullets are listed word for word in the script (`CANON_SUBS`); any other sub-bullet under H5 is linted as ordinary text. Only caches, `.git` and `node_modules` are skipped: `mapping.md` and any `models/` folder are linted like every other doc, and a `--notes` path that holds no doc file is NOT RUN. Fails (exit 1) if a sentence about posting, sharing, publishing or uploading (including repost, reupload, republish, crosspost, autopost, auto-publish, "schedule it on YouTube", "make it public", "release it to the channel") is neither the exact hub H5 text nor a bare pointer; if anything follows the exact H5 sentence in the same sentence other than a pointer to H5 or "This is the one posting rule." (so "(Shorts excluded)", ", save for teasers" and "or the batch" all fail); if a later sentence in the same bullet or line follows the exact H5 sentence and is not one of the short approved tails ("This is the one posting rule.", allowed in every file; the getting-started card sentence that names the approval-card tap; or the package README sentence "Finished files come back to you, and the only yes is your tap on an approval card."); if a leading qualifier comes before the exact H5 sentence, whether in the same sentence or as an earlier sentence in the same bullet or line (nothing but a list marker, "H5", "Post or upload: it", "it" or "the bot" may precede it); or if the words around it add an exception, timing or default ("except", "excluding", "unless", "automatic", "when", "default" and similar listed words); if a pointer to H5 also says "automatically", "right away", "immediately" and similar; if a harmless phrase such as "upload step" sits in a sentence with "automatic", "daily", "schedule" or a channel or platform name; if a sentence inside the hub's retry-cap block talks about posting; if a regenerate/retake sentence does not point to the hub's one retry cap; or if spend wording promises an exact figure instead of a shown estimate. |
| `scripts/flat-emotion-check.sh <file>...` | Engagement wording gate. Exit 0 if clean, 1 if banned flat-emotion wording is found (serious neutral, no smile, stoic, blank, deadpan, expressionless, and similar). A line marked `owner-asked-flat` is ignored. A negation directly in front of a banned word ("not blank/stoic", "never deadpan") is ignored; any other wording is still checked, so "not smiling", "do not smile and keep a deadpan stare" and "avoid grading but keep her expressionless" are found. The text is normalized first (every hidden or combining mark, invisible filler, no-break space and look-alike dash is removed or mapped, and accents are dropped for the match, so none can hide wording); a file that is not UTF-8, is empty, or mixes Latin with Greek, Cyrillic, IPA or Latin Extended-B letters inside a word, and any unknown option, is NOT RUN (exit 3). "Lips closed" on non-singing shots is mouth control and is allowed. The match runs on every line and again on each wrapped paragraph joined into one line, and a literal `\n` written inside a JSON string counts as a line break, so a phrase split over two lines ("poker" then "face") is found. Also found: "blank" said about the face, eyes, look, gaze or expression ("her face is blank", "blank-faced"); a negated smile ("does not smile", "doesn't smile", "never smiles", "won't smile", "without smiling"); "impassive", "stone-faced", "straight face", "serious expression", "neutral face" or "neutral look", "no expression"; "without emotion", "without (any) expression"; "flat-affect" and "flat-expression" with a hyphen; "blankly staring", "blankly gazing" and "blankly looking"; and "pokerface" in any spelling; "Expression: neutral" and "Expression - neutral" (a colon or a dash); "smileless" and "smile-less"; "stops smiling" and "stopped smiling". "Don't stop smiling" and "non-stop smiling" stay clean. |
| `audio/align_lyrics.py` | Optional local adapter for `align_words`: forced lyric alignment with WhisperX. Needs its own virtualenv (whisperx, faster-whisper). See the script's `--help`. |
| `audio/generate_song-notes.md` | Vendor how-to notes for `generate_song` and `split_stems` (example: Suno). Menu labels change; never give click-by-click steps that have not been checked against the owner's live screen. |
| `vendor/` | Setup notes: capability list, adapter pattern, pricing guidance, and `vendors.example.yaml`. Copy the example to `vendors.yaml` in the owner's chosen save location (not this repository) and keep a memory note of that path. |
| `qa/validate.py` | The one shared input check every script uses (standard library only). **Numbers** go through `in_range` (finite, never a boolean, inside sane bounds); **times** are 0 to 3600 s with end after start and spans inside the media; **flags** must be real true/false; word onsets are de-duplicated and a word longer than 8 s is refused; references and face tracks must cover what they are compared with and media must hold samples. **Text** (shot files, prompt and lock files, docs, lyrics) is read as strict UTF-8, then normalized: NFKC, every format character, combining mark and invisible filler removed, no-break spaces and dash look-alikes mapped, and NOT RUN on control characters or on a word that mixes Latin with Greek, Cyrillic, IPA or Latin Extended-B letters. **JSON** (gate input, face tracks, manifests, tolerances, shots) goes through one strict loader: strict UTF-8, no duplicate keys, no NaN or Infinity, and the top-level type checked. **Arguments**: unknown, repeated and extra arguments are refused (no abbreviations), and a usage error is NOT RUN. **Files**: a script never overwrites an input, a folder, or a file it did not write. **Tolerances**: one range table checks `qa/tolerances.json` and a `--tol` file with the same ranges as the command-line overrides. Input the checks cover gives NOT RUN, exit 3. **Media**: `is_video` accepts a file only when ffprobe finds a video stream with at least 2 frames, not a cover picture, and a duration above 0; `hair_lock.py`, `zoom_trend.py`, `cuts.py`, `face_track.py` and `run_regression.py` all use it, so a PNG, an MP3 or a WAV is NOT RUN. Not run on its own (`validate.py normalize FILE` prints the normalized text; `normalize-fold` also drops accents; `match-fold` prints the lines the flat-emotion check matches: every line, then each wrapped paragraph joined). |
| `qa/probe_invalid.py [--seed N --n N --python PATH --face-clip F]` | Self-check for the exit contract: builds valid inputs (exit 0 or 1), then feeds every gate and script about 1,400 invalid ones (negative, NaN, infinity, absurd, reversed, out-of-range and wrong-type values, duplicate JSON keys, silent, zero-sample or too-short audio, short face tracks, words or shots outside the media, bad tolerance files, manifest paths that leave the manifest's folder, repeated options, look-alike and hidden characters, wrong encodings, extra arguments, loosened hub rules, link loops, unreadable folders, broken manifests, outputs that would overwrite an input), asserting NOT RUN with exit 3 (or the correct FAIL), plus in-process checks of the validator, and it confirms no input file changed. Exit 0 means every case behaved. Pass `--python` with an interpreter that has mediapipe to cover `hair_lock.py` and `face_track.py`, and `--face-clip` for real base runs. Needs ffmpeg and numpy. |
| `run_regression.py` | Runs the gates against a regression manifest you supply (your own rejected shots and accepted controls). This repo does not ship a regression set. Every file a clip names is a path relative to the manifest's folder: it must exist, stay inside that folder (no `..`, no absolute path, no link out) and `video` must pass `ffprobe` as a real video (a video stream with at least 2 frames and a duration above 0, not a still image, not cover art on an audio file), or the run is NOT RUN. A clip key that `run_regression.py` does not use (for example `gain_vocal_db`, `profile`, `luma`; the balance key here is `vocal_gain_db`) is NOT RUN, never silently ignored. Every `shots` span must lie inside the clip's video, and when the sung flags are worked out from `vocals`, inside the vocal track too, or the run is NOT RUN. `vocals` and `inst` may not be the same file. A `face_json` you name is only read; without one the face track is built in a temporary folder and deleted, so no input file is ever overwritten. A `--tol` file must pass the same ranges as `qa/tolerances.json`. |

## What the two keyword checks are, and what is binding

`qa/lint_wording.py` (the posting-wording lint) and `scripts/flat-emotion-check.sh` are keyword aids: they catch the listed phrases and their common forms, not every rewording, and a sentence nobody listed can pass them. Every round of probing finds another paraphrase, so treat a clean result as "none of the known phrases found", never as proof.

The binding posting rule is structural, not a keyword: the bot never posts or publishes, and the owner's own tap on an approval card is the only way anything goes public, so a missed keyword cannot post anything. The same holds for the engagement rule: the reviewer's "alive, warm and engaged, or flat?" look before anything goes to the owner is the real gate; the script is a first filter.

## Exit codes

Exit codes used by the Python QA scripts: **0** PASS, SKIP (a readable video clip with too few usable faces), or N/A (a valid input the gate cannot judge); **1** FAIL; **3** NOT RUN (a missing package, model, or input, any invalid value, or a usage error such as an unknown, repeated or abbreviated option). The one other code is **2** from `audio/align_lyrics.py`, when fewer words were timed than `--min-coverage` (its output is still written and marked needs_model). A NOT RUN is never a PASS. `python3 qa/probe_invalid.py` checks this contract. Numeric overrides have fixed ranges, and a value outside one is NOT RUN: `floor_db` -90 to -10, `bpm` 30 to 300, `under` and `over` 0.5 to 24 LU, `gain_vocal_db` -24 to 24, `luma` and `warm` 1 to 255, cut-pace `budget` 1 to 120 cuts per minute, `--drift-max` 1.0 to 2.0, every time 0 to 3600 s.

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
