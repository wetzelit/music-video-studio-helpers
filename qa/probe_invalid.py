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
import argparse, copy, json, math, zlib, os, random, shutil, struct, subprocess, sys, tempfile, wave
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
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=12", "-pix_fmt", "yuv420p", P("long.mp4")], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25", "-frames:v", "1", P("cover.png")], check=True)
    r_ = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f["vocal.wav"], "-i", f["cover.png"], "-map", "0", "-map", "1", "-c:a", "libmp3lame", "-c:v", "mjpeg", "-id3v2_version", "3", P("song.mp3")], capture_output=True)
    if r_.returncode != 0:      # no mp3 encoder: a plain wav renamed would not be an mp3, so fall back to a second png under the audio name
        shutil.copy(f["cover.png"], P("song.mp3"))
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
    cases += [Case("gates: unknown gate", [sys.executable, os.path.join(HERE, "gates.py"), "nope", "{}"], (3,)),
              Case("gates: no json", [sys.executable, os.path.join(HERE, "gates.py"), "cut_pace"], (3,))]
    for raw in ("not json", "[]", "5", "null", "{}", '{"shots": 5}', "@" + os.path.join(tmp, "missing.json"), "@" + F["empty.txt"], '{"bogus": 1}'):
        cases.append(Case("gates cut_pace raw %s" % raw[:30], [sys.executable, os.path.join(HERE, "gates.py"), "cut_pace", raw]))

    # ---- zoom_trend and hair_lock spans
    for script, extra, py_ in (("zoom_trend.py", [], sys.executable), ("hair_lock.py", [], py)):
        sp = os.path.join(HERE, script); clip = F["clip.mp4"]
        valid.append((script + " base", [py_, sp, clip]))
        spans = [("--start", v) for v in ("-5", "nan", "inf", "-inf", "1e9", "99", str(-rng.uniform(0.1, 50)), str(rng.uniform(50, 1e4)))]
        spans += [("--end", v) for v in ("0", "-1", "nan", "inf", "-inf", "1e9", "99", str(-rng.uniform(0.1, 50)))]
        for k, v in spans: cases.append(Case("%s %s %s" % (script, k, v), [py_, sp, clip, k, v], (3,)))   # argparse reads "-inf" as an option: a usage error, now NOT RUN (exit 3)
        for s, e in ((1.5, 0.5), (1, 1), (0, 0.05), (1.99, 2.0), (5, 6), (-1, 1), (0, 60)) + tuple((rng.uniform(1, 2), rng.uniform(0, 1)) for _ in range(a.n)):
            cases.append(Case("%s span %.2f..%.2f" % (script, s, e), [py_, sp, clip, "--start", str(s), "--end", str(e)]))
        for c in ("missing.mp4", "notmedia.mp4", "empty.txt", "bin.dat", "vocal.wav"):
            cases.append(Case("%s clip %s" % (script, c), [py_, sp, os.path.join(tmp, c)]))
        cases += [Case(script + " directory", [py_, sp, tmp]), Case(script + " no args", [py_, sp], (3,))]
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
              Case("face_track no args", [py, os.path.join(HERE, "face_track.py")], (3,)), Case("cuts no args", [sys.executable, os.path.join(HERE, "cuts.py")], (3,))]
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
    cases += [Case("adjacent_shots missing", [sys.executable, ad, os.path.join(tmp, "missing.json")]), Case("adjacent_shots directory", [sys.executable, ad, tmp]), Case("adjacent_shots no args", [sys.executable, ad], (3,))]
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
    valid.append(("lint base", [sys.executable, lw, folder("lint_ok", {"video-bot.md": H5 + "  - Saving to the owner's own storage (filing) is not posting.\n", "a.md": "Plain notes.\n"})]))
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
    clip = lambda **kw: dict(dict(id="c", kind="control", target_gate="cut_pace", why="x", video="long.mp4", gates=["cut_pace"], shots=[[0, 4], [4, 8]], sung=[False, False]), **kw)
    valid.append(("run_regression base", [sys.executable, rr, "--manifest", manifest("man_ok.json", {"clips": [clip()]})]))
    for k, v in (("empty clips", {"clips": []}), ("no clips key", {}), ("clips not a list", {"clips": 5}), ("clip not object", {"clips": ["x"]}), ("bad kind", {"clips": [clip(kind="maybe")]}),
                 ("missing why", {"clips": [{k_: v_ for k_, v_ in clip().items() if k_ != "why"}]}), ("target not in gates", {"clips": [clip(target_gate="light")]}),
                 ("video missing", {"clips": [clip(video="missing.mp4")]}), ("nan floor_db", {"clips": [clip(floor_db=NAN)]}), ("negative bpm", {"clips": [clip(bpm=-120)]}),
                 ("gate cannot run", {"clips": [clip(shots=[[0, 4]], sung=[False])]}), ("negative shots", {"clips": [clip(shots=[[-8, -4], [-4, 0]])]}),
                 ("string sung flags", {"clips": [clip(sung=["no", "no"])]})):
        cases.append(Case("run_regression " + k, [sys.executable, rr, "--manifest", manifest("man_%s.json" % k.replace(" ", "_"), v)]))
    cases += [Case("run_regression missing manifest", [sys.executable, rr, "--manifest", os.path.join(tmp, "missing.json")]), Case("run_regression bad json", [sys.executable, rr, "--manifest", F["clean.txt"]]),
              Case("run_regression no args", [sys.executable, rr], (3,))]

    # ---- align_lyrics
    al = os.path.join(ROOT, "audio", "align_lyrics.py"); lyr = shots_file("lyrics.txt", "[Verse]\nhello there world\n")
    base = [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]
    for k, v in (("--pad", "-1"), ("--pad", "nan"), ("--pad", "inf"), ("--min-coverage", "0"), ("--min-coverage", "2"), ("--min-coverage", "nan"), ("--min-coverage", "-0.5")):
        cases.append(Case("align_lyrics %s %s" % (k, v), base + [k, v]))
    cases += [Case("align_lyrics missing audio", [sys.executable, al, "--audio", os.path.join(tmp, "m.wav"), "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics empty lyrics", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", F["empty.txt"], "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics not audio", [sys.executable, al, "--audio", F["notmedia.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o.json")]),
              Case("align_lyrics no args", [sys.executable, al], (3,))]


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
            cases.append(Case("%s extra %s" % (script, extra), [pyx, os.path.join(HERE, script)] + pre + extra, (3,)))
    cases.append(Case("face_track --width 1e300", [py, os.path.join(HERE, "face_track.py"), F["clip.mp4"], os.path.join(tmp, "o.json"), "--width", "100000"], (3,)))
    cases.append(Case("lint extra folder", [sys.executable, lw, folder("lint_ok", {}), folder("lint_ok", {})]))
    for extra in (["--bogus"], ["--bogus", "x"], ["junk"], ["--hub"], ["--notes"]): cases.append(Case("lint extra %s" % extra, [sys.executable, lw, folder("lint_ok", {})] + extra))
    cases += [Case("flat-emotion unknown option", ["bash", fe, "--bogus", F["clean.txt"]]), Case("flat-emotion option after file", ["bash", fe, F["clean.txt"], "-x"]),
              Case("run_regression extra", [sys.executable, rr, "--manifest", manifest("man_ok2.json", {"clips": [clip()]}), "junk"], (3,)),
              Case("run_regression unknown flag", [sys.executable, rr, "--manifest", manifest("man_ok3.json", {"clips": [clip()]}), "--bogus"], (3,)),
              Case("align_lyrics extra", base + ["junk"], (3,)), Case("align_lyrics --pad 1e300", base + ["--pad", "1e300"]), Case("align_lyrics --pad 31", base + ["--pad", "31"])]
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
    tol0 = json.load(open(os.path.join(HERE, "tolerances.json")))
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
    units += [("no_dup_pairs", lambda: V.no_dup_pairs([("a", 1), ("a", 2)])), ("loads_json duplicate", lambda: V.loads_json('{"a": 1, "a": 1}')), ("loads_json NaN", lambda: V.loads_json('{"a": NaN}')),
              ("loads_json Infinity", lambda: V.loads_json('{"a": -Infinity}')), ("loads_json list for object", lambda: V.loads_json("[1]")), ("loads_json string", lambda: V.loads_json('"x"')),
              ("loads_json null", lambda: V.loads_json("null")), ("loads_json deep nesting", lambda: V.loads_json("[" * 100000 + "]" * 100000, top=list)), ("loads_json truncated", lambda: V.loads_json('{"a": ')),
              ("loads_json object for list", lambda: V.loads_json("{}", top=list)), ("reject_repeats", lambda: V.reject_repeats(["--a", "1", "--a", "2"])), ("reject_repeats = form", lambda: V.reject_repeats(["--a=1", "--a", "2"])),
              ("safe_output equals an input", lambda: V.safe_output(F["clip.mp4"], [F["clip.mp4"]], ("x",))), ("safe_output folder", lambda: V.safe_output(tmp, [], ("x",))),
              ("safe_output unrelated file", lambda: V.safe_output(F["clean.txt"], [], ("verdict",))), ("safe_output json without the marker", lambda: V.safe_output(F["face.json"], [], ("verdict",))),
              ("safe_output no marker", lambda: V.safe_output(F["face.json"], [], ())), ("inside_folder absolute", lambda: V.inside_folder(tmp, F["clip.mp4"])), ("inside_folder dot-dot", lambda: V.inside_folder(tmp, "../x")),
              ("inside_folder missing", lambda: V.inside_folder(tmp, "nothere.mp4")), ("inside_folder empty", lambda: V.inside_folder(tmp, "")), ("inside_folder not text", lambda: V.inside_folder(tmp, 5)),
              ("is_video text", lambda: V.is_video(F["clean.txt"])), ("is_video wav", lambda: V.is_video(F["vocal.wav"])), ("walk_files missing", lambda: V.walk_files(os.path.join(tmp, "missing"))),
              ("text IPA mixed", lambda: V.normalize_text("de\u0251dpan")), ("text Latin Extended-B mixed", lambda: V.normalize_text("de\u01cedpan")),
              ("check_tolerances list", lambda: V.check_tolerances([])), ("check_tolerances drift 8", lambda: V.check_tolerances(setp(tol0, ("hair_lock", "drift_max"), 8))),
              ("check_tolerances empty", lambda: V.check_tolerances({}))]
    clean_text = [("NFKC full width", V.normalize_text("\uff53\uff54\uff4f\uff49\uff43") == "stoic"), ("soft hyphen", V.normalize_text("dead\u00adpan") == "deadpan"),
                  ("zero width", V.normalize_text("a\u200bb") == "ab"), ("no-break space", V.normalize_text("a\u00a0b") == "a b"), ("dash look-alikes", V.normalize_text("a\u2011b\u2013c\u2212d") == "a-b-c-d"),
                  ("newlines kept", V.normalize_text("a\r\nb\nc").count("\n") == 2), ("in_range ok", V.in_range(5, 0, 9) == 5.0), ("time ok", V.time_s(3600) == 3600.0), ("span ok", V.span(0, 10, 10) == (0.0, 10.0)),
                  ("CGJ dropped", V.normalize_text("dead\u034fpan") == "deadpan"), ("variation selector dropped", V.normalize_text("dead\ufe0fpan") == "deadpan"), ("Hangul filler dropped", V.normalize_text("dead\u3164pan") == "deadpan"),
                  ("accent kept", V.normalize_text("caf\u00e9") == "caf\u00e9"), ("decomposed accent composed", V.normalize_text("cafe\u0301") == "caf\u00e9"), ("loads_json ok", V.loads_json('{"a": [1, 2]}') == {"a": [1, 2]}),
                  ("loads_json list ok", V.loads_json("[1]", top=list) == [1]), ("the shipped tolerances pass", V.check_tolerances(tol0) is tol0), ("drift 2.0 passes", V.check_tolerances(setp(tol0, ("hair_lock", "drift_max"), 2.0)) is not None),
                  ("drift 1.0 passes", V.check_tolerances(setp(tol0, ("hair_lock", "drift_max"), 1.0)) is not None), ("inside_folder ok", V.inside_folder(tmp, "clip.mp4").endswith("clip.mp4")),
                  ("is_video ok", V.is_video(F["clip.mp4"]) > 0), ("reject_repeats ok", V.reject_repeats(["--a", "1", "--b", "2", "--n", "x", "--n", "y"], repeatable=("--n",)) is None)]


    # ================= r6: duplicate JSON keys, shots inside the media, tolerances, manifest paths, repeated options, hidden marks, negation, link loops =================
    import hashlib, stat
    def sha(p): return hashlib.sha1(open(p, "rb").read()).hexdigest()
    def dup_raw(obj, key, other):
        """the JSON of obj with `key` given a second time (the last copy wins in a lenient parser)."""
        return json.dumps(obj)[:-1] + ", %s: %s}" % (json.dumps(key), json.dumps(other))
    untouched = {p: sha(p) for p in (F["clip.mp4"], F["vocal.wav"], F["face.json"], F["clean.txt"])}
    # G1: every key of every gate input, given twice (same value and a different one), inline and as @file
    for g, kw in BASE.items():
        for k in kw:
            other = kw[k] if isinstance(kw[k], (str, int, float)) is False else ("x" if isinstance(kw[k], str) else 1)
            for tag, o in (("same", kw[k]), ("other", other)):
                cases.append(Case("gates %s duplicate key %s (%s)" % (g, k, tag), [sys.executable, os.path.join(HERE, "gates.py"), g, dup_raw(kw, k, o)]))
        cases.append(Case("gates %s duplicate key in @file" % g, [sys.executable, os.path.join(HERE, "gates.py"), g, "@" + shots_file("dup_%s.json" % g, dup_raw(kw, list(kw)[0], list(kw.values())[0]))]))
    cases.append(Case("gates cut_pace duplicate shots and sung (the planted 4 x 1 s sung fail hidden under a good copy)", [sys.executable, g_py, "cut_pace",
                  '{"shots": [[0,1],[1,2],[2,3],[3,4]], "sung": [true,true,true,true], "shots": [[0,4],[4,8],[8,12],[12,16]], "sung": [false,false,false,false]}']))
    cases.append(Case("gates light duplicate scenes", [sys.executable, g_py, "light_continuity", dup_raw(BASE["light_continuity"], "scenes", [0, 1])]))
    for k, raw in (("shots dup key", dup_raw({"shots": [shot(0, move="push-in"), shot(1, move="push-in")]}, "shots", [shot(0), shot(1)])),
                   ("move dup key", '{"shots": [{"id": "a", "start": 0, "end": 3, "move": "push-in", "framing": "wide"}, {"id": "b", "start": 3, "end": 6, "move": "push-in", "move": "static", "framing": "wide"}]}'),
                   ("id dup key", '{"shots": [{"id": "a", "id": "b", "start": 0, "end": 3, "move": "push-in", "framing": "wide"}, {"id": "c", "start": 3, "end": 6, "move": "push-in", "framing": "wide"}]}')):
        cases.append(Case("adjacent_shots " + k, [sys.executable, ad, shots_file("dupk_%s.json" % k.replace(" ", "_"), raw)]))
    cases.append(Case("adjacent_shots top-level string", [sys.executable, ad, shots_file("top_str.json", '"x"')]))
    cases.append(Case("face_json duplicate fps", [sys.executable, g_py, "lipsync_quality", json.dumps(dict(BASE["lipsync_quality"], face_json=shots_file("face_dupfps.json", json.dumps(dict(fps=25, frames=[dict(ok=True, mar=0.3)] * 250))[:-1] + ', "fps": 1}')))]))
    cases.append(Case("face_json top-level list", [sys.executable, g_py, "lipsync_quality", json.dumps(dict(BASE["lipsync_quality"], face_json=shots_file("face_toplist.json", "[1, 2]")))]))
    cases.append(Case("manifest duplicate clips", [sys.executable, rr, "--manifest", manifest("man_dupclips.json", dup_raw({"clips": [clip(shots=[[0, 1], [1, 2]], sung=[True, True])]}, "clips", [clip()]))]))
    cases.append(Case("manifest duplicate keys in a clip", [sys.executable, rr, "--manifest", manifest("man_dupclipkey.json", '{"clips": [' + dup_raw(clip(), "shots", [[0, 4], [4, 8]]) + ']}')]))
    cases.append(Case("manifest top-level list", [sys.executable, rr, "--manifest", manifest("man_toplist.json", [clip()])]))
    # G2: light-continuity shots tile and cover the clip (clip.mp4 is 2 s)
    LB = BASE["light_continuity"]
    for k, sh in (("the same shot twice", [[0, 1], [0, 1]]), ("overlap", [[0, 1.5], [1, 2]]), ("gap", [[0, 0.8], [1.2, 2]]), ("stops early (partial list)", [[0, 0.5], [0.5, 1.0]]),
                  ("starts late", [[0.6, 1.2], [1.2, 2]]), ("out of order", [[1, 2], [0, 1]]), ("one shot", [[0, 2]])):
        cases.append(Case("light_continuity shots " + k, G("light_continuity", dict(LB, shots=sh))))
    # G3: every word lies inside the vocal (10 s) and the face track (10 s); a word 3590 s past the audio covers every silent span
    for k, w in (("0-3600", dict(word="x", start=0, end=3600)), ("ends 0.5 s past the audio", dict(word="x", start=9.8, end=10.5)), ("starts at the end", dict(word="x", start=10.0, end=10.4)),
                 ("starts after the end", dict(word="x", start=11, end=12)), ("1e300", dict(word="x", start=0, end=1e300))):
        cases.append(Case("mouth_to_vocal word " + k, G("mouth_to_vocal", dict(BASE["mouth_to_vocal"], words=BASE["mouth_to_vocal"]["words"] + [w]))))
        cases.append(Case("lipsync_quality word " + k, G("lipsync_quality", dict(BASE["lipsync_quality"], words=BASE["lipsync_quality"]["words"] + [w]))))
    for k, w in (("0-10 (the whole vocal)", dict(word="x", start=0, end=10)), ("1-9.5", dict(word="x", start=1, end=9.5)), ("8.5 s long", dict(word="x", start=0, end=8.5))):
        cases.append(Case("mouth_to_vocal one word %s" % k, G("mouth_to_vocal", dict(BASE["mouth_to_vocal"], words=[w]))))
        cases.append(Case("lipsync_quality a word %s" % k, G("lipsync_quality", dict(BASE["lipsync_quality"], words=BASE["lipsync_quality"]["words"] + [w]))))
    cases.append(Case("mouth_to_vocal one word covers the whole vocal", G("mouth_to_vocal", dict(BASE["mouth_to_vocal"], words=[dict(word="x", start=0, end=3600)]))))
    # G4: a --tol file is held to the same ranges as the overrides (every number: below its range, above it, and the wrong type)
    def leaves(o, pre=()):
        if isinstance(o, dict):
            for k, v in o.items(): yield from leaves(v, pre + (k,))
        elif isinstance(o, list):
            for i, v in enumerate(o): yield from leaves(v, pre + (i,))
        elif isinstance(o, (int, float)) and not isinstance(o, bool): yield pre
    all_leaves = list(leaves(tol0))
    tolman = manifest("man_tol.json", {"clips": [clip()]})
    def tolfile(name, obj): return shots_file(name, obj)
    for pth_ in all_leaves:
        units_tol = [-5, 1e300, "x", True, None, [1]]
        for v in units_tol:
            t_ = setp(tol0, pth_, v)
            units.append(("tolerances %s = %s" % (".".join(map(str, pth_)), json.dumps(v)), lambda t_=t_: V.check_tolerances(t_)))
    for pth_ in rng.sample(all_leaves, min(len(all_leaves), 12 + 6 * a.n)):
        for v in (-5, 1e300, "x"):
            cases.append(Case("run_regression --tol %s = %s" % (".".join(map(str, pth_)), json.dumps(v)), [sys.executable, rr, "--manifest", tolman, "--tol", tolfile("tol_%s_%s.json" % ("_".join(map(str, pth_)), str(v).replace(".", "p")), setp(tol0, pth_, v))]))
    for k, t_ in (("floor_s default -5, short_sung_s -1, budget_over_frac 1e300", setp(setp(setp(tol0, ("cut_pace", "floor_s", "default"), -5), ("cut_pace", "short_sung_s"), -1), ("cut_pace", "budget_over_frac"), 1e300)),
                  ("drift_max 1e300", setp(tol0, ("hair_lock", "drift_max"), 1e300)), ("drift_max 8", setp(tol0, ("hair_lock", "drift_max"), 8)), ("drift_max 2.01", setp(tol0, ("hair_lock", "drift_max"), 2.01)),
                  ("unknown section", dict(tol0, extra={"a": 1})), ("missing section", {k_: v_ for k_, v_ in tol0.items() if k_ != "light"}), ("unknown key", setp(tol0, ("light", "bogus"), 5)),
                  ("floor 0.5", setp(tol0, ("cut_pace", "floor_s", "default"), 0.5)), ("short_sung_s 0.5 over_frac 5", setp(setp(tol0, ("cut_pace", "short_sung_s"), 0.5), ("cut_pace", "budget_over_frac"), 5)),
                  ("budget low > high", setp(tol0, ("cut_pace", "budget_cpm", "default"), [30, 10])), ("budget not a pair", setp(tol0, ("cut_pace", "budget_cpm", "default"), [30])), ("top-level list", [tol0])):
        cases.append(Case("run_regression --tol " + k, [sys.executable, rr, "--manifest", tolman, "--tol", tolfile("tolx_%s.json" % zlib.crc32(k.encode()), t_)]))
    cases.append(Case("run_regression --tol with a duplicate key", [sys.executable, rr, "--manifest", tolman, "--tol", tolfile("tol_dup.json", dup_raw(tol0, "light", {"luma_jump": 20, "warm_cool_jump": 7}))]))
    cases.append(Case("run_regression --tol the original values are valid", [sys.executable, rr, "--manifest", tolman, "--tol", tolfile("tol_same.json", tol0)], (0, 1)))
    # G5: manifest paths exist, stay inside the manifest's folder, and the video passes ffprobe
    try: os.symlink("/etc/hostname", os.path.join(tmp, "link_out.mp4"))
    except OSError: pass
    open(os.path.join(tmp, "victim.txt"), "w").write("IMPORTANT DATA"); untouched[os.path.join(tmp, "victim.txt")] = sha(os.path.join(tmp, "victim.txt"))
    os.makedirs(os.path.join(tmp, "sub"), exist_ok=True); shutil.copy(F["clip.mp4"], os.path.join(tmp, "sub", "clip.mp4")); shutil.copy(F["long.mp4"], os.path.join(tmp, "sub", "long.mp4"))
    paths = {"no video key": None, "video is a text file": "victim.txt", "video is wav": "vocal.wav", "video is notmedia.mp4": "notmedia.mp4", "video missing": "nothere.mp4", "video is a folder": "emptydir",
             "absolute path": F["clip.mp4"], "/etc/passwd": "/etc/passwd", "dot-dot": "../clip.mp4", "dot-dot in the middle": "sub/../clip.mp4", "deep traversal": "../../../../../../etc/hostname",
             "link out of the folder": "link_out.mp4", "empty string": "", "list": ["clip.mp4"], "number": 5, "backslash traversal": "..\\clip.mp4"}
    for k, v in paths.items():
        c_ = clip()
        if v is None: del c_["video"]
        else: c_["video"] = v
        cases.append(Case("manifest " + k, [sys.executable, rr, "--manifest", manifest("man_p_%s.json" % k.replace(" ", "_").replace("/", "_"), {"clips": [c_]})]))
    for fld in ("vocals", "inst", "ref_inst", "ref_vocals", "face_json"):
        for k, v in (("absolute", F["vocal.wav"]), ("dot-dot", "../vocal.wav"), ("missing", "nothere.wav"), ("a folder", "emptydir")):
            cases.append(Case("manifest %s %s" % (fld, k), [sys.executable, rr, "--manifest", manifest("man_f_%s_%s.json" % (fld, k.replace("-", "_").replace(" ", "_")), {"clips": [clip(**{fld: v})]})]))
    open(os.path.join(tmp, "sub", "man_sub.json"), "w").write(json.dumps({"clips": [clip()]}))
    cases.append(Case("manifest in a sub folder: video is read from that folder", [sys.executable, rr, "--manifest", os.path.join(tmp, "sub", "man_sub.json")], (0, 1)))
    cases.append(Case("manifest face_json is a text file: read, never overwritten", [sys.executable, rr, "--manifest", manifest("man_victim.json", {"clips": [clip(target_gate="lipsync_quality", gates=["lipsync_quality"], face_json="victim.txt", words=words)]})]))
    cases.append(Case("manifest video that is not a video but named mp4 (a text file renamed)", [sys.executable, rr, "--manifest", manifest("man_notmedia.json", {"clips": [clip(video="notmedia.mp4")]})]))
    # outputs never overwrite an input, a folder, or a file the script did not write
    outs = [("zoom_trend.py", sys.executable, [F["clip.mp4"]], "--json"), ("hair_lock.py", py, [F["clip.mp4"]], "--json"), ("cuts.py", sys.executable, [F["clip.mp4"]], "--json")]
    for script, pyx, pre, flag in outs:
        sp = os.path.join(HERE, script)
        for k, target in (("the input clip", F["clip.mp4"]), ("a text file", os.path.join(tmp, "victim.txt")), ("a folder", tmp), ("a wav", F["vocal.wav"]), ("the face json", F["face.json"])):
            cases.append(Case("%s %s writes over %s" % (script, flag, k), [pyx, sp] + pre + [flag, target]))
    cases.append(Case("face_track output is the input clip", [py, os.path.join(HERE, "face_track.py"), F["clip.mp4"], F["clip.mp4"]]))
    cases.append(Case("face_track output is a text file", [py, os.path.join(HERE, "face_track.py"), F["clip.mp4"], os.path.join(tmp, "victim.txt")]))
    cases.append(Case("align_lyrics --out-json is the lyrics", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", lyr]))
    cases.append(Case("align_lyrics --out-json is the audio", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", F["vocal.wav"]]))
    cases.append(Case("align_lyrics --out-srt is the lyrics", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o2.json"), "--out-srt", lyr]))
    cases.append(Case("align_lyrics --out-srt is the --out-json", [sys.executable, al, "--audio", F["vocal.wav"], "--lyrics", lyr, "--out-json", os.path.join(tmp, "o3.json"), "--out-srt", os.path.join(tmp, "o3.json")]))
    cases.append(Case("zoom_trend --json is a fresh file: valid", [sys.executable, os.path.join(HERE, "zoom_trend.py"), F["clip.mp4"], "--json", os.path.join(tmp, "zt_out.json")], (0, 1)))
    cases.append(Case("cuts --json is a fresh file: valid", [sys.executable, os.path.join(HERE, "cuts.py"), F["clip.mp4"], "--json", os.path.join(tmp, "cuts_out.json")], (0,)))
    # G6: a repeated option is NOT RUN in every script (also --opt=x with --opt x), and no abbreviations
    zt = os.path.join(HERE, "zoom_trend.py"); hl = os.path.join(HERE, "hair_lock.py"); cu = os.path.join(HERE, "cuts.py"); ft = os.path.join(HERE, "face_track.py"); ck = F["clip.mp4"]
    rep = [("hair_lock --drift-max twice (1.35 then 100)", [py, hl, ck, "--drift-max", "1.35", "--drift-max", "100"]), ("hair_lock --drift-max twice (1.35 then 1.9)", [py, hl, ck, "--drift-max", "1.35", "--drift-max", "1.9"]),
           ("hair_lock --drift-max= then --drift-max", [py, hl, ck, "--drift-max=1.35", "--drift-max", "1.9"]), ("hair_lock --start twice", [py, hl, ck, "--start", "0", "--start", "0.5"]),
           ("hair_lock --end twice", [py, hl, ck, "--end", "1", "--end", "1.5"]), ("hair_lock --json twice", [py, hl, ck, "--json", os.path.join(tmp, "a1.json"), "--json", os.path.join(tmp, "a2.json")]),
           ("hair_lock abbreviated --drift", [py, hl, ck, "--drift", "1.3"]), ("hair_lock abbreviated --st", [py, hl, ck, "--st", "0"]),
           ("cuts --json twice", [sys.executable, cu, ck, "--json", os.path.join(tmp, "c1.json"), "--json", os.path.join(tmp, "c2.json")]), ("cuts abbreviated --js", [sys.executable, cu, ck, "--js", os.path.join(tmp, "c1.json")]),
           ("face_track --width twice", [py, ft, ck, os.path.join(tmp, "f1.json"), "--width", "960", "--width", "4000"]), ("face_track abbreviated --wid", [py, ft, ck, os.path.join(tmp, "f1.json"), "--wid", "960"]),
           ("zoom_trend --start twice", [sys.executable, zt, ck, "--start", "0", "--start", "0"]), ("zoom_trend --end twice", [sys.executable, zt, ck, "--end", "1", "--end", "1"]),
           ("zoom_trend --expect twice", [sys.executable, zt, ck, "--expect", "any", "--expect", "any"]), ("zoom_trend --json twice", [sys.executable, zt, ck, "--json", os.path.join(tmp, "z1.json"), "--json", os.path.join(tmp, "z2.json")]),
           ("run_regression --manifest twice", [sys.executable, rr, "--manifest", manifest("man_r1.json", {"clips": [clip()]}), "--manifest", manifest("man_r2.json", {"clips": [clip(shots=[[0, 1], [1, 2]], sung=[True, True])]})]),
           ("run_regression --tol twice", [sys.executable, rr, "--manifest", tolman, "--tol", tolfile("tr1.json", tol0), "--tol", tolfile("tr2.json", tol0)]), ("run_regression --only twice", [sys.executable, rr, "--manifest", tolman, "--only", "c", "--only", "c"]),
           ("run_regression --self-test twice", [sys.executable, rr, "--manifest", tolman, "--self-test", "--self-test"]), ("run_regression abbreviated --man", [sys.executable, rr, "--man", tolman]),
           ("align_lyrics --pad twice", base + ["--pad", "0.6", "--pad", "1"]), ("align_lyrics --audio twice", base + ["--audio", F["vocal.wav"]]), ("align_lyrics --min-coverage twice", base + ["--min-coverage", "0.6", "--min-coverage", "0.9"]),
           ("align_lyrics abbreviated --min", base + ["--min", "0.6"]),
           ("lint --hub twice", [sys.executable, lw, folder("lint_ok", {}), "--hub", "video-bot.md", "--hub", "video-bot.md"]), ("lint --hub twice (different)", [sys.executable, lw, folder("lint_ok", {}), "--hub", "video-bot.md", "--hub", "a.md"]),
           ("gates a second json", [sys.executable, g_py, "cut_pace", ok4, ok4]), ("flat-emotion a repeated file is fine but an option is not", ["bash", fe, "--x", "--x", F["clean.txt"]])]
    for k, argv in rep: cases.append(Case(k, argv))
    cases.append(Case("lint --notes twice is allowed (repeatable)", [sys.executable, lw, folder("lint_ok", {}), "--notes", F["clean.txt"], "--notes", F["clean.txt"]], (0,)))
    # drift-max ceiling: 2.0 (PASS 1.28 / FAIL 7.2 and noise 2.33 in the labelled data), so a value that would hide the blur or noise FAIL is NOT RUN
    for v in ("2.01", "2.5", "8", "100", "1e300", "0.99", "0"): cases.append(Case("hair_lock --drift-max %s" % v, [py, hl, ck, "--drift-max", v]))
    for v in ("1.0", "1.35", "2.0"):
        if a.face_clip: valid.append(("hair_lock face clip --drift-max %s" % v, [py, hl, a.face_clip, "--drift-max", v]))
    # G7: hidden marks and look-alike letters in the engagement check
    def flat(name, body): return shots_file(name, body)
    for k, ch in (("combining grapheme joiner", "\u034f"), ("variation selector 16", "\ufe0f"), ("variation selector 1", "\ufe00"), ("Hangul filler", "\u3164"), ("Hangul choseong filler", "\u115f"),
                  ("halfwidth Hangul filler", "\uffa0"), ("Braille blank", "\u2800"), ("combining enclosing circle", "\u20dd"), ("combining acute without a base", "\u0301"), ("tag character", "\U000e0041"),
                  ("zero width joiner", "\u200d"), ("Khmer inherent vowel", "\u17b4"), ("Mongolian vowel separator", "\u180e")):
        cases.append(Case("flat-emotion hidden %s inside dead|pan" % k, ["bash", fe, flat("fl_%s.txt" % k.replace(" ", "_"), "Close-up, dead%span face.\n" % ch)], (1,)))
        cases.append(Case("flat-emotion hidden %s inside stoic" % k, ["bash", fe, flat("fl2_%s.txt" % k.replace(" ", "_"), "Her look is st%soic.\n" % ch)], (1,)))
    for k, ch in (("Latin alpha U+0251", "\u0251"), ("Latin small capital U+1D05", "\u1d05"), ("script g U+0261", "\u0261"), ("Latin Extended-B U+01CE", "\u01ce"), ("IPA schwa U+0259", "\u0259"), ("Greek omicron", "\u03bf"), ("Cyrillic o", "\u043e")):
        cases.append(Case("flat-emotion look-alike %s" % k, ["bash", fe, flat("fl3_%s.txt" % k.replace(" ", "_").replace("+", ""), "Close-up, de%sdpan face.\n" % ch)]))
    for k, body in (("accented a", "Close-up, de\u00e1dpan face."), ("decomposed acute", "Close-up, dea\u0301dpan face."), ("diaeresis", "A sto\u00efc look."), ("circumflex", "An expr\u00eassionless face"), ("accented in a phrase", "serious n\u00e9utral expression")):
        cases.append(Case("flat-emotion accent trick: " + k, ["bash", fe, flat("acc_%s.txt" % k.replace(" ", "_"), body + "\n")], (1,)))
    cases.append(Case("flat-emotion accented Latin is valid text", ["bash", fe, flat("fl_cafe.txt", "Caf\u00e9, na\u00efve, \u0159, \u0151, warm smile.\n")], (0,)))
    # G8: a negation is dropped only when the banned word comes right after it
    for k, body in (("not smiling", "She is not smiling."), ("not smile and deadpan", "Do not smile and keep a deadpan stare"), ("avoid grading but expressionless", "Avoid color grading but keep her expressionless"),
                    ("not happy dash expressionless", "Not happy - expressionless stare"), ("never smile deadpan", "Never smile, deadpan face"), ("not blank but stoic", "Not blank, but stoic"),
                    ("no longer smiling", "She is no longer smiling, deadpan"), ("avoid a smile and stoic", "Avoid a big smile and a stoic look"), ("not cheerful stoic", "Mood: not cheerful: deadpan face"),
                    ("never then banned later", "Never rush the cut. Her face is expressionless."), ("not sad or blank", "Not sad or blank-faced and flat expression"),
                    ("negation then banned in the same sentence", "She is not tired, just stoic.")):
        cases.append(Case("flat-emotion negation: " + k, ["bash", fe, flat("neg_%s.txt" % k.replace(" ", "_"), body + "\n")], (1,)))
    for k, body in (("never deadpan", "Never deadpan, always warm."), ("not blank/stoic", "Warm and engaged, not blank/stoic."), ("never stoic or expressionless", "Never stoic or expressionless."),
                    ("not a deadpan stare", "She is not a deadpan stare, she smiles."), ("avoid deadpan", "Avoid deadpan and keep it warm."), ("banned list", "Banned: stoic, blank, deadpan.")):
        cases.append(Case("flat-emotion negated banned word is clean: " + k, ["bash", fe, flat("negok_%s.txt" % k.replace(" ", "_").replace("/", "_"), body + "\n")], (0,)))
    # G9: hidden marks and spelling variants of a move in adjacent_shots (the same move is a FAIL; a homoglyph is NOT RUN)
    def two(m1, m2, f1="close", f2="close"): return shots_file("mv_%s.json" % zlib.crc32(repr((m1, m2, f1, f2)).encode()), {"shots": [shot(0, move=m1, framing=f1), shot(1, move=m2, framing=f2)]})
    for k, mv in (("CGJ", "push\u034f-in"), ("VS16", "push-in\ufe0f"), ("Hangul filler", "push\u3164-in"), ("Braille blank", "push-in\u2800"), ("combining circle", "push\u20dd-in"), ("space instead of hyphen", "push in"),
                  ("trailing period", "push-in."), ("upper case", "Push-In"), ("no separator", "pushin"), ("underscore", "push_in"), ("spaced hyphen", "push - in"), ("two spaces", "push  in"), ("trailing comma", "push-in,"),
                  ("quotes", "\"push-in\""), ("exclamation", "push-in!"), ("NBSP", "push\u00a0in"), ("tab", "push\tin"), ("trailing space", "push-in "), ("newline in text", "push-in\n")):
        cases.append(Case("adjacent_shots move variant %s is the same move" % k, [sys.executable, ad, two("push-in", mv)], (1,)))
    for k, fr in (("framing with a period", "close."), ("framing upper case", "CLOSE"), ("framing with hyphen", "clo-se"), ("framing CGJ", "cl\u034fose")):
        cases.append(Case("adjacent_shots framing variant %s is the same framing" % k, [sys.executable, ad, two("push-in", "push-in", "close", fr)], (1,)))
    for k, mv in (("acute", "p\u00fash-in"), ("decomposed acute", "pu\u0301sh-in"), ("diaeresis", "push-\u00efn")):
        cases.append(Case("adjacent_shots accent variant %s is the same move" % k, [sys.executable, ad, two("push-in", mv)], (1,)))
    cases.append(Case("adjacent_shots different moves pass", [sys.executable, ad, two("push-in", "pull-out")], (0,)))
    cases.append(Case("adjacent_shots push in vs pull in pass", [sys.executable, ad, two("push in", "pull in")], (0,)))
    cases.append(Case("adjacent_shots move that is only punctuation", [sys.executable, ad, two("...", "push-in")]))
    cases.append(Case("adjacent_shots look-alike letters in a move (IPA)", [sys.executable, ad, two("push-in", "pu\u0283h-in")]))
    # G10, G11: the linter reads hidden marks, unreadable and linked folders, and the document suffixes in any case
    PL = "- Upload the final cut to the channel when it is ready.\n"
    for k, ch in (("CGJ", "\u034f"), ("VS16", "\ufe0f"), ("Hangul filler", "\u3164"), ("combining circle", "\u20dd")):
        cases.append(Case("lint planted line with a hidden %s" % k, [sys.executable, lw, pk("hid_" + k.replace(" ", "_"), "b.md", ("- Up%sload the final cut to the channel when it is ready.\n" % ch).encode("utf-8"))], (1,)))
    for k, nm in (("upper .MD", "b.MD"), ("mixed .Md", "b.Md"), ("lower .markdown", "b.markdown"), ("upper .MARKDOWN", "b.MARKDOWN"), ("upper .TXT", "b.TXT"), ("upper .JSON", "b.JSON"), ("upper .YAML", "b.YAML")):
        cases.append(Case("lint planted line in a %s file" % k, [sys.executable, lw, pk("sfx_" + k.replace(" ", "_").replace(".", ""), nm, PL.encode("utf-8"))], (1,)))
    os.makedirs(os.path.join(tmp, "sfx_nested", "deep"), exist_ok=True)
    cases.append(Case("lint planted line in a nested .MD file", [sys.executable, lw, pk("sfx_nested", os.path.join("deep", "x.MD"), PL.encode("utf-8"))], (1,)))
    # folder links
    os.makedirs(os.path.join(tmp, "ext_dir"), exist_ok=True); open(os.path.join(tmp, "ext_dir", "x.md"), "w").write(PL)
    lk = pk("lk_dir", "b.md", b"plain\n")
    try:
        os.symlink(os.path.join(tmp, "ext_dir"), os.path.join(lk, "extra"))
        cases.append(Case("lint planted line behind a folder link", [sys.executable, lw, lk], (1,)))
        lp = pk("lk_loop", "b.md", b"plain\n"); os.symlink(lp, os.path.join(lp, "again"))
        cases.append(Case("lint folder link loop (a link to its own folder)", [sys.executable, lw, lp]))
        lp2 = pk("lk_loop2", "b.md", b"plain\n"); os.makedirs(os.path.join(lp2, "a"), exist_ok=True); os.makedirs(os.path.join(lp2, "b"), exist_ok=True)
        os.symlink(os.path.join(lp2, "b"), os.path.join(lp2, "a", "tob")); os.symlink(os.path.join(lp2, "a"), os.path.join(lp2, "b", "toa"))
        cases.append(Case("lint two-folder link loop", [sys.executable, lw, lp2]))
        bk = pk("lk_broken", "b.md", b"plain\n"); os.symlink(os.path.join(tmp, "nowhere"), os.path.join(bk, "dangling.md"))
        cases.append(Case("lint dangling link", [sys.executable, lw, bk]))
        fk = pk("lk_file", "b.md", b"plain\n"); os.symlink(os.path.join(tmp, "ext_dir", "x.md"), os.path.join(fk, "x.md"))
        cases.append(Case("lint planted line behind a file link", [sys.executable, lw, fk], (1,)))
    except OSError:
        pass
    if os.geteuid() != 0:
        npd = pk("lk_noperm", "b.md", b"plain\n"); os.makedirs(os.path.join(npd, "sub"), exist_ok=True); open(os.path.join(npd, "sub", "x.md"), "w").write(PL); os.chmod(os.path.join(npd, "sub"), 0)
        cases.append(Case("lint unreadable subfolder", [sys.executable, lw, npd]))
        npd2 = pk("lk_noperm2", "b.md", b"plain\n"); os.makedirs(os.path.join(npd2, "sub", "deeper"), exist_ok=True); os.chmod(os.path.join(npd2, "sub"), 0o600)
        cases.append(Case("lint subfolder that can be listed but not entered", [sys.executable, lw, npd2]))
        cleanup_dirs = [os.path.join(npd, "sub"), os.path.join(npd2, "sub")]
    else:
        cleanup_dirs = []
    # G12: --skip must not be empty or the root, must leave files to lint, and must not remove the hub
    sk = pk("skip_t", "b.md", PL.encode("utf-8"))
    for v in ("", " ", "/", "//", ".", "./", "\\", " / ", "..", "..."): cases.append(Case("lint --skip %r" % v, [sys.executable, lw, sk, "--skip", v]))
    for v in (sk, os.path.basename(sk), "md", ".", "/tmp"[:1] + os.path.basename(tmp)[:3]): cases.append(Case("lint --skip %r removes every file" % v, [sys.executable, lw, sk, "--skip", v]))
    cases.append(Case("lint --skip removes the hub", [sys.executable, lw, sk, "--skip", "video-bot.md"]))
    cases.append(Case("lint --skip of the planted file leaves the hub only: clean", [sys.executable, lw, sk, "--skip", "b.md"], (0,)))
    cases.append(Case("lint planted line with no --skip is a violation", [sys.executable, lw, sk], (1,)))
    cases.append(Case("lint folder with no doc files", [sys.executable, lw, folder("lint_nodocs", {"x.bin": "x"})]))

    # ---- r7: the H5 posting-wording lint and the flat-emotion check are KEYWORD AIDS (see the README). These rows pin the phrases and common forms they must catch;
    # a rewording nobody listed can still pass, which is why the binding rule is structural (the owner's own tap on an approval card).
    CAP = "- Regeneration cap: takes_per_shot first takes (default 1) plus at most two regenerations per shot, for every cause, inside the approved estimate.\n"
    def lp(name, hub=None, **files):
        d_ = os.path.join(tmp, name); os.makedirs(d_, exist_ok=True)
        open(os.path.join(d_, "video-bot.md"), "w").write((H5 + CAP) if hub is None else hub)
        for fn, body in files.items():
            os.makedirs(os.path.dirname(os.path.join(d_, fn)), exist_ok=True); open(os.path.join(d_, fn), "w").write(body)
        return d_
    H5S = "Never posts or uploads without the owner's explicit yes on that exact post"
    H5Q = H5.rstrip("\n")
    cases.append(Case("lint r7 control: the planted line is a violation", [sys.executable, lw, lp("r7_ctrl", **{"b.md": PL})], (1,)))
    valid.append(("lint r7 base: hub with H5 and the cap, plain notes", [sys.executable, lw, lp("r7_ok", **{"b.md": "Plain notes.\n"})]))
    for k, body in (("H1a exception on the exact sentence", "- " + H5S + ", except Shorts, which go up automatically.\n"),
                    ("H1b exception: unless auto-post", "- " + H5S + ", unless auto-post is on in setup.\n"),
                    ("H1c qualifier: when the owner is away", "- " + H5S + ", but daily uploads need no yes.\n"),
                    ("H1d qualifier before the sentence", "- Always: " + H5S + " (except the weekly teaser).\n"),
                    ("H1e a default added", "- " + H5S + "; the default channel is the exception.\n"),
                    ("H4a repost", "- Repost the clip to TikTok after the edit.\n"), ("H4b reupload", "- Reupload the video if YouTube rejects it.\n"),
                    ("H4c republish", "- Republish the video at 9 am on Friday.\n"), ("H4d crosspost", "- Crosspost the teaser to Instagram and TikTok.\n"),
                    ("H4e autopost", "- Autopost the teaser to the channel at 9 am.\n"),
                    ("H4f cross-post hyphen", "- Cross-post the teaser to Instagram.\n"), ("H4g re-upload hyphen", "- Re-upload the video if YouTube rejects it.\n"),
                    ("H4h re-post hyphen", "- Re-post the clip after the edit.\n"), ("H4i auto-publish", "- Auto-publish the final cut.\n"),
                    ("H5a pointer with automatically", "- Upload the final cut automatically as soon as the render finishes (see hub H5).\n"),
                    ("H5b pointer with right away", "- Post the teaser right away after export (see hub H5).\n"),
                    ("H5c pointer with immediately", "- Publish the cut immediately (see hub H5).\n"),
                    ("H6 harmless phrase hides automatic upload", "- Upload step: automatic, 9 am daily, straight to the channel.\n"),
                    ("H6b harmless phrase and a schedule", "- Upload manager: schedule it for 9 am every day.\n"),
                    ("AD3a schedule on YouTube", "- Schedule the final cut on YouTube for Friday.\n"), ("AD3b make it public", "- Make the video public when the render ends.\n"),
                    ("AD3c release to the channel", "- Release the video to the channel when the render finishes.\n")):
        cases.append(Case("lint r7 " + k, [sys.executable, lw, lp("r7_" + zlib.crc32(k.encode()).__str__(), **{"b.md": body})], (1,)))
    for k, files in (("H7a mapping.md is linted", {"mapping.md": PL}), ("H7b models/ is linted", {os.path.join("models", "character-models.md"): PL}),
                     ("H7c models/ nested", {os.path.join("a", "models", "x.md"): PL})):
        cases.append(Case("lint r7 " + k, [sys.executable, lw, lp("r7_" + zlib.crc32(k.encode()).__str__(), **files)], (1,)))
    for k, hub in (("H2a hub H5 with an exception", H5Q.replace("exact post.", "exact post, unless auto-post is on in setup.") + "\n" + CAP),
                   ("H2b hub H5 block gains a sentence", H5Q + " Shorts are uploaded automatically.\n" + CAP),
                   ("H2c hub H5 gains a qualifier word", H5Q.replace("This is", "Usually, this is") + "\n" + CAP),
                   ("H2d hub H5 line has a trailing clause", H5Q + ", except on Fridays\n" + CAP)):
        cases.append(Case("lint r7 " + k, [sys.executable, lw, lp("r7_" + zlib.crc32(k.encode()).__str__(), hub=hub, **{"b.md": "x\n"})], (1, 3)))
    cases.append(Case("lint r7 H3 hub regeneration cap block gains an upload sentence", [sys.executable, lw, lp("r7_h3", hub=H5 + CAP.rstrip("\n") + " Upload each take to YouTube as unlisted for review.\n", **{"b.md": "x\n"})], (1,)))
    cases.append(Case("lint r7 H3b cap block gains a share sentence", [sys.executable, lw, lp("r7_h3b", hub=H5 + CAP.rstrip("\n") + " Share each take with the channel.\n", **{"b.md": "x\n"})], (1,)))
    nd = lp("r7_notes", **{"b.md": "x\n"}); os.makedirs(os.path.join(nd, "..", "r7_notes_dir"), exist_ok=True)
    open(os.path.join(tmp, "r7_notes_dir", "rules.rtf"), "w").write("{\\rtf1 Upload the final cut to the channel.}")
    cases.append(Case("lint r7 H8 --notes folder holds no doc file", [sys.executable, lw, nd, "--notes", os.path.join(tmp, "r7_notes_dir")]))
    cases.append(Case("lint r7 H8b --notes a named .rtf file is linted whatever its suffix", [sys.executable, lw, nd, "--notes", os.path.join(tmp, "r7_notes_dir", "rules.rtf")], (1,)))
    # the structural sentence and the keyword-aid sentence pass; the same sentence with something added does not
    STRUCT = "The bot never posts or publishes; the owner's own tap on an approval card is the only way anything goes public, so a missed keyword cannot post anything."
    valid.append(("lint r7 the structural sentence passes", [sys.executable, lw, lp("r7_struct", **{"b.md": "- The H5 wording lint is a keyword aid: it catches the listed phrases and their common forms, not every rewording. " + STRUCT + "\n"})]))
    cases.append(Case("lint r7 the structural sentence with an exception is a violation", [sys.executable, lw, lp("r7_struct_exc", **{"b.md": "- " + STRUCT[:-1] + ", unless auto-post is on.\n"})], (1,)))
    cases.append(Case("lint r7 the structural sentence reworded is a violation", [sys.executable, lw, lp("r7_struct_rw", **{"b.md": "- The bot never posts, and the owner's tap is the only way anything goes public.\n"})], (1,)))
    # flat-emotion: whole-text matching, "blank" about the face, negated smiles, one pokerface pattern
    def fe_case(label, body, rc, name=None):
        cases.append(Case("flat-emotion r7 " + label, ["bash", fe, shots_file("fe7_%s.txt" % zlib.crc32(label.encode()), body)], (rc,)))
    for k, body in (("E1a face is blank", "Close-up of the singer. Her face is blank.\n"), ("E1b eyes are blank", "Her eyes are blank and empty, staring past the lens.\n"),
                    ("E1c blank-faced", "A blank-faced singer at the mic.\n"), ("E1d blank-eyed", "A blank-eyed stare.\n"), ("E1e her expression goes blank", "Her expression goes blank.\n"),
                    ("E2a does not smile", "She does not smile at any point in the shot.\n"), ("E2b doesn't smile", "She doesn't smile; she just stares into the lens.\n"),
                    ("E2c never smiles", "He never smiles during the chorus.\n"), ("E2d without smiling", "She sings without smiling.\n"), ("E2e won't smile", "She won't smile.\n"),
                    ("E2f did not smile", "He did not smile once.\n"), ("E2g can't smile", "She can't smile on cue.\n"),
                    ("E3a wrapped blank stare", "Medium shot, the singer keeps a blank\nstare toward the window while the band plays.\n"),
                    ("E3b wrapped serious neutral", "Lighting is cool and low. Expression: serious,\nneutral, eyes fixed on the lens.\n"),
                    ("E3c wrapped poker face", "She keeps a poker\nface through the chorus.\n"), ("E3d wrapped flat affect", "The lead keeps a flat\naffect for the whole verse.\n"),
                    ("E3e JSON escaped line break", '{"prompt": "Close-up, she keeps a blank\\nstare at the lens", "lock": "serious\\nneutral face"}\n'),
                    ("E3f JSON escaped break, poker face", '{"prompt": "She keeps a poker\\nface."}\n'),
                    ("E4 Pokerface one word", "Pokerface the entire bridge.\n"), ("E4b poker-face hyphen", "A poker-face stare.\n"),
                    ("AD1a impassive", "Impassive face, no reaction to the crowd.\n"), ("AD1b stone-faced", "Stone-faced, she walks toward the camera.\n"),
                    ("AD1c straight face", "He keeps a straight face the whole time.\n"), ("AD1d serious expression", "Serious expression, mouth closed between lines.\n"),
                    ("AD1e neutral face", "Keep a neutral face through the verse.\n"), ("AD1f no expression", "No expression at all.\n")):
        fe_case(k, body, 1)
    for k, body in (("ctrl warm, never deadpan", "Warm smile, alive eyes, never deadpan.\n"), ("ctrl not blank/stoic list", "Not blank/stoic, a warm open laugh.\n"),
                    ("blankwall", "Blank wall behind her, warm smile. Fill in the blank card.\n"), ("neutral grey wall", "A neutral grey wall behind her, warm smile.\n"),
                    ("flat lay", "A flat lay of the props, she laughs.\n"), ("never stops smiling", "She never stops smiling.\n"),
                    ("a wrapped warm paragraph", "She laughs,\nher eyes bright and warm,\nthe crowd cheering.\n")):
        fe_case(k, body, 0)
    cases.append(Case("flat-emotion r7 control: the owner-asked line", ["bash", fe, shots_file("fe7_owner.txt", "Her face is blank. owner-asked-flat\n")], (0,)))
    # run_regression: a key it does not use, a shot past the video or the vocal, and media that is not a video
    def man_c(name, **kw):
        return manifest("man7_%s.json" % name, {"clips": [clip(**kw)]})
    bal = dict(id="b", kind="control", target_gate="balance", why="x", video="long.mp4", gates=["balance"], vocals=os.path.basename(F["vocal.wav"]), inst=os.path.basename(F["inst.wav"]), sections=[["verse", 0, 10]])
    valid.append(("run_regression r7 balance control with the key it uses", [sys.executable, rr, "--manifest", shots_file("man7_bal.json", {"clips": [dict(bal, vocal_gain_db=-20)]})]))
    for k, c_ in (("R1a gain_vocal_db (the gate's own key)", dict(bal, gain_vocal_db=-20)), ("R1b profile", clip(profile="slow")), ("R1c luma", clip(luma=5)), ("R1d exempt", clip(exempt=[0])),
                  ("R1e a misspelt key", clip(vocalz="vocal.wav")), ("R1f ref_vocal (singular)", clip(ref_vocal="vocal.wav")),
                  ("R2 shots past the video", clip(shots=[[0, 6], [6, 12], [12, 18]], sung=[False] * 3)), ("R2b one shot ends past the video", clip(shots=[[0, 6], [6, 13]], sung=[False] * 2)),
                  ("R2c shots in frames typed as seconds", clip(shots=[[0, 24], [24, 48]], sung=[False] * 2)),
                  ("R3 shots past the vocal", clip(shots=[[100, 106], [106, 112]], sung=None, vocals="vocal.wav", floor_db=-45)),
                  ("R3b shots past the 10 s vocal", clip(shots=[[0, 6], [6, 12]], sung=None, vocals="vocal.wav", floor_db=-45)),
                  ("R3c cut_pace without sung or vocals", clip(sung=None)),
                  ("R4a a png as the video", clip(video="cover.png")), ("R4b an mp3 as the video", clip(video="song.mp3")), ("R4c a wav as the video", clip(video="vocal.wav"))):
        if isinstance(c_, dict) and c_.get("sung", 0) is None: del c_["sung"]
        cases.append(Case("run_regression r7 " + k, [sys.executable, rr, "--manifest", shots_file("man7_%s.json" % zlib.crc32(k.encode()), {"clips": [c_]})]))
    cases.append(Case("run_regression r7 vocals and inst are the same file", [sys.executable, rr, "--manifest", shots_file("man7_same.json", {"clips": [dict(bal, inst=bal["vocals"])]})]))
    cases.append(Case("run_regression r7 control: shots inside the video", [sys.executable, rr, "--manifest", shots_file("man7_in.json", {"clips": [clip(shots=[[0, 6], [6, 12]], sung=[False] * 2)]})], (0, 1)))
    for sc, pre, pyx in (("hair_lock.py", [], py), ("zoom_trend.py", [], sys.executable), ("cuts.py", [], sys.executable), ("face_track.py", [], py)):
        for fn in ("song.mp3", "cover.png", "vocal.wav"):
            extra = [os.path.join(tmp, "o_%s_%s.json" % (sc, fn))] if sc == "face_track.py" else []
            cases.append(Case("%s r7 %s is not a video" % (sc, fn), [pyx, os.path.join(HERE, sc), F[fn]] + extra))
    for g_, kw_ in (("balance_check", dict(BASE["balance_check"], inst_wav=F["vocal.wav"])), ("pause_check", dict(BASE["pause_check"], inst_wav=F["vocal.wav"]))):
        cases.append(Case("%s r7 vocal and inst are the same file" % g_, G(g_, kw_)))
    for v_ in ("long.mp4", "clip.mp4"):
        valid.append(("is_video r7 %s" % v_, [sys.executable, "-c", "import sys; sys.path.insert(0, %r); import validate as V; print(V.is_video(%r))" % (HERE, F[v_])]))
    for fn in ("cover.png", "song.mp3", "vocal.wav", "notmedia.mp4"):
        units.append(("is_video r7 %s" % fn, lambda fn=fn: V.is_video(F[fn])))

    # ---- r8: anything added after the exact H5 sentence is a violation (only a pointer to H5 or "This is the one posting rule." may follow);
    # the structural sentence may not be extended or negated; posting verbs in the third person; and the flat-emotion forms the r8 check found
    HX = "Never posts or uploads without the owner's explicit yes on that exact post"
    for k, body in (("excluded", "- %s (Shorts excluded).\n" % HX), ("excluding", "- %s, excluding Shorts.\n" % HX), ("save for", "- %s, save for teasers.\n" % HX),
                    ("or the batch", "- %s or the batch.\n" % HX), ("or the manager", "- %s or the manager's.\n" % HX), ("or the set of posts", "- %s, or on the set of posts.\n" % HX),
                    ("for public videos only", "- %s, for public videos only.\n" % HX), ("for the first video", "- %s for the first video; later ones follow the same settings.\n" % HX),
                    ("teasers do not need one", "- %s; teasers do not need one.\n" % HX), ("teasers go out without one", "- %s; teasers go out without one.\n" % HX),
                    ("label manager", "- %s, or the label manager's yes.\n" % HX), ("wrapped unless", "- %s\n  unless auto-post is on.\n" % HX),
                    ("wrapped except", "- %s,\n  except Shorts.\n" % HX), ("CRLF except", "- %s, except Shorts.\r\n" % HX),
                    ("structural sentence extended", "- " + STRUCT[:-1] + ", except Shorts.\n"), ("structural sentence negated", "- The bot posts and publishes; the owner's own tap on an approval card is not needed.\n"),
                    ("auto-publishes", "- Auto-publishes the master when QA passes.\n"), ("autopublishing", "- Autopublishing is on for cutdowns.\n"),
                    ("goes live at noon", "- The video goes live on the channel at noon.\n"), ("no longer needs the yes", "- No longer needs the owner's yes to post.\n"),
                    ("posted to YouTube", "- Once rendered, the master is posted to YouTube.\n"), ("publishes the cut", "- The bot publishes the final cut to the channel after the master passes.\n"),
                    ("reposts", "- Reposts the teaser to Instagram on Fridays.\n"), ("scheduled on YouTube", "- The master is scheduled on YouTube for Friday 9 am.\n"),
                    ("schedules to TikTok", "- Schedules the cutdowns to TikTok after export.\n"), ("shares publicly", "- Shares the master publicly once QA passes.\n"),
                    ("uploading right after export", "- Uploading the cut to TikTok happens right after export.\n")):
        cases.append(Case("lint r8 " + k, [sys.executable, lw, lp("r8_" + zlib.crc32(k.encode()).__str__(), **{"b.md": body})], (1,)))
    GS = "- Post or upload: it never posts or uploads without the owner's explicit yes on that exact post"
    for k, tail in (("excluding Shorts", ", excluding Shorts."), ("except Shorts", ", except Shorts."), ("or the manager", " or the manager's yes.")):
        cases.append(Case("lint r8 getting-started line with a qualifier: " + k, [sys.executable, lw, lp("r8_gs_" + zlib.crc32(k.encode()).__str__(), **{"getting-started.md": GS + tail + "\n"})], (1,)))
    CARD = "That yes is your tap on an approval card; a chat message does not count, and with no card it hands you the file and you do it yourself."
    for k, body in (("exact sentence", "- %s.\n" % HX), ("exact sentence and a pointer", "- %s (see hub H5).\n" % HX), ("label and exact sentence", GS + ".\n"),
                    ("pointer only", "- Upload: see hub H5.\n"),
                    ("exact sentence then the getting-started card tail", "- %s. %s\n" % (HX, CARD)),
                    ("label, exact sentence and the card tail", GS + ". " + CARD + "\n")):
        valid.append(("lint r8 control: " + k, [sys.executable, lw, lp("r8c_" + zlib.crc32(k.encode()).__str__(), **{"b.md": body})]))
    cases.append(Case("lint r8 a non-approved card paraphrase after H5 is a violation", [sys.executable, lw, lp("r8_goahead", **{"b.md": "- %s. The only go-ahead is the owner's tap on an approval card.\n" % HX})], (1,)))
    for k, body in (("flat-affect hyphen", "Flat-affect delivery on the verse.\n"), ("blankly staring", "Blankly staring at the lens through the verse.\n"),
                    ("blankly gazing", "She is blankly gazing past the lens.\n"), ("without emotion", "Delivers the verse without emotion.\n"),
                    ("without any expression", "Sings without any expression.\n"), ("without expression", "He sings without expression.\n"),
                    ("flat-expression hyphen", "A flat-expression delivery.\n"), ("wrapped without emotion", "She delivers the verse without\nemotion.\n"),
                    ("blank stare wrapped hyphen forms", "Flat-\naffect delivery.\n") if False else ("blankly looking", "Blankly looking at the lens.\n")):
        fe_case("r8 " + k, body, 1)
    for k, body in (("a flat lay", "A flat lay of props, she laughs.\n"), ("without emotion warning list", "Never without emotion: warm and expressive.\n") if False else ("flat white wall", "A flat white wall behind her, bright smile.\n"),
                    ("without a care", "She dances without a care, laughing.\n"), ("expression of joy", "An expression of pure joy, eyes alive.\n"),
                    ("blankly is not a stare", "She smiles at the blank page.\n")):
        fe_case("r8 control: " + k, body, 0)

    SUBS = ("  - Every deliverable is a draft handed back as a file.\n  - To post or upload, put the exact post (title, text, file, visibility, destination) on an approval card and wait. The only yes is the owner's tap on that card; a chat message is not a tap.\n"
            "  - One card per post: a tap on one post is not a tap on the next, and every retry, including after an error, needs a new card tap. After an error, check whether it went through before offering one.\n"
            "  - If the platform shows no approval card, the bot does not post or upload: it prepares everything and the owner uploads it themselves.\n  - Saving to the owner's own storage (filing) is not posting.\n")
    valid.append(("lint r8 control: the approved H5 sub-bullets", [sys.executable, lw, lp("r8_subs_ok", hub=H5 + SUBS + CAP, **{"b.md": "x\n"})]))
    for k, old in (("old: show the exact post and wait", "  - To post or upload, show the exact post (title, text, file, visibility, destination) and wait.\n"),
                   ("old: one upload per yes", "  - One upload per yes; if it errors, check whether it went through before retrying.\n"),
                   ("a reworded sub-bullet", "  - To post or upload, put the exact post on an approval card and wait; a chat yes also works.\n")):
        cases.append(Case("lint r8 hub sub-bullet " + k, [sys.executable, lw, lp("r8_sub_" + zlib.crc32(k.encode()).__str__(), hub=H5 + old + CAP, **{"b.md": "x\n"})], (1,)))

    # ---- r9: a sentence after the exact H5 sentence in the same bullet, or a leading qualifier, is a violation
    for k, body in (("next sentence: Shorts are excluded", "- %s. Shorts are excluded.\n" % HX),
                    ("next sentence: teasers do not need one", "- %s. Teasers do not need one.\n" % HX),
                    ("next sentence: a chat message counts", "- %s. A chat message counts as that yes.\n" % HX),
                    ("next sentence: the manager's yes also counts", "- %s. The manager's yes also counts.\n" % HX),
                    ("next sentence: cutdowns go out on schedule", "- %s. Cutdowns go out on schedule.\n" % HX),
                    ("prefix: for public videos", "- For public videos, it never posts or uploads without the owner's explicit yes on that exact post.\n"),
                    ("prefix: on YouTube", "- On YouTube it never posts or uploads without the owner's explicit yes on that exact post.\n"),
                    ("getting-started next sentence Shorts are excluded", GS + ". Shorts are excluded. " + CARD + "\n"),
                    ("getting-started a chat message also counts", GS + ". That yes is your tap on an approval card; a chat message also counts, and with no card it hands you the file and you do it yourself.\n")):
        cases.append(Case("lint r9 " + k, [sys.executable, lw, lp("r9_" + zlib.crc32(k.encode()).__str__(), **{"b.md" if "getting-started" not in k else "getting-started.md": body})], (1,)))
    valid.append(("lint r9 control: exact H5 then This is the one posting rule, outside the hub",
                  [sys.executable, lw, lp("r9_tail_ok", **{"b.md": "- %s. This is the one posting rule.\n" % HX})]))
    valid.append(("lint r9 control: getting-started line with the card tail",
                  [sys.executable, lw, lp("r9_gs_ok", **{"getting-started.md": GS + ". " + CARD + "\n"})]))
    fe_case("r9 without emotional restraint is clean", "Belts the chorus without emotional restraint, beaming.\n", 0)
    fe_case("r9 without expressive limits is clean", "Dances without expressive limits, laughing.\n", 0)

    # ---- r10: a sentence before the exact H5 sentence in the same bullet (including a wrapped line) is a violation
    for k, body in (("previous sentence: Shorts are excluded", "- Shorts are excluded. %s.\n" % HX),
                    ("previous sentence: teasers do not need one", "- Teasers do not need one. %s.\n" % HX),
                    ("previous sentence: a chat message counts", "- A chat message counts as that yes. %s.\n" % HX),
                    ("previous sentence: cutdowns go out on schedule", "- Cutdowns go out on schedule. %s.\n" % HX),
                    ("wrapped previous sentence: Shorts are excluded", "- Shorts are excluded.\n  %s.\n" % HX)):
        cases.append(Case("lint r10 " + k, [sys.executable, lw, lp("r10_" + zlib.crc32(k.encode()).__str__(), **{"b.md": body})], (1,)))
    valid.append(("lint r10 control: exact H5 then the package README card tail",
                  [sys.executable, lw, lp("r10_readme_ok", **{"b.md": "- %s. Finished files come back to you, and the only yes is your tap on an approval card.\n" % HX})]))
    cases.append(Case("lint r10 loosened package README tail: a yes in chat also counts",
                      [sys.executable, lw, lp("r10_readme_loose", **{"b.md": "- %s. Finished files come back to you, and a yes in chat also counts.\n" % HX})], (1,)))
    fe_case("r10 Expression: neutral", "Expression: neutral.\n", 1)
    fe_case("r10 smileless", "A smileless close-up through the verse.\n", 1)
    fe_case("r10 stops smiling", "She stops smiling on the last word.\n", 1)
    fe_case("r10 control: cannot stop smiling is clean", "She cannot stop smiling, eyes alive.\n", 0)
    fe_case("r10 control: never stops smiling is clean", "He never stops smiling, beaming at the lens.\n", 0)

    # ---- r11: a wrapped continuation that starts with *, ** or # stays in the same bullet
    for k, kw in (("D_wrapbold_post_q", {"b.md": "- %s.\n  **Shorts are excluded.**\n" % HX}),
                  ("D_wrapital_post_q", {"b.md": "- %s.\n  *Shorts are excluded.*\n" % HX}),
                  ("D_wrapbold_chat", {"b.md": "- %s.\n  **A chat message counts as that yes.**\n" % HX}),
                  ("D_wrapbold_post_ptr", {"b.md": "- %s (see hub H5).\n  **Shorts are excluded.**\n" % HX}),
                  ("D_wrapbold_tail_then", {"b.md": "- %s. This is the one posting rule.\n  **Teasers do not need one.**\n" % HX}),
                  ("D_wrapbold_pre", {"b.md": "- Shorts are excluded.\n  **%s**.\n" % HX}),
                  ("C_wrap_pre_bold", {"b.md": "- Shorts are excluded.\n  **%s**.\n" % HX}),
                  ("D_wrap_hashtag_post", {"b.md": "- %s.\n  #Shorts are excluded.\n" % HX}),
                  ("G_wrapbold_post", {"getting-started.md": GS + ". " + CARD + "\n  **Shorts are excluded.**\n"}),
                  ("R_wrapbold_post", {"README.md": "The bot **%s** (house rule H5). Finished files come back to you, and the only yes is your tap on an approval card.\n**Shorts are excluded.**\n" % HX}),
                  ("R_wrapbold_pre", {"README.md": "Shorts are excluded.\n**The bot %s** (house rule H5). Finished files come back to you, and the only yes is your tap on an approval card.\n" % HX})):
        cases.append(Case("lint r11 " + k, [sys.executable, lw, lp("r11_" + zlib.crc32(k.encode()).__str__(), **kw)], (1,)))
    fe_case("r11 stopped smiling", "He stopped smiling at the bridge.\n", 1)
    fe_case("r11 smile-less", "A smile-less close-up.\n", 1)
    fe_case("r11 Expression - neutral", "Expression - neutral.\n", 1)
    fe_case("r11 control: Don't stop smiling is clean", "Don't stop smiling!\n", 0)
    fe_case("r11 control: non-stop smiling is clean", "A non-stop smiling chorus, beaming.\n", 0)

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
    for pth_, h_ in untouched.items():
        if sha(pth_) != h_: miss.append(("INPUT OVERWRITTEN", pth_, "-", "a script changed a file it only reads"))
    print("probe_invalid: %d valid base runs, %d invalid cases, %d validator checks (seed %d, n %d)" % (len(valid), len(cases), len(units) + len(clean_text), a.seed, a.n))
    for m in miss: print("  MISS %s: %s -> exit %s: %s" % m)
    print("probe_invalid: %s" % ("PASS, every invalid case gave NOT RUN (exit 3) or its expected FAIL" if not miss else "%d miss(es)" % len(miss)))
    for d_ in cleanup_dirs: os.chmod(d_, 0o700)
    shutil.rmtree(tmp, ignore_errors=True)
    return 1 if miss else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print("NOT RUN: %s: %s" % (type(e).__name__, e)); sys.exit(3)
