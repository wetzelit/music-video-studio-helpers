"""validate.py: the one shared input check for every gate and script in this folder (standard library only).

Any invalid input raises InvalidInput (a ValueError). Every script's main turns that into "NOT RUN" with exit 3, never a verdict.

Numbers: every numeric input goes through in_range (finite, not a boolean, inside sane bounds); a time goes through time_s
(0 to 3600 s). Flags go through strict_bool. A span has end > start and sits inside the media it names. Word onsets are
de-duplicated. A reference covers what it is compared with and is not silent. Any media must hold samples.
Text: every text input (shots files, wording files, prompts, hub files) goes through read_text / normalize_text: strict UTF-8
(anything else is NOT RUN), no control characters, NFKC, zero-width and soft-hyphen characters removed, no-break spaces and dash look-alikes mapped,
and NOT RUN on a word that mixes Latin with Greek or Cyrillic letters. The hub must define H5 with its exact sentence.
Arguments: every script rejects unknown or extra arguments (no_extra_args).
Command line: python3 validate.py normalize FILE   prints "N:line" for each normalized line (exit 3 = NOT RUN).
"""
import math, os, re, sys, unicodedata

MAX_T = 3600.0          # no time value, in seconds, may exceed one hour
H5_SENTENCE = "Never posts or uploads without the owner's explicit yes on that exact post"


class InvalidInput(ValueError):
    pass


# ---------- numbers and flags ----------
def in_range(x, lo, hi, name="value"):
    """a finite real number (not a boolean) with lo <= x <= hi."""
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise InvalidInput(f"{name} must be a finite number, got {x!r}")
    if not lo <= x <= hi:
        raise InvalidInput(f"{name} must be between {lo} and {hi}, got {x}")
    return float(x)


def time_s(x, name="time"):
    """a time in seconds: 0 to 3600."""
    return in_range(x, 0, MAX_T, name)


def whole(x, lo, hi, name="value"):
    """a whole number (not a boolean) with lo <= x <= hi."""
    if isinstance(x, bool) or not isinstance(x, int):
        raise InvalidInput(f"{name} must be a whole number, got {x!r}")
    return int(in_range(x, lo, hi, name))


def strict_bool(x, name="flag"):
    if not isinstance(x, bool):
        raise InvalidInput(f"{name} must be true or false, got {x!r}")
    return x


def flag_list(xs, n, name="flags"):
    """a list of exactly n real booleans."""
    if not isinstance(xs, list) or len(xs) != n:
        raise InvalidInput(f"{name} must be a list of {n} true/false values")
    for i, x in enumerate(xs):
        strict_bool(x, f"{name}[{i}]")
    return xs


def span(start, end, dur=None, name="span", slack=0.25, min_len=0.0, open_ended=False):
    """0 <= start < end <= 3600 and (when dur is given) end within dur + slack. With open_ended=True (command-line spans only),
    start may be None (0) and end may be None (to the end of the media); in a list of shots, sections or words both are required."""
    s = time_s(0.0 if (start is None and open_ended) else start, name + " start")
    if end is None and open_ended:
        if dur is not None and s >= dur:
            raise InvalidInput(f"{name} starts at {s} s, outside the {dur:.2f} s media")
        return s, end
    e = time_s(end, name + " end")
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
    """a list of {word, start, end}: word is text, times are finite and inside 0-3600 s, end after start."""
    if not isinstance(ws, list):
        raise InvalidInput(f"{name} must be a list")
    for i, w in enumerate(ws):
        if not isinstance(w, dict) or not isinstance(w.get("word"), str) or "start" not in w or "end" not in w:
            raise InvalidInput(f"{name}[{i}] needs word, start and end")
        span(w["start"], w["end"], None, f"{name}[{i}]")
    return ws


def dedupe_onsets(ws, places=2):
    """one onset per start time (rounded), so repeated copies of a word count once."""
    return list({round(float(w["start"]), places): w for w in ws}.values())


def covers(ref_len, need_len, name="reference", frac=0.9):
    if ref_len < frac * need_len:
        raise InvalidInput(f"{name} is shorter than what it must cover ({ref_len:.2f} < {frac} x {need_len:.2f} s)")


def not_silent(peak, name="audio", floor=1e-4):
    if not peak > floor:
        raise InvalidInput(f"{name} is silent")


def has_samples(n, name="audio"):
    if not n or n <= 0:
        raise InvalidInput(f"{name} has no samples")


def is_choice(x, choices, name="value"):
    if x not in choices:
        raise InvalidInput(f"{name} must be one of {list(choices)}, got {x!r}")
    return x


def no_extra_args(extra, name="arguments"):
    if extra:
        raise InvalidInput(f"unexpected extra {name}: {list(extra)}")


# ---------- text ----------
_DASHES = re.compile("[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
_SPACES = re.compile("[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\x0b\x0c\x85\r]")
_MIXED = re.compile("[A-Za-z][\u0370-\u03ff\u0400-\u04ff\u1f00-\u1fff]|[\u0370-\u03ff\u0400-\u04ff\u1f00-\u1fff][A-Za-z]")


def normalize_text(s, name="text"):
    """NFKC, no format characters (zero-width, soft hyphen, BOM), no-break spaces and dash look-alikes mapped, and NOT RUN on a
    word that mixes Latin with Greek or Cyrillic letters. Newlines are kept, so line numbers stay true."""
    if not isinstance(s, str):
        raise InvalidInput(f"{name} must be text, got {type(s).__name__}")
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Cf")
    s = _SPACES.sub(" ", _DASHES.sub("-", s))
    if any(unicodedata.category(ch) == "Cc" and ch not in "\n\t" for ch in s):
        raise InvalidInput(f"{name} holds control characters (binary data or the wrong encoding, such as UTF-16 without a byte-order mark)")
    if _MIXED.search(s):
        raise InvalidInput(f"{name} mixes Latin with Greek or Cyrillic letters inside a word")
    return s


def read_text(path, normalize=True):
    """read a text file as strict UTF-8 (anything else is NOT RUN), normalized unless normalize=False."""
    try:
        raw = open(path, "rb").read()
    except OSError as e:
        raise InvalidInput(f"cannot read {path}: {e}")
    try:
        t = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidInput(f"{path} is not UTF-8 text")
    return normalize_text(t, path) if normalize else t


def hub_has_h5(paths):
    """at least one of the hub files defines H5 with its exact sentence."""
    pat = re.compile(r"^-\s*\**H5\**\s+" + re.escape(H5_SENTENCE), re.M)
    for p in paths:
        if pat.search(read_text(p)):
            return True
    return False


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "normalize":
            for n, line in enumerate(read_text(sys.argv[2]).split("\n"), 1):
                print(f"{n}:{line}")
            sys.exit(0)
        if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
            print(__doc__); sys.exit(0)
        print("NOT RUN: usage: validate.py normalize FILE"); sys.exit(3)
    except SystemExit:
        raise
    except Exception as e:
        print(f"NOT RUN: {e}"); sys.exit(3)
