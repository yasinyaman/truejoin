#!/bin/sh
# Point 4: a source that fails: what the log, the trail and the answer hold. A limit of its own is put on
# the reviewer's database for it, and taken off.      sh f1_fallback.sh > f1.txt
SQL() { PGPASSWORD=flows psql -h 127.0.0.1 -p 5544 -U flows -d postgres -Atc "$1"; }
L=/tmp/sec-a2/s8881.log; T=/tmp/sec-a2/8881/audit.jsonl; B=http://127.0.0.1:8881/api/v1/flows/supply-chain; W='from=2026-11-24T01:02:03&to=2026-12-25T00:00:00'
get() { curl -s -m 100 -w ' [%{http_code} in %{time_total} s]' -H 'X-API-Key: sample-sec-a2-reader' "$B$1" | tail -c 230; echo; }
for ms in 0 1 3 4 5 5 5 5 6; do SQL "ALTER DATABASE screen_supply_8881 SET statement_timeout = $ms" >/dev/null; a=$(wc -l < $L); b=$(wc -l < $T)
  echo "== the source gives up after $ms ms (0: never)"; for p in "/metrics?database=supply&$W" "/metrics?database=supply&$W&by=place" "/history?database=supply&count=53&every=1"; do get "$p"; done
  echo "log:"; tail -n +$((a+1)) $L | sed 's/\x1b\[[0-9;]*m//g' | grep -v "DEBUG.*OpenAPI" | cut -c1-260 | sort | uniq -c | head -12; echo "trail:"; tail -n +$((b+1)) $T | cut -c1-330
  echo "SQL, a step or a moment of the request in the new lines: $(tail -n +$((a+1)) $L | grep -ciE 'select |tj_|01:02:03|amount_total') in the log, $(tail -n +$((b+1)) $T | grep -ciE 'select |tj_|01:02:03|amount_total') in the trail"; done
SQL "ALTER DATABASE screen_supply_8881 RESET statement_timeout"
