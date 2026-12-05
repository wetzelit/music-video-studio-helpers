#!/usr/bin/env python3
"""hair_lock.py: free, local hair-lock check for MOVING footage (OpenCV + MediaPipe face landmarks; no vendor, no credits).

What it catches: the hair stops matching itself inside one moving shot (for example the head turns and tight ringlets
loosen into soft waves, or a colour streak changes into a face-framing panel). The
lock sheet rule this enforces: "fails on ... hair that becomes a different texture mid-shot".

Method: sample N frames between start+0.2 s and end-0.2 s (cut transitions excluded). On each, find the face, scale it
to 200 px wide, take a band around the face (sides and top, chin up, face masked out) and measure curl texture =
mean |Laplacian of Gaussian, sigma 1.2| on dark hair pixels / their mean brightness. Tight ringlets score high,
loose waves low. drift = max/min of the per-frame curl values.
  FAIL  drift >= --drift-max (default 1.35, a starting value tuned on a small labelled set; re-tune on your own clips)
  PASS  drift <  --drift-max
  SKIP  fewer than --min-frames frames with a face at least 120 px wide (judge on stills instead)
Also reported (information only, not a verdict): optical-flow "follow" = hair-band flow / face flow. It was tried as
the primary signal and did not separate a known-bad take from good takes, so it does not gate.
Limit: it measures a band around the head (sides and top), not a braid or ponytail below the chin, and shadows or dark
objects behind the head can move the reading. A FAIL on footage where the hair looks the same by eye is a
human-override case: log it as "script FAIL, human override", never as a PASS.
Needs MediaPipe's face_landmarker.task (see README.md); without it the check is NOT RUN (exit 3).
Usage: hair_lock.py clip.mp4 [--start s --end s] [--drift-max 1.35] [--json out.json]
  --drift-max must be 1.0 to 2.0 (README: the ceiling sits below the weakest documented FAIL); a repeated option is NOT RUN.
Exit: 0 PASS/SKIP, 1 FAIL, 3 NOT RUN (model file missing, invalid input or a usage error)."""

import sys as _sys_help
if __name__ == "__main__" and any(a in ("-h", "--help") for a in _sys_help.argv[1:]):
    print(__doc__ or "")
    _sys_help.exit(0)

def _not_run_missing(e):
    import json as _j, sys as _s
    print(_j.dumps({"verdict": "NOT RUN", "reason": "missing Python package: " + str(getattr(e, "name", e)) + ". Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)"})); _s.exit(3)
try:
    import sys, os, json, argparse
    import numpy as np
    import cv2
except ImportError as _e:
    _not_run_missing(_e)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hair_feat import features
import validate as V_

def run(path, start=None, end=None, n=9, drift_max=1.35, min_frames=5, min_face_px=120):
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 24; dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    a = (start or 0) + 0.2; b = (end if end is not None else dur) - 0.2
    samples = []
    for t in np.linspace(a, b, n) if b > a else []:
        cap.set(cv2.CAP_PROP_POS_MSEC, float(t) * 1000); ok, img = cap.read()
        f = features(img) if ok else None
        samples.append(dict(t=round(float(t), 3), **(f or {})))
    good = [s for s in samples if s.get('curl') and s.get('face_w_px', 0) >= min_face_px]
    res = dict(clip=path, start=start, end=end, params=dict(n=n, drift_max=drift_max, min_frames=min_frames, min_face_px=min_face_px), samples=samples)
    if len(good) < min_frames:
        res.update(verdict='SKIP', reason=f'only {len(good)} frames with a usable face; run the stills Hair-lock check by eye')
        return res
    c = [s['curl'] for s in good]
    drift = max(c) / min(c)
    res.update(curl_median=round(float(np.median(c)), 4), drift=round(drift, 3),
               verdict='FAIL' if drift >= drift_max else 'PASS',
               reason=(f'hair texture changes mid-shot (curl {min(c):.3f}..{max(c):.3f}, drift {drift:.2f} >= {drift_max})' if drift >= drift_max
                       else f'hair texture steady (drift {drift:.2f} < {drift_max})'))
    return res

if __name__ == '__main__':
    try:
        ap = V_.strict_parser(); ap.add_argument('clip'); ap.add_argument('--json'); ap.add_argument('--start', type=float); ap.add_argument('--end', type=float)
        ap.add_argument('--drift-max', type=float, default=1.35)
        a = V_.parse_strict(ap)
        from hair_feat import MODEL, MODEL_URL
        if not os.path.exists(MODEL):
            print(json.dumps(dict(verdict='NOT RUN', reason=f'face_landmarker.task not found at {MODEL}; download it from {MODEL_URL} or set FACE_LANDMARKER_TASK')))
            sys.exit(3)
        if os.path.isfile(a.clip):
            V_.is_video(a.clip, 'clip')
        import cv2 as _cv
        _c = _cv.VideoCapture(a.clip)
        _n = _c.get(_cv.CAP_PROP_FRAME_COUNT) if _c.isOpened() else 0
        _fps = _c.get(_cv.CAP_PROP_FPS) or 24
        if not os.path.isfile(a.clip) or _n <= 0:
            print(json.dumps(dict(verdict='NOT RUN', reason=f'cannot read video {a.clip}'))); sys.exit(3)
        _dur = _n / _fps
        V_.in_range(a.drift_max, V_.DRIFT_MAX_RANGE[0], V_.DRIFT_MAX_RANGE[1], '--drift-max')
        if a.json: V_.safe_output(a.json, [a.clip], ('verdict', 'clip'))
        _s, _e = V_.span(a.start, a.end, _dur, 'span', min_len=5 / _fps, open_ended=True)
        if a.end is None and (_dur - _s) * _fps < 5:
            raise V_.InvalidInput(f'span {_s}-{_dur:.2f} s is shorter than 5 frames')
        r = run(a.clip, a.start, a.end, drift_max=a.drift_max)
        if a.json: json.dump(r, open(a.json, 'w'), indent=1)
        print(json.dumps({k: v for k, v in r.items() if k != 'samples'}))
        if r.get('verdict') == 'NOT RUN':
            sys.exit(3)
        sys.exit(1 if r['verdict'] == 'FAIL' else 0)
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps(dict(verdict='NOT RUN', reason=f'{type(e).__name__}: {e}'))); sys.exit(3)
