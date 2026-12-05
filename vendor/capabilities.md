# Video bot capability interface

Skills call **capabilities**; the owner's
`vendors.yaml` decides which vendor, model and call method fill each one. Swap a vendor by
editing `vendors.yaml` only. No skill text changes.

## Call contract (every capability)

```
call <capability>(inputs) -> outputs
  1. resolve   : look up vendors.yaml -> profile.capabilities.<capability>
                 no entry or `vendor: none`  -> REFUSE (say which capability is unset; offer setup)
                 vendor on profile `never` list -> REFUSE
  2. estimate  : cost = units x unit_cost (from vendors.yaml); add to the job's running total
                 total > a spend cap or any paid unit without a yes on the total shown (hub § Spend) -> STOP,
                 hand over copy-ready prompts instead
  3. pre-checks: run the capability's required checks that apply before the call
  4. call      : method = mcp | browser | manual | local (see vendors.example.yaml)
  5. post-checks + log: file, vendor, model, units, cost, check results, take name
```

Common fields used below:
- **cost_estimate**: `{unit, units, unit_cost, currency_or_credits, total, source, checked_on}`.
  `unit` is one of: `image`, `second`, `minute`, `clip`, `character`, `song`, `track`, `job`, `free`.
  `source` and `checked_on` are required; prices change, so a price older than 30 days is
  re-checked from the vendor's live pricing page or tool schema (the live-source rule: never quote a remembered price) before the yes request.
- **asset ref**: a local path on the bot's own machine, or a vendor-hosted URL/id returned by an upload step.

## Gates that never depend on the vendor

These run around the capability calls whatever vendor fills them. A vendor swap can't turn them off.

| Gate | Where it runs | Skill that runs it |
|---|---|---|
| G1 Test clip first: a short test video approved by the owner before any full run | before the first batch of `image_to_video` / `text_to_video` / `lip_sync` | video-bot hub H1 |
| G2 Spend yes on the total shown; every spend cap defaults to 0 | step 2 of every paid call | video-bot hub § Spend, video-lock-sheet `spend_cap` |
| G3 Warm, expressive faces; flat/neutral wording fails | every prompt that shows a face | video-bot hub H3 |
| G4 Figure realism sheet, every row PASS, on any visual with people | after `generate_still`, after clip QA | video-lock-sheet § Figure realism gate (hub H4) |
| G5 Lip sync quality + mouth-to-vocal (no lips moving on silence, repeat words not lip-synced) | after `lip_sync`, on the master | audio-check Part B |
| G6 Cut-pace and picture edit | after `edit_assemble` (excerpt + master) | video-edit-check |
| G7 No text over faces (face boxes from `measure_video`) | after `render_text_overlay` | text-overlay-styles, video-edit-check (hub H2) |
| G8 Light/colour continuity | after `measure_video` | video-edit-check § Light and colour continuity (tolerances untested) |
| G9 Vocal-to-music balance and pause check | after `measure_audio` | audio-check |
| G10 Never posts or uploads without the owner's explicit yes on that exact post | end of every job | video-bot hub H5 |
| G11 Allowed/never vendor list (per model, not per platform) | step 1 of every call | the owner's `allowed_vendors` / `never` lists (hub H6) |

---

## Capabilities

### 1. generate_still
- **Inputs:** `prompt` (shot + character + world + style lines), `ratio`, `size`, `reference_images[]` (optional, owner's own), `seed` (optional), `count` (default 1)
- **Outputs:** `image[]` (asset refs), `model_used`, `task_id`
- **Required checks:** G3 before; G4 and the face identity check against the lock sheet after; G11
- **cost_estimate:** unit `image`

### 2. image_to_video
- **Inputs:** `start_frame` (asset ref), `prompt` (action + one camera move), `duration_s`, `ratio`, `resolution`, `audio` (off by default for music videos; the song is the soundtrack)
- **Outputs:** `clip` (mp4 asset ref), `duration_s`, `model_used`, `task_id`
- **Required checks:** G1, G2, G3 before; after: action/camera match the shot plan, face identity holds in motion, hair/eye lock, mouth closed on non-singing shots (G5)
- **cost_estimate:** unit `second`

### 3. text_to_video
- **Inputs:** `prompt`, `duration_s`, `ratio`, `resolution`
- **Outputs:** `clip`, `model_used`, `task_id`
- **Required checks:** same as image_to_video. Not allowed for face or identity-locked shots (no first frame to lock). Use it only for non-face plates or B-roll
- **cost_estimate:** unit `second`

### 4. lip_sync
- **Inputs:** `face` (still or clip asset ref), `vocal` (**isolated vocal stem** for the sung window, never the full mix), `window` (start/end s in the song), `duration_s`
- **Outputs:** `clip`, `sync_offset_ms` (measured after), `model_used`
- **Required checks:** pilot on one window before any batch (G1); G5 after every clip and on the master; G3; G4
- **cost_estimate:** unit `second` (or `clip` if the vendor bills per clip)

### 5. frame_control (keyframe / last-frame)
- **Inputs:** `start_frame`, `end_frame` (optional), `mid_keyframes[]` (optional `{t_s, image}`), plus the image_to_video inputs
- **Outputs:** `clip`, `pinned_frames_honoured` (bool, checked after)
- **Required checks:** if the resolved model can't pin frames, fall back to first-frame-only (the next shot starts from this shot's last frame); faces out of reveal shots or re-run the face gate; counted in G2
- **cost_estimate:** unit `second`
- **Note:** resolve per model. Check `supports.end_frame` in vendors.yaml

