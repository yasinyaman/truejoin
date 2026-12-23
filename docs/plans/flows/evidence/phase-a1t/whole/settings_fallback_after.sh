#!/bin/sh
# R2 after the fix, over HTTP: the same sequence, then the way back.
cd /tmp/phase-a1t/r2
B=http://127.0.0.1:18161/api/v1; A="X-API-Key: sys-analyst-key-00000000003"; AD="X-API-Key: sys-admin-key-0000000000004"
rd() { curl -s -m 5 -H "$A" "$B/smoke/musteriler?limit=2" | python3 -c "import sys,json; d=json.load(sys.stdin); print('   analyst reads tc_kimlik:', [r.get('tc_kimlik') for r in d.get('items', [])] or str(d)[:160])" 2>/dev/null || echo "   analyst: no answer (nothing is listening)"; }
st() { curl -s -m 5 -H "$AD" "$B/settings" | python3 -c "
import sys,json
o={x['path']:x['value'] for x in json.load(sys.stdin)['settings']}
print('   server runs with:', {k.split('settings.')[-1]:o.get(k) for k in ('settings.masking.enabled','settings.flows.checks.warn_share','settings.flows.checks.stop_share','settings.flows.min_group')})" 2>/dev/null || echo "   settings: no answer"; }
edit() { python3 - "$1" <<'PY'
import sys, yaml
c = yaml.safe_load(open("/tmp/phase-a1t/r2/config.yaml")); c["settings"]["flows"]["checks"] = yaml.safe_load(sys.argv[1])
yaml.safe_dump(c, open("/tmp/phase-a1t/r2/config.yaml", "w"), sort_keys=False)
PY
}
val() { (cd /home/claude/truejoin && UV_SYSTEM_CERTS=1 TRUEJOIN_SECRET_KEY="$(cat /tmp/phase-a1t/r2/fernet.key)" uv run --frozen truejoin config validate -c /tmp/phase-a1t/r2/config.yaml > /tmp/phase-a1t/r2/val.out 2>&1; echo "   config validate -> exit $?: $(grep -v UV_NATIVE /tmp/phase-a1t/r2/val.out | tail -1 | cut -c1-330)"); }
./up.sh >/dev/null
echo "1. the console turns masking on and sets the pair 0.6 / 0.9 and the least group 20:"
curl -s -o put.out -w "   PUT settings -> %{http_code}\n" -X PUT -H "$AD" -H "Content-Type: application/json" "$B/settings" -d '{"changes":{"settings.masking.enabled":true,"settings.flows.checks.warn_share":0.6,"settings.flows.checks.stop_share":0.9,"settings.flows.min_group":20},"confirm":["settings.masking.enabled","settings.flows.checks.warn_share","settings.flows.checks.stop_share","settings.flows.min_group"]}'; st; rd
echo "2. the file gets only stop_share: 0.5:"; edit '{stop_share: 0.5}'; val
echo "3. a restart:"; ./down.sh >/dev/null; ./up.sh; rd
echo "   the server said: $(grep -v UV_NATIVE serve.log | grep -i "error\|do not fit" | tail -1 | cut -c1-400)"; echo "   traceback lines in its output: $(grep -c Traceback serve.log)"
echo "4. the way back: the file also says warn_share: 0.2:"; edit '{stop_share: 0.5, warn_share: 0.2}'; val
./down.sh >/dev/null 2>&1; ./up.sh; st; rd
./down.sh
