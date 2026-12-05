"""gates.py: local, free video/audio gates (ffmpeg, numpy, OpenCV, MediaPipe).
Each gate returns dict(gate, verdict PASS|FAIL|N/A|EAR-CHECK (exit 3, never a pass)|NOT RUN, reason, evidence). Thresholds come from tolerances.json so a tune
is one file edit. Gate wording mirrors the Music Video Studio skill pack:
  audio-check: Mouth-to-vocal gate, Lip-sync quality gate, Vocal-to-music pause check, Vocal-to-music balance check
  video-edit-check: Cut-pace gate, Light and colour continuity pass
  video-lock-sheet: Hair-lock check (motion version: hair_lock.py)
All times inside a gate are clip-relative seconds unless named *_master.
Command line (exit 0 PASS or N/A, 1 FAIL, 3 NOT RUN or EAR-CHECK):
  python gates.py cut_pace '{"shots": [[0,4],[4,10],[10,14],[14,18]], "sung": [false,false,false,false], "profile": "default"}'
  python gates.py light_continuity '{"clip": "master.mp4", "shots": [[0,4],[4,10]], "scenes": [0,0]}'
  python gates.py balance_check '{"vocal_wav": "vocal.wav", "inst_wav": "inst.wav", "sections": [["verse",10,40]]}'
  python gates.py mouth_to_vocal '{"face_json": "face.json", "vocal_wav": "vocal.wav", "words": [], "floor_db": -45}'
  python gates.py lipsync_quality '{"face_json": "face.json", "words": [{"word": "time", "start": 1.2, "end": 1.5}]}'
  python gates.py pause_check '{"vocal_wav": "vocal.wav", "inst_wav": "inst.wav", "floor_db": -45, "bpm": 120, "sections": [[0, 30]], "ref_inst": "accepted_inst.wav", "ref_vocal": "accepted_vocal.wav"}'
  (pause_check sections are [start, end]; balance_check sections are [name, start, end]; words come from align_words)
  (the JSON keys are the function's argument names; give the JSON as @file.json to read it from a file; face_json is a path)
Gates that need face tracking read the JSON written by face_track.py, which needs face_landmarker.task (see README.md)."""
def _not_run_missing(e):
    import json as _j, sys as _s
    print(_j.dumps({"verdict": "NOT RUN", "reason": "missing Python package: " + str(getattr(e, "name", e)) + ". Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)"})); _s.exit(3)
try:
    import json, os, re, subprocess, sys
    import numpy as np
except ImportError as _e:
    _not_run_missing(_e)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import validate as V_
MAX_T = V_.MAX_T
load_json = V_.load_json      # the one strict loader: UTF-8, no duplicate keys, no NaN/Infinity, top-level type checked
try:
    TOL = V_.check_tolerances(load_json(os.path.join(HERE, 'tolerances.json')), 'tolerances.json')
except V_.InvalidInput as _e:
    print(json.dumps({"verdict": "NOT RUN", "reason": str(_e)})); sys.exit(3)

# ---------- audio helpers ----------
def load_audio(path, sr=16000, ss=None, t=None, af=None):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', str(ss)] if ss is not None else []) + (['-t', str(t)] if t is not None else []) + ['-i', path]
    if af: cmd += ['-af', af]
    cmd += ['-vn', '-f', 'f32le', '-ac', '1', '-ar', str(sr), '-']
    x = np.frombuffer(subprocess.run(cmd, capture_output=True, check=True).stdout, np.float32)
    V_.has_samples(len(x), path)
    return x

def env_db(x, sr=16000, hop=0.02):
    h = int(hop * sr); k = len(x) // h
    return 20 * np.log10(np.sqrt((x[:k * h].reshape(k, h) ** 2).mean(1)) + 1e-9)

def runs(mask):
    out = []; i = 0
    while i < len(mask):
        j = i
        while j < len(mask) and mask[j] == mask[i]: j += 1
        out.append((bool(mask[i]), i, j)); i = j
    return out

