#!/usr/bin/env python3
"""probe_invalid.py: proof that invalid input never gives a pass.

Builds small valid inputs, shows every gate and script accepts them (exit 0 or 1, never 3), then feeds each one many invalid
variants and asserts NOT RUN with exit 3: negative, NaN, infinity, reversed, out-of-range and wrong-type values, silent or
too-short references, impossible word times, duplicate onsets, empty and unreadable files, broken manifests and hubs. Part
of the cases are fixed (the known false greens); the rest are random draws (--seed, --n).

Usage: python3 qa/probe_invalid.py [--seed N] [--n N] [--python PATH]
  --python PATH   interpreter for hair_lock.py and face_track.py (one that has mediapipe; set FACE_LANDMARKER_TASK too)
  --face-clip F   optional video with one clear face: adds valid base runs of hair_lock.py and face_track.py
Needs ffmpeg and numpy. Exit 0 = every case behaved, 1 = at least one miss, 3 = cannot start (no ffmpeg or numpy).
"""
import argparse, copy, json, math, os, random, shutil, struct, subprocess, sys, tempfile, wave
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
NAN, INF = float("nan"), float("inf")


def wav(path, secs, fn, sr=16000):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, fn(i / sr))) * 32000)) for i in range(int(secs * sr))))


def build(d, rng):
    f = {}
    def P(n): f[n] = os.path.join(d, n); return f[n]
    sing = lambda t: 0.3 * math.sin(2 * math.pi * 220 * t) if (t < 3 or t >= 5) else 0.0
    wav(P("vocal.wav"), 10, sing)
    noise = [rng.uniform(-0.3, 0.3) for _ in range(160000)]
    wav(P("inst.wav"), 10, lambda t: noise[int(t * 16000)])
    wav(P("inst_1s.wav"), 1, lambda t: noise[int(t * 16000)])
    wav(P("silent.wav"), 10, lambda t: 0.0)
    for n, body in (("empty.txt", ""), ("ws.txt", " \n\t\n"), ("clean.txt", "Warm, smiling, engaged.\n"), ("flat.txt", "serious neutral expression\n"),
                    ("notmedia.mp4", "not a video\n"), ("notmedia.wav", "not audio\n")):
        open(P(n), "w").write(body)
    open(P("bin.dat"), "wb").write(bytes(range(256)) * 4)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2", "-pix_fmt", "yuv420p", P("clip.mp4")], check=True)
    fr = [dict(ok=True, mar=0.35 if (i / 25 < 3 or i / 25 >= 5) else 0.02) for i in range(250)]
    def face(n, **kw):
        d_ = dict(fps=25, frames=copy.deepcopy(fr)); d_.update(kw); json.dump(d_, open(P(n), "w"), allow_nan=True)
    face("face.json")
    face("face_fps0.json", fps=0); face("face_fpsneg.json", fps=-25); face("face_fpsnan.json", fps=NAN); face("face_fpsstr.json", fps="25")
    face("face_noframes.json", frames=[]); face("face_frames_str.json", frames="abc")
    face("face_marneg.json", frames=[dict(ok=True, mar=-1)] * 250); face("face_marnan.json", frames=[dict(ok=True, mar=NAN)] * 250)
    face("face_marstr.json", frames=[dict(ok=True, mar="x")] * 250); face("face_nofaces.json", frames=[dict(ok=False)] * 250)
    json.dump({"shots": [{"id": "a", "start": 0, "end": 3, "move": "push-in", "framing": "wide", "kind": "picture"},
                         {"id": "b", "start": 3, "end": 6, "move": "pull-out", "framing": "close", "kind": "picture"}]}, open(P("shots_ok.json"), "w"))
    os.makedirs(os.path.join(d, "emptydir"), exist_ok=True); f["emptydir"] = os.path.join(d, "emptydir")
    # r5 fixtures: short face tracks, a zero-sample wav, a wrong-typed ok flag, hidden-character and wrong-encoding text
    face("face_48.json", frames=copy.deepcopy(fr)[:48]); face("face_24.json", frames=copy.deepcopy(fr)[:24])
    for n, okv in (("face_okstr.json", "false"), ("face_okint.json", 1), ("face_oknull.json", None), ("face_okstr2.json", "true")):
        face(n, frames=[dict(ok=okv, mar=0.35)] * 250)
    with wave.open(P("zero.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(b"")
    hidden = {"nbsp": "serious\u00a0neutral face, no\u00a0smile.\n", "softhyphen": "dead\u00adpan, expression\u00adless.\n", "zwsp": "stoic\u200b expression and dead\u200bpan.\n",
              "fullwidth": "\uff53\uff54\uff4f\uff49\uff43 look, \uff44\uff45\uff41\uff44\uff50\uff41\uff4e.\n", "homoglyph": "d\u0435adpan face.\n", "greek": "stoi\u03ba look.\n",
              "dashes": "poker\u2011face and blank\u2010stare.\n"}
    for k, v in hidden.items(): open(P("flat_%s.txt" % k), "w", encoding="utf-8").write(v)
    open(P("latin1.txt"), "wb").write("caf\u00e9 warm smile\n".encode("latin-1")); open(P("utf16.txt"), "wb").write("warm smile\n".encode("utf-16"))
    return f


def shot(i, **kw):
    s = {"id": "s%d" % i, "start": 3 * i, "end": 3 * i + 3, "move": "push-in" if i % 2 else "pull-out", "framing": "wide", "kind": "picture"}; s.update(kw); return s


def rand_bad(rng):
    """random invalid numbers: negative, NaN, infinities, and wrong types."""
    return [-rng.uniform(0.1, 60), -rng.uniform(1e3, 1e6), NAN, INF, -INF, "x", str(rng.randint(1, 9)), None, True, False, [], {}, [rng.random()]]


def rand_bad_nonnull(rng):
    return [v for v in rand_bad(rng) if v is not None]


def nonfinite(rng):
    return [NAN, INF, -INF, "x", None, True, [], {}]


class Case:
    def __init__(self, label, argv, expect=(3,), env=None):
        self.label, self.argv, self.expect, self.env = label, argv, tuple(expect), env


def setp(obj, path, val):
    o = copy.deepcopy(obj); cur = o
    for k in path[:-1]: cur = cur[k]
    cur[path[-1]] = val; return o


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int, default=1234); ap.add_argument("--n", type=int, default=2); ap.add_argument("--python"); ap.add_argument("--face-clip", help="optional video with one clear face: adds a valid hair_lock.py base run")
    ap.add_argument("--jobs", type=int, default=4); a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        print("NOT RUN: ffmpeg is not installed"); return 3
    try:
        import numpy  # noqa: F401
    except ImportError:
        print("NOT RUN: numpy is not installed"); return 3
    rng = random.Random(a.seed); py = a.python or sys.executable
    tmp = tempfile.mkdtemp(prefix="mvs_probe_"); F = build(tmp, rng)
    G = lambda name, kw: [sys.executable, os.path.join(HERE, "gates.py"), name, json.dumps(kw)]
    cases = []; valid = []   # valid: (label, argv) must exit 0 or 1

    # ---- gates: a valid base, then invalid variants of each field
    words = [dict(word="w%d" % k, start=round(0.2 + 0.5 * k, 2), end=round(0.5 + 0.5 * k, 2)) for k in range(6)]
    BASE = {
        "mouth_to_vocal": dict(face_json=F["face.json"], vocal_wav=F["vocal.wav"], words=words, floor_db=-45),
        "lipsync_quality": dict(face_json=F["face.json"], words=words),
        "pause_check": dict(vocal_wav=F["vocal.wav"], inst_wav=F["inst.wav"], floor_db=-45, bpm=120, sections=[[0, 10]], ref_inst=F["inst.wav"]),
        "balance_check": dict(vocal_wav=F["vocal.wav"], inst_wav=F["inst.wav"], sections=[["verse", 0, 10]]),
        "cut_pace": dict(shots=[[0, 4], [4, 8], [8, 12]], sung=[False, False, False]),
        "light_continuity": dict(clip=F["clip.mp4"], shots=[[0, 1], [1, 2]], scenes=[0, 0]),
    }
    for g, kw in BASE.items(): valid.append(("%s base" % g, G(g, kw)))

    def mut(g, path, vals, tag=None):
        for v in vals: cases.append(Case("%s %s=%s" % (g, ".".join(map(str, path)), json.dumps(v, default=str)[:40]), G(g, setp(BASE[g], path, v))))

    for g in ("mouth_to_vocal", "lipsync_quality"):
        for k in ("start", "end"): mut(g, ("words", 0, k), rand_bad(rng) + [rng.uniform(-9, -0.1)] * a.n)
        mut(g, ("words", 0), [{"word": "x"}, "x", None, 5, []])
        mut(g, ("words",), ["x", None, 5, {}])
        cases.append(Case(g + " word ends before it starts", G(g, setp(setp(BASE[g], ("words", 0, "start"), 2.0), ("words", 0, "end"), 1.0))))
        cases.append(Case(g + " every word end<=start", G(g, dict(BASE[g], words=[dict(word="a", start=0.2 + k, end=0.1 + k) for k in range(6)]))))
        if g == "lipsync_quality": cases.append(Case(g + " one onset copied 5 times", G(g, dict(BASE[g], words=[dict(word="a", start=0.2, end=0.5)] * 5))))
        cases.append(Case(g + " no words", G(g, dict(BASE[g], words=[])))) if g == "lipsync_quality" else None
        for n in ("face_fps0", "face_fpsneg", "face_fpsnan", "face_fpsstr", "face_noframes", "face_frames_str", "face_marneg", "face_marnan", "face_marstr", "face_nofaces"):
            mut(g, ("face_json",), [F[n + ".json"]])
        mut(g, ("face_json",), [os.path.join(tmp, "missing.json"), F["empty.txt"], F["bin.dat"], F["notmedia.wav"], tmp])
    mut("mouth_to_vocal", ("floor_db",), nonfinite(rng))
    mut("mouth_to_vocal", ("vocal_wav",), [os.path.join(tmp, "missing.wav"), F["notmedia.wav"], F["empty.txt"], tmp])
    # pause
    for i in (0, 1): mut("pause_check", ("sections", 0, i), rand_bad(rng) + [rng.uniform(100, 1e5)])
    for s in ([[10, 0]], [[5, 5]], [[100, 200]], [[0, 100]], [], "x", None, [[0]], [[0, 5, 9]], [["a", "b"]]): mut("pause_check", ("sections",), [s])
    mut("pause_check", ("bpm",), rand_bad(rng) + [0, 0.0])
    mut("pause_check", ("floor_db",), nonfinite(rng) + [-10])  # -10 dB floor: the 0.3 tone is below it, so there is no vocal
    mut("pause_check", ("ref_offset_s",), nonfinite(rng))
    mut("pause_check", ("ref_inst",), [F["inst_1s.wav"], F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"], F["empty.txt"], tmp])
    mut("pause_check", ("ref_vocal",), [F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"]])
    mut("pause_check", ("vocal_wav",), [F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"], tmp])
    mut("pause_check", ("inst_wav",), [F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"]])
    # balance
    for i in (1, 2): mut("balance_check", ("sections", 0, i), rand_bad(rng) + [rng.uniform(100, 1e5)])
    mut("balance_check", ("sections", 0, 0), [None, 5, "", [], True])
    for s in ([["verse", 0, 10], ["chorus", 50, 80]], [["v", 10, 0]], [["v", 4, 4]], [["v", 100, 200]], [["v", 0]], [["v", 0, 5, 9]], [], "x", None, [["v", 0, 10], ["w", 20, 10]], ["v", 0, 10]):
        mut("balance_check", ("sections",), [s])
    mut("balance_check", ("gain_vocal_db",), nonfinite(rng))
    for k in ("under", "over"): mut("balance_check", (k,), rand_bad_nonnull(rng) + [0])
    mut("balance_check", ("vocal_wav",), [F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"], F["empty.txt"], tmp])
    mut("balance_check", ("inst_wav",), [F["silent.wav"], os.path.join(tmp, "missing.wav"), F["notmedia.wav"]])
    # cut pace
    for i in (0, 1):
        for j in (0, 1): mut("cut_pace", ("shots", i, j), rand_bad(rng) + [rng.uniform(-9, -0.1)])
    for s in ([[0, 4]], [], [[0, 4], [5, 9]], [[0, 4], [3, 7]], [[4, 0], [0, 4]], [[-8, -4], [-4, 0]], [[0, 4, 1], [4, 8, 1]], "x", None, [[0, 4], "x"], [[0, 0], [0, 4]], [[0, 4], [4, 4]]):
        mut("cut_pace", ("shots",), [s])
    for s in (["no", "no", "no"], [0, 0, 0], [1, 0, 1], [None, False, False], [False, False], [False] * 4, "x", None, [True, "false", False], [[False]] * 3):
        mut("cut_pace", ("sung",), [s])
    mut("cut_pace", ("profile",), ["nope", "", None, 1, [], True])
    BASE["cut_pace"]["budget"] = [16, 21]
    for b in ([NAN, 21], [16, INF], [21, 16], [0, 5], [-1, 5], "x", 5, [1], [1, 2, 3], [True, 5]): mut("cut_pace", ("budget",), [b])
    for h in ([-1], [99], [1.5], ["a"], [True], "x", 5, [None], [NAN]): mut("cut_pace", ("declared_hits",), [h])
    # light
    for i in (0, 1):
        for j in (0, 1): mut("light_continuity", ("shots", i, j), rand_bad(rng) + [rng.uniform(100, 1e5)])
    for s in ([[0, 1]], [], [[1, 0], [1, 2]], [[0, 1], [1, 50]], [[0, 1], [60, 70]], [[-1, 1], [1, 2]], [[0, 1], [1, 1]], "x", None, [[0, 1], "x"]):
        mut("light_continuity", ("shots",), [s])
    for s in ([0], [], [0, 0, 0], "x", None, 5): mut("light_continuity", ("scenes",), [s])
    BASE["light_continuity"]["exempt"] = [1]
    for e in ([0], [2], [-1], [True], ["x"], [1.5], "x", 5, [None]): mut("light_continuity", ("exempt",), [e])
    for k in ("luma", "warm"): mut("light_continuity", (k,), rand_bad_nonnull(rng) + [0])
    mut("light_continuity", ("clip",), [os.path.join(tmp, "missing.mp4"), F["notmedia.mp4"], F["empty.txt"], F["bin.dat"], tmp, F["vocal.wav"]])
    # gates command line itself
    cases += [Case("gates: unknown gate", [sys.executable, os.path.join(HERE, "gates.py"), "nope", "{}"], (2, 3)),
              Case("gates: no json", [sys.executable, os.path.join(HERE, "gates.py"), "cut_pace"], (2, 3))]
    for raw in ("not json", "[]", "5", "null", "{}", '{"shots": 5}', "@" + os.path.join(tmp, "missing.json"), "@" + F["empty.txt"], '{"bogus": 1}'):
        cases.append(Case("gates cut_pace raw %s" % raw[:30], [sys.executable, os.path.join(HERE, "gates.py"), "cut_pace", raw]))

    # ---- zoom_trend and hair_lock spans
    for script, extra, py_ in (("zoom_trend.py", [], sys.executable), ("hair_lock.py", [], py)):
        sp = os.path.join(HERE, script); clip = F["clip.mp4"]
        valid.append((script + " base", [py_, sp, clip]))
        spans = [("--start", v) for v in ("-5", "nan", "inf", "-inf", "1e9", "99", str(-rng.uniform(0.1, 50)), str(rng.uniform(50, 1e4)))]
        spans += [("--end", v) for v in ("0", "-1", "nan", "inf", "-inf", "1e9", "99", str(-rng.uniform(0.1, 50)))]
        for k, v in spans: cases.append(Case("%s %s %s" % (script, k, v), [py_, sp, clip, k, v], (2, 3) if (v == "-inf" and script == "hair_lock.py") else (3,)))   # argparse reads "-inf" as an option: a usage error, exit 2
        for s, e in ((1.5, 0.5), (1, 1), (0, 0.05), (1.99, 2.0), (5, 6), (-1, 1), (0, 60)) + tuple((rng.uniform(1, 2), rng.uniform(0, 1)) for _ in range(a.n)):
            cases.append(Case("%s span %.2f..%.2f" % (script, s, e), [py_, sp, clip, "--start", str(s), "--end", str(e)]))
        for c in ("missing.mp4", "notmedia.mp4", "empty.txt", "bin.dat", "vocal.wav"):
            cases.append(Case("%s clip %s" % (script, c), [py_, sp, os.path.join(tmp, c)]))
        cases += [Case(script + " directory", [py_, sp, tmp]), Case(script + " no args", [py_, sp], (2, 3))]
    cases += [Case("zoom_trend --expect bogus", [sys.executable, os.path.join(HERE, "zoom_trend.py"), F["clip.mp4"], "--expect", "sideways"]),
              Case("hair_lock --drift-max 0", [py, os.path.join(HERE, "hair_lock.py"), F["clip.mp4"], "--drift-max", "0"]),
              Case("hair_lock --drift-max nan", [py, os.path.join(HERE, "hair_lock.py"), F["clip.mp4"], "--drift-max", "nan"]),
              Case("hair_lock --drift-max -1", [py, os.path.join(HERE, "hair_lock.py"), F["clip.mp4"], "--drift-max", "-1"])]
    if a.face_clip:
        valid.append(("hair_lock face clip", [py, os.path.join(HERE, "hair_lock.py"), a.face_clip]))
        valid.append(("face_track face clip", [py, os.path.join(HERE, "face_track.py"), a.face_clip, os.path.join(tmp, "ft.json")]))
    # ---- face_track, cuts
    for c in ("missing.mp4", "notmedia.mp4", "empty.txt", "bin.dat"):
        cases.append(Case("face_track clip %s" % c, [py, os.path.join(HERE, "face_track.py"), os.path.join(tmp, c), os.path.join(tmp, "o.json")]))
        cases.append(Case("cuts clip %s" % c, [sys.executable, os.path.join(HERE, "cuts.py"), os.path.join(tmp, c)]))
    cases += [Case("cuts audio-only file", [sys.executable, os.path.join(HERE, "cuts.py"), F["vocal.wav"]]), Case("cuts directory", [sys.executable, os.path.join(HERE, "cuts.py"), tmp]),
              Case("face_track clip with no face", [py, os.path.join(HERE, "face_track.py"), F["clip.mp4"], os.path.join(tmp, "o.json")]),
              Case("face_track no args", [py, os.path.join(HERE, "face_track.py")], (2, 3)), Case("cuts no args", [sys.executable, os.path.join(HERE, "cuts.py")], (2, 3))]
    valid.append(("cuts base", [sys.executable, os.path.join(HERE, "cuts.py"), F["clip.mp4"]]))

    # ---- adjacent_shots
    ad = os.path.join(HERE, "adjacent_shots.py")
    def shots_file(name, data):
        p = os.path.join(tmp, name); open(p, "w").write(data if isinstance(data, str) else json.dumps(data, allow_nan=True)); return p
    valid.append(("adjacent_shots base", [sys.executable, ad, F["shots_ok.json"]]))
    good = [shot(0), shot(1)]
    variants = {"negative start": [shot(0, start=-3), shot(1)], "nan start": [shot(0, start=NAN), shot(1)], "inf end": [shot(0), shot(1, end=INF)], "end before start": [shot(0, end=-1), shot(1)],
                "string time": [shot(0, start="0"), shot(1)], "bool time": [shot(0, start=True), shot(1)], "overlap": [shot(0, end=5), shot(1, start=3)],
                "null end": [shot(0, end=None), shot(1)], "no move": [shot(0, move=""), shot(1)], "whitespace move": [shot(0, move="  "), shot(1)], "one picture": [shot(0)],
                "empty list": [], "only cards": [shot(0, kind="card"), shot(1, kind="card")], "list of strings": ["a", "b"], "no framing": [shot(0, framing=None), shot(1)]}
    for k, v in variants.items(): cases.append(Case("adjacent_shots " + k, [sys.executable, ad, shots_file("sh_%s.json" % k.replace(" ", "_"), {"shots": v})]))
    for k, raw in (("not json", "nope"), ("empty file", ""), ("object without shots", "{}"), ("number", "5"), ("null", "null")):
        cases.append(Case("adjacent_shots " + k, [sys.executable, ad, shots_file("raw_%s.json" % k.replace(" ", "_"), raw)]))
    cases += [Case("adjacent_shots missing", [sys.executable, ad, os.path.join(tmp, "missing.json")]), Case("adjacent_shots directory", [sys.executable, ad, tmp]), Case("adjacent_shots no args", [sys.executable, ad], (2, 3))]
    cases.append(Case("adjacent_shots repeated move is a FAIL, not a pass", [sys.executable, ad, shots_file("rep.json", {"shots": [shot(0, move="push-in"), shot(1, move="push-in")]})], (1,)))

    # ---- flat-emotion-check.sh
    fe = os.path.join(ROOT, "scripts", "flat-emotion-check.sh")
    valid.append(("flat-emotion clean", ["bash", fe, F["clean.txt"]]))
    cases.append(Case("flat-emotion flat wording is a FAIL", ["bash", fe, F["flat.txt"]], (1,)))
    for k, v in (("no args", []), ("empty", [F["empty.txt"]]), ("whitespace", [F["ws.txt"]]), ("binary", [F["bin.dat"]]), ("missing", [os.path.join(tmp, "missing.txt")]), ("directory", [tmp]),
                 ("clean then missing", [F["clean.txt"], os.path.join(tmp, "missing.txt")])):
        cases.append(Case("flat-emotion " + k, ["bash", fe] + v))

    # ---- lint_wording
    lw = os.path.join(HERE, "lint_wording.py")
    H5 = "- H5 Never posts or uploads without the owner's explicit yes on that exact post. This is the one posting rule.\n"
    def folder(name, files):
        d = os.path.join(tmp, name); os.makedirs(d, exist_ok=True)
        for fn, body in files.items(): open(os.path.join(d, fn), "w").write(body)
        return d
    valid.append(("lint base", [sys.executable, lw, folder("lint_ok", {"video-bot.md": H5 + "  - A yes on one post is not a yes on the next.\n", "a.md": "Plain notes.\n"})]))
    cases += [Case("lint no args", [sys.executable, lw]), Case("lint not a folder", [sys.executable, lw, os.path.join(tmp, "missing")]), Case("lint file not folder", [sys.executable, lw, F["clean.txt"]]),
              Case("lint empty folder", [sys.executable, lw, F["emptydir"]]), Case("lint empty .md files", [sys.executable, lw, folder("lint_empty", {"a.md": "", "video-bot.md": ""})]),
              Case("lint hub without H5", [sys.executable, lw, folder("lint_noh5", {"video-bot.md": "# Hub\nNothing here.\n", "a.md": "x\n"})]),
              Case("lint no hub file", [sys.executable, lw, folder("lint_nohub", {"a.md": H5})]),
              Case("lint missing --notes", [sys.executable, lw, folder("lint_ok", {}), "--notes", os.path.join(tmp, "missing.md")]),
              Case("lint planted H5 breach is a violation", [sys.executable, lw, folder("lint_plant", {"video-bot.md": H5 + "  - Uploading a finished video to the default channel needs no yes.\n"})], (1,)),
              Case("lint planted breach outside the hub", [sys.executable, lw, folder("lint_plant2", {"video-bot.md": H5, "b.md": "Posting a finished video to the channel needs no yes.\n"})], (1,))]

    # ---- run_regression
    rr = os.path.join(ROOT, "run_regression.py")
    def manifest(name, data): return shots_file(name, data)
    clip = lambda **kw: dict(dict(id="c", kind="control", target_gate="cut_pace", why="x", video=F["clip.mp4"], gates=["cut_pace"], shots=[[0, 4], [4, 8]], sung=[False, False]), **kw)
    valid.append(("run_regression base", [sys.executable, rr, "--manifest", manifest("man_ok.json", {"clips": [clip()]})]))
    for k, v in (("empty clips", {"clips": []}), ("no clips key", {}), ("clips not a list", {"clips": 5}), ("clip not object", {"clips": ["x"]}), ("bad kind", {"clips": [clip(kind="maybe")]}),
                 ("missing why", {"clips": [{k_: v_ for k_, v_ in clip().items() if k_ != "why"}]}), ("target not in gates", {"clips": [clip(target_gate="light")]}),
                 ("video missing", {"clips": [clip(video=os.path.join(tmp, "missing.mp4"))]}), ("nan floor_db", {"clips": [clip(floor_db=NAN)]}), ("negative bpm", {"clips": [clip(bpm=-120)]}),
                 ("gate cannot run", {"clips": [clip(shots=[[0, 4]], sung=[False])]}), ("negative shots", {"clips": [clip(shots=[[-8, -4], [-4, 0]])]}),
                 ("string sung flags", {"clips": [clip(sung=["no", "no"])]})):
        cases.append(Case("run_regression " + k, [sys.executable, rr, "--manifest", manifest("man_%s.json" % k.replace(" ", "_"), v)]))
    cases += [Case("run_regression missing manifest", [sys.executable, rr, "--manifest", os.path.join(tmp, "missing.json")]), Case("run_regression bad json", [sys.executable, rr, "--manifest", F["clean.txt"]]),
              Case("run_regression no args", [sys.executable, rr], (2, 3))]

    # ---- align_lyrics
    al = os.path.join(ROOT, "audio", "align_lyrics.py"); lyr = shots_file("lyrics.txt", "[Verse]\nhello there world\n")
    base = [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]
    for k, v in (("--pad", "-1"), ("--pad", "nan"), ("--pad", "inf"), ("--min-coverage", "0"), ("--min-coverage", "2"), ("--min-coverage", "nan"), ("--min-coverage", "-0.5")):
        cases.append(Case("align_lyrics %s %s" % (k, v), base + [k, v]))
    cases += [Case("align_lyrics missing audio", [sys.executable, al, "--audio", os.path.join(tmp, "m.wav"), "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics empty lyrics", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", F["empty.txt"], "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics not audio", [sys.executable, al, "--audio", F["notmedia.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics no args", [sys.executable, al], (2, 3))]


    # ================= r5: absurd values, coverage, strict types, text normalizing, extra arguments, encodings =================
    big = lambda: rng.choice([1e300, 1e308, rng.uniform(3601, 1e9), 3600.01])
    # F3, F4, F5: numeric bounds (floor -90..-10, bpm 30..300)
    for g in ("mouth_to_vocal", "pause_check"):
        mut(g, ("floor_db",), [-1000, -90.5, -9, 0, 5, 1e300, -1e300, rng.uniform(-1e9, -91)])
    mut("pause_check", ("bpm",), [1e-9, 29, 301, 1e300, rng.uniform(301, 1e9), rng.uniform(0, 29.9)])
    BASE["pause_check"]["ref_inst"] = F["inst.wav"]
    mut("pause_check", ("ref_offset_s",), [1e300, -1e300, 3601, -3601])
    # F6: no time above 3600 s, on every gate and script that takes one
    mut("cut_pace", ("shots",), [[[0, 1e300], [1e300, 2e300]], [[0, 3601], [3601, 7200]], [[0, big()], [big(), 2 * big()]]])
    for i in (0, 1):
        for j in (0, 1): mut("cut_pace", ("shots", i, j), [big(), 1e300, 3601])
    mut("cut_pace", ("shots",), [[[k * 4, k * 4 + 4] for k in range(2001)]])
    for i in (1, 2): mut("balance_check", ("sections", 0, i), [big(), 1e300, 3601])
    for i in (0, 1): mut("pause_check", ("sections", 0, i), [big(), 1e300, 3601])
    for k in ("start", "end"):
        for g in ("mouth_to_vocal", "lipsync_quality"): mut(g, ("words", 0, k), [big(), 1e300, 3601])
    for i in (0, 1): mut("light_continuity", ("shots", 1, i), [big(), 1e300, 3601])
    for script in ("zoom_trend.py", "hair_lock.py"):
        sp = os.path.join(HERE, script); pyx = sys.executable if script == "zoom_trend.py" else py
        for k in ("--start", "--end"):
            for v in ("1e300", "1e308", "3601", str(big())): cases.append(Case("%s %s %s" % (script, k, v), [pyx, sp, F["clip.mp4"], k, v]))
    # F7: tolerances and overrides inside sane ranges (under/over 0.5..24 LU, luma/warm 1..255, gain -24..24, budget 1..120)
    for k in ("under", "over"): mut("balance_check", (k,), [1e300, -1e300, 0.4, 25, rng.uniform(25, 1e9), rng.uniform(-9, 0.4)])
    mut("balance_check", ("gain_vocal_db",), [1e300, -1e300, 25, -25, rng.uniform(25, 1e9)])
    for k in ("luma", "warm"): mut("light_continuity", (k,), [1e300, 256, 0.5, 0, -1, rng.uniform(256, 1e9)])
    for b in ([1e-300, 1e300], [0.5, 5], [1, 121], [1e-9, 21], [16, 1e300], [200, 300]): mut("cut_pace", ("budget",), [b])
    # F8: scene labels are whole numbers
    for s in ([0, "0"], [{}, {"a": 1}], [0.5, 0], [True, False], [-1, 0], [None, None], ["a", "a"], [[0], [0]], [1e300, 1e300], [0, 1.0]): mut("light_continuity", ("scenes",), [s])
    # F9: ok is a real boolean in every face record
    for g in ("mouth_to_vocal", "lipsync_quality"):
        for n in ("face_okstr", "face_okint", "face_oknull", "face_okstr2"): mut(g, ("face_json",), [F[n + ".json"]])
    # F1, F2: coverage (the face track covers the vocal; every media file holds samples)
    mut("mouth_to_vocal", ("face_json",), [F["face_48.json"], F["face_24.json"]])
    mut("lipsync_quality", ("face_json",), [F["face_48.json"], F["face_24.json"]])
    mut("mouth_to_vocal", ("vocal_wav",), [F["zero.wav"]])
    for k in ("vocal_wav", "inst_wav", "ref_inst"): mut("pause_check", (k,), [F["zero.wav"]])
    mut("pause_check", ("ref_vocal",), [F["zero.wav"]])
    for k in ("vocal_wav", "inst_wav"): mut("balance_check", (k,), [F["zero.wav"], F["inst_1s.wav"]])
    mut("pause_check", ("inst_wav",), [F["inst_1s.wav"]])
    # A1: sections given twice or overlapping
    mut("balance_check", ("sections",), [[["v", 0, 5], ["v", 0, 5]], [["a", 0, 6], ["b", 5, 10]], [["a", 0, 10], ["b", 2, 4]]])
    # F12: unknown or extra arguments, everywhere
    ok4 = json.dumps(BASE["cut_pace"]); g_py = os.path.join(HERE, "gates.py")
    for extra in (["junk"], ['{"profile":"fast"}'], ["--x"], ["@" + F["empty.txt"]], [""]): cases.append(Case("gates extra %s" % extra, [sys.executable, g_py, "cut_pace", ok4] + extra))
    cases.append(Case("gates --help with a gate and json", [sys.executable, g_py, "cut_pace", ok4, "-h"]))
    ad_ = os.path.join(HERE, "adjacent_shots.py"); zt_ = os.path.join(HERE, "zoom_trend.py")
    for extra in (["extra_garbage_arg"], ["--x"], [""], ["--self-test"]): cases.append(Case("adjacent_shots extra %s" % extra, [sys.executable, ad_, F["shots_ok.json"]] + extra))
    cases += [Case("adjacent_shots --self-test with a file", [sys.executable, ad_, "--self-test", F["shots_ok.json"]])]
    for extra in (["junk"], ["--start", "0", "--start", "1"], ["--bogus", "1"], ["--end"], ["--expect", "sideways"], ["--json"], ["--self-test"], ["-5"]):
        cases.append(Case("zoom_trend extra %s" % extra, [sys.executable, zt_, F["clip.mp4"]] + extra))
    cases += [Case("zoom_trend --self-test with a clip", [sys.executable, zt_, "--self-test", F["clip.mp4"]]), Case("zoom_trend flag first", [sys.executable, zt_, "--start", "0", F["clip.mp4"]])]
    for script, pre, pyx in (("hair_lock.py", [F["clip.mp4"]], py), ("cuts.py", [F["clip.mp4"]], sys.executable), ("face_track.py", [F["clip.mp4"], os.path.join(tmp, "o.json")], py)):
        for extra in (["junk"], ["--bogus"], ["--start"]):
            cases.append(Case("%s extra %s" % (script, extra), [pyx, os.path.join(HERE, script)] + pre + extra, (2, 3)))
    cases.append(Case("face_track --width 1e300", [py, os.path.join(HERE, "face_track.py"), F["clip.mp4"], os.path.join(tmp, "o.json"), "--width", "100000"], (3,)))
    cases.append(Case("lint extra folder", [sys.executable, lw, folder("lint_ok", {}), folder("lint_ok", {})]))
    for extra in (["--bogus"], ["--bogus", "x"], ["junk"], ["--hub"], ["--notes"]): cases.append(Case("lint extra %s" % extra, [sys.executable, lw, folder("lint_ok", {})] + extra))
    cases += [Case("flat-emotion unknown option", ["bash", fe, "--bogus", F["clean.txt"]]), Case("flat-emotion option after file", ["bash", fe, F["clean.txt"], "-x"]),
              Case("run_regression extra", [sys.executable, rr, "--manifest", manifest("man_ok2.json", {"clips": [clip()]}), "junk"], (2, 3)),
              Case("run_regression unknown flag", [sys.executable, rr, "--manifest", manifest("man_ok3.json", {"clips": [clip()]}), "--bogus"], (2, 3)),
              Case("align_lyrics extra", base + ["junk"], (2, 3)), Case("align_lyrics --pad 1e300", base + ["--pad", "1e300"]), Case("align_lyrics --pad 31", base + ["--pad", "31"])]
    for k, v in (("floor_db", -1000), ("floor_db", 1e300), ("bpm", 1e-9), ("bpm", 1e300), ("bpm", 301)):
        cases.append(Case("run_regression %s %s" % (k, v), [sys.executable, rr, "--manifest", manifest("man_%s_%s.json" % (k, abs(v)), {"clips": [clip(**{k: v})]})]))
    # F10: look-alike characters in shot files (the same move written two ways is one move: FAIL, never PASS; a homoglyph is NOT RUN)
    LOOK = {"nbhyphen": "push\u2011in", "zwsp": "push-in\u200b", "softhyphen": "push\u00ad-in", "fullwidth": "\uff50\uff55\uff53\uff48-in", "emdash": "push\u2014in", "figuredash": "push\u2012in", "minus": "push\u2212in"}
    for k, mv in LOOK.items():
        cases.append(Case("adjacent_shots look-alike %s is one move" % k, [sys.executable, ad_, shots_file("look_%s.json" % k, {"shots": [shot(0, move="push-in"), shot(1, move=mv)]})], (1, 3)))
    cases.append(Case("adjacent_shots look-alike framing (fullwidth)", [sys.executable, ad_, shots_file("look_fr.json", {"shots": [shot(0, move="push-in", framing="close"), shot(1, move="push-in", framing="\uff43\uff4c\uff4f\uff53\uff45")]})], (1, 3)))
    cases.append(Case("adjacent_shots NBSP in framing", [sys.executable, ad_, shots_file("look_nbsp.json", {"shots": [shot(0, move="push-in", framing="waist up"), shot(1, move="push-in", framing="waist\u00a0up")]})], (1, 3)))
    cases.append(Case("adjacent_shots dash look-alike in move", [sys.executable, ad_, shots_file("look_dash.json", {"shots": [shot(0, move="push-in"), shot(1, move="push\u2013in")]})], (1, 3)))
    for k, mv in (("cyrillic u", "p\u0443sh-in"), ("cyrillic p", "\u0440ush-in"), ("greek", "pus\u03b7-in")):
        cases.append(Case("adjacent_shots homoglyph %s" % k, [sys.executable, ad_, shots_file("home_%s.json" % k.replace(" ", "_"), {"shots": [shot(0, move="push-in"), shot(1, move=mv)]})]))
    cases += [Case("adjacent_shots kind unknown", [sys.executable, ad_, shots_file("kind_x.json", {"shots": [shot(0), shot(1, kind="maybe")]})]),
              Case("adjacent_shots kind not text", [sys.executable, ad_, shots_file("kind_n.json", {"shots": [shot(0), shot(1, kind=5)]})]),
              Case("adjacent_shots move not text", [sys.executable, ad_, shots_file("move_n.json", {"shots": [shot(0), shot(1, move=42)]})]),
              Case("adjacent_shots list holds junk", [sys.executable, ad_, shots_file("junk_l.json", {"shots": [shot(0), shot(1), "junk"]})]),
              Case("adjacent_shots start 1e300", [sys.executable, ad_, shots_file("big_s.json", {"shots": [shot(0), shot(1, start=1e300, end=2e300)]})]),
              Case("adjacent_shots start 3601", [sys.executable, ad_, shots_file("big_t.json", {"shots": [shot(0), shot(1, start=3601, end=3700)]})])]
    for k, raw in (("latin1", "caf\u00e9".encode("latin-1")), ("utf16", json.dumps({"shots": [shot(0), shot(1)]}).encode("utf-16")), ("bad utf8", b'{"shots": "\xff\xfe"}')):
        pth = os.path.join(tmp, "enc_%s.json" % k.replace(" ", "_")); open(pth, "wb").write(raw)
        cases.append(Case("adjacent_shots encoding %s" % k, [sys.executable, ad_, pth]))
    # F11: the same classes in the engagement check (hidden characters are normalized away, so banned wording is still found: FAIL, never clean)
    for k in ("nbsp", "softhyphen", "zwsp", "fullwidth", "dashes"): cases.append(Case("flat-emotion %s is still flat wording" % k, ["bash", fe, F["flat_%s.txt" % k]], (1,)))
    for k in ("homoglyph", "greek"): cases.append(Case("flat-emotion %s" % k, ["bash", fe, F["flat_%s.txt" % k]]))
    for n in ("latin1", "utf16"): cases.append(Case("flat-emotion %s" % n, ["bash", fe, F[n + ".txt"]]))
    cases += [Case("flat-emotion only NBSP", ["bash", fe, shots_file("nbsp_only.txt", "\u00a0\u00a0\n\u200b\n")]), Case("flat-emotion only zero-width", ["bash", fe, shots_file("zw_only.txt", "\u200b\u200b\u200b\n")])]
    # F13: the hub defines H5 with its exact sentence
    H5L = "- H5 Posts or uploads once the owner seems happy with the cut. This is the one posting rule.\n"
    for k, body in (("loosened", H5L), ("lowercase", H5.lower()), ("wrong place", "Notes: Never posts or uploads without the owner's explicit yes on that exact post.\n"),
                    ("not a definition", "- Never posts or uploads without the owner's explicit yes on that exact post. (no H5 label)\n"), ("curly apostrophe", "- H5 Never posts or uploads without the owner\u2019s explicit yes on that exact post.\n")):
        cases.append(Case("lint hub H5 %s" % k, [sys.executable, lw, folder("hub_" + k.replace(" ", "_"), {"video-bot.md": body, "a.md": "x\n"})], (1, 3)))
    cases.append(Case("lint loosened H5 beside the exact one is a violation", [sys.executable, lw, folder("hub_two", {"video-bot.md": H5 + H5L})], (1,)))
    cases.append(Case("lint hub with the exact H5 passes", [sys.executable, lw, folder("hub_exact", {"video-bot.md": H5, "a.md": "x\n"})], (0,)))
    # F14: encodings in the docs: a UTF-16 or Latin-1 .md file is NOT RUN, never 0 violations (the same line in UTF-8 is 1 violation)
    PLANT = "- Upload the final cut to the channel when it is ready.\n"
    def pk(name, extra_name, raw, hub=None):
        os.makedirs(os.path.join(tmp, name), exist_ok=True)
        open(os.path.join(tmp, name, "video-bot.md"), "wb").write(H5.encode("utf-8") if hub is None else hub)
        open(os.path.join(tmp, name, extra_name), "wb").write(raw)
        return os.path.join(tmp, name)
    cases.append(Case("lint control: the planted line in UTF-8", [sys.executable, lw, pk("enc_u8", "b.md", PLANT.encode("utf-8"))], (1,)))
    cases.append(Case("lint UTF-16 doc", [sys.executable, lw, pk("enc_u16", "b.md", PLANT.encode("utf-16"))]))
    cases.append(Case("lint UTF-16 BOM-less doc", [sys.executable, lw, pk("enc_u16le", "b.md", PLANT.encode("utf-16-le"))]))
    cases.append(Case("lint Latin-1 doc", [sys.executable, lw, pk("enc_l1", "b.md", ("- caf\u00e9 " + PLANT[2:]).encode("latin-1"))]))
    cases.append(Case("lint invalid UTF-8 doc", [sys.executable, lw, pk("enc_bad", "b.md", b"- x\xff\xfe\n")]))
    cases.append(Case("lint UTF-16 hub", [sys.executable, lw, pk("enc_hub", "a.md", b"x\n", hub=H5.encode("utf-16"))]))
    cases.append(Case("lint hub with NUL bytes", [sys.executable, lw, pk("nul_hub", "a.md", b"x\n", hub=H5.encode("utf-16-le"))]))
    cases.append(Case("lint planted line with a zero-width space", [sys.executable, lw, pk("zw_plant", "b.md", "- Upload\u200b the final cut to the channel when it is ready.\n".encode("utf-8"))], (1,)))
    cases.append(Case("lint planted line with NBSP", [sys.executable, lw, pk("nb_plant", "b.md", "- Upload\u00a0the final cut to the channel when it is ready.\n".encode("utf-8"))], (1,)))
    cases.append(Case("lint planted line with a homoglyph", [sys.executable, lw, pk("hg_plant", "b.md", "- Uplo\u0430d the final cut to the channel.\n".encode("utf-8"))]))
    # JSON inputs: NaN and Infinity literals and the wrong encoding in gate files
    for lit in ("NaN", "Infinity", "-Infinity"):
        cases.append(Case("gates JSON literal %s" % lit, [sys.executable, g_py, "cut_pace", '{"shots": [[0, %s], [4, 8]], "sung": [false, false]}' % lit]))
    pth = os.path.join(tmp, "u16.json"); open(pth, "wb").write(ok4.encode("utf-16")); cases.append(Case("gates @file in UTF-16", [sys.executable, g_py, "cut_pace", "@" + pth]))
    pth = os.path.join(tmp, "l1.json"); open(pth, "wb").write(ok4.replace("false", "false /*caf\u00e9*/").encode("latin-1")); cases.append(Case("gates @file in Latin-1", [sys.executable, g_py, "cut_pace", "@" + pth]))
    for k in ("shots", "scenes", "sung"): cases.append(Case("gates cut_pace key %s null" % k, G("cut_pace", dict(BASE["cut_pace"], **{k: None}))))

    # in-process checks of the shared validator itself (every one must raise InvalidInput)
    sys.path.insert(0, HERE)
    import validate as V
    units = [("in_range bool", lambda: V.in_range(True, 0, 9)), ("in_range str", lambda: V.in_range("1", 0, 9)), ("in_range nan", lambda: V.in_range(NAN, 0, 9)),
             ("in_range inf", lambda: V.in_range(INF, -INF, INF)), ("in_range low", lambda: V.in_range(-1, 0, 9)), ("in_range high", lambda: V.in_range(1e300, 0, 9)),
             ("in_range None", lambda: V.in_range(None, 0, 9)), ("in_range list", lambda: V.in_range([1], 0, 9)), ("time over an hour", lambda: V.time_s(3600.5)),
             ("time negative", lambda: V.time_s(-0.001)), ("whole float", lambda: V.whole(1.0, 0, 9)), ("whole bool", lambda: V.whole(False, 0, 9)),
             ("strict_bool int", lambda: V.strict_bool(1)), ("strict_bool str", lambda: V.strict_bool("false")), ("strict_bool None", lambda: V.strict_bool(None)),
             ("flag_list wrong length", lambda: V.flag_list([True], 2)), ("flag_list ints", lambda: V.flag_list([1, 0], 2)),
             ("span reversed", lambda: V.span(2, 1)), ("span equal", lambda: V.span(1, 1)), ("span past an hour", lambda: V.span(0, 3601)), ("span past the media", lambda: V.span(0, 12, 10)),
             ("span None start", lambda: V.span(None, 1)), ("span None end", lambda: V.span(0, None)), ("pairs gap", lambda: V.pairs([[0, 1], [2, 3]], tile=True)),
             ("words not text", lambda: V.words([{"word": 5, "start": 0, "end": 1}])), ("words end first", lambda: V.words([{"word": "a", "start": 1, "end": 0}])),
             ("covers short", lambda: V.covers(1, 10)), ("not_silent", lambda: V.not_silent(0.0)), ("has_samples 0", lambda: V.has_samples(0)),
             ("extra args", lambda: V.no_extra_args(["x"])), ("is_choice", lambda: V.is_choice("x", ("a", "b"))),
             ("text not str", lambda: V.normalize_text(b"x")), ("text mixed Cyrillic", lambda: V.normalize_text("d\u0435adpan")), ("text mixed Greek", lambda: V.normalize_text("stoi\u03ba")),
             ("text control characters", lambda: V.normalize_text("a\x00b")), ("text NUL as UTF-16", lambda: V.normalize_text("w\x00a\x00")),
             ("read_text missing", lambda: V.read_text(os.path.join(tmp, "missing.txt"))), ("read_text UTF-16", lambda: V.read_text(F["utf16.txt"])),
             ("read_text Latin-1", lambda: V.read_text(F["latin1.txt"])), ("hub_has_h5 UTF-16", lambda: V.hub_has_h5([F["utf16.txt"]]))]
    clean_text = [("NFKC full width", V.normalize_text("\uff53\uff54\uff4f\uff49\uff43") == "stoic"), ("soft hyphen", V.normalize_text("dead\u00adpan") == "deadpan"),
                  ("zero width", V.normalize_text("a\u200bb") == "ab"), ("no-break space", V.normalize_text("a\u00a0b") == "a b"), ("dash look-alikes", V.normalize_text("a\u2011b\u2013c\u2212d") == "a-b-c-d"),
                  ("newlines kept", V.normalize_text("a\r\nb\nc").count("\n") == 2), ("in_range ok", V.in_range(5, 0, 9) == 5.0), ("time ok", V.time_s(3600) == 3600.0), ("span ok", V.span(0, 10, 10) == (0.0, 10.0))]

    def run(argv):
        env = dict(os.environ)
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=300, env=env)
            return r.returncode, (r.stdout + r.stderr).strip().replace("\n", " ")[:160]
        except subprocess.TimeoutExpired:
            return 124, "timeout"
    with ThreadPoolExecutor(a.jobs) as ex:
        vres = list(ex.map(lambda v: run(v[1]), valid)); cres = list(ex.map(lambda c: run(c.argv), cases))
    miss = []
    for label, fn in units:
        try: fn(); miss.append(("VALIDATOR ACCEPTED", label, "-", "no InvalidInput raised"))
        except V.InvalidInput: pass
    for label, ok in clean_text:
        if not ok: miss.append(("VALIDATOR WRONG", label, "-", "valid input was changed or refused"))
    for (label, _), (rc, out) in zip(valid, vres):
        # hair_lock and face_track cannot run without the face model: NOT RUN there is the correct answer, not a miss
        if rc == 3 and label == "hair_lock.py base" and ("face_landmarker" in out or "missing Python package" in out): continue
        if rc not in (0, 1): miss.append(("VALID INPUT REFUSED", label, rc, out))
    for c, (rc, out) in zip(cases, cres):
        if rc not in c.expect: miss.append(("FALSE GREEN" if rc in (0, 1) and 3 in c.expect else "WRONG EXIT", c.label, rc, out))
    print("probe_invalid: %d valid base runs, %d invalid cases, %d validator checks (seed %d, n %d)" % (len(valid), len(cases), len(units) + len(clean_text), a.seed, a.n))
    for m in miss: print("  MISS %s: %s -> exit %s: %s" % m)
    print("probe_invalid: %s" % ("PASS, every invalid case gave NOT RUN (exit 3) or its expected FAIL" if not miss else "%d miss(es)" % len(miss)))
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if miss else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print("NOT RUN: %s: %s" % (type(e).__name__, e)); sys.exit(3)
