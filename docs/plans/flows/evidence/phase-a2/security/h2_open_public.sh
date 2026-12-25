#!/bin/sh
# Point 1, the rest: authentication off (8882 development, 8883 APP_ENV=staging; production refuses to
# start, see below), /api/v1/flows listed as a public path (8884), queries the framework itself refuses,
# methods nobody made, and a page of another origin.    sh h2_open_public.sh > h2.txt
ask() { # port key method path [body] [header]
  code=$(curl -s -m 60 -o /tmp/sec-a2-body -w '%{http_code}' -X "$3" ${2:+-H "X-API-Key: sample-sec-a2-$2"} ${6:+-H "$6"} ${5:+--data "$5"} "http://127.0.0.1:$1$4")
  n=$(grep -c . /tmp/sec-a2/$1/audit.jsonl 2>/dev/null || true)
  printf '%s %-12s %-7s %-78s %s events:%+d %s\n' "$1" "${2:-no key}" "$3" "$4" "$code" $((${n:-0}-${last:-0})) "$(head -c 170 /tmp/sec-a2-body)"; last=${n:-0}
}
count() { last=$(grep -c . /tmp/sec-a2/$1/audit.jsonl 2>/dev/null || true); last=${last:-0}; }
P=/api/v1/flows; Q='database=supply'; W='from=2026-11-24T00:00:00&to=2026-12-25T00:00:00'
all() { for f in supply-chain supply-plain; do
  ask $1 "$2" GET "$P/$f?$Q"; ask $1 "$2" GET "$P/$f/metrics?$Q&$W&by=place"; ask $1 "$2" GET "$P/$f/history?$Q&count=1"
  ask $1 "$2" PUT "$P/$f/layout?$Q" '{"positions":{"requested":[0,600]}}'; ask $1 "$2" DELETE "$P/$f/layout?$Q"; done; }
echo "# authentication off, development: masks for a caller with no role hold for everybody"; count 8882; all 8882 ""
echo "# authentication off, APP_ENV=staging"; count 8883; all 8883 ""
echo "# authentication off, APP_ENV=production: does not start"; grep -h "ConfigurationError:" /tmp/sec-a2/s8883-production.log | head -1
echo "# /api/v1/flows public, authentication on"; count 8884; all 8884 ""; all 8884 "not-a-key"; ask 8884 reader GET "$P/supply-plain?$Q"
echo "# refused by the framework before the route's own code: is there an event?"; count 8881
LONG=$(printf 'x%.0s' $(seq 64))
ask 8881 admin PUT "$P/supply-chain/layout?database=$LONG" '{"positions":{"requested":[0,600]}}'
ask 8881 admin DELETE "$P/supply-chain/layout?database=$LONG"
ask 8881 admin PUT "$P/supply-chain/layout?$Q" 'no json'
ask 8881 reader GET "$P/supply-chain/metrics?$Q&$W&by=PLACE"
ask 8881 reader GET "$P/supply-chain/history?$Q&count=54"
ask 8881 masked GET "$P/supply-chain/history?$Q&count=54"
ask 8881 ruled GET "$P/supply-chain/history?$Q&count=54"
echo "# other methods, a trailing slash, a method said in a header"
for m in POST PATCH OPTIONS HEAD; do [ $m = HEAD ] || ask 8881 reader $m "$P/supply-chain/layout?$Q"; done
ask 8881 reader GET "$P/supply-chain/layout?$Q"
ask 8881 reader POST "$P/supply-chain/layout?$Q" '{"positions":{"requested":[0,600]}}' "X-HTTP-Method-Override: PUT"
ask 8881 reader PUT "$P/supply-chain/layout/?$Q" '{"positions":{"requested":[0,600]}}'
echo "# a page of another origin: the preflight of a PUT"
curl -s -i -X OPTIONS -H 'Origin: http://evil.test' -H 'Access-Control-Request-Method: PUT' "http://127.0.0.1:8882$P/supply-plain/layout?$Q" | head -8
