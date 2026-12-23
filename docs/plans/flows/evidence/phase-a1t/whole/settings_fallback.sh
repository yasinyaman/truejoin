#!/bin/sh
# R2 over HTTP: masking turned on from the console, one threshold then written to the file, a restart.
cd /tmp/phase-a1t/r2
B=http://127.0.0.1:18161/api/v1; A="X-API-Key: sys-analyst-key-00000000003"; AD="X-API-Key: sys-admin-key-0000000000004"
rd() { curl -s -H "$A" "$B/smoke/musteriler?limit=2" | python3 -c "import sys,json; d=json.load(sys.stdin); print('   analyst reads tc_kimlik:', [r.get('tc_kimlik') for r in d.get('items', [])] or str(d)[:160])"; }
st() { curl -s -H "$AD" "$B/settings" | python3 -c "
import sys,json
o={x['path']:x['value'] for x in json.load(sys.stdin)['settings']}
print('   server runs with:', {k.split('settings.')[-1]:o.get(k) for k in ('settings.masking.enabled','settings.flows.checks.warn_share','settings.flows.checks.stop_share','settings.flows.min_group')})"; }
./up.sh >/dev/null
echo "1. the file alone (it does not turn masking on):"; st; rd
echo "2. the console turns masking on and sets the pair 0.6 / 0.9 and the least group 20:"
curl -s -o put.out -w "   PUT settings -> %{http_code}\n" -X PUT -H "$AD" -H "Content-Type: application/json" "$B/settings" -d '{"changes":{"settings.masking.enabled":true,"settings.flows.checks.warn_share":0.6,"settings.flows.checks.stop_share":0.9,"settings.flows.min_group":20},"confirm":["settings.masking.enabled","settings.flows.checks.warn_share","settings.flows.checks.stop_share","settings.flows.min_group"]}'; st; rd
echo "3. a restart, nothing changed:"; ./down.sh >/dev/null; ./up.sh >/dev/null; st; rd
echo "4. the file gets only settings.flows.checks.stop_share: 0.5 (valid beside the default 0.2):"
python3 - <<'PY'
import yaml
c = yaml.safe_load(open("/tmp/phase-a1t/r2/config.yaml")); c["settings"]["flows"]["checks"] = {"stop_share": 0.5}
yaml.safe_dump(c, open("/tmp/phase-a1t/r2/config.yaml", "w"), sort_keys=False)
PY
(cd /home/claude/truejoin && UV_SYSTEM_CERTS=1 TRUEJOIN_SECRET_KEY="$(cat /tmp/phase-a1t/r2/fernet.key)" uv run --frozen truejoin config validate -c /tmp/phase-a1t/r2/config.yaml 2>&1 | tail -1 | sed 's/^/   config validate: /')
echo "5. a restart:"; ./down.sh >/dev/null; ./up.sh >/dev/null; st; rd
echo "   what the log says: $(grep -o 'The settings changed from the console do not apply.*' serve.log | head -1)"
curl -s -o put2.out -w "6. the console then changes another setting (pagination.max_limit) -> %{http_code}: " -X PUT -H "$AD" -H "Content-Type: application/json" "$B/settings" -d '{"changes":{"settings.pagination.max_limit":50}}'; head -c 220 put2.out; echo
./down.sh
