#!/usr/bin/env bash
# claude supplies the session fields. skid supplies the account's last known percentages.

line="$(python3 -c '
import json
import math
import subprocess
import sys
import unicodedata

def fields(value):
    return value if isinstance(value, dict) else {}

def unsafe(char):
    return char in "[]│\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069" or unicodedata.category(char) in ("Cc", "Cs", "Zl", "Zp")

def part(field, value, max_bytes):
    if isinstance(value, str) and value.strip() and not any(map(unsafe, value)) and len(value.encode()) <= max_bytes:
        return field + " " + value
    return ""

data = fields(json.load(sys.stdin))
model = part("model", fields(data.get("model")).get("display_name"), 256)
effort = part("effort", fields(data.get("effort")).get("level"), 32)
selection = " │ ".join(filter(None, (model, effort)))
directory = fields(data.get("workspace")).get("current_dir")
branch = ""
if isinstance(directory, str) and directory and "\0" not in directory:
    for command in (("symbolic-ref", "--short", "-q", "HEAD"), ("rev-parse", "--short", "HEAD")):
        try:
            result = subprocess.run(["git", "-C", directory, *command], capture_output=True)
        except OSError:
            break
        if result.returncode == 0:
            branch = " " + result.stdout.decode(errors="replace").removesuffix("\n")
            break
    place = directory.rsplit("/", 1)[-1] + branch
else:
    place = ""
place = "".join(" " if unsafe(char) else char for char in place)
context = fields(data.get("context_window")).get("used_percentage")
known = type(context) is int or (type(context) is float and math.isfinite(context))
ctx = "ctx " + (f"{math.floor(context)}%" if known else "--")
print(f"[{selection}] │ " if selection else "", place, " │ ", ctx, sep="")
' 2>/dev/null)" || exit 0
limits="$("$HOME/.local/bin/skid" claude-usage 2>/dev/null)" || limits=''
if [[ ${COLUMNS:-} =~ ^[1-9][0-9]{0,4}$ ]]; then
  # the separators occupy one cell each. count other bytes conservatively.
  LC_ALL=C
  while [[ -n "$limits" ]]; do
    candidate="$line │ $limits"
    width_text="${candidate//│/|}"
    width_text="${width_text//·/.}"
    (( ${#width_text} + 4 <= COLUMNS )) && break
    if [[ "$limits" == *' · '* ]]; then
      limits="${limits% · *}"
    else
      limits=''
    fi
  done
fi
printf '%s\n' "$line${limits:+ │ $limits}"
