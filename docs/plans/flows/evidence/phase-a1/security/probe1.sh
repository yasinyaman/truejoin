#!/bin/bash
# Who may call what: every key against the three routes.
B=http://127.0.0.1:18231/api/v1
W='from=2026-01-01T00:00:00&to=2027-01-01T00:00:00'
declare -A K=( [none]="" [wrong]="nope" [admin]=probe-admin-key-000000000001 [reader]=probe-reader-key-00000000002 [tenant]=probe-tenant-key-00000000003 [elsewhere]=probe-other-filter-key-00004 [queryonly]=probe-query-only-key-0000005 )
for who in none wrong admin reader tenant elsewhere queryonly; do
  for path in "/flows" "/flows/supply-chain" "/flows/supply-chain/metrics?$W" "/flows/nosuch" "/flows/nosuch/metrics?$W"; do
    if [ -z "${K[$who]}" ]; then
      out=$(curl -s -w ' [%{http_code} %{time_total}s]' "$B$path")
    else
      out=$(curl -s -w ' [%{http_code} %{time_total}s]' -H "X-API-Key: ${K[$who]}" "$B$path")
    fi
    echo "$who $path -> ${out:0:160} ... ${out: -22}"
  done
done
