#!/usr/bin/env python3
"""align_lyrics.py — example local adapter for the `align_words` capability. Per-word lyric timings by WhisperX forced alignment.

Input: a vocal stem WAV (a full mix works, less precisely) and the lyric sheet (song-vendor style: [Section] tags,
[style cues] and blank lines are ignored; whole-line (ad-libs) are dropped unless --keep-adlibs).
Steps: (1) faster-whisper (small, int8, CPU) gives rough word times; (2) lyric words are matched to the
heard words (difflib) to give every lyric line a time window; (3) WhisperX aligns each sheet line's text
inside its window with the wav2vec2 English model, giving a start/end/score per sheet word.
Output: JSON (lines -> words) and SRT (one cue per line; --word-srt for one cue per word).
Exit: 0 ok; 2 needs model (low coverage: read `reason`, check by ear); 3 NOT RUN (missing files, packages, or no lyric lines).
Licences: WhisperX (m-bain/whisperX, BSD-2) does the
alignment; faster-whisper (SYSTRAN, MIT) the rough pass; this file is glue only. No network after models are
cached (~/.cache/huggingface, ~/.cache/torch). Install: pip install whisperx faster-whisper (in a virtualenv), then run with that venv's python.
"""
import argparse, difflib, json, os, re, sys, warnings

warnings.filterwarnings("ignore")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'")).strip("'")


def parse_lyrics(text, keep_adlibs=False):
    lines, section = [], ""
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        m = re.fullmatch(r"\[(.+)\]", s)
        if m:
            tag = m.group(1)
            if re.match(r"(intro|verse|pre-?chorus|chorus|bridge|outro|hook|break|interlude|post-?chorus|refrain|final)", tag, re.I):
                section = tag
            continue
        if re.fullmatch(r"\(.*\)", s) and not keep_adlibs:
            continue
        s = re.sub(r"\[[^\]]*\]", "", s).strip()
        if not keep_adlibs:
            s = re.sub(r"\([^)]*\)", "", s).strip()
        else:
            s = s.replace("(", "").replace(")", "")
        if s and any(norm(w) for w in s.split()):
            lines.append({"section": section, "text": s})
    return lines


