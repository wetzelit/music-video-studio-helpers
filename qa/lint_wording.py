#!/usr/bin/env python3
"""lint_wording.py: stop house-rule wording from drifting between docs. Local, free, no dependencies.

Run it after any edit to a skill or a status doc:   python3 lint_wording.py <skills_folder> [--hub FILE] [--notes PATH]... [--skip TEXT]...
`skills_folder` is required. `--hub` names the hub file that holds the canonical H5, spend and retry-cap definitions (default: video-bot.md), so the linter works on this pack's layout as well as a skills/video-bot/SKILL.md tree. When a README.md or an optional docs/ folder sits next to that skills folder, those docs are checked too. `--notes PATH` (repeatable; a file or a folder, searched for .md,
.json, .yaml, .yml, .txt) adds more docs, such as the owner's own notes or the draft profile; `--skip TEXT` leaves out any path that
contains TEXT. Doc suffixes are matched in any letter case (.MD and .markdown are linted). An unreadable folder, a folder-link loop, an empty or root `--skip`, a repeated `--hub`, or no file left to lint is NOT RUN (exit 3); folder links are followed.
Exit 0 = clean, 1 = at least one violation (printed as file:line: rule: sentence), 3 = NOT RUN.

EVERY rule runs on EVERY doc it scans (skills, status docs, notes, JSON profile). There are no doc-specific subsets. The only exemptions
are the hub's own H5, spend and regeneration-cap definitions (the sources; skipped wherever the hub file is passed, as a skill or as a notes doc), and, for rule D, the gate-results file (it holds the list).

KEYWORD AID, NOT A PROOF: this lint catches the listed phrases and their common forms, not every rewording. The binding posting rule is
structural: the bot never posts or publishes, and the owner's own tap on an approval card is the only way anything goes public.
Details of what it catches: the hub's H5 must be the exact full line; a sentence before or after the exact H5 sentence in the same bullet
is a violation unless it is an allowed lead-in or an approved tail; the exact H5 sentence with an added exception, timing or default
(EXCEPTION_WORDS) is a violation; repost, reupload, republish, crosspost, autopost and auto-publish count as posting words; "schedule it on
YouTube", "make it public" and "release it to the channel" count too; a pointer to H5 that says "automatically" or "right away" is a
violation; the hub's regeneration-cap block is linted sentence by sentence; mapping.md and models/ folders are linted; a --notes path
with no doc file is NOT RUN. One structural sentence (STRUCT_SENTENCE) is allowed word for word.

Canonical sentences (the CANON block below is the one place they live):
  H5 posting rule:  "Never posts or uploads without the owner's explicit yes on that exact post"
  Spend rule:       "The yes covers the shown estimate: the billed amount may be lower, and is never higher without a new yes."
A doc that states either rule must contain that sentence word for word, or only point to the hub ("see hub H5", "see hub spend rule").

Rule A, posting: a sentence that talks about posting, sharing, publishing, uploading or tweeting (any tense: "published",
"uploaded", "posted", "shared" count; so do "go live" and "go public") must carry the exact H5 text or be a bare pointer. A pointer
that also restates the rule in other words (yes, approval, without, never, only...) is a violation, and so is any other wording of
the rule ("posts or uploads without your yes", "no posting or uploading without the owner's explicit yes on that exact post").
Rule B, retries: a sentence that makes the bot regenerate, retake, retry, redo or re-roll something, or ask for "another take" or a
"new take", must point to the hub's one retry cap ("retry cap" or "regeneration cap"; the song vendor's own `song_create_retries`
setting is its own cap).
Rule C, spend wording: "exact" or "exactly" must not sit in front of total, cost, price, amount, spend or bill. A sentence that
states the estimate rule in its own words ("the yes covers that estimate", "the bill may be lower", "never higher", "stop and ask
again before going past it") must be the canonical spend sentence or a bare pointer. A looser sentence about a yes on the total
or estimate must sit in a block that holds the canonical sentence, or point to the hub spend rule. A spend pass condition may not allow a tolerance above the shown total ("±10%", "within 5%"): credits used must be at or under it.
An H5 pointer may not sit on a different rule: a sentence that points to H5 and also says something else about who acts (yes, tap, without, only...) is a violation.
Rule D, status: a dedicated gate-results file is the ONLY place that lists open or not-run items. In every other doc, a sentence with
"open:", "open items:", "NOT RUN", a heading that starts with "Open", or an open item restated in free text ("still open", "still
needed", "not yet run", "needs a human", "remains open") must be a pointer: it has to name the gate-results file and its "Open list"
("Open items: see gate-results, Open list").
Phrases listed in BENIGN below (words like "post mockup" or "shared beat" that are not about posting) exempt their sentence from rule
A only if the sentence has none of the approval or trigger words in TRIGGER_WORDS."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import validate as V_

# ---- CANON: the one place the two canonical sentences live ----
H5_SENTENCE = "Never posts or uploads without the owner's explicit yes on that exact post"
SPEND_SENTENCE = "The yes covers the shown estimate: the billed amount may be lower, and is never higher without a new yes"
H5_EXACT = H5_SENTENCE.lower()
SPEND_EXACT = SPEND_SENTENCE.lower()
# a spend rule that is only pointed at: "(see hub spend rule)", "per hub spend rule", "hub spend rule applies"
SPEND_POINTER = re.compile(r"(\((see )?(the )?hub spend rule\)|\(hub\s*§\s*spend\)|\bhub\s*§\s*spend\b|\b(see|per|under|as in|follows|follow|obeys|obey)\s+(the\s+)?hub\s+spend rule\b|\bhub spend rule applies\b)", re.I)
# the estimate rule worded another way: these sentences must be the canonical sentence word for word
SPEND_STRONG = re.compile(r"(\byes\s+covers\b|\bcovers\s+(the|that|this)\s+(shown\s+)?(estimate|total)\b|\bbill(ed|ing)?\b[^.]*\blower\b|\blower\b[^.]*\b(bill|billed|billing)\b|\bnever\s+higher\b|\bask\s+again\b|\bgoing\s+past\b|\bpast\s+the\s+(shown\s+)?(estimate|total)\b)", re.I)
# a looser yes-on-the-total sentence: allowed when its block holds the canonical sentence or it points to the hub spend rule
# a spend pass condition may not allow the bill above the total shown: "within 10%", "±10%", "plus or minus 5%", "up to 5% over"
SPEND_TOLERANCE = re.compile(r"(±|\+/-|plus or minus|within|up to|tolerance of|tolerance)\s*\d+(\.\d+)?\s*(%|percent)|\d+(\.\d+)?\s*(%|percent)\s+(over|above|more than)\b", re.I)
SPEND_TERMS = re.compile(r"\b(cost|credits?|spend|spent|bill|billed|total|price|amount|dollars?)\b", re.I)
SPEND_WEAK = re.compile(r"\b(yes|approval|approve\w*|go-ahead)\b[^.]{0,45}\b(on|for|to)\b[^.]{0,25}\b(total|estimate)\b", re.I)
POST_WORDS = re.compile(r"\b(?:re-?|cross-?|auto-?)?(post|posts|posted|posting|publish|publishes|published|publishing|share|shares|shared|sharing|upload|uploads|uploaded|uploading|tweet|tweets|tweeted|tweeting|(go|goes|going|went)\s+(live|public))\b", re.I)
# posting by another name: "schedule it on the channel", "make it public", "release it to the channel" (a keyword aid, like every list here)
POST_SYNONYMS = re.compile(r"\b(schedul\w*|push\w*)\b[^.;]{0,40}\b(youtube|tiktok|instagram|channel|social|public)\b|\breleas\w*\b[^.;]{0,40}\b(to|on|onto|for)\s+(the |a |your |his |her |its )?(channel|youtube|tiktok|instagram|public|social)\b|\bmak\w+\s+(it|them|this|that|the \w+)\s+(public|live)\b", re.I)
RETRY_WORDS = re.compile(r"\b(regenerat\w*|retak\w+|retry|retries|retrying|redo|redoes|redone|re-?roll\w*|re-?generat\w*|another takes?|new takes?)\b", re.I)
SPEND_WORDS = re.compile(r"\bexact(ly)?[\s-]+((credit|dollar|money|price)(\s+or\s+\w+)*[\s-]+)?(total|cost|costs|price|prices|amount|spend|bill|action and (the )?total)\b", re.I)
# A pointer is only a pointer: "(hub H5)", "see hub H5", "per hub H5", "hub H5 applies". It must not restate the rule in other
# words, so a sentence that points to H5 AND carries any of RESTATE_WORDS is still a violation (use the exact H5 text instead).
H5_POINTER = re.compile(r"(\((see )?(hub )?H5\)|\b(see|per|under|as in|follows|follow|obeys|obey)\s+(the\s+)?(hub\s+)?(house rule\s+)?H5\b|\b(hub\s+)?H5 applies\b|\bhouse rule H5\b)", re.I)
# An exempt (BENIGN) phrase hides its sentence from rule A only when the sentence carries none of these approval or trigger words.
# Otherwise a rule built around a harmless phrase ("Create the social post when the owner says ok.") would go unseen.
TRIGGER_WORDS = re.compile(r"\b(automatic\w*|auto|daily|schedul\w*|channel|youtube|tiktok|instagram|yes|ok|okay|approv\w*|says?|said|after|when|once|live|goes|go|public|send\w*|sent)\b", re.I)
RESTATE_WORDS = re.compile(r"\b(automatic\w*|auto|right away|immediately|as soon as|straight|directly|yes|approv\w*|permission|consent|without|never|only|unless|explicit\w*|ok|okay|confirm\w*|ask\w*|wait\w*|tap\w*)\b", re.I)
POSTS_OR_UPLOADS = re.compile(r"posts? or uploads?\b", re.I)
CAP_POINTER = re.compile(r"(retry cap|regeneration cap|song_create_retries)", re.I)

# Single literal phrases that contain a posting/retry word but are not about the rule (matched case-insensitively and removed
# first). Keep each entry a specific phrase: a broad pattern such as "(every|each|a) post" once hid a real drift ("taps every post").
# social post / x post: the platform's content format; no post marked ready, planned post, post results, post numbers: calendar
# and analytics wording in channel-slate; post mockup: a graphic style; the rest are nouns or compounds that are not an action.
BENIGN = [
    r"post mockup", r"reference video the owner shared", r"shared rules", r"never ask the owner to upload", r"post (results|numbers)", r"post-finish", r"post-production", r"post-checks?", r"posting calendar", r"planned post", r"social post", r"\bx post\b", r"no post marked ready",
    r"on-screen share", r"\blead share\b", r"share one emotion word", r"shared? (element|beat|context|pronunciation|finishing|video finishing|specs?|line)",
    r"upload (step|manager|or public link)", r"intake the upload", r"published (rate|per-second|price|prices)",
    r"no shared",
    # status words and owner to-dos that are not the posting rule: "Not published." / "check X before publishing"
    r"\bnot published\b", r"\bnothing\s+(?:(?:is|was|has\s+been)\s+)?(?:created,\s+)?(?:posted|shared|published)(?:(?:,\s+|\s+or\s+)(?:posted|shared|published|sent))*(?=\W|$)",
    r"\bbefore publishing\b", r"share the joke", r"shared files",
]
BENIGN_RE = re.compile("|".join(BENIGN), re.I)

def blocks(path):
    """yield (first_line_number, text): wrapped lines are joined; a bullet (`-`, `*` or `+` followed by a space), numbered item, table row or heading (`#` followed by a space) starts a new block; a line that starts with bold or italic text continues the block."""
    for n, text, _indent in blocks_indented(path):
        yield n, text

def blocks_indented(path):
    """like blocks(), and also yield the indent of the block's first line: (first_line_number, text, indent)."""
    cur, start, ind = [], 0, 0
    one_line = path.endswith(".json")      # JSON: each line is its own block, so a reported line number is the real line
    for n, line in enumerate(V_.read_text(path).split("\n"), 1):     # strict UTF-8 and the shared normalizer; anything else is NOT RUN
        t = line.strip()
        starts_new = (not t) or one_line or bool(re.match(r"([-*+](\s|$)|\d+[.)](\s|$)|\||#{1,6}(\s|$)|---)", t))
        if starts_new and cur:
            yield start, " ".join(cur), ind; cur = []
        if t:
            if not cur:
                start = n; ind = len(line) - len(line.lstrip())
            cur.append(t)
            if t.startswith("#"):
                yield start, " ".join(cur), ind; cur = []
    if cur:
        yield start, " ".join(cur), ind

