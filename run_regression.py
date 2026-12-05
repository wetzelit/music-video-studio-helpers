#!/usr/bin/env python3
"""run_regression.py: run the QA gates on a regression set you supply.

Pass rule: each failure clip must FAIL its target gate; each control must PASS every
gate run on it (N/A means the gate cannot judge this clip, and is not a failure).

This repository does not ship a regression set. Point --manifest at your own
manifest.json (a "clips" list). Each clip is a dict with at least:
  id, kind ("failure" or "control"), target_gate, why, video, and the fields
  that gate needs (for example vocals, words, shots, inst, sections).

Usage:
  python3 run_regression.py --manifest path/to/manifest.json [--only ID] [--tol qa/tolerances.json]
                            [--qc-script path/to/optional_qc.sh]
Exit 0 if every expectation is met, 1 if at least one miss, 3 (NOT RUN) if the runner cannot start, the manifest is invalid, or any gate could not run.
"""
import argparse, json, os, sys, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
QA = os.path.join(HERE, "qa")
sys.path.insert(0, QA)


def not_run(reason):
    print(json.dumps({"verdict": "NOT RUN", "reason": reason}))
    return 3


def main():
    ap = argparse.ArgumentParser(
        description="Run Music Video Studio QA gates against a user-supplied regression manifest."
    )
    ap.add_argument("--manifest", required=True, help="path to a manifest.json with a clips list")
    ap.add_argument("--only", help="run only clips whose id contains this string")
    ap.add_argument("--tol", help="tolerances.json (default: qa/tolerances.json)")
    ap.add_argument("--qc-script", help="optional extra QC script; each clip's video is passed as argv[1]")
    ap.add_argument("--self-test", action="store_true", help="run zoom_trend.py and adjacent_shots.py --self-test first")
    a = ap.parse_args()

    if a.tol:
        os.environ["MVS_TOLERANCES"] = os.path.abspath(a.tol)

    try:
        import gates
    except Exception as e:
        return not_run("cannot import qa scripts: %s. Install with: python3 -m pip install -r requirements.txt (from the root of this helpers repo)" % e)

    if a.tol:
        import gates as gates_mod
        try:
            gates_mod.TOL = gates_mod.load_json(a.tol)
        except Exception as e:
            return not_run("cannot read tolerances file %s: %s" % (a.tol, e))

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
    clips = man.get("clips") if isinstance(man, dict) else None
    if not isinstance(clips, list) or not clips:
        return not_run("manifest must be an object with a non-empty clips list")
    import validate as V_
    try:
        for c in clips:
            if not isinstance(c, dict):
                raise V_.InvalidInput("each clip must be an object")
            for k in ("id", "kind", "target_gate", "why", "gates"):
                if k not in c:
                    raise V_.InvalidInput("clip %r is missing %s" % (c.get("id"), k))
            V_.is_choice(c["kind"], ("failure", "control"), "kind")
            if not isinstance(c["gates"], list) or not c["gates"] or c["target_gate"] not in c["gates"]:
                raise V_.InvalidInput("clip %r: gates must be a list that includes its target_gate" % c["id"])
            if not isinstance(c.get("video", ""), str) or ("video" in c and not os.path.isfile(c["video"])):
                raise V_.InvalidInput("clip %r: video is not a file" % c["id"])
            if "floor_db" in c:
                V_.in_range(c["floor_db"], -90, -10, "floor_db")
            if "bpm" in c:
                V_.in_range(c["bpm"], 30, 300, "bpm")
    except V_.InvalidInput as e:
        return not_run(str(e))

    def face_json(clip):
        from face_track import track      # needs mediapipe; imported only by a clip that uses a face gate
        out = clip.get("face_json") or clip["video"].replace(".mp4", "_face.json")
        if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(clip["video"]):
            json.dump(track(clip["video"]), open(out, "w"))
        return out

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

    out = [run_clip(c) for c in selected]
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
