"""validate.py: the one shared input check for every gate and script in this folder (standard library only).

Any invalid input raises InvalidInput (a ValueError). Every script's main turns that into "NOT RUN" with exit 3, never a
verdict. The rules: numbers are finite real numbers (not booleans); times are not negative; a span has end > start and sits
inside the media it names; a BPM is above 0; flags are real booleans; word onsets are de-duplicated; a reference covers what it
is compared with and is not silent; a hub file has an H5 definition.
"""
import math, os


class InvalidInput(ValueError):
    pass


def num(x, name="value"):
    """a finite real number (a bool is not a number here)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise InvalidInput(f"{name} must be a finite number, got {x!r}")
    return float(x)


def nonneg(x, name="value"):
    x = num(x, name)
    if x < 0:
        raise InvalidInput(f"{name} must not be negative, got {x}")
    return x


def positive(x, name="value"):
    x = num(x, name)
    if x <= 0:
        raise InvalidInput(f"{name} must be above 0, got {x}")
    return x


def flag_list(xs, n, name="flags"):
    """a list of exactly n real booleans."""
    if not isinstance(xs, list) or len(xs) != n or not all(isinstance(x, bool) for x in xs):
        raise InvalidInput(f"{name} must be a list of {n} true/false values")
    return xs


def span(start, end, dur=None, name="span", slack=0.5, min_len=0.0, open_ended=False):
    """start >= 0, end > start, and (when dur is given) end within dur + slack. With open_ended=True (command-line spans only),
    start may be None (0) and end may be None (to the end of the media); in a list of shots, sections or words both are required."""
    s = nonneg(0.0 if (start is None and open_ended) else start, name + " start")
    if end is None and open_ended:
        if dur is not None and s >= dur:
            raise InvalidInput(f"{name} starts at {s} s, outside the {dur:.2f} s media")
        return s, end
    e = num(end, name + " end")
    if not e > s:
        raise InvalidInput(f"{name} end {e} must be after start {s}")
    if dur is not None and (s >= dur or e > dur + slack):
        raise InvalidInput(f"{name} {s}-{e} s is outside the {dur:.2f} s media")
    if e - s < min_len:
        raise InvalidInput(f"{name} {s}-{e} s is shorter than {min_len:.2f} s")
    return s, e


def pairs(items, name="shots", dur=None, tile=False, tol=0.05, minimum=1):
    """a list of [start, end] pairs; optionally tiling (no gap or overlap) and inside dur."""
    if not isinstance(items, (list, tuple)) or len(items) < minimum:
        raise InvalidInput(f"{name} must be a list of at least {minimum} [start, end] pair(s)")
    out = []
    for i, p in enumerate(items):
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            raise InvalidInput(f"{name}[{i}] must be [start, end]")
        out.append(span(p[0], p[1], dur, f"{name}[{i}]"))
    if tile:
        for i in range(1, len(out)):
            if abs(out[i][0] - out[i - 1][1]) > tol:
                raise InvalidInput(f"{name} must tile with no gap or overlap (at index {i})")
    return out


def words(ws, name="words"):
    """a list of {word, start, end} with finite non-negative times and end > start."""
    if not isinstance(ws, list):
        raise InvalidInput(f"{name} must be a list")
    for i, w in enumerate(ws):
        if not isinstance(w, dict) or "start" not in w or "end" not in w:
            raise InvalidInput(f"{name}[{i}] needs start and end")
        span(w["start"], w["end"], None, f"{name}[{i}]")
    return ws


def dedupe_onsets(ws, places=2):
    """one onset per start time (rounded), so repeated copies of a word count once."""
    return list({round(float(w["start"]), places): w for w in ws}.values())


def covers(ref_len, need_len, name="reference", frac=0.9):
    if ref_len < frac * need_len:
        raise InvalidInput(f"{name} is shorter than the audio it must cover ({ref_len:.2f} < {frac} x {need_len:.2f})")


def not_silent(peak, name="audio", floor=1e-4):
    if not peak > floor:
        raise InvalidInput(f"{name} is silent")


def is_choice(x, choices, name="value"):
    if x not in choices:
        raise InvalidInput(f"{name} must be one of {list(choices)}, got {x!r}")
    return x


def hub_has_h5(paths):
    """at least one of the hub files defines H5 (a line starting '- H5')."""
    import re
    for p in paths:
        try:
            if re.search(r"^-\s*\**H5\b", open(p, encoding="utf-8", errors="replace").read(), re.M):
                return True
        except OSError:
            continue
    return False