# the hub's own canonical blocks: H5 only with its exact sentence (a loosened H5 line is linted like any other text), and the retry cap
CANON_BLOCK = re.compile(r"-\s*\**H5\**\s+" + re.escape(V_.H5_SENTENCE) + r"\.(\s+This is the one posting rule\.)?\s*$")
CAP_BLOCK = re.compile(r"-\s*\**Regeneration cap\b")

CANON_SUBS = {
    "Every deliverable is a draft handed back as a file.",
    "To post or upload, put the exact post (title, text, file, visibility, destination) on an approval card and wait. The only yes is the owner's tap on that card; a chat message is not a tap.",
    "One card per post: a tap on one post is not a tap on the next, and every retry, including after an error, needs a new card tap. After an error, check whether it went through before offering one.",
    "If the platform shows no approval card, the bot does not post or upload: it prepares everything and the owner uploads it themselves.",
    "Saving to the owner's own storage (filing) is not posting.",
    'Every "redo" or "regenerate" means this cap.',
    "Song Creates use song_create_retries (setup).",
}

def sentences(path, hub=False):
    """yield (line, sentence, block). In the hub file, the blocks that define H5 and the regeneration cap, with their indented sub-bullets, are skipped:
    they are the source the other docs must match."""
    canon = False
    for n, block, ind in blocks_indented(path):
        if hub and CANON_BLOCK.fullmatch(block):
            canon = True
            continue
        if hub and CAP_BLOCK.match(block):
            canon = True
            for part in re.split(r"(?<=[.!?])\s+(?=[A-Z*`(\[\"])", block):     # the cap block is linted sentence by sentence like any text
                if part.strip():
                    yield n, part.strip(), block
            continue
        if hub and canon and ind > 0 and block.startswith("-"):
            if re.sub(r"^-\s*", "", block).strip() in CANON_SUBS:
                continue        # an approved sub-bullet of the H5 or regeneration-cap block; any other sub-bullet is linted as text
        canon = False
        for part in re.split(r"(?<=[.!?])\s+(?=[A-Z*`(\[\"])", block):
            if part.strip():
                yield n, part.strip(), block

