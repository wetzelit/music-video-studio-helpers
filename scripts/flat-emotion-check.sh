#!/usr/bin/env bash
# Engagement gate, automated part. Fails if a prompt, lock or character file asks for a flat, no-emotion face.
# Usage: flat-emotion-check.sh <file>... ; exit 0 clean, 1 if banned wording found, 3 NOT RUN (no files, an unknown option, a file that is missing, unreadable, empty, not UTF-8 text, or that mixes Latin with Greek, Cyrillic, IPA or Latin Extended-B letters inside a word).
# The text is normalized first (NFKC; every format character, combining mark and invisible filler removed; no-break spaces and dash look-alikes mapped), so hidden characters cannot hide banned wording; accents are dropped for the match ("de\u00e1dpan" is found).
# "lips closed" / "mouth closed" for non-singing shots is mouth control and is allowed.
# A negation directly in front of a banned word ("not blank/stoic", "never deadpan") is ignored; "not smiling", "do not smile and keep a deadpan stare" and "avoid grading but keep her expressionless" are still found. Override only when the owner explicitly asked: put "owner-asked-flat" on that line.
if [ $# -eq 0 ]; then
  echo "NOT RUN: no files given"
  exit 3
fi
# ONE word list for what is banned. pat finds it; ban is the same words, and only these may be cancelled by a directly preceding negation.
# Keyword aid: it catches these phrases and their common forms, not every rewording (the README says so).
core='serious[ ,-]*neutral|neutral( facial)?( expression| face| look)|serious (expression|face|look)|straight[ -]?faced?|stone[ -]?faced|impassive|stoic|blank( expression| stare| face| look| gaze| eyes)?|blank[ -]?(faced|eyed)|expressionless|emotionless|deadpan|flat([ -]affect|[ -]expression)?|no emotion|no expression|poker[ -]?face(d)?|unsmiling|smile[-]?less'
# pat = the banned words, minus the bare adjectives that are fine alone ("neutral grey wall", "a flat lay", "blank canvas"), plus the negated-smile forms
# and "blank" said about the face ("her face is blank", "eyes go blank").
pat="serious[ ,-]*neutral|neutral( facial)?( expression| face| look)|serious (expression|face|look)|straight[ -]?faced?|stone[ -]?faced|impassive|stoic|blank (expression|stare|face|look|gaze|eyes)|blank[ -]?(faced|eyed)|expressionless|emotionless|deadpan|flat[ -](affect|expression)|no emotion|no expression|without (any |a |an )?(emotions?|expressions?)\b|blankly[ -]+(star|gaz|look)[a-z]*|poker[ -]?face(d)?|unsmiling|smile[-]?less|expressions?\s*[-:]\s*neutral|no smil(e|es|ing)|((do|does|did|will|would|should|must|can|could)[ ]*(not|n.t)|not|never|cannot|can.t|won.t)[ ]+(once[ ]+)?smil(e|es|ed|ing)|without (a |any |one )?(single )?smil(e|es|ing)|(face|expression|eyes?|look|gaze|stare|features)[^.;]{0,30}\\bblank(ly)?\\b|\\bstop(s|ped|ping)?[ ]+smil(e|es|ing|ed)\\b"
# a negation counts only when a banned word directly follows it (a list such as "not blank/stoic or deadpan" counts); the rest of the sentence stays checked
ban="(${core})"
sep='([ ]*[/,][ ]*|[ ]+(or|and)[ ]+)'
for a in "$@"; do
  case "$a" in -*) echo "NOT RUN: unknown option $a (this script takes only file names; write ./$a for a file that starts with -)"; exit 3;; esac
done
here=$(cd "$(dirname "$0")" && pwd)
rc=0
for f in "$@"; do
  if [ ! -r "$f" ]; then
    echo "NOT RUN: $f is missing or unreadable"
    exit 3
  fi
  if [ ! -s "$f" ]; then
    echo "NOT RUN: $f is empty"
    exit 3
  fi
  if ! grep -Iq '[^[:space:]]' -- "$f"; then
    echo "NOT RUN: $f is not a text file or has no text"
    exit 3
  fi
  # The text goes through the shared normalizer (qa/validate.py): strict UTF-8, NFKC, every Cf, Mn and Me character and invisible filler removed,
  # no-break spaces and dash look-alikes mapped, NOT RUN on Latin mixed with Greek, Cyrillic, IPA or Latin Extended-B letters. Its exit 3 stops this script.
  norm=$(python3 "$here/../qa/validate.py" match-fold "$f" 2>&1); nrc=$?
  if [ $nrc -ne 0 ]; then
    if [ $nrc -eq 3 ]; then echo "$norm"; else echo "NOT RUN: the text normalizer (python3 qa/validate.py) could not run (exit $nrc)"; fi
    exit 3
  fi
  if ! printf '%s' "$norm" | sed -E 's/^[0-9]+://' | grep -q '[^[:space:]]'; then
    echo "NOT RUN: $f has no text after normalizing"
    exit 3
  fi
  hits=$(printf '%s\n' "$norm" | grep -vi 'owner-asked-flat' \
    | sed -E "s#\b(not|never|no longer|avoid|banned:?)[ ]+(a |an |the )?${ban}(${sep}${ban})*\b##Ig" \
    | sed -E "s#\b(never|can('t|.t|not)|could(n.t| not)|won('t|.t)|will not|does(n.t| not)|did(n.t| not)|would(n.t| not)|do not|don('t|.t))[ ]+stop(s|ped|ping)?[ ]+smil(e|es|ing|ed)\b##Ig" \
    | sed -E "s#\bnon[ -]+stop(s|ped|ping)?[ ]+smil(e|es|ing|ed)\b##Ig" \
    | grep -iE "$pat")
  if [ -n "$hits" ]; then echo "FLAT WORDING in $f:"; echo "$hits" | cut -c1-300 | head -20; rc=1; fi
done
exit $rc