def vocal_activity(vocal_wav, floor_db, hop=0.02):
    """Voice-activity on the isolated vocal stem (isolated vocal stem only, never the full mix). floor_db is absolute dBFS on the
    150 Hz-4 kHz band (an alternative floor is the stem's 95th-percentile level minus 25 dB)."""
    e = env_db(load_audio(vocal_wav, af='highpass=f=150,lowpass=f=4000'))
    V_.has_samples(len(e), vocal_wav)
    act = e > floor_db
    for v, i, j in runs(act):          # close <80 ms holes, drop <60 ms blips
        if not v and j - i < 4: act[i:j] = True
    for v, i, j in runs(act):
        if v and j - i < 3: act[i:j] = False
    return e, act

# ---------- face helpers ----------
def mar_series(face_json):
    d = load_json(face_json)
    if 'fps' not in d or 'frames' not in d: raise V_.InvalidInput(f'{face_json}: needs fps and frames')
    fps = V_.in_range(d['fps'], 1, 1000, 'fps')
    if not isinstance(d['frames'], list) or not d['frames'] or not all(isinstance(f, dict) and isinstance(f.get('ok'), bool) for f in d['frames']):
        raise V_.InvalidInput(f'{face_json}: frames must be a non-empty list of face records with a true/false ok')
    mar = np.array([V_.in_range(f.get('mar'), 0, 10, 'mar') if f['ok'] else np.nan for f in d['frames']])
    if np.all(np.isnan(mar)): raise V_.InvalidInput(f'no usable face frames in {face_json}')
    return fps, mar

def mouth_cycles(m, open_thr, prominence):
    """count articulation peaks in a MAR series: local maxima above open_thr separated by a dip of at least
    `prominence` (a re-articulation, e.g. a fresh 'time' on each echo). Returns peaks-1 = fresh cycles after the first."""
    m = m[~np.isnan(m)]
    if len(m) < 3: return 0
    m = np.array([np.median(m[max(0, i - 1):i + 2]) for i in range(len(m))])   # 3-frame median
    peaks = []; lo = m[0]; hi = None
    for v in m:
        if hi is None:
            if v > open_thr and v - lo >= prominence: hi = v
            lo = min(lo, v)
        else:
            if v > hi: hi = v
            elif hi - v >= prominence:
                peaks.append(hi); hi = None; lo = v
    if hi is not None: peaks.append(hi)
    return max(0, len(peaks) - 1)