# Rule D words. Besides "open:" and "NOT RUN", a doc may not restate an open item in free text ("still open", "not yet run", "needs a
# human"...): it has to point to the Open list instead.
# A sentence that tells the bot how to LABEL a check ("mark them NOT RUN", "never PASS") is a definition, not a status.
VERDICT_RULE = re.compile(r"\bnever\s+(a\s+)?PASS\b|\bnever\s+mark\b|\bmark\s+(them|it|each|a\s+check)\b|\bsays?\s+NOT RUN\b|\*\*ready\*\*|\bprints?\s+\*{0,2}NOT RUN\b|\bis\s+marked\s+NOT RUN\s+with\b")
STATUS_WORDS = re.compile(r"((?-i:\bNOT RUN\b)|\bopen(\s+items?)?\W*:|^\W*#+\s*open\b"
    r"|\bstill\s+(open|needed|needs?|required|to\s+do|to\s+be\s+(done|run|checked|reviewed)|pending|outstanding|unchecked|unreviewed)\b"
    r"|\bnot\s+yet\s+(run|done|checked|reviewed|tested|verified|started)\b|\bnot\s+done\s+yet\b|\byet\s+to\s+(be\s+)?(run|done|checked|reviewed|do)\b"
    r"|\bneeds?\s+(a\s+)?(human|ear-?check|eye-?check)\b|\b(has|have)\s+not\s+been\s+(run|done|checked|reviewed)\b|\bremains?\s+open\b|\bonly\s+a\s+paper\s+dry-?run\b|\bno\s+(real|live)\b[^.]*\bhave\s+been\s+run\b)", re.I)
