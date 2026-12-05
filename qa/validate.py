"""validate.py: the one shared input check for every gate and script in this folder (standard library only).

Any invalid input raises InvalidInput (a ValueError). Every script's main turns that into "NOT RUN" with exit 3, never a verdict.

Numbers: every numeric input goes through in_range (finite, not a boolean, inside sane bounds); a time goes through time_s
(0 to 3600 s). Flags go through strict_bool. A span has end > start and sits inside the media it names. Word onsets are
de-duplicated. A reference covers what it is compared with and is not silent. Any media must hold samples.
Text: every text input (shots files, wording files, prompts, hub files) goes through read_text / normalize_text: strict UTF-8
(anything else is NOT RUN), no control characters, NFKC, zero-width and soft-hyphen characters removed, no-break spaces and dash look-alikes mapped,
and NOT RUN on a word that mixes Latin with Greek or Cyrillic letters. The hub must define H5 with its exact sentence.
JSON: every JSON input (gate input, face track, manifest, tolerances, shots) goes through loads_json / load_json: strict UTF-8, no duplicate keys,
no NaN or Infinity, and the top-level type must be the one the caller names.
Arguments: every script rejects unknown, repeated and extra arguments (strict_parser, parse_strict, no_extra_args); a usage error is NOT RUN (exit 3).
Files: a script never overwrites an input; an output path goes through safe_output.
Tolerances: check_tolerances holds the one range table for qa/tolerances.json and a --tol file (the same ranges as the command-line overrides).
Command line: python3 validate.py normalize FILE   prints "N:line" for each normalized line (exit 3 = NOT RUN); normalize-fold FILE also drops accents (for matching).
"""
import argparse, json, math, os, re, subprocess, sys, unicodedata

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
        s_, e_ = span(w["start"], w["end"], None, f"{name}[{i}]")
        if e_ - s_ > MAX_WORD_S:
            raise InvalidInput(f"{name}[{i}] {s_}-{e_} s is longer than {MAX_WORD_S:g} s; no sung word is that long, so the alignment is wrong")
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


