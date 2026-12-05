"""hair_feat.py: hair identity features from one frame (BGR) + MediaPipe landmarks. Local and free.
Normalises scale so the face is 200 px wide, then measures in a band around the face (sides + top, chin up):
  curl   = mean |LoG(sigma=1.2)| on dark hair pixels / mean brightness of those pixels  (tight ringlets -> high)
  streak_frac  = highlight pixels / hair-band pixels
  streak_w     = width of the largest highlight blob / face width   (narrow ringlet ~0.1-0.3; face-framing panel larger)
  streak_side  = 'L' or 'R' (image side of the face centre the largest highlight blob sits on), or None
"""

import sys as _sys_help
if __name__ == "__main__" and any(a in ("-h", "--help") for a in _sys_help.argv[1:]):
    print(__doc__ or "")
    print("Library helper used by hair_lock.py; no standalone clip arguments.")
    _sys_help.exit(0)

def _not_run_missing(e):
    import json as _j, sys as _s
    print(_j.dumps({"verdict": "NOT RUN", "reason": "missing Python package: " + str(getattr(e, "name", e)) + ". Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)"})); _s.exit(3)
try:
    import os
    import numpy as np
    import cv2
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
except ImportError as _e:
    _not_run_missing(_e)

MODEL = os.environ.get('FACE_LANDMARKER_TASK', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'face_landmarker.task'))
MODEL_URL = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'

def _highlight_hsv():
    import json as _json
    here = os.path.dirname(os.path.abspath(__file__))
    h = _json.load(open(os.path.join(here, "tolerances.json"))).get("hair_lock", {}).get("highlight_hsv", {})
    import sys as _s
    _s.path.insert(0, here)
    import validate as V_
    vals = [V_.num(h.get(k, d), "highlight_hsv " + k) for k, d in (("h_min", 8), ("h_max", 32), ("s_min", 50), ("v_min", 100))]
    if not (0 <= vals[0] <= vals[1] <= 179 and 0 <= vals[2] <= 255 and 0 <= vals[3] <= 255):
        raise V_.InvalidInput("highlight_hsv out of range (hue 0-179 with h_min <= h_max; s and v 0-255)")
    return tuple(int(v) for v in vals)

_lm = None
def landmarker():
    global _lm
    if _lm is None:
        _lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=mpt.BaseOptions(model_asset_path=MODEL), num_faces=1,
            min_face_detection_confidence=0.3, min_face_presence_confidence=0.3))
    return _lm
def face_box(img_bgr):
    H, W = img_bgr.shape[:2]
    r = landmarker().detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img_bgr[..., ::-1])))
    if not r.face_landmarks: return None
    P = np.array([[p.x * W, p.y * H] for p in r.face_landmarks[0]])
    return P
def features(img_bgr, P=None, band=0.55):
    if P is None: P = face_box(img_bgr)
    if P is None: return None
    x0, y0 = P.min(0); x1, y1 = P.max(0); fw = x1 - x0
    if fw < 30: return None
    s = 200.0 / fw
    img = cv2.resize(img_bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    x0, y0, x1, y1 = [v * s for v in (x0, y0, x1, y1)]; fw, fh = x1 - x0, y1 - y0
    H, W = img.shape[:2]
    band_m = np.zeros((H, W), bool)
    band_m[int(max(0, y0 - band * fh)):int(min(H, y1)), int(max(0, x0 - band * fw)):int(min(W, x1 + band * fw))] = True
    hull = cv2.convexHull((P * s).astype(np.int32))
    face_m = np.zeros((H, W), np.uint8); cv2.fillConvexPoly(face_m, hull, 1)
    face_m = cv2.dilate(face_m, np.ones((9, 9), np.uint8)).astype(bool)
    band_m &= ~face_m
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)
    dark = (hsv[..., 2] < 95) & band_m
    h_min, h_max, s_min, v_min = _highlight_hsv()
    highlight = (hsv[..., 0] >= h_min) & (hsv[..., 0] <= h_max) & (hsv[..., 1] > s_min) & (hsv[..., 2] > v_min) & band_m
    hair = dark | highlight
    if hair.sum() < 500: return None
    log = np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1.2), cv2.CV_32F))
    curl = float(log[dark].mean() / max(g[dark].mean(), 1.0)) if dark.sum() > 300 else None
    n, lab, st, _ = cv2.connectedComponentsWithStats(highlight.astype(np.uint8), 8)
    side = None; sw = 0.0
    if n > 1:
        k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if st[k, cv2.CC_STAT_AREA] > 0.004 * fw * fh:
            cx = st[k, cv2.CC_STAT_LEFT] + st[k, cv2.CC_STAT_WIDTH] / 2
            side = 'L' if cx < (x0 + x1) / 2 else 'R'; sw = float(st[k, cv2.CC_STAT_WIDTH] / fw)
    return dict(curl=None if curl is None else round(curl, 4), streak_frac=round(float(highlight.sum() / hair.sum()), 4),
                streak_w=round(sw, 3), streak_side=side, face_w_px=round(fw / s, 1))

if __name__ == "__main__":
    import sys
    print("NOT RUN: hair_feat.py is a library used by hair_lock.py; pass --help or call it from hair_lock.py")
    sys.exit(3)