STATUS_POINTER = re.compile(r"gate-results\S*\s*,?\s*(the\s+)?[\"“]?open list", re.I)
DOC_SUFFIXES = (".md", ".markdown", ".yaml", ".yml", ".txt", ".json")     # matched case-insensitively
SKIP_DIRS = ("__pycache__", ".git", "node_modules")      # only caches, git data and installed packages; mapping.md and models/ are linted

# words that add an exception, a timing, a default or a different gate around the exact H5 text ("unless", "except", "automatic", "when", ...).
# A keyword list: it catches these words and their common forms, not every possible qualifier (see the README).
EXCEPTION_WORDS = re.compile(r"\b(unless|except\w*|but|other than|apart from|besides|aside from|automatic\w*|auto|autopilot|however|instead|always|anyway|right away|immediately|as soon as|straight away|"
                             r"if|when|whenever|once|while|although|though|even|default|daily|weekly|schedul\w*|skip\w*|ignor\w*|waiv\w*|no yes|no need|needs? no|"
                             r"free to|allowed|allowing|permit\w*|may|can|might|sometimes|usually|normally|generally|mostly|typically|often|rarely|"
                             r"exclud\w*|save for|barring|aside|not including|not for|minus|own channel|own account|own storage|trusted|pre-?approved|standing|blanket|from now on|going forward|already)\b", re.I)