### 6. upscale
- **Inputs:** `asset` (image or clip), `target` (`2x`, `1080p`, `4k`), `mode` (`precise` default)
- **Outputs:** `asset` (new version; original never overwritten)
- **Required checks:** face identity re-check after (upscalers can invent detail); G2
- **cost_estimate:** unit `image` or `minute`

### 7. generate_song
- **Inputs:** `lyrics` (QA'd package from the lyric-scansion skill), `style_line` (owner's exact text), `exclude`, `title`, `vocal` (from profile), `take_name`
- **Outputs:** `take` (wav), `take_name`, `duration_s`
- **Required checks:** audio-check Part 0 before (the owner presses Create in their own song account by default; the bot presses it only if the vendor entry says `method: mcp` and the owner explicitly opted in); audio-check § Song master check after
- **cost_estimate:** unit `song` (or plan credits per generation)

### 8. split_stems
- **Inputs:** `take` (wav), `stems[]` (e.g. `lead vocal, drums, bass, other`)
- **Outputs:** `stem_files{}`
- **Required checks:** the vocal stem is clean enough for lip_sync and align_words (owner ear-check logged)
- **cost_estimate:** unit `track` or `free`

### 9. voice_tts (optional)
- **Inputs:** `script`, `voice`, `speed`, `language`
- **Outputs:** `audio` (wav/mp3), `duration_s`
- **Required checks:** never on music-video shots (the song is the voice); script approved by owner; G11
- **cost_estimate:** unit `character`

### 10. align_words (forced alignment)
- **Inputs:** `vocal` (stem preferred), `lyrics` (exact text)
- **Outputs:** `words.json` (`[{word, start_s, end_s, confidence}]`), `silent_spans[]`
- **Required checks:** low-confidence words listed for the owner; feeds G5 (silent spans) and shot timing
- **cost_estimate:** unit `free` when local

### 11. edit_assemble (local)
- **Inputs:** `edit_list` (shots, in/out points, beat grid), `soundtrack`, `finish` (optional look), `excerpt_window` (20–40 s first)
- **Outputs:** `excerpt.mp4` first, then `master.mp4` (1080p24 default), `edit_notes`
- **Required checks:** excerpt reviewed before the full cut (G1); G6; loudness; no flashing over 3 per second
- **cost_estimate:** unit `free` (local ffmpeg or Remotion)

### 12. render_text_overlay (local)
- **Inputs:** `video`, `text_events[]` (`{text, start_s, end_s, style}`), `face_boxes` (from measure_video)
- **Outputs:** `video` (new version)
- **Required checks:** G7 (no text over any face box, ever); panel cap; text timed from words.json
- **cost_estimate:** unit `free`

### 13. measure_audio (local)
- **Inputs:** `audio` or `video`, `checks[]` (`loudness`, `silence`, `vocal_vs_music`, `stutter`)
- **Outputs:** `report.json` (LUFS, true peak, silent spans, vocal-minus-music LU per section, flagged timestamps)
- **Required checks:** none (it is the check). Thresholds come from the lock sheet, marked "untested" until calibrated on real footage
- **cost_estimate:** unit `free`

### 14. measure_video (local)
- **Inputs:** `video` or `shots[]`, `checks[]` (`luma`, `warm_cool`, `cut_pace`, `black`, `flash`, `face_boxes`, `frames_every_s`)
- **Outputs:** `report.json` (per-shot YAVG, VAVG−UAVG, cut times, face boxes, contact-sheet path)
- **Required checks:** none (it is the check)
- **cost_estimate:** unit `free`

## Units and estimate example

```
job estimate (test clip, 20 s):
  generate_still  x 6  @ unit_cost image     = 6 x c_img
  image_to_video  x 4 x 5 s @ unit_cost second = 20 x c_sec
  lip_sync        x 1 x 5 s                    = 5 x c_ls
  align_words, edit_assemble, measure_*        = 0 (local)
  total -> show it as an estimate and ask the owner for a yes on it; the yes covers the shown estimate: the billed amount may be lower, and is never higher without a new yes (G2)
```