# ---------- JSON ----------
def no_dup_pairs(prs):
    keys = [k for k, _ in prs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise InvalidInput(f"duplicate JSON key(s): {dup}")
    return dict(prs)


def _no_const(c):
    raise InvalidInput(f"JSON constant {c} is not a number")


def loads_json(text, name="JSON", top=dict):
    """parse JSON text strictly: no duplicate keys, no NaN/Infinity, top-level type must be `top` (a type or tuple of types)."""
    try:
        d = json.loads(text, object_pairs_hook=no_dup_pairs, parse_constant=_no_const)
    except InvalidInput:
        raise
    except (ValueError, RecursionError) as e:
        raise InvalidInput(f"{name} is not valid JSON: {e}")
    if not isinstance(d, top):
        want = "/".join(t.__name__ for t in (top if isinstance(top, tuple) else (top,)))
        raise InvalidInput(f"{name} must hold a JSON {want} at the top level, got {type(d).__name__}")
    return d


def load_json(path, top=dict):
    """read a file as strict UTF-8 and parse it with loads_json."""
    return loads_json(read_text(path, normalize=False), path, top)


# ---------- command line ----------
def no_extra_args(extra, name="arguments"):
    if extra:
        raise InvalidInput(f"unexpected extra {name}: {list(extra)}")


class _Usage(argparse.ArgumentParser):
    """argparse with no abbreviations, and a usage error is NOT RUN (exit 3)."""
    def error(self, message):
        print(json.dumps({"verdict": "NOT RUN", "reason": "usage: " + message}))
        sys.exit(3)


def strict_parser(**kw):
    kw.setdefault("allow_abbrev", False)
    return _Usage(**kw)


def reject_repeats(argv, repeatable=()):
    """NOT RUN when the same --option appears twice (also --opt=x and --opt x together). Options in `repeatable` may repeat."""
    seen = set()
    for tok in argv:
        if tok == "--":
            break
        if tok.startswith("--") and len(tok) > 2:
            k = tok.split("=", 1)[0]
            if k in seen and k not in repeatable:
                raise InvalidInput(f"option {k} is given more than once")
            seen.add(k)


def parse_strict(ap, argv=None):
    """parse with a strict_parser after rejecting repeated options."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        reject_repeats(argv)
    except InvalidInput as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": str(e)}))
        sys.exit(3)
    return ap.parse_args(argv)


# ---------- files ----------
def safe_output(out, inputs=(), markers=()):
    """an output path is never an input, never a directory, and never an existing file that is not one of our own outputs
    (a JSON object holding every key in `markers`, or an .srt file when markers == "srt"). Raises InvalidInput otherwise."""
    rp = os.path.realpath(out)
    for i in inputs:
        if i and os.path.realpath(i) == rp:
            raise InvalidInput(f"output {out} is also an input; refusing to overwrite it")
    if os.path.isdir(rp):
        raise InvalidInput(f"output {out} is a folder")
    if os.path.exists(rp):
        try:
            txt = read_text(rp, normalize=False)
            if markers == "srt":
                ours = txt.strip() == "" or re.match(r"\d+\r?\n\d\d:\d\d:\d\d,\d{3} --> ", txt) is not None
            else:
                d = loads_json(txt, out)
                ours = bool(markers) and all(m in d for m in markers)
        except InvalidInput:
            ours = False
        if not ours:
            raise InvalidInput(f"output {out} already exists and is not a file this script wrote; refusing to overwrite it")
    return out


def inside_folder(base, rel, name="path"):
    """rel must be a relative path with no .. part that resolves (symlinks included) to a file inside the folder `base`."""
    if not isinstance(rel, str) or not rel or os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/"):
        raise InvalidInput(f"{name} {rel!r} must be a relative path inside the manifest's folder (no .. and no absolute path)")
    full = os.path.realpath(os.path.join(base, rel)); root = os.path.realpath(base)
    if not (full == root or full.startswith(root + os.sep)):
        raise InvalidInput(f"{name} {rel!r} leaves the manifest's folder")
    if not os.path.isfile(full):
        raise InvalidInput(f"{name} {rel!r} is not a file")
    return full


def is_video(path, name="video"):
    """ffprobe must report a real video stream: at least 2 frames, not a cover picture, and a duration above 0. Returns the duration in seconds."""
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_type,nb_read_packets:stream_disposition=attached_pic:format=duration", "-of", "json", path],
                           capture_output=True, text=True)
        d = json.loads(r.stdout or "{}")
    except (OSError, ValueError) as e:
        raise InvalidInput(f"cannot run ffprobe on {path}: {e}")
    st = (d.get("streams") or [{}])[0]
    try:
        dur = float(d.get("format", {}).get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    if (r.returncode != 0 or st.get("codec_type") != "video" or (st.get("disposition") or {}).get("attached_pic") == 1
            or int(st.get("nb_read_packets") or 0) < 2 or not dur > 0):
        raise InvalidInput(f"{name} {path} is not a video file (no video stream with frames and a duration; a still image, cover art or audio file is not a clip)")
    return dur


def walk_files(root, skip_dirs=(".git", "__pycache__", "node_modules")):
    """every file under root: unreadable folders raise, folder links are followed, a link loop raises, and a file is listed once."""
    seen_files = set(); out = []
    def rec(d, chain):
        rp = os.path.realpath(d)
        if rp in chain:
            raise InvalidInput(f"folder link loop at {d}")
        try:
            ents = sorted(os.scandir(d), key=lambda e: e.name)
        except OSError as e:
            raise InvalidInput(f"cannot read folder {d}: {e.strerror}")
        for e in ents:
            try:
                is_dir = e.is_dir(follow_symlinks=True); is_file = e.is_file(follow_symlinks=True)
            except OSError as ex:
                raise InvalidInput(f"cannot read {e.path}: {ex.strerror}")
            if is_dir:
                if e.name in skip_dirs:
                    continue
                rec(e.path, chain | {rp})
            elif is_file:
                fr = os.path.realpath(e.path)
                if fr not in seen_files:
                    seen_files.add(fr); out.append(e.path)
            else:
                raise InvalidInput(f"{e.path} is a broken link or not a regular file")
    rec(root, frozenset())
    return out


# ---------- tolerances ----------
_TOL_RANGES = {
    "mouth_to_vocal": dict(silent_span_min_s=(0.05, 5), open_mar=(0.01, 1), open_run_min_frames=("w", 1, 30), repeat_span_min_s=(0.1, 10),
                           burst_min_s=(0.02, 2), repeat_min_bursts=("w", 2, 20), repeat_min_cycles=("w", 1, 20), cycle_open_mar=(0.01, 1), cycle_prominence=(0.01, 1)),
    "lipsync_quality": dict(min_onsets=("w", 1, 100), onset_window_frames=("w", 1, 30), open_mar=(0.01, 1), min_open_fraction=(0.05, 1)),
    "pause": dict(min_gap_floor_s=(0.05, 5), align_window_s=(0.1, 10), edit_shift_tol_s=(0.001, 1), ear_check_beats=("w", 1, 16)),
    "balance": dict(buried_lu=(0.5, 24), pasted_lu=(0.5, 24), gate_below_peak_lu=(1, 40)),
    "light": dict(luma_jump=(1, 255), warm_cool_jump=(1, 255)),
}
MAX_WORD_S = 8.0       # a sung word longer than this is a bad alignment (one long word would hide every silent span)
PROFILES = ("slow", "default", "bar-cut", "fast")
DRIFT_MAX_RANGE = (1.0, 2.0)   # hair_lock drift-max; see README: the ceiling sits below the weakest documented FAIL (2.33)


def check_tolerances(T, name="tolerances"):
    """the one range table for qa/tolerances.json and a --tol file; the same ranges as the command-line overrides. Raises InvalidInput."""
    if not isinstance(T, dict):
        raise InvalidInput(f"{name} must be a JSON object")
    allowed = set(_TOL_RANGES) | {"cut_pace", "hair_lock", "_note"}
    extra = sorted(set(T) - allowed); missing = sorted((allowed - {"_note"}) - set(T))
    if extra or missing:
        raise InvalidInput(f"{name}: unknown sections {extra}, missing sections {missing}")
    if "_note" in T and not isinstance(T["_note"], str):
        raise InvalidInput(f"{name}: _note must be text")
    def fields(sec, spec):
        d = T[sec]
        if not isinstance(d, dict) or set(d) != set(spec):
            raise InvalidInput(f"{name}.{sec} must hold exactly these keys: {sorted(spec)}")
        for k, r in spec.items():
            if r[0] == "w":
                whole(d[k], r[1], r[2], f"{name}.{sec}.{k}")
            else:
                in_range(d[k], r[0], r[1], f"{name}.{sec}.{k}")
    for sec, spec in _TOL_RANGES.items():
        fields(sec, spec)
    cp = T["cut_pace"]
    if not isinstance(cp, dict) or set(cp) != {"floor_s", "budget_cpm", "budget_over_frac", "short_sung_s"}:
        raise InvalidInput(f"{name}.cut_pace must hold floor_s, budget_cpm, budget_over_frac, short_sung_s")
    for key in ("floor_s", "budget_cpm"):
        if not isinstance(cp[key], dict) or set(cp[key]) != set(PROFILES):
            raise InvalidInput(f"{name}.cut_pace.{key} must hold exactly the profiles {list(PROFILES)}")
    for p in PROFILES:
        in_range(cp["floor_s"][p], 1, 10, f"{name}.cut_pace.floor_s.{p}")
        b = cp["budget_cpm"][p]
        if not isinstance(b, list) or len(b) != 2 or not in_range(b[0], 1, 120, "budget") <= in_range(b[1], 1, 120, "budget"):
            raise InvalidInput(f"{name}.cut_pace.budget_cpm.{p} must be [low, high] cuts per minute with low <= high")
    in_range(cp["budget_over_frac"], 0, 0.5, f"{name}.cut_pace.budget_over_frac")
    in_range(cp["short_sung_s"], 0.5, 5, f"{name}.cut_pace.short_sung_s")
    hl = T["hair_lock"]
    if not isinstance(hl, dict) or set(hl) != {"drift_max", "highlight_hsv"}:
        raise InvalidInput(f"{name}.hair_lock must hold drift_max and highlight_hsv")
    in_range(hl["drift_max"], DRIFT_MAX_RANGE[0], DRIFT_MAX_RANGE[1], f"{name}.hair_lock.drift_max")
    hv = hl["highlight_hsv"]
    if not isinstance(hv, dict) or set(hv) != {"h_min", "h_max", "s_min", "v_min"}:
        raise InvalidInput(f"{name}.hair_lock.highlight_hsv must hold h_min, h_max, s_min, v_min")
    for k, hi in (("h_min", 179), ("h_max", 179), ("s_min", 255), ("v_min", 255)):
        in_range(hv[k], 0, hi, f"{name}.hair_lock.highlight_hsv.{k}")
    if hv["h_min"] > hv["h_max"]:
        raise InvalidInput(f"{name}.hair_lock.highlight_hsv: h_min must not exceed h_max")
    return T


# ---------- text ----------
_DASHES = re.compile("[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
_SPACES = re.compile("[\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\x0b\x0c\x85\r]")
_OTHER = "\u0180-\u024f\u0250-\u02af\u1d00-\u1dbf\u0370-\u03ff\u0400-\u04ff\u1f00-\u1fff\ua720-\ua7ff"   # Latin Extended-B, IPA, phonetic ext., Greek, Cyrillic, Latin Extended-D
_MIXED = re.compile("[A-Za-z][" + _OTHER + "]|[" + _OTHER + "][A-Za-z]")
_BLANKS = set("\u115f\u1160\u3164\uffa0\u2800\u17b4\u17b5\u180e")   # invisible fillers that are letters or symbols, not marks


def normalize_text(s, name="text"):
    """NFKC, then every format character (Cf: zero-width, soft hyphen, BOM, variation selectors), every combining mark (Mn, Me: grapheme
    joiner, stray accents) and the invisible fillers (Hangul and Braille blanks) dropped, no-break spaces and dash look-alikes mapped,
    and NOT RUN on a word that mixes Latin with Greek, Cyrillic, IPA or Latin Extended-B letters. Newlines are kept, so line numbers stay true."""
    if not isinstance(s, str):
        raise InvalidInput(f"{name} must be text, got {type(s).__name__}")
    s = unicodedata.normalize("NFKC", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) not in ("Cf", "Mn", "Me") and ch not in _BLANKS)
    s = _SPACES.sub(" ", _DASHES.sub("-", s))
    if any(unicodedata.category(ch) == "Cc" and ch not in "\n\t" for ch in s):
        raise InvalidInput(f"{name} holds control characters (binary data or the wrong encoding, such as UTF-16 without a byte-order mark)")
    if _MIXED.search(s):
        raise InvalidInput(f"{name} mixes Latin with Greek, Cyrillic, IPA or Latin Extended-B letters inside a word")
    return s


def fold_accents(s):
    """for matching only: letters with accents become the plain letter (NFD, marks dropped, NFC), so "de\u00e1dpan" matches "deadpan"."""
    return unicodedata.normalize("NFC", "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) not in ("Mn", "Me")))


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
    pat = re.compile(r"^-\s*\**H5\**\s+" + re.escape(H5_SENTENCE) + r"\.(\s+This is the one posting rule\.)?[ \t]*$", re.M)
    for p in paths:
        if pat.search(read_text(p)):
            return True
    return False


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] in ("normalize", "normalize-fold"):
            txt = read_text(sys.argv[2])
            if sys.argv[1] == "normalize-fold":
                txt = fold_accents(txt)
            for n, line in enumerate(txt.split("\n"), 1):
                print(f"{n}:{line}")
            sys.exit(0)
        if len(sys.argv) == 3 and sys.argv[1] == "match-fold":
            # the text as the flat-emotion check matches it: every line (a literal \\n, \\r or \\t written inside the text counts as a line break),
            # then every wrapped paragraph joined into one line, so a phrase split over two lines is still found. Same line numbers as the file.
            lines = fold_accents(read_text(sys.argv[2])).split("\n")
            lines = [re.sub(r"\\[nrt]", " ", x) for x in lines]
            for n, line in enumerate(lines, 1):
                print(f"{n}:{line}")
            cur, start = [], 0
            def flush():
                if len(cur) > 1:
                    print(f"{start}:{' '.join(cur)}")
            for n, line in enumerate(lines, 1):
                t = line.strip()
                if not t or re.match(r"(-|\*|\d+\.|\||#|---)", t):
                    flush(); cur = []
                if t:
                    if not cur:
                        start = n
                    cur.append(t)
            flush()
            sys.exit(0)
        if len(sys.argv) == 2 and sys.argv[1] in ("-h", "--help"):
            print(__doc__); sys.exit(0)
        print("NOT RUN: usage: validate.py normalize|normalize-fold|match-fold FILE"); sys.exit(3)
    except SystemExit:
        raise
    except Exception as e:
        print(f"NOT RUN: {e}"); sys.exit(3)