# ---------- gate: mouth-to-vocal (silent spans + repeated words) ----------
def mouth_to_vocal(face_json, vocal_wav, words, floor_db):
    T = TOL['mouth_to_vocal']
    V_.in_range(floor_db, -90, -10, 'floor_db'); V_.words(words)
    fps, mar = mar_series(face_json)
    e, act = vocal_activity(vocal_wav, floor_db)
    hop = 0.02
    V_.covers(len(mar) / fps, len(act) * hop, f'face_json {face_json} (face track vs vocal length)')
    for i, w_ in enumerate(words): V_.span(w_['start'], w_['end'], len(act) * hop, f'words[{i}]')
    wspans = [(w['start'], w['end']) for w in words]
    def has_word(a, b): return any(s < b and t > a for s, t in wspans)
    silent = [(i * hop, j * hop) for v, i, j in runs(act) if not v and (j - i) * hop >= T['silent_span_min_s'] and not has_word(i * hop + 0.05, j * hop - 0.05)]
    fails_written, fails_dense, log = [], [], []
    for a, b in silent:
        fa, fb = int(np.ceil(a * fps)), int(np.floor(b * fps))
        if fb <= fa: continue
        seg = mar[fa:fb]
        # as written: first, middle, last frame of the span
        pick = [fa + 1 if fb - fa > 2 else fa, (fa + fb) // 2, fb - 2 if fb - fa > 2 else fb - 1]
        w_open = [round(float(mar[k]), 3) for k in pick if k < len(mar) and not np.isnan(mar[k]) and mar[k] > T['open_mar']]
        # proposed: every frame; fail on >= N consecutive open frames
        ok = ~np.isnan(seg) & (seg > T['open_mar'])
        longest = max([j - i for v, i, j in runs(ok) if v] or [0])
        rec = dict(span=[round(a, 3), round(b, 3)], frames=int(fb - fa), open_at_3_frames=w_open, longest_open_run_frames=int(longest),
                   max_mar=None if np.all(np.isnan(seg)) else round(float(np.nanmax(seg)), 3))
        log.append(rec)
        if w_open: fails_written.append(rec)
        if longest >= T['open_run_min_frames']: fails_dense.append(rec)
    # repeated words / echoes: >= N voiced bursts inside a span with no new sheet word, while the mouth articulates
    reps = []
    word_gaps = []
    edges = sorted(wspans)
    clip_end = len(act) * hop
    pts = [0.0] + [x for s in edges for x in s] + [clip_end]
    cur = 0.0
    for s, t in edges:
        if s - cur >= T['repeat_span_min_s']: word_gaps.append((cur, s))
        cur = max(cur, t)
    if clip_end - cur >= T['repeat_span_min_s']: word_gaps.append((cur, clip_end))
    for a, b in word_gaps:
        i0, i1 = int(a / hop), int(b / hop)
        bursts = [(i, j) for v, i, j in runs(act[i0:i1]) if v and (j - i) * hop >= T['burst_min_s']]
        fa, fb = int(a * fps), int(b * fps)
        cyc = mouth_cycles(mar[fa:fb], T['cycle_open_mar'], T['cycle_prominence'])
        rec = dict(span=[round(a, 3), round(b, 3)], voiced_bursts=len(bursts), mouth_cycles=cyc)
        if len(bursts) >= T['repeat_min_bursts'] and cyc >= T['repeat_min_cycles']: reps.append(rec)
        log.append(dict(no_word_span=rec))
    verdict = 'FAIL' if (fails_dense or reps) else 'PASS'
    reason = []
    if fails_dense: reason.append(f"mouth open on {len(fails_dense)} silent span(s)")
    if reps: reason.append(f"fresh mouth cycles on {len(reps)} repeat/echo span(s)")
    return dict(gate='mouth_to_vocal', verdict=verdict, reason='; '.join(reason) or 'mouth closed on silence; no lip-synced repeats',
                as_written_3_frame_verdict='FAIL' if fails_written else 'PASS', silent_spans=len(silent), repeat_spans=reps, evidence=log)

# ---------- gate: lip-sync quality (word-onset spot check) ----------
def lipsync_quality(face_json, words):
    T = TOL['lipsync_quality']
    V_.words(words)
    fps, mar = mar_series(face_json)
    for i, w_ in enumerate(words): V_.span(w_['start'], w_['end'], len(mar) / fps, f'words[{i}] (vs the face track)')
    late = [w for w in words if w['start'] * fps >= len(mar) - 4]
    if late: raise V_.InvalidInput(f"face track ends at {len(mar) / fps:.2f} s, before the word '{late[0]['word']}' at {late[0]['start']} s")
    ons = V_.dedupe_onsets(words)
    if len(ons) < T['min_onsets']:
        return dict(gate='lipsync_quality', verdict='NOT RUN', reason=f'{len(ons)} word onsets in clip (< {T["min_onsets"]}); cannot spot-check')
    hits = []
    for w in ons:
        k = int(round(w['start'] * fps)); win = mar[k:k + T['onset_window_frames'] + 1]
        hits.append(bool(np.nanmax(win) > T['open_mar']) if not np.all(np.isnan(win)) else None)
    judged = [h for h in hits if h is not None]
    frac = sum(judged) / max(len(judged), 1)
    return dict(gate='lipsync_quality', verdict='PASS' if frac >= T['min_open_fraction'] else 'FAIL',
                reason=f'mouth opening at {sum(judged)}/{len(judged)} word onsets ({frac:.0%})', evidence=[(w['word'], round(w['start'], 2), h) for w, h in zip(ons, hits)])

# ---------- gate: vocal-to-music pause ----------
def xcorr_offset(a, b, sr, max_lag):
    n = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    c = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    L = int(max_lag * sr); c = np.concatenate([c[-L:], c[:L + 1]]); k = int(np.argmax(c)) - L
    return k / sr, float(c.max() / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

def pause_check(vocal_wav, inst_wav, floor_db, bpm, sections, ref_inst=None, ref_offset_s=0.0, ref_vocal=None):
    """sections: list of [start,end] clip-relative (a rest that touches a section edge is a planned instrumental break).
    ref_inst/ref_vocal: the accepted song take's stems (Part A pass), aligned so clip t=0 is ref t=ref_offset_s."""
    if isinstance(vocal_wav, str) and isinstance(inst_wav, str) and os.path.realpath(vocal_wav) == os.path.realpath(inst_wav):
        raise V_.InvalidInput('vocal_wav and inst_wav are the same file')
    T = TOL['pause']
    V_.in_range(floor_db, -90, -10, 'floor_db'); V_.in_range(bpm, 30, 300, 'bpm'); V_.in_range(ref_offset_s, -MAX_T, MAX_T, 'ref_offset_s')
    beat = 60.0 / bpm; min_gap = max(beat, T['min_gap_floor_s'])
    e, act = vocal_activity(vocal_wav, floor_db); hop = 0.02
    if not act.any(): raise V_.InvalidInput(f'no vocal above floor_db {floor_db} in {vocal_wav}')
    dur = len(act) * hop
    if not isinstance(sections, list) or not sections: raise V_.InvalidInput('sections must be a non-empty list of [start, end]')
    sections = V_.pairs(sections, 'sections', dur)
    gaps = [(i * hop, j * hop) for v, i, j in runs(act) if not v and (j - i) * hop > min_gap and i > 0 and j < len(act)]
    out = []; fails = []
    sr = 8000
    inst = load_audio(inst_wav, sr=sr)
    V_.not_silent(np.abs(inst).max() if len(inst) else 0, f'inst_wav {inst_wav}')
    V_.covers(len(inst) / sr, dur, f'inst_wav {inst_wav} (vs the vocal length)')
    refI = load_audio(ref_inst, sr=sr) if ref_inst else None
    if refI is not None:
        V_.not_silent(np.abs(refI).max() if len(refI) else 0, f'ref_inst {ref_inst}')
        V_.covers(len(refI) / sr, len(inst) / sr, f'ref_inst {ref_inst}')
    refV_act = vocal_activity(ref_vocal, floor_db)[1] if ref_vocal else None
    if refV_act is not None and not refV_act.any(): raise V_.InvalidInput(f'ref_vocal {ref_vocal} is silent')
    for a, b in gaps:
        at_edge = any(abs(a - s) < 0.5 * beat or abs(b - s) < 0.5 * beat or abs(a - t) < 0.5 * beat or abs(b - t) < 0.5 * beat or not (s <= a and b <= t) for s, t in sections)
        rec = dict(gap=[round(a, 3), round(b, 3)], dur=round(b - a, 3), beats=round((b - a) / beat, 2), section_edge=bool(at_edge))
        if refI is not None:
            W = T['align_window_s']
            pre = inst[int(max(0, a - W) * sr):int(a * sr)]; post = inst[int(b * sr):int((b + W) * sr)]
            def off(x, t0):
                r0 = int(max(0.0, t0 + ref_offset_s - 3.0) * sr); seg = refI[r0:r0 + len(x) + int(6.0 * sr)]
                if len(seg) <= len(x) or len(x) < sr: return None
                n = 1 << int(np.ceil(np.log2(len(seg) + len(x))))
                cc = np.fft.irfft(np.fft.rfft(seg, n) * np.conj(np.fft.rfft(x, n)), n)[:len(seg) - len(x) + 1]
                k = int(np.argmax(cc))
                return (r0 + k) / sr - (t0 + ref_offset_s)
            o1, o2 = off(pre, max(0, a - W)), off(post, b)
            if o1 is None or o2 is None:
                raise V_.InvalidInput(f'ref_inst does not cover the rest at {a:.2f}-{b:.2f} s; cannot compare')
            shift = o2 - o1
            rec.update(bed_shift_s=round(shift, 3))
            # length of the same rest in the accepted take
            if refV_act is not None:
                ra, rb = a + ref_offset_s + o1, b + ref_offset_s + o2
                i0, i1 = int(ra / hop), int(rb / hop)
                rec['ref_rest_s'] = round(float((~refV_act[max(0, i0 - 25):i1 + 25]).sum() * hop), 3) if i1 > i0 else None
            if abs(shift) > T['edit_shift_tol_s']:
                rec['flag'] = f'audio edit at this rest: {shift:+.2f} s of music {"inserted" if shift < 0 else "removed"} vs the accepted take'
                fails.append(rec)
        if 'flag' not in rec and not at_edge and (b - a) > T['ear_check_beats'] * beat:
            rec['ear_check'] = 'long rest inside a section: listen for the pause between vocal and music'
        out.append(rec)
    if refI is None:
        v = 'N/A' if not gaps else 'EAR-CHECK'
        return dict(gate='pause', verdict=v, reason='no accepted-take stems given; listed rests are ear-check spots only', evidence=out)
    return dict(gate='pause', verdict='FAIL' if fails else 'PASS',
                reason=('; '.join(r['flag'] for r in fails)) if fails else f'{len(gaps)} rest(s) > {min_gap:.2f} s, all present in the accepted take',
                evidence=out)

# ---------- gate: vocal-to-music balance ----------
def short_term(path):
    txt = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-af', 'ebur128=metadata=1,ametadata=print:key=lavfi.r128.S:file=-', '-f', 'null', '-'],
                         capture_output=True, text=True, check=True).stdout
    t, v, cur = [], [], None
    for line in txt.splitlines():
        m = re.search(r'pts_time:([\d.]+)', line)
        if m: cur = float(m.group(1))
        m = re.search(r'lavfi.r128.S=(-?[\d.]+|-inf|nan)', line)
        if m and cur is not None: t.append(cur); v.append(float(m.group(1)) if m.group(1) not in ('-inf', 'nan') else -120.0)
    if not t:
        raise TypeError('no ebur128 short-term data in %s' % path)
    return np.array(t), np.array(v)

def balance_check(vocal_wav, inst_wav, sections, gain_vocal_db=0.0, under=None, over=None):
    if isinstance(vocal_wav, str) and isinstance(inst_wav, str) and os.path.realpath(vocal_wav) == os.path.realpath(inst_wav):
        raise V_.InvalidInput('vocal_wav and inst_wav are the same file')
    T = TOL['balance']; under = T['buried_lu'] if under is None else under; over = T['pasted_lu'] if over is None else over
    V_.in_range(under, 0.5, 24, 'under'); V_.in_range(over, 0.5, 24, 'over'); V_.in_range(gain_vocal_db, -24, 24, 'gain_vocal_db')
    if not isinstance(sections, list) or not sections: raise V_.InvalidInput('sections must be a non-empty list of [name, start, end]')
    for sec in sections:
        if not isinstance(sec, (list, tuple)) or len(sec) != 3 or not isinstance(sec[0], str) or not sec[0]:
            raise V_.InvalidInput('each section must be [name, start, end]')
        V_.span(sec[1], sec[2], None, f'section {sec[0]}')
    ordered = sorted(sections, key=lambda s: s[1])
    for x, y in zip(ordered, ordered[1:]):
        if y[1] < x[2]: raise V_.InvalidInput(f'sections {x[0]} and {y[0]} overlap or repeat')
    tv, V = short_term(vocal_wav); ti, I = short_term(inst_wav)
    V_.covers(len(I), len(V), 'inst_wav (vs the vocal length)'); V_.covers(len(V), len(I), 'vocal_wav (vs the inst length)')
    n = min(len(V), len(I)); tv, V, I = tv[:n], V[:n] + gain_vocal_db, I[:n]
    out = []; fails = []
    for name, a, b in sections:
        s = (tv >= a) & (tv < b)
        if b > tv.max() + 0.5 or s.sum() < 5 or V[s].max() <= -70 or I[s].max() <= -70:
            raise V_.InvalidInput(f'section {name} {a}-{b} s is outside the audio or silent; fix the section list')
        top = np.percentile(V[s], 90); g = s & (V > top - T['gate_below_peak_lu'])
        d = float(np.mean(V[g] - I[g]))
        rec = dict(section=name, vocal_minus_inst_lu=round(d, 2))
        if d < -under: rec['flag'] = f'vocal buried ({d:.1f} LU < -{under})'
        if d > over: rec['flag'] = f'vocal pasted on top ({d:+.1f} LU > +{over})'
        if 'flag' in rec: fails.append(rec)
        out.append(rec)
    if not out:
        return dict(gate='balance', verdict='NOT RUN', reason='no measurable section', evidence=out)
    return dict(gate='balance', verdict='FAIL' if fails else 'PASS', reason='; '.join(f"{r['section']}: {r['flag']}" for r in fails) or 'vocal sits inside the window in every section', evidence=out)

# ---------- gate: cut pace ----------
def cut_pace(shots, sung, profile='default', budget=None, declared_hits=()):
    # Defaults: average shot 2.8-3.8 s (16-21 cuts/min), fast-profile floor 2.2 s. Budgets per profile live in tolerances.json.
    T = TOL['cut_pace']
    if budget is None: budget = tuple(T.get('budget_cpm', {}).get(profile, T.get('budget_cpm', {}).get('default', (16, 21)))) if isinstance(profile, str) else ()
    budget = tuple(budget) if isinstance(budget, (list, tuple)) else ()
    if not isinstance(profile, str) or profile not in T['floor_s']: raise V_.InvalidInput(f'unknown profile {profile!r}; use one of {list(T["floor_s"])}')
    floor = T['floor_s'][profile]
    shots = V_.pairs(shots, 'shots', tile=True, minimum=2)
    shots = [(a, b) for a, b in shots]
    V_.flag_list(sung, len(shots), 'sung')
    if len(shots) > 2000: raise V_.InvalidInput('more than 2000 shots is not a music-video shot list')
    if len(budget) != 2 or not V_.in_range(budget[0], 1, 120, 'budget') <= V_.in_range(budget[1], 1, 120, 'budget'): raise V_.InvalidInput('budget must be [low, high] cuts per minute')
    if not isinstance(declared_hits, (list, tuple)): raise V_.InvalidInput('declared_hits must be a list of shot indexes')
    for i in declared_hits: V_.whole(i, 0, len(shots) - 1, 'declared_hits item')
    L = [b - a for a, b in shots]; dur = shots[-1][1] - shots[0][0]
    asl = float(np.mean(L)); cpm = (len(shots) - 1) / dur * 60 if dur > 0 else 0
    fails = []
    if asl < floor: fails.append(f'average shot {asl:.2f} s < {floor} s floor ({profile})')
    if cpm > budget[1] * (1 + T['budget_over_frac']): fails.append(f'{cpm:.1f} cuts/min > {budget[1]} +{int(T["budget_over_frac"]*100)}%')
    pairs = [i for i in range(1, len(shots)) if sung[i] and sung[i - 1] and L[i] < T['short_sung_s'] and L[i - 1] < T['short_sung_s'] and not (i in declared_hits and i - 1 in declared_hits)]
    if pairs: fails.append(f'{len(pairs)} back-to-back sung shots both < {T["short_sung_s"]} s (first at {shots[pairs[0]][0]:.2f} s)')
    return dict(gate='cut_pace', verdict='FAIL' if fails else 'PASS', reason='; '.join(fails) or f'average shot {asl:.2f} s, {cpm:.1f} cuts/min',
                evidence=dict(shots=len(shots), avg_shot_s=round(asl, 3), cuts_per_min=round(cpm, 2), short_sung_pairs=len(pairs)))

# ---------- gate: light and colour continuity ----------
def shot_light(clip, shots):
    txt = subprocess.run(['ffmpeg', '-v', 'error', '-i', clip, '-vf', 'scale=480:-2,signalstats,metadata=print:file=-', '-an', '-f', 'null', '-'],
                         capture_output=True, text=True, check=True).stdout
    T, Y, U, V = [], [], [], []
    for blk in txt.split('frame:')[1:]:
        T.append(float(re.search(r'pts_time:([\d.]+)', blk).group(1)))
        Y.append(float(re.search(r'YAVG=([\d.]+)', blk).group(1))); U.append(float(re.search(r'UAVG=([\d.]+)', blk).group(1))); V.append(float(re.search(r'VAVG=([\d.]+)', blk).group(1)))
    if not T:
        raise TypeError('no frame light data in %s' % clip)
    T, Y, U, V = map(np.array, (T, Y, U, V))
    if shots[0][0] > 0.25 or shots[-1][1] < T.max() - 0.25:
        raise V_.InvalidInput(f'shots {shots[0][0]}-{shots[-1][1]} s must cover the whole {T.max():.2f} s clip (a partial list can stop before a jump)')
    res = []
    for a, b in shots:
        if a < 0 or b > T.max() + 0.25: raise V_.InvalidInput(f'shot {a}-{b} s is outside the {T.max():.2f} s clip')
        s = (T >= a + 0.05) & (T < b - 0.05)
        if s.sum() < 2: s = (T >= a) & (T < b)
        if s.sum() == 0: raise TypeError(f'shot {a}-{b} s has no frames in {clip}')
        res.append((float(Y[s].mean()), float((V[s] - U[s]).mean())))
    return res

def light_continuity(clip, shots, scenes, exempt=(), luma=None, warm=None):
    T = TOL['light']; luma = T['luma_jump'] if luma is None else luma; warm = T['warm_cool_jump'] if warm is None else warm
    shots = V_.pairs(shots, 'shots', tile=True, minimum=2)      # cuts are between neighbouring shots, so the shots tile
    if not isinstance(scenes, list) or len(scenes) != len(shots): raise V_.InvalidInput('need one scene label per shot')
    if not isinstance(exempt, (list, tuple)): raise V_.InvalidInput('exempt must be a list of cut indexes')
    for i in exempt: V_.whole(i, 1, len(shots) - 1, 'exempt item')
    for s_ in scenes: V_.whole(s_, 0, 10000, 'scene number')
    V_.in_range(luma, 1, 255, 'luma'); V_.in_range(warm, 1, 255, 'warm')
    m = shot_light(clip, shots); fails = []; ev = []
    for i in range(1, len(shots)):
        dy, dw = m[i][0] - m[i - 1][0], m[i][1] - m[i - 1][1]
        same = scenes[i] == scenes[i - 1]
        rec = dict(cut_at=round(shots[i][0], 3), same_scene=same, d_luma=round(dy, 1), d_warm=round(dw, 1))
        if same and i not in exempt and (abs(dy) > luma or abs(dw) > warm):
            rec['flag'] = f'jump luma {dy:+.1f} (tol {luma}) warm/cool {dw:+.1f} (tol {warm})'; fails.append(rec)
        ev.append(rec)
    return dict(gate='light', verdict='FAIL' if fails else 'PASS', reason='; '.join(f"cut {r['cut_at']} s: {r['flag']}" for r in fails) or 'no same-scene jump over tolerance', evidence=ev)

# ---------- command line ----------
GATES = dict(mouth_to_vocal=mouth_to_vocal, lipsync_quality=lipsync_quality, pause_check=pause_check, balance_check=balance_check,
             cut_pace=cut_pace, light_continuity=light_continuity)

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__); print('gates:', ', '.join(GATES)); sys.exit(0)
    if len(sys.argv) < 3 or sys.argv[1] not in GATES:
        print(__doc__); print('gates:', ', '.join(GATES)); sys.exit(3)
    raw = sys.argv[2]
    try:
        V_.no_extra_args(sys.argv[3:])
        kw = load_json(raw[1:]) if raw.startswith('@') else V_.loads_json(raw, 'the gate input')
        for k in ('shots', 'sections', 'declared_hits'):
            if k in kw: kw[k] = [tuple(x) if isinstance(x, list) else x for x in kw[k]]
        r = GATES[sys.argv[1]](**kw)
    except SystemExit:
        raise
    except (FileNotFoundError, subprocess.CalledProcessError, KeyError, TypeError, ValueError, IndexError, OSError) as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": str(e)})); sys.exit(3)
    except Exception as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": "%s: %s" % (type(e).__name__, e)})); sys.exit(3)
    if r.get('verdict') == 'NOT RUN':
        print(json.dumps({"verdict": "NOT RUN", "reason": r.get("reason")}, default=str)); sys.exit(3)
    print(json.dumps(r, indent=1, default=str))
    v = r.get('verdict'); sys.exit(0 if v in ('PASS', 'N/A') else 1 if v == 'FAIL' else 3)
