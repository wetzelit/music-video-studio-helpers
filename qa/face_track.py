#!/usr/bin/env python3
"""face_track.py: per-frame face landmarks for a clip (local, free: MediaPipe FaceLandmarker + OpenCV).
Writes JSON: fps, frames:[{t, ok, mar, mouth_w, face_box[x0,y0,x1,y1], yaw_proxy, pts?}]
mar = inner-lip gap (13-14) / mouth width (78-308). Used by mouth-to-vocal, lip-sync quality and hair-lock checks.
Usage: face_track.py clip.mp4 out.json [--width 960]"""

import sys as _sys_help
if __name__ == "__main__" and any(a in ("-h", "--help") for a in _sys_help.argv[1:]):
    print(__doc__ or "")
    _sys_help.exit(0)

def _not_run_missing(e):
    import json as _j, sys as _s
    print(_j.dumps({"verdict": "NOT RUN", "reason": "missing Python package: " + str(getattr(e, "name", e)) + ". Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)"})); _s.exit(3)
try:
    import sys, json, subprocess, argparse, os
    import numpy as np
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision
except ImportError as _e:
    _not_run_missing(_e)

MODEL = os.environ.get('FACE_LANDMARKER_TASK', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'models', 'face_landmarker.task'))
def probe(p):
    o=json.loads(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate','-of','json',p],capture_output=True,text=True).stdout)['streams'][0]
    n,d=o['r_frame_rate'].split('/'); return o['width'],o['height'],float(n)/float(d)
def track(path,width=960,keep_pts=False):
    w0,h0,fps=probe(path); W=width; H=int(round(h0*W/w0/2))*2
    opts=vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=MODEL),running_mode=vision.RunningMode.VIDEO,num_faces=1,
        min_face_detection_confidence=0.4,min_face_presence_confidence=0.4,min_tracking_confidence=0.4)
    lm=vision.FaceLandmarker.create_from_options(opts)
    pr=subprocess.Popen(['ffmpeg','-v','error','-i',path,'-vf',f'scale={W}:{H}','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
    out=[];i=0
    while True:
        b=pr.stdout.read(W*H*3)
        if len(b)<W*H*3: break
        img=np.frombuffer(b,np.uint8).reshape(H,W,3)
        r=lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,data=np.ascontiguousarray(img)),int(i*1000/fps))
        t=round(i/fps,4); rec={'t':t,'ok':False}
        if r.face_landmarks:
            P=np.array([[p.x*W,p.y*H] for p in r.face_landmarks[0]])
            mw=np.linalg.norm(P[78]-P[308]); gap=np.linalg.norm(P[13]-P[14])
            x0,y0=P.min(0); x1,y1=P.max(0)
            # yaw proxy: nose tip x relative to cheek midpoint, normalised by face width
            yaw=float((P[1,0]-(P[234,0]+P[454,0])/2)/max(P[454,0]-P[234,0],1e-3))
            rec.update(ok=True,mar=float(gap/max(mw,1e-3)),mouth_w=float(mw),face_box=[float(x0),float(y0),float(x1),float(y1)],yaw=yaw,
                       eye_mid=[float((P[33,0]+P[263,0])/2),float((P[33,1]+P[263,1])/2)],nose=[float(P[1,0]),float(P[1,1])])
            if keep_pts: rec['pts']=P[[10,152,234,454,1,33,263,13,14,78,308]].round(1).tolist()
        out.append(rec); i+=1
    return {'path':path,'fps':fps,'W':W,'H':H,'frames':out}
if __name__=='__main__':
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import validate as V_
        ap=V_.strict_parser(); ap.add_argument('clip'); ap.add_argument('out'); ap.add_argument('--width',type=int,default=960)
        a=V_.parse_strict(ap)
        V_.safe_output(a.out, [a.clip], ('fps','frames'))
        V_.in_range(a.width, 64, 4096, '--width')
        if os.path.isfile(a.clip):
            V_.is_video(a.clip, 'clip')
        if not os.path.exists(MODEL):
            print('NOT RUN: face_landmarker.task not found at '+MODEL+'; download https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task or set FACE_LANDMARKER_TASK'); sys.exit(3)
        d=track(a.clip,a.width); json.dump(d,open(a.out,'w'))
        ok=sum(f['ok'] for f in d['frames']); print(f"{a.clip}: {len(d['frames'])} frames, face on {ok}")
        if ok == 0:
            print('NOT RUN: no face found on any frame'); sys.exit(3)
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": "%s: %s" % (type(e).__name__, e)})); sys.exit(3)
