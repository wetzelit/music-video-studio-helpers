#!/usr/bin/env python3
"""adjacent_shots.py: fail when two adjacent picture shots have the same camera move and framing.

Usage: python3 adjacent_shots.py shots.json
shots.json holds a "shots" list (strict JSON: no duplicate keys, no NaN). Each shot has id, start, end, move, framing, and kind
("picture" or "card"). Title and end cards are skipped, as they are in the cut-pace gate.
Exit 0 = pass, 1 = at least one repeated move-and-framing pair, 3 = NOT RUN (missing, unreadable or invalid input).
A move or framing is compared with case, accents, spaces, hyphens and punctuation ignored ("push in", "push-in." and "Push-In" are one move).

When a middle shot is dropped, re-run this on the shots that are now next to each other.
The list is the current cut, not the old board.
"""
import json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V_

def norm(s):
    """the shared text normalizer (validate.normalize_text), then lower case and single spaces."""
    return re.sub(r"\s+", " ", V_.normalize_text(s or "", "shots text").strip().lower())

def key(s):
    """the comparison key for a move or framing: normalized text with every space, hyphen and punctuation mark dropped, so
    "push-in", "push in", "Push-In." and "pushin" are the same move, and accents are ignored."""
    return "".join(ch for ch in V_.fold_accents(norm(s)) if ch.isalnum())

def kind_of(s):
    """"picture" (default) or "card", after the shared normalizer; anything else is NOT RUN."""
    k = norm(s.get("kind") or "picture")
    if k not in ("picture", "card"):
        raise V_.InvalidInput("shot %s: kind must be picture or card, got %r" % (s.get("id"), s.get("kind")))
    return k

def check(shots):
    """Return a list of (left_id, right_id, move, framing) failures."""
    pics = [s for s in shots if kind_of(s) != "card"]
    pics = sorted(pics, key=lambda s: float(s.get("start", 0)))
    bad = []
    for a, b in zip(pics, pics[1:]):
        move, fr = key(a.get("move")), key(a.get("framing"))
        if move and fr and move == key(b.get("move")) and fr == key(b.get("framing")):
            bad.append((a.get("id"), b.get("id"), norm(a.get("move")), norm(a.get("framing"))))
    return bad

def self_test():
    fail_planted = {
        "shots": [
            {"id": "A", "start": 0, "end": 3, "move": "slow push-in", "framing": "waist-up, three-quarter", "kind": "picture"},
            {"id": "B", "start": 3, "end": 7, "move": "slow push-in", "framing": "waist-up, three-quarter", "kind": "picture"},
            {"id": "END", "start": 7, "end": 10, "move": "static", "framing": "title card", "kind": "card"},
        ]
    }
    pass_one = {
        "shots": [
            {"id": "shot-c", "start": 0, "end": 4, "move": "slow push-in", "framing": "waist-up, three-quarter", "kind": "picture"},
            {"id": "END", "start": 4, "end": 7, "move": "static", "framing": "title card", "kind": "card"},
        ]
    }
    pass_diff = {
        "shots": [
            {"id": "A", "start": 0, "end": 3, "move": "slow push-in", "framing": "waist-up, three-quarter", "kind": "picture"},
            {"id": "B", "start": 3, "end": 6, "move": "locked off", "framing": "waist-up, three-quarter", "kind": "picture"},
        ]
    }
    assert check(fail_planted["shots"]), "planted repeated push-in must fail"
    assert not check(pass_one["shots"]), "one picture shot plus a card must pass"
    assert not check(pass_diff["shots"]), "same framing with a different move must pass"
    return "self-test: 1 planted fail and 2 clean controls: PASS"

if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] in ("-h", "--help"):
            print(__doc__ or "")
            print("Usage: adjacent_shots.py <shots.json> | --self-test")
            sys.exit(0)
        if len(sys.argv) == 1:
            print("NOT RUN: pass a shots.json file (or --self-test)"); sys.exit(3)
        if len(sys.argv) > 2:
            print(f"NOT RUN: unexpected extra arguments {sys.argv[2:]}"); sys.exit(3)
        if sys.argv[1] in ("--self-test", "-t"):
            print(self_test()); sys.exit(0)
        path = sys.argv[1]
        if not os.path.isfile(path):
            print(f"NOT RUN: {path} is not a file"); sys.exit(3)
        try:
            data = V_.load_json(path, (dict, list))
            shots = data["shots"] if isinstance(data, dict) else data
        except Exception as e:
            print(f"NOT RUN: cannot read {path}: {e}"); sys.exit(3)
        if not isinstance(shots, list) or not all(isinstance(s, dict) for s in shots):
            print(f"NOT RUN: {path} must hold a list of shot objects"); sys.exit(3)
        n_pic = sum(1 for s in shots if kind_of(s) != "card")
        if n_pic < 2:
            print(f"NOT RUN: {path} has fewer than 2 picture shots"); sys.exit(3)
        nofield = [s.get("id") for s in shots if kind_of(s) != "card" and not (key(s.get("move")) and key(s.get("framing")))]
        if nofield:
            print(f"NOT RUN: picture shots without move or framing: {nofield[:5]}"); sys.exit(3)
        try:
            prev_end = None
            for s in sorted((s for s in shots if kind_of(s) != "card"), key=lambda s: V_.time_s(s.get("start"), "start")):
                st, en = V_.span(s.get("start"), s.get("end"), None, "shot %s" % s.get("id"))
                if prev_end is not None and st < prev_end - 0.05:
                    raise V_.InvalidInput("shot %s overlaps the one before it" % s.get("id"))
                prev_end = en
        except (V_.InvalidInput, KeyError, TypeError, ValueError) as e:
            print(f"NOT RUN: invalid shot times in {path}: {e}"); sys.exit(3)
        bad = check(shots)
        for a, b, move, fr in bad:
            print(f"FAIL: adjacent picture shots {a} and {b} have move {move!r} and framing {fr!r}")
        if not bad:
            print(f"PASS: no two adjacent picture shots have the same camera move and framing ({len(shots)} shots in the list)")
        sys.exit(1 if bad else 0)
    except SystemExit:
        raise
    except Exception as e:
        print(f"NOT RUN: {e}"); sys.exit(3)
