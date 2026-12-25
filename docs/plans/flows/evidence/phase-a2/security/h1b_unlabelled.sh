#!/bin/sh
# Point 1, the rest: a database with no masking labels (customer has no approved catalog), the
# database left unsaid, a database that is none, and a flow asked of another database than its own.
#   sh h1b_unlabelled.sh 8881 > h1b.txt
B=http://127.0.0.1:${1:-8881}/api/v1
ask() { # caller method path [body]
  if [ -n "$4" ]; then
    out=$(curl -s -o /tmp/sec-a2-body -w '%{http_code}' -X "$2" -H "X-API-Key: sample-sec-a2-$1" -H 'Content-Type: application/json' --data "$4" "$B$3")
  else
    out=$(curl -s -o /tmp/sec-a2-body -w '%{http_code}' -X "$2" -H "X-API-Key: sample-sec-a2-$1" "$B$3")
  fi
  printf '%-14s %-6s %-70s %s %s\n' "$1" "$2" "$3" "$out" "$(head -c 230 /tmp/sec-a2-body)"
}
echo "# customer: no approved catalog, so no labels. A masked caller is refused every flow."
for who in reader masked masked-admin finance finance-admin; do
  ask $who GET "/flows?database=customer"
  ask $who GET "/flows/lead-to-payment?database=customer"
  ask $who GET "/flows/lead-to-payment/metrics?database=customer&from=2026-11-24T00:00:00&to=2026-12-25T00:00:00&by=place"
  ask $who GET "/flows/lead-to-payment/history?database=customer&count=2"
  ask $who PUT "/flows/lead-to-payment/layout?database=customer" '{"positions":{"new":[0.0,600.0]},"place_positions":{}}'
  ask $who DELETE "/flows/lead-to-payment/layout?database=customer"
done
echo "# no database said (three are configured), one that is none, and a flow of another database"
for who in reader admin masked-admin; do
  ask $who GET "/flows/supply-chain/history"
  ask $who GET "/flows/supply-chain/history?database=nosuch"
  ask $who GET "/flows/supply-chain/history?database=customer"
  ask $who GET "/flows/supply-chain/metrics?database=fifty&from=2026-11-24T00:00:00&to=2026-12-25T00:00:00&by=place"
  ask $who PUT "/flows/supply-chain/layout?database=fifty" '{"positions":{"requested":[0.0,600.0]},"place_positions":{}}'
  ask $who DELETE "/flows/supply-chain/layout?database=fifty"
  ask $who DELETE "/flows/supply-chain/layout?database=nosuch"
done
echo "# what was saved by a refused PUT: the files beside the kept flows"
ls /tmp/sec-a2/${1:-8881}/flows
