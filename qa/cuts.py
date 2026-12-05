"""cuts.py: shot boundaries for a finished cut with a static HUD/overlay (ffmpeg scdet undercounts those).
Measures frame-to-frame change only inside the picture area (inset), so HUD bars and corner text do not mask cuts.
Usage: cuts.py clip.mp4 [--json out.json]  -> {"fps":..,"duration":..,"cuts":[t...],"shots":[[a,b]...]}"""
def _not_run_missing(e):
    import json as _j, sys as _s
    print(_j.dumps({"verdict": "NOT RUN", "reason": "missing Python package: " + str(getattr(e, "name", e)) + ". Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)"})); _s.exit(3)
try:
    import sys, json, subprocess, argparse, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import validate as V_
    import numpy as np
    import cv2
except ImportError as _e:
    _not_run_missing(_e)

def cut_list(path, W=160, H=90):
    o = json.loads(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=r_frame_rate:format=duration','-of','json',path],capture_output=True,text=True).stdout)
    if not o.get('streams'):
        print(json.dumps({"verdict": "NOT RUN", "reason": "ffprobe reported no video streams for %s" % path})); sys.exit(3)
    n, d = o['streams'][0]['r_frame_rate'].split('/'); fps = float(n)/float(d); dur = float(o['format']['duration'])
    b = subprocess.run(['ffmpeg','-v','error','-i',path,'-vf',f'scale={W}:{H}','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
    F = np.frombuffer(b, np.uint8).reshape(-1, H, W, 3)
    if not (np.isfinite(fps) and fps > 0 and np.isfinite(dur) and dur > 0) or len(F) < 2:
        print(json.dumps({"verdict": "NOT RUN", "reason": "%s has no measurable video (fps %s, duration %s, %d frames)" % (path, fps, dur, len(F))})); sys.exit(3)
    c = F[:, int(H*0.13):int(H*0.85), int(W*0.12):int(W*0.88)]
    g = c.astype(np.float32).mean(3)
    d1 = np.abs(np.diff(g, axis=0)).mean((1, 2))
    hs = []
    for x in c:
        h = cv2.calcHist([x], [0, 1, 2], None, [8, 8, 8], [0, 256]*3); hs.append(cv2.normalize(h, h).flatten())
    hd = np.array([cv2.compareHist(hs[i], hs[i+1], cv2.HISTCMP_BHATTACHARYYA) for i in range(len(hs)-1)])
    med = np.array([np.median(d1[max(0, i-12):i+12]) for i in range(len(d1))])
    cand = np.where((d1 > np.maximum(6, 4*med)) | (hd > 0.35))[0]
    cuts = []
    for i in cand:
        t = (i+1)/fps
        if cuts and t - cuts[-1] <= 2.5/fps: continue   # merge 1-2 frame flashes into one cut
        cuts.append(round(t, 3))
    cuts = [t for t in cuts if 0.15 < t < len(F)/fps - 0.15]
    # A fade to or from black is not a cut: it flags every few frames while the picture steadily darkens or brightens.
    # Drop a run of 3 or more hits within 1.5 s whose frame brightness moves one way by more than 40% of its peak.
    lum = g.mean((1, 2)); drop = set(); i = 0
    while i < len(cuts):
        j = i
        while j + 1 < len(cuts) and cuts[j + 1] - cuts[j] <= 0.5: j += 1
        if j - i + 1 >= 3 and cuts[j] - cuts[i] <= 1.5:
            cl = [float(lum[min(int(round(cuts[k] * fps)), len(lum) - 1)]) for k in range(i, j + 1)]
            steps = np.diff(cl)
            if (np.all(steps <= 1) or np.all(steps >= -1)) and abs(cl[-1] - cl[0]) > 0.4 * max(cl): drop.update(range(i, j + 1))
        i = j + 1
    cuts = [t for k, t in enumerate(cuts) if k not in drop]
    edges = [0.0] + cuts + [round(len(F)/fps, 3)]
    return dict(path=path, fps=fps, duration=round(len(F)/fps, 3), cuts=cuts, shots=[[edges[i], edges[i+1]] for i in range(len(edges)-1)])
if __name__ == '__main__':
    try:
        ap = V_.strict_parser(); ap.add_argument('clip'); ap.add_argument('--json'); a = V_.parse_strict(ap)
        if a.json: V_.safe_output(a.json, [a.clip], ('cuts', 'shots'))
        if os.path.isfile(a.clip):
            V_.is_video(a.clip, 'clip')
        try:
            r = cut_list(a.clip)
        except (FileNotFoundError, subprocess.CalledProcessError, KeyError, TypeError, ValueError, json.JSONDecodeError, IndexError, OSError) as e:
            print(json.dumps({"verdict": "NOT RUN", "reason": str(e)})); sys.exit(3)
        if a.json: json.dump(r, open(a.json, 'w'), indent=1)
        print(json.dumps(dict(cuts=len(r['cuts']), duration=r['duration'])))
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": "%s: %s" % (type(e).__name__, e)})); sys.exit(3)
