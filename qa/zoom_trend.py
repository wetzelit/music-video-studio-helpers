#!/usr/bin/env python3
"""zoom_trend.py: check that one picture shot is ONE continuous camera move, with no reset, bob, loop or hidden cut.

Local and free (OpenCV + NumPy). Scene-cut detectors only see a hard cut; this also catches a push-in that restarts
wider, a move that reverses, and footage that repeats. It measures the camera, not the subject.

Usage: python3 zoom_trend.py clip.mp4 [--start S] [--end E] [--expect push-in|pull-out|any] [--json out.json]
       python3 zoom_trend.py --self-test
Exit 0 = pass, 1 = fail, 3 = not run (missing package or unreadable clip).

Per consecutive frame pair it fits a similarity transform (tracked corners, RANSAC) and reads the scale step r = ln(scale).
Four checks, each with a reason in the output:
  tracking   a pair whose tracked points are mostly lost (inlier share < 0.30) is a hidden hard cut or a morph.
  spike      |r - median r| above 0.01 on any pair (about 27% a second) is a jump: a reset, or a cut the scene detector missed.
  reversal   3 or more pairs zooming in (r > 0.0004) AND 3 or more zooming out (r < -0.0004) in one shot means the move
             bobs or reverses. With --expect push-in the median must be positive; pull-out, negative.
  loop       the mean frame-to-frame PSNR must fall (or hold) as the frame gap grows; a rise of more than 1.5 dB at a larger
             gap means the shot repeats itself.
The thresholds were set on a labelled continuous push-in (per-frame r 0.0006 to 0.0012, PSNR by gap falling from 44 to 22 dB).
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V_
try:
    import numpy as np
    import cv2
except ImportError as e:
    print(json.dumps({"verdict": "NOT RUN", "reason": "missing Python package: %s. Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)" % getattr(e, "name", e)}))
    sys.exit(3)

SPIKE = 0.01; REV_TOL = 0.0004; REV_MIN_FRAMES = 3; MIN_INLIER = 0.30; LOOP_RISE_DB = 1.5

def load(path, start=0.0, end=None, width=480):
    c = cv2.VideoCapture(path)
    if not c.isOpened():
        return None, 0
    fps = c.get(cv2.CAP_PROP_FPS) or 24.0
    out = []; i = 0
    while True:
        ok, f = c.read()
        if not ok:
            break
        t = i / fps; i += 1
        if t < start - 1e-6:
            continue
        if end is not None and t >= end - 1e-6:
            break
        h = int(round(f.shape[0] * width / f.shape[1]))
        out.append(cv2.cvtColor(cv2.resize(f, (width, h)), cv2.COLOR_BGR2GRAY))
    return out, fps

def pair_scale(a, b):
    p0 = cv2.goodFeaturesToTrack(a, 500, 0.01, 6)
    if p0 is None or len(p0) < 12:
        return None, 0.0
    p1, st, _ = cv2.calcOpticalFlowPyrLK(a, b, p0, None, winSize=(21, 21), maxLevel=3)
    ok = st.ravel() == 1
    if ok.sum() < 8:
        return None, 0.0
    M, inl = cv2.estimateAffinePartial2D(p0[ok], p1[ok], method=cv2.RANSAC, ransacReprojThreshold=1.5)
    if M is None:
        return None, 0.0
    share = float(inl.sum()) / float(len(p0))
    return float(np.log(np.hypot(M[0, 0], M[1, 0]))), share

def psnr(a, b):
    m = float(((a.astype(np.float32) - b.astype(np.float32)) ** 2).mean())
    return 99.0 if m < 1e-9 else 10 * np.log10(255.0 ** 2 / m)

def analyze(frames, expect="any"):
    """frames: list of equal-size gray images. Returns dict(verdict, reasons, ...)."""
    n = len(frames)
    if n < 12:
        return dict(verdict="N/A", reasons=["fewer than 12 frames: too short to judge a move"], frames=n)
    r = []; lost = []
    for i in range(n - 1):
        v, share = pair_scale(frames[i], frames[i + 1])
        if v is None or share < MIN_INLIER:
            lost.append(i + 1); r.append(np.nan)
        else:
            r.append(v)
    r = np.array(r); good = r[~np.isnan(r)]
    reasons = []
    if lost:
        reasons.append("tracking lost at frame(s) %s (points not followed: a hidden cut or a morph)" % lost[:6])
    med = float(np.median(good)) if len(good) else 0.0
    spikes = [i + 1 for i in range(len(r)) if not np.isnan(r[i]) and abs(r[i] - med) > SPIKE]
    if spikes:
        reasons.append("scale jump at frame(s) %s (a reset or a hidden cut; step %.3f against a median of %.4f)" % (spikes[:6], float(r[spikes[0] - 1]), med))
    up = [i + 1 for i in range(len(r)) if not np.isnan(r[i]) and r[i] > REV_TOL]
    down = [i + 1 for i in range(len(r)) if not np.isnan(r[i]) and r[i] < -REV_TOL]
    if len(up) >= REV_MIN_FRAMES and len(down) >= REV_MIN_FRAMES:
        reasons.append("the move runs both ways (%d frames in, %d frames out; first reversal near frame %d): a bob or a restart" % (len(up), len(down), min(up[0], down[0])))
    if expect == "push-in" and med <= 0:
        reasons.append("expected a push-in but the median zoom step is %.4f" % med)
    if expect == "pull-out" and med >= 0:
        reasons.append("expected a pull-out but the median zoom step is %.4f" % med)
    gaps = [g for g in (1, 2, 4, 6, 8, 12, 16, 20, 24, 30, 36, 48) if g <= n // 2]
    curve = []
    for g in gaps:
        curve.append(float(np.mean([psnr(frames[i], frames[i + g]) for i in range(0, n - g)])))
    loop_at = [(gaps[k], round(curve[k], 1)) for k in range(1, len(gaps)) if curve[k] - min(curve[:k]) > LOOP_RISE_DB]
    if loop_at:
        reasons.append("the picture comes back: PSNR rises with a larger frame gap at %s (a loop or repeated footage)" % loop_at[:3])
    return dict(verdict="FAIL" if reasons else "PASS", reasons=reasons or ["one continuous move: scale step %.4f a frame (median), %.3f over the shot, no jump, no reversal, no repeat" % (med, float(np.nansum(r)))],
                frames=n, median_step=round(med, 5), net_log_scale=round(float(np.nansum(r)), 4),
                min_step=round(float(np.nanmin(r)), 5) if len(good) else None, max_step=round(float(np.nanmax(r)), 5) if len(good) else None,
                psnr_by_gap={str(g): round(c, 1) for g, c in zip(gaps, curve)})

def _tex(h=360, w=640, seed=3):
    rng = np.random.RandomState(seed)
    base = rng.rand(h, w).astype(np.float32)
    img = cv2.GaussianBlur(base, (0, 0), 3) * 0.7 + cv2.GaussianBlur(base, (0, 0), 9) * 1.6
    img = (img - img.min()) / (img.max() - img.min())
    return (img * 255).astype(np.uint8)

def _zoom(img, s):
    h, w = img.shape
    M = np.array([[s, 0, (1 - s) * w / 2], [0, s, (1 - s) * h / 2]], np.float32)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

def self_test():
    img = _tex(); other = _tex(seed=11)
    push = lambda n, a=1.0, b=1.08: [_zoom(img, a + (b - a) * k / (n - 1)) for k in range(n)]
    cases = {
        "control: one steady push-in (96 frames, +8%)": (push(96), "PASS"),
        "control: static camera": ([img.copy() for _ in range(48)], "PASS"),
        "planted: push-in that restarts wider at the middle": (push(48, 1.0, 1.06) + push(48, 1.0, 1.06), "FAIL"),
        "planted: push-in then pull back (a bob)": (push(48, 1.0, 1.06) + push(48, 1.06, 1.0), "FAIL"),
        "planted: a 1 s move repeated four times (a loop)": (push(24, 1.0, 1.02) * 4, "FAIL"),
        "planted: hidden cut to a different frame, same size": (push(48, 1.0, 1.03) + [_zoom(other, 1.03 + 0.03 * k / 47) for k in range(48)], "FAIL"),
    }
    bad = 0
    for name, (fr, want) in cases.items():
        rng = np.random.RandomState(5)
        fr = [np.clip(f.astype(np.float32) + rng.randn(*f.shape) * 1.5, 0, 255).astype(np.uint8) for f in fr]
        got = analyze(fr)["verdict"]
        ok = got == want; bad += (not ok)
        print("%s: wanted %s, got %s%s" % (name, want, got, "" if ok else "   <-- WRONG"))
    print("self-test: %s" % ("PASS" if bad == 0 else "FAIL (%d wrong)" % bad))
    return 0 if bad == 0 else 1

def parse_args(argv):
    """strict: clip path first, then only --start S, --end E, --expect X, --json F (each once, each with a value). Anything else is NOT RUN."""
    if not argv or argv[0].startswith("-"):
        raise V_.InvalidInput("the first argument must be the clip path")
    opts = {"--start": 0.0, "--end": None, "--expect": "any", "--json": None}; seen = set(); i = 1
    while i < len(argv):
        k = argv[i]
        if k not in opts or k in seen or i + 1 >= len(argv):
            raise V_.InvalidInput("unexpected or repeated argument %r (use --start S --end E --expect push-in|pull-out|any --json FILE)" % k)
        v = argv[i + 1]; seen.add(k); i += 2
        opts[k] = float(v) if k in ("--start", "--end") else v
    return argv[0], opts["--start"], opts["--end"], opts["--expect"], opts["--json"]

def main(argv):
    if argv in (["-h"], ["--help"]):
        print(__doc__); return 0
    if argv == ["--self-test"]:
        return self_test()
    if not argv:
        print(__doc__); return 3
    path, start, end, expect, out = parse_args(argv)
    V_.is_choice(expect, ("push-in", "pull-out", "any"), "--expect")
    if out:
        V_.safe_output(out, [path], ("verdict", "path"))
    if os.path.isfile(path):
        V_.is_video(path, 'clip')
    cap = cv2.VideoCapture(path)
    dur = (cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 24.0)) if cap.isOpened() else None
    if dur:
        V_.span(start, end, dur, "--start/--end", min_len=3 / (cap.get(cv2.CAP_PROP_FPS) or 24.0), open_ended=True)
    else:
        V_.span(start, end, None, "--start/--end", open_ended=True)
    frames, fps = load(path, start, end)
    if not frames:
        print(json.dumps({"verdict": "NOT RUN", "reason": "cannot read %s" % path})); return 3
    res = analyze(frames, expect); res.update(path=path, start=start, end=end, fps=fps)
    if out:
        json.dump(res, open(out, "w"), indent=1)
    print("%s: %s" % (res["verdict"], "; ".join(res["reasons"])))
    return 0 if res["verdict"] in ("PASS", "N/A") else 1

if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": "%s: %s" % (type(e).__name__, e)})); sys.exit(3)
