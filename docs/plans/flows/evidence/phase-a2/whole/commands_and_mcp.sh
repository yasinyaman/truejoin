#!/bin/bash
# The commands and MCP beside the routes, on setup.py's server (127.0.0.1:8891). Keys are made up.
#   TRUEJOIN_SECRET_KEY=<the run's throwaway key> bash docs/plans/flows/evidence/phase-a2/whole/commands_and_mcp.sh
C=docs/plans/flows/evidence/phase-a2/whole/config.yaml; T=".venv/bin/truejoin"; S=/tmp/phase-a2/sys
echo "## flow check (supply-chain)"; $T flow -c $C check -d supply -f $S/supply-0.yaml 2>&1 | tail -40; echo "exit ${PIPESTATUS[0]}"
echo; echo "## flow show, and what it prints certified again"
$T flow -c $C show supply-chain > $S/shown.yaml 2>$S/shown.err; echo "exit $?"; head -30 $S/shown.yaml
$T flow -c $C check -d supply -f $S/shown.yaml 2>&1 | tail -3
echo; echo "## config validate"; $T config validate -c $C 2>&1 | tail -4 || true
echo; echo "## MCP: tools, and one figure"
PYTHONPATH=. .venv/bin/python - <<'PY'
import asyncio, httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def one(who, key):
    async with httpx.AsyncClient(headers={"X-API-Key": key}, trust_env=False, timeout=60) as client:
        async with streamable_http_client("http://127.0.0.1:8891/mcp", http_client=client) as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                names = sorted(t.name for t in (await s.list_tools()).tools)
                print(who, len(names), "tools; one of them about flows:", [n for n in names if "flow" in n])
                got = await s.call_tool("query_data", {"sql": "SELECT count(*) AS n FROM supply.purchase_order WHERE state <> 'cancel'"})
                print("  orders that count:", got.content[0].text[:160])
async def main():
    for who, key in (("dpo", "sys-dpo-key-000000000000002"), ("analyst", "sys-analyst-key-00000000003")):
        try: await one(who, key)
        except BaseException as e: print(who, type(e).__name__, str(e)[:200], [str(x)[:200] for x in getattr(e, "exceptions", [])])
asyncio.run(main())
PY
