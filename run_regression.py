#!/usr/bin/env python3
"""run_regression.py: run the QA gates on a regression set you supply.

Pass rule: each failure clip must FAIL its target gate; each control must PASS every
gate run on it (N/A means the gate cannot judge this clip, and is not a failure).

This repository does not ship a regression set. Point --manifest at your own
manifest.json (a "clips" list). Each clip is a dict with at least:
  id, kind ("failure" or "control"), target_gate, why, video, and the fields
  that gate needs (for example vocals, words, shots, inst, sections).
Every file a clip names (video, vocals, inst, ref_inst, ref_vocals, face_json) is a path relative to the manifest's folder: it must exist,
must stay inside that folder (no .. part, no absolute path, no link out of it), and video must pass ffprobe as a video. A face_json you name
is read, never written. Without one, the face track is made in a temporary folder and thrown away; no input file is ever overwritten.
The manifest, the tolerances file and every JSON input are read strictly (no duplicate keys, no NaN or Infinity, the right top-level type);
a --tol file is held to the same ranges as qa/tolerances.json.

Usage:
  python3 run_regression.py --manifest path/to/manifest.json [--only ID] [--tol qa/tolerances.json]
                            [--qc-script path/to/optional_qc.sh]
Exit 0 if every expectation is met, 1 if at least one miss, 3 (NOT RUN) if the runner cannot start, the manifest or a usage error is invalid, or any gate could not run.
"""
import json, os, sys, subprocess, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
QA = os.path.join(HERE, "qa")
sys.path.insert(0, QA)


ALLOWED_KEYS = {"id", "kind", "target_gate", "why", "gates", "video", "vocals", "inst", "ref_inst", "ref_vocals", "face_json",
                "words", "floor_db", "bpm", "sections", "ref_offset_s", "vocal_gain_db", "shots", "sung", "scenes"}


def not_run(reason):
    print(json.dumps({"verdict": "NOT RUN", "reason": reason}))
    return 3