def srt_time(t):
    t = max(0.0, t)
    h, r = divmod(int(round(t * 1000)), 3600000)
    m, r = divmod(r, 60000)
    s, ms = divmod(r, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def main():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "qa"))
    import validate as V_
    ap = V_.strict_parser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("--out-json", required=True)
    ap.add_argument("--out-srt")
    ap.add_argument("--word-srt", action="store_true")
    ap.add_argument("--language", default="en")
    ap.add_argument("--asr-model", default="small")
    ap.add_argument("--pad", type=float, default=0.6, help="seconds added each side of a line window")
    ap.add_argument("--keep-adlibs", action="store_true")
    ap.add_argument("--min-coverage", type=float, default=0.6)
    a = V_.parse_strict(ap)
    try:
        V_.safe_output(a.out_json, [a.audio, a.lyrics, a.out_srt], ("summary", "lines"))
        if a.out_srt: V_.safe_output(a.out_srt, [a.audio, a.lyrics, a.out_json], "srt")
        V_.in_range(a.pad, 0, 30, "--pad")
        V_.in_range(a.min_coverage, 0.01, 1, "--min-coverage")
    except V_.InvalidInput as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": str(e)})); return 3
    for p in (a.audio, a.lyrics):
        if not os.path.isfile(p) or not os.access(p, os.R_OK):
            print(json.dumps({"verdict": "NOT RUN", "reason": f"missing or unreadable {p}"})); return 3
    try:
        lyric_text = V_.read_text(a.lyrics)     # strict UTF-8 and the shared normalizer
    except V_.InvalidInput as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": str(e)})); return 3
    lines = parse_lyrics(lyric_text, a.keep_adlibs)
    if not lines:
        print(json.dumps({"verdict": "NOT RUN", "reason": "no lyric lines after parsing"})); return 3

    try:
        import torch, whisperx
        from faster_whisper import WhisperModel
    except ImportError as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": f"missing package: {getattr(e, 'name', e)}"})); return 3
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    audio = whisperx.load_audio(a.audio)  # 16 kHz mono float32
    dur = len(audio) / 16000.0

    # 1) rough heard words
    fw = WhisperModel(a.asr_model, device="cpu", compute_type="int8")
    segs, _ = fw.transcribe(audio, language=a.language, word_timestamps=True, vad_filter=False,
                            initial_prompt=" ".join(l["text"] for l in lines)[:800], condition_on_previous_text=False)
    heard = [(norm(w.word), w.start, w.end) for s in segs for w in (s.words or []) if norm(w.word)]

    # 2) sheet word -> heard word matching, then a window per sheet line
    sheet = [(li, norm(w)) for li, l in enumerate(lines) for w in l["text"].split() if norm(w)]
    sm = difflib.SequenceMatcher(None, [w for _, w in sheet], [w for w, _, _ in heard], autojunk=False)
    hit = {}
    for blk in sm.get_matching_blocks():
        if blk.size < 2:  # single-word hits are mostly chance ("the", "every")
            continue
        for k in range(blk.size):
            hit[blk.a + k] = blk.b + k
    win = []
    for li in range(len(lines)):
        idx = [i for i, (l, _) in enumerate(sheet) if l == li]
        hs = sorted(hit[i] for i in idx if i in hit)
        if len(hs) < max(1, 0.3 * len(idx)):
            win.append(None); continue
        # keep the biggest cluster of heard words (gap > 2.5 s splits); stray far matches are dropped
        clusters, cur = [], [hs[0]]
        for h in hs[1:]:
            if heard[h][1] - heard[cur[-1]][2] > 2.5:
                clusters.append(cur); cur = [h]
            else:
                cur.append(h)
        clusters.append(cur)
        best = max(clusters, key=len)
        win.append((heard[best[0]][1], heard[best[-1]][2], len(best) / max(1, len(idx))))
    # windows must run forward: a line starting before the last kept line ended is treated as unmatched
    last_end = -1.0
    for li in range(len(lines)):
        if win[li] is None:
            continue
        if win[li][0] < last_end - 1.0:
            win[li] = None
        else:
            last_end = win[li][1]
    # unmatched runs share the gap between their neighbours in proportion to word count
    nw = [max(1, sum(1 for l, _ in sheet if l == li)) for li in range(len(lines))]
    li = 0
    while li < len(lines):
        if win[li] is not None:
            li += 1; continue
        j = li
        while j < len(lines) and win[j] is None:
            j += 1
        g0 = win[li - 1][1] if li > 0 else 0.0
        g1 = win[j][0] if j < len(lines) else dur
        if g1 - g0 < 0.5 * (j - li):
            g1 = min(dur, g0 + 0.5 * (j - li))
        total = sum(nw[li:j]); t = g0
        for k in range(li, j):
            step = (g1 - g0) * nw[k] / total
            win[k] = (t, t + step, 0.0); t += step
        li = j
    segments = []
    for li, (s, e, cov) in enumerate(win):
        lo = max(0.0, s - a.pad); hi = min(dur, e + a.pad)
        segments.append({"start": lo, "end": max(hi, lo + 0.3), "text": lines[li]["text"]})

    # 3) forced alignment of the sheet text
    model, meta = whisperx.load_align_model(language_code=a.language, device="cpu")
    res = whisperx.align(segments, model, meta, audio, "cpu", return_char_alignments=False)
    out_lines, n_words, n_timed, scores = [], 0, 0, []
    for li, seg in enumerate(res["segments"][: len(lines)]):
        words = []
        for w in seg.get("words", []):
            n_words += 1
            item = {"word": w.get("word")}
            if "start" in w and "end" in w:
                n_timed += 1
                item.update(start=round(w["start"], 3), end=round(w["end"], 3), score=round(w.get("score", 0.0), 3))
                scores.append(w.get("score", 0.0))
            words.append(item)
        timed = [w for w in words if "start" in w]
        out_lines.append({"n": li + 1, "section": lines[li]["section"], "text": lines[li]["text"],
                          "start": timed[0]["start"] if timed else None, "end": timed[-1]["end"] if timed else None,
                          "heard_match": round(win[li][2], 2), "check_by_ear": win[li][2] < 0.5, "words": words})
    coverage = n_timed / max(1, n_words)
    summary = {"audio": a.audio, "lyrics": a.lyrics, "duration_s": round(dur, 2), "lines": len(out_lines),
               "words": n_words, "words_timed": n_timed, "coverage": round(coverage, 3),
               "mean_score": round(sum(scores) / max(1, len(scores)), 3),
               "check_by_ear_lines": [l["n"] for l in out_lines if l["check_by_ear"]],
               "engine": "whisperx 3.8.6 align (wav2vec2) + faster-whisper " + a.asr_model}
    json.dump({"summary": summary, "lines": out_lines}, open(a.out_json, "w"), indent=1)
    if a.out_srt:
        cues = []
        if a.word_srt:
            for l in out_lines:
                cues += [(w["start"], w["end"], w["word"]) for w in l["words"] if "start" in w]
        else:
            cues = [(l["start"], l["end"], l["text"]) for l in out_lines if l["start"] is not None]
        with open(a.out_srt, "w", encoding="utf-8") as f:
            for i, (s, e, t) in enumerate(cues, 1):
                f.write(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{t}\n\n")
    if coverage < a.min_coverage:
        summary.update(status="needs_model", reason=f"only {coverage:.0%} of sheet words timed; check stem and sheet")
        print(json.dumps(summary)); return 2
    summary["status"] = "ok"
    print(json.dumps(summary)); return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print(json.dumps({"verdict": "NOT RUN", "reason": f"{type(e).__name__}: {e}"})); sys.exit(3)