# the structural statement (the bot never posts; the owner's tap is the only way anything goes public): exact sentence only
STRUCT_SENTENCE = "The bot never posts or publishes; the owner's own tap on an approval card is the only way anything goes public, so a missed keyword cannot post anything"
STRUCT_EXACT = STRUCT_SENTENCE.lower()

# Approved sentences that may follow the exact H5 sentence in the same bullet or line (compared without a trailing period).
# "This is the one posting rule." is allowed in every file, not only the hub. The others are the getting-started.md card sentence
# and the package README sentence that names the approval-card tap.
H5_TAILS = {
    "this is the one posting rule",
    "that yes is your tap on an approval card; a chat message does not count, and with no card it hands you the file and you do it yourself",
    "finished files come back to you, and the only yes is your tap on an approval card",
}

def _h5_tail(s):
    return s.strip().rstrip(".").strip()

def exact_h5(low):
    """the sentence carries the exact H5 text, with only an allowed lead-in and no added exception, timing or default around it."""
    if H5_EXACT not in low:
        return False
    # text before the exact sentence: only a list marker, "H5", "Post or upload: it", "it" or "the bot" (optional markdown bold)
    head, tail = low.split(H5_EXACT, 1)
    if re.fullmatch(r"[-*\s]*(h5\s+|post or upload:\s+it\s+|it\s+|the bot\s+\**)?", head) is None:
        return False
    # nothing may follow the exact sentence except a pointer to H5 or the canonical tail "This is the one posting rule."
    tail_ok = re.fullmatch(r"\**\s*(\(\s*(see\s+)?(hub|house rule)?\s*h5\s*\))?\s*[.;]?\s*(this is the one posting rule\.?)?\s*", tail) is not None
    return tail_ok and not EXCEPTION_WORDS.search(low.replace(H5_EXACT, " ", 1))

def exact_struct(low):
    return re.fullmatch(r"-?\s*" + re.escape(STRUCT_EXACT) + r"\.?", low.strip()) is not None

