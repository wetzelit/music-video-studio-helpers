#!/usr/bin/env bash
# Engagement gate, automated part. Fails if a prompt, lock or character file asks for a flat, no-emotion face.
# Usage: flat-emotion-check.sh <file>... ; exit 0 clean, 1 if banned wording found, 3 NOT RUN (no files, an unknown option, a file that is missing, unreadable, empty, not UTF-8 text, or that mixes Latin with Greek or Cyrillic letters inside a word).
# The text is normalized first (NFKC; zero-width and soft-hyphen characters removed; no-break spaces and dash look-alikes mapped), so hidden characters cannot hide banned wording.
# "lips closed" / "mouth closed" for non-singing shots is mouth control and is allowed.
# Negated phrases ("not blank/stoic", "never deadpan") are ignored. Override only when the owner explicitly asked: put "owner-asked-flat" on that line.
if [ $# -eq 0 ]; then
  echo "NOT RUN: no files given"
  exit 3
fi
pat='serious[ ,-]*neutral|neutral (facial )?expression|no smil(e|ing)|not smiling|without (a )?smile|stoic|blank (expression|stare|face|look)|expressionless|emotionless|deadpan|flat (affect|expression)|no emotion|poker[ -]face|unsmiling'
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
  # The text goes through the shared normalizer (qa/validate.py): strict UTF-8, NFKC, zero-width and soft-hyphen characters removed,
  # no-break spaces and dash look-alikes mapped, NOT RUN on Latin mixed with Greek or Cyrillic letters. Its exit 3 stops this script.
  norm=$(python3 "$here/../qa/validate.py" normalize "$f" 2>&1); nrc=$?
  if [ $nrc -ne 0 ]; then
    if [ $nrc -eq 3 ]; then echo "$norm"; else echo "NOT RUN: the text normalizer (python3 qa/validate.py) could not run (exit $nrc)"; fi
    exit 3
  fi
  if ! printf '%s' "$norm" | sed -E 's/^[0-9]+://' | grep -q '[^[:space:]]'; then
    echo "NOT RUN: $f has no text after normalizing"
    exit 3
  fi
  hits=$(printf '%s\n' "$norm" | grep -vi 'owner-asked-flat' \
    | sed -E 's/\b(not|never|no longer|avoid|banned:?)[ ]+[^,;.)]*//Ig' | grep -iE "$pat")
  if [ -n "$hits" ]; then echo "FLAT WORDING in $f:"; echo "$hits" | cut -c1-300 | head -20; rc=1; fi
done
exit $rc
