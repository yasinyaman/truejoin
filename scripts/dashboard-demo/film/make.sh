#!/usr/bin/env bash
# The whole film, from a clean setup: the terminal part takes the setup down and
# starts it afresh, then each part is filmed in order, then join.sh and tr_md.js.
# Run from the repository's root, with the images built (make dashboard-demo-up).
set -euo pipefail
here="$(dirname "$0")"
OUT="${OUT:-demo-out}"
[ -d "$OUT/node_modules/@xterm/xterm" ] || npm install --no-save --prefix "$OUT" @xterm/xterm@5
rm -f "$OUT"/film/[0-9][0-9]-*
python3 "$here/terminal.py" "$OUT/film/setup.cast"
for part in setup database superset discovery publishing dashboard updates cards; do
  node "$here/record.js" "$part"
done
bash "$here/join.sh"
node "$here/tr_md.js"