def check_sentence(rel, n, s, block, status_source=False):
    """ALL rules, on one sentence. status_source: the gate-results file, which holds the Open list (exempt from rule D only)."""
    bad = []
    low = s.lower().replace("\u2019", "'")
    clean = s if TRIGGER_WORDS.search(s) else BENIGN_RE.sub(" ", s)
    # Rule C: spend wording
    if SPEND_WORDS.search(s):
        bad.append((rel, n, "C spend wording (say the yes covers the estimate shown)", s))
    has_canon = SPEND_EXACT in low
    if not has_canon:
        pointer = SPEND_POINTER.search(s)
        if SPEND_STRONG.search(s):
            bad.append((rel, n, "C spend rule in other words: use the canonical spend sentence word for word (" + SPEND_SENTENCE + "), or only point to the hub spend rule", s))
        elif SPEND_WEAK.search(s) and not pointer and SPEND_EXACT not in block.lower().replace("\u2019", "'"):
            bad.append((rel, n, "C a yes on the total or estimate with no canonical spend sentence in its block: add the canonical sentence or point to the hub spend rule", s))
    if SPEND_TOLERANCE.search(s) and SPEND_TERMS.search(s):
        bad.append((rel, n, "C a spend pass condition with a tolerance above the total shown (credits used must be at or under the shown total; see hub spend rule)", s))
    # Rule A0: a sentence after the exact H5 sentence in the same block must be an approved tail (allowed in every file, not only the hub)
    blow = block.lower().replace("\u2019", "'")
    is_h5_follow = H5_EXACT not in low and H5_EXACT in blow and blow.find(low) > blow.find(H5_EXACT)
    if is_h5_follow and _h5_tail(low) not in H5_TAILS:
        bad.append((rel, n, "A a sentence added after the exact H5 sentence (only a pointer or an approved tail may follow it)", s))
    # Rule A0b: nothing may come before the exact H5 sentence in the same block either (a lead-in sentence is a qualifier)
    if H5_EXACT not in low and H5_EXACT in blow and -1 < blow.find(low) < blow.find(H5_EXACT):
        if re.fullmatch(r"[-*\s]*(h5|post or upload:\s+it|it|the bot\s*\**)?", _h5_tail(low)) is None:
            bad.append((rel, n, "A a sentence added before the exact H5 sentence in the same bullet (put it on its own line or drop it)", s))
    # Rule A: posting
    if is_h5_follow and _h5_tail(low) in H5_TAILS:
        pass        # an approved tail after H5, including "This is the one posting rule." outside the hub
    elif exact_struct(low):
        pass        # the one structural sentence, word for word
    elif POSTS_OR_UPLOADS.search(clean):
        if not exact_h5(low):
            bad.append((rel, n, "A posting rule is not the exact H5 text", s))
    elif (POST_WORDS.search(clean) or POST_SYNONYMS.search(clean)) and "no posting or uploading" not in low and not exact_h5(low):
        if not H5_POINTER.search(clean):
            bad.append((rel, n, "A posting/sharing/publishing/uploading sentence is neither the exact H5 text nor a pointer to H5", s))
        elif RESTATE_WORDS.search(H5_POINTER.sub(" ", clean)):
            bad.append((rel, n, "A pointer to H5 that also restates the rule in other words: use the exact H5 text, or only a short pointer", s))
    elif "no posting or uploading" in low and not exact_h5(low):
        bad.append((rel, n, "A posting rule is not the exact H5 text", s))
    # Rule B: retries
    if RETRY_WORDS.search(clean) and not CAP_POINTER.search(clean):
        bad.append((rel, n, "B retry trigger does not point to the hub retry cap", s))
    # Rule D: status
    if not status_source and STATUS_WORDS.search(s) and not STATUS_POINTER.search(s) and not VERDICT_RULE.search(s):
        bad.append((rel, n, "D status wording outside gate-results: use a pointer (Open items: see gate-results, Open list)", s))
    return bad

def lint_file(path, rel, hub=False):
    bad = []
    status_source = os.path.basename(path).startswith("gate-results")
    for n, s, block in sentences(path, hub):
        bad += check_sentence(rel, n, s, block, status_source)
    return bad

def expand(paths, skip=()):
    """files from a list of files and folders (docs only, any letter case, in a stable order; an unreadable folder or a link loop raises
    InvalidInput, folder links are followed); `skip` drops any path that contains one of its texts."""
    out = []
    for p in paths:
        if os.path.isfile(p):
            out.append(p)
        elif os.path.isdir(p):
            out += [f for f in V_.walk_files(p, SKIP_DIRS) if f.lower().endswith(DOC_SUFFIXES)]
    return [f for f in out if not any(t in f for t in skip)]

def _is_hub(path, hub):
    """True if `path` is the hub file (`--hub`, default video-bot.md)."""
    name = os.path.basename(hub.replace("\\", "/").rstrip("/"))
    p = path.replace(os.sep, "/")
    return p == hub or p.endswith("/" + name) or os.path.basename(p) == name

