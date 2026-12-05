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
    for (label, _), (rc, out) in zip(valid, vres):
        # hair_lock and face_track cannot run without the face model: NOT RUN there is the correct answer, not a miss
        if rc == 3 and label == "hair_lock.py base" and ("face_landmarker" in out or "missing Python package" in out): continue
        if rc not in (0, 1): miss.append(("VALID INPUT REFUSED", label, rc, out))
    for c, (rc, out) in zip(cases, cres):
        if rc not in c.expect: miss.append(("FALSE GREEN" if rc in (0, 1) and 3 in c.expect else "WRONG EXIT", c.label, rc, out))
    print("probe_invalid: %d valid base runs, %d invalid cases (seed %d, n %d)" % (len(valid), len(cases), a.seed, a.n))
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
