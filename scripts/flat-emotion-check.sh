#!/usr/bin/env bash
# Engagement gate, automated part. Fails if a prompt, lock or character file asks for a flat, no-emotion face.
# Usage: flat-emotion-check.sh <file>... ; exit 0 clean, 1 if banned wording found, 3 NOT RUN (no files, or a file is missing or unreadable).
# "lips closed" / "mouth closed" for non-singing shots is mouth control and is allowed.
# Negated phrases ("not blank/stoic", "never deadpan") are ignored. Override only when the owner explicitly asked: put "owner-asked-flat" on that line.
if [ $# -eq 0 ]; then
  echo "NOT RUN: no files given"
  exit 3
fi
pat='serious[ ,-]*neutral|neutral (facial )?expression|no smil(e|ing)|not smiling|without (a )?smile|stoic|blank (expression|stare|face|look)|expressionless|emotionless|deadpan|flat (affect|expression)|no emotion|poker[ -]face|unsmiling'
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
  if ! grep -Iq '[^[:space:]]' "$f"; then
    echo "NOT RUN: $f is not a text file or has no text"
    exit 3
  fi
  hits=$(grep -nE '.' "$f" | grep -vi 'owner-asked-flat' \
    | sed -E 's/\b(not|never|no longer|avoid|banned:?)[ ]+[^,;.)]*//Ig' | grep -iE "$pat")
  if [ -n "$hits" ]; then echo "FLAT WORDING in $f:"; echo "$hits" | cut -c1-300 | head -20; rc=1; fi
done
exit $rc