def lint(root, docs=(), skip=(), hub="video-bot.md"):
    """Every rule on every doc: the skills folder `root`, then each file or folder in `docs` (README, notes, profile...)."""
    bad = []
    for p in expand([root], skip):
        rel = os.path.relpath(p, root)
        bad += lint_file(p, rel, _is_hub(rel, hub) or _is_hub(p, hub))
    base = os.path.dirname(os.path.abspath(root))
    for p in expand(list(docs), skip):
        rel = os.path.relpath(os.path.abspath(p), base)
        bad += lint_file(p, rel, _is_hub(rel, hub) or _is_hub(p, hub))
    return bad

def package_docs(pkg):
    """the docs that sit next to the skills folder: README.md and any extra docs folder the caller passes."""
    d = [os.path.join(pkg, "README.md")] if os.path.isfile(os.path.join(pkg, "README.md")) else []
    extra_docs = os.path.join(pkg, "docs")
    if os.path.isdir(extra_docs):
        d.append(extra_docs)
    return d

if __name__ == "__main__":
    try:
        args, notes, skip, folder, hub, i = sys.argv[1:], [], [], None, "video-bot.md", 0
        if args and args[0] in ("-h", "--help"):
            print(__doc__ or "")
            print("Usage: lint_wording.py <skills-folder> [--hub FILE] [--notes PATH] [--skip PATH]")
            print("  --hub FILE   hub file with the canonical H5 / spend / retry-cap text (default: video-bot.md)")
            sys.exit(0)
        if not args:
            print("NOT RUN: pass a skills folder to lint"); sys.exit(3)
        V_.reject_repeats(args, repeatable=("--notes", "--skip"))
        while i < len(args):
            if args[i] == "--notes" and i + 1 < len(args):
                notes.append(args[i + 1]); i += 2
            elif args[i] == "--skip" and i + 1 < len(args):
                if args[i + 1].strip().strip("/\\.") == "":
                    print("NOT RUN: --skip needs a path text that is not empty, '/' or '.' (it would match every file)"); sys.exit(3)
                skip.append(args[i + 1]); i += 2
            elif args[i] == "--hub" and i + 1 < len(args):
                hub = args[i + 1]; i += 2
            elif args[i].startswith("-") or folder is not None:
                print(f"NOT RUN: unexpected argument {args[i]!r} (usage: lint_wording.py <skills-folder> [--hub FILE] [--notes PATH] [--skip PATH])"); sys.exit(3)
            else:
                folder = args[i]; i += 1
        if not folder:
            print("NOT RUN: pass a skills folder to lint"); sys.exit(3)
        root = folder
        if not os.path.isdir(root):
            print(f"NOT RUN: {root} is not a folder"); sys.exit(3)
        md = [f for f in V_.walk_files(root, SKIP_DIRS) if f.lower().endswith((".md", ".markdown"))]
        left = expand([root], skip)
        if not left:
            print(f"NOT RUN: no file left to lint in {root} (nothing matches the doc suffixes, or --skip removed everything)"); sys.exit(3)
        if not md:
            print(f"NOT RUN: no markdown files in {root}"); sys.exit(3)
        if not any(_is_hub(p, hub) for p in md):
            print(f"NOT RUN: hub file {hub} not found in {root}"); sys.exit(3)
        if not any(_is_hub(p, hub) for p in left):
            print(f"NOT RUN: --skip removed the hub file {hub}; it must be linted"); sys.exit(3)
        if not V_.hub_has_h5([p for p in md if _is_hub(p, hub)]):
            print(f"NOT RUN: hub file {hub} has no exact H5 definition"); sys.exit(3)
        missing = [n for n in notes if not os.path.exists(n)]
        if missing:
            print(f"NOT RUN: {missing[0]} does not exist"); sys.exit(3)
        empty = [n for n in notes if not expand([n], skip)]
        if empty:
            print(f"NOT RUN: --notes {empty[0]} holds no doc file to lint"); sys.exit(3)
        bad = lint(root, package_docs(os.path.dirname(os.path.abspath(root))) + notes, skip, hub=hub)
        for rel, n, rule, s in bad:
            print(f"{rel}:{n}: {rule}: {s[:200]}")
        print(f"lint_wording: {len(bad)} violation(s) in {root} and its docs")
        sys.exit(1 if bad else 0)
    except SystemExit:
        raise
    except Exception as e:
        print(f"NOT RUN: {e}"); sys.exit(3)