def main():
    import validate as V_
    ap = V_.strict_parser(
        description="Run Music Video Studio QA gates against a user-supplied regression manifest."
    )
    ap.add_argument("--manifest", required=True, help="path to a manifest.json with a clips list")
    ap.add_argument("--only", help="run only clips whose id contains this string")
    ap.add_argument("--tol", help="tolerances.json (default: qa/tolerances.json)")
    ap.add_argument("--qc-script", help="optional extra QC script; each clip's video is passed as argv[1]")
    ap.add_argument("--self-test", action="store_true", help="run zoom_trend.py and adjacent_shots.py --self-test first")
    a = V_.parse_strict(ap)

    try:
        import gates
    except Exception as e:
        return not_run("cannot import qa scripts: %s. Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)" % e)

    if a.tol:
        try:
            gates.TOL = V_.check_tolerances(gates.load_json(a.tol), a.tol)
        except Exception as e:
            return not_run("cannot use tolerances file %s: %s" % (a.tol, e))
    if a.qc_script and not os.path.isfile(a.qc_script):
        return not_run("--qc-script is not a file: %s" % a.qc_script)

    self_ok = True
    extra_lines = []
    if a.self_test:
        for scr in ("zoom_trend.py", "adjacent_shots.py"):
            sp = os.path.join(QA, scr)
            if not os.path.isfile(sp):
                extra_lines.append("%s self-test: NOT RUN (script missing)." % scr)
                self_ok = False
                continue
            r = subprocess.run([sys.executable, sp, "--self-test"], capture_output=True, text=True)
            ok = r.returncode == 0
            self_ok = self_ok and ok
            extra_lines.append("%s self-test: %s: %s." % (scr, (r.stdout.strip().splitlines() or ["(no output)"])[-1], "PASS" if ok else "FAIL"))

    if not os.path.isfile(a.manifest):
        return not_run("manifest is not a file: %s" % a.manifest)
    try:
        man = gates.load_json(a.manifest)
    except Exception as e:
        return not_run("cannot read manifest: %s" % e)
    clips = man.get("clips")
    if not isinstance(clips, list) or not clips:
        return not_run("manifest must be an object with a non-empty clips list")
    base = os.path.dirname(os.path.abspath(a.manifest))
    inputs = [os.path.abspath(a.manifest)] + ([os.path.abspath(a.tol)] if a.tol else [])
    try:
        for c in clips:
            if not isinstance(c, dict):
                raise V_.InvalidInput("each clip must be an object")
            for k in ("id", "kind", "target_gate", "why", "gates", "video"):
                if k not in c:
                    raise V_.InvalidInput("clip %r is missing %s" % (c.get("id"), k))
            V_.is_choice(c["kind"], ("failure", "control"), "kind")
            if not isinstance(c["gates"], list) or not c["gates"] or c["target_gate"] not in c["gates"]:
                raise V_.InvalidInput("clip %r: gates must be a list that includes its target_gate" % c["id"])
            for k in ("video", "vocals", "inst", "ref_inst", "ref_vocals", "face_json"):
                if k in c:
                    c[k] = V_.inside_folder(base, c[k], "clip %r %s" % (c["id"], k))
                    inputs.append(c[k])
            extra = sorted(set(c) - ALLOWED_KEYS)
            if extra:
                raise V_.InvalidInput("clip %r has keys run_regression does not use: %s (allowed: %s)" % (c["id"], extra, sorted(ALLOWED_KEYS)))
            vdur = V_.is_video(c["video"], "clip %r video" % c["id"])
            if "shots" in c:
                V_.pairs(c["shots"], "clip %r shots" % c["id"], vdur)
            if "cut_pace" in c["gates"]:
                if "shots" not in c:
                    raise V_.InvalidInput("clip %r: cut_pace needs shots" % c["id"])
                if "sung" in c:
                    if not isinstance(c["sung"], list) or len(c["sung"]) != len(c["shots"]) or not all(isinstance(x, bool) for x in c["sung"]):
                        raise V_.InvalidInput("clip %r: sung must be one true/false per shot" % c["id"])
                elif "vocals" not in c or "floor_db" not in c:
                    raise V_.InvalidInput("clip %r: cut_pace needs sung, or vocals and floor_db to work it out" % c["id"])
            if "floor_db" in c:
                V_.in_range(c["floor_db"], -90, -10, "floor_db")
            if "bpm" in c:
                V_.in_range(c["bpm"], 30, 300, "bpm")
        for c in clips:
            # a shot that starts or ends after the vocal track ends has no vocal to judge it by: NOT RUN, never a quiet PASS
            if "cut_pace" in c["gates"] and "sung" not in c:
                _e, act = gates.vocal_activity(c["vocals"], c["floor_db"])
                vend = len(act) * 0.02
                late = [s for s in c["shots"] if s[1] > vend + 0.25]
                if late:
                    raise V_.InvalidInput("clip %r: shot %s runs past the end of the vocal track (%.2f s)" % (c["id"], late[0], vend))
            if "vocals" in c and "inst" in c and os.path.realpath(c["vocals"]) == os.path.realpath(c["inst"]):
                raise V_.InvalidInput("clip %r: vocals and inst are the same file" % c["id"])
    except V_.InvalidInput as e:
        return not_run(str(e))
    except Exception as e:
        return not_run("cannot read an input: %s" % e)

    tmp = tempfile.TemporaryDirectory(prefix="mvs-face-")
    made = {}

    def face_json(clip):
        """a named face_json is read as it is; otherwise the track is made in the temporary folder, once per clip, never next to an input."""
        if "face_json" in clip:
            return clip["face_json"]
        if id(clip) not in made:
            from face_track import track      # needs mediapipe; imported only by a clip that uses a face gate
            out = V_.safe_output(os.path.join(tmp.name, "face_%d.json" % len(made)), inputs, ("fps", "frames"))
            with open(out, "w") as fh:
                json.dump(track(clip["video"]), fh)
            made[id(clip)] = out
        return made[id(clip)]

    def sung_flags(clip):
        if "sung" in clip:
            return clip["sung"]
        e, act = gates.vocal_activity(clip["vocals"], clip["floor_db"])
        return [bool(act[int(a / 0.02):max(int(b / 0.02), int(a / 0.02) + 1)].mean() >= 0.5) for a, b in clip["shots"]]

    def run_clip(c):
        res = []
        for g in c["gates"]:
            try:
                if g == "mouth_to_vocal":
                    r = gates.mouth_to_vocal(face_json(c), c["vocals"], c["words"], c["floor_db"])
                elif g == "lipsync_quality":
                    r = gates.lipsync_quality(face_json(c), c["words"])
                elif g == "hair_lock":
                    import hair_lock
                    h = hair_lock.run(c["video"], drift_max=gates.TOL["hair_lock"]["drift_max"])
                    r = dict(gate="hair_lock", verdict="N/A" if h["verdict"] == "SKIP" else h["verdict"], reason=h["reason"], evidence={k: h.get(k) for k in ("drift", "curl_median")})
                elif g == "pause":
                    r = gates.pause_check(c["vocals"], c["inst"], c["floor_db"], c["bpm"], [s[1:] for s in c["sections"]], c.get("ref_inst"), c.get("ref_offset_s", 0.0), c.get("ref_vocals"))
                elif g == "balance":
                    r = gates.balance_check(c["vocals"], c["inst"], [tuple(s) for s in c["sections"]], gain_vocal_db=c.get("vocal_gain_db", 0.0))
                elif g == "cut_pace":
                    r = gates.cut_pace(c["shots"], sung_flags(c))
                elif g == "light":
                    r = gates.light_continuity(c["video"], c["shots"], c["scenes"])
                else:
                    r = dict(gate=g, verdict="ERROR", reason="unknown gate")
            except Exception as e:
                r = dict(gate=g, verdict="ERROR", reason=repr(e))
            res.append(r)
        if a.qc_script:
            q = subprocess.run(["bash", a.qc_script, c["video"]], capture_output=True, text=True)
            res.append(dict(gate="qc_script_info", verdict="INFO", reason="exit %s" % q.returncode))
        tgt = next((r for r in res if r["gate"] == c["target_gate"]), None)
        if c["kind"] == "failure":
            ok = tgt is not None and tgt["verdict"] == "FAIL"
        else:
            ok = all(r["verdict"] in ("PASS", "N/A", "INFO") for r in res)
        return dict(id=c["id"], kind=c["kind"], target_gate=c["target_gate"], expected="FAIL" if c["kind"] == "failure" else "PASS",
                    target_verdict=tgt["verdict"] if tgt else None, expectation_met=ok, gates=res, why=c["why"])

    selected = [c for c in clips if not a.only or a.only in c["id"]]
    if not selected:
        return not_run("no clips selected")

    try:
        out = [run_clip(c) for c in selected]
    finally:
        tmp.cleanup()
    lines = [
        "| Clip | Kind | Target gate | Expected | Got | Met | Other gates | Reason (target) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in out:
        tg = next((g for g in r["gates"] if g["gate"] == r["target_gate"]), {"reason": "missing"})
        skip = {r["target_gate"], "qc_script_info"}
        other = ", ".join("%s=%s" % (g["gate"], g["verdict"]) for g in r["gates"] if g["gate"] not in skip)
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["kind"], r["target_gate"], r["expected"], r["target_verdict"],
            "yes" if r["expectation_met"] else "NO", other or "-", tg.get("reason")))
    unrun = [(r["id"], g["gate"]) for r in out for g in r["gates"] if g["verdict"] in ("ERROR", "NOT RUN", "EAR-CHECK")]
    met = sum(1 for r in out if r["expectation_met"])
    lines.append("")
    lines.append("%s of %s expectations met." % (met, len(out)))
    lines.extend(extra_lines)
    print("\n".join(lines))
    if unrun:
        print("NOT RUN: %d gate(s) could not run (ERROR, NOT RUN or EAR-CHECK), first: %s" % (len(unrun), unrun[0])); return 3
    all_ok = (met == len(out)) and self_ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print("NOT RUN: %s: %s" % (type(e).__name__, e)); sys.exit(3)
