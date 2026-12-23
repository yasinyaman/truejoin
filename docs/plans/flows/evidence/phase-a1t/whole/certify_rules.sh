#!/bin/sh
# M1: what `flow certify` says when the firm's preset changed between the check and the certification.
cd /home/claude/truejoin-sec; export UV_SYSTEM_CERTS=1
T="uv run --frozen truejoin flow -c /tmp/phase-a1t/m1/config.yaml"
P=/tmp/phase-a1t/m1/presets/depo.yaml
say() { printf '\n== %s\n' "$1"; }
printf 'preset: depo\ntitle: Depo\nrules:\n  grace_days: 2\n' > $P
say "1. check, the preset says grace_days: 2"
$T check -d tedarik -f /tmp/phase-a1t/m1/depo.yaml 2>&1 | grep -v UV_NATIVE | grep -i "rule\|grace\|digest\|supply-depo\|STOP\|order_holds" | head -8
say "2. the preset is changed: grace_days 45, entry last, backdated kept. certify of the same file:"
printf 'preset: depo\ntitle: Depo\nrules:\n  grace_days: 45\n  entry: last\n  backdated: kept\n' > $P
$T certify -d tedarik -f /tmp/phase-a1t/m1/depo.yaml --by sample-certifier 2>&1 | grep -v UV_NATIVE | grep -v "^  ok\|^  info" | tail -14
say "3. stages in the wrong order, preset back to grace_days 2 alone: certify"
printf 'preset: depo\ntitle: Depo\nrules:\n  grace_days: 2\n' > $P
$T certify -d tedarik -f /tmp/phase-a1t/m1/wrong.yaml --by sample-certifier 2>&1 | grep -v UV_NATIVE | grep -v "^  ok\|^  info" | tail -8; echo "   exit $?"
say "4. the same definition once the preset says backdated: kept: certify, with no --accept"
printf 'preset: depo\ntitle: Depo\nrules:\n  grace_days: 2\n  backdated: kept\n' > $P
$T certify -d tedarik -f /tmp/phase-a1t/m1/wrong.yaml --by sample-certifier 2>&1 | grep -v UV_NATIVE | grep -v "^  ok\|^  info" | tail -14
say "5. what the trail kept of the certifications"
grep -c . /tmp/phase-a1t/m1/audit.jsonl; python3 - <<'PY'
import json
for line in open("/tmp/phase-a1t/m1/audit.jsonl"):
    e = json.loads(line)
    print("  ", {k: e[k] for k in e if k in ("action", "actor", "table", "status", "detail", "target", "note", "resource") and e[k] not in (None, "")}, "| keys:", sorted(e)[:20])
PY
say "6. the same with --accept order_holds, then what flow show says above the file"
$T certify -d tedarik -f /tmp/phase-a1t/m1/wrong.yaml --by sample-certifier --accept order_holds 2>&1 | grep -v UV_NATIVE | tail -2
$T show supply-wrong 2>&1 | grep "^#" | head -12
grep -o '"change": "[^"]*"' /tmp/phase-a1t/m1/audit.jsonl
