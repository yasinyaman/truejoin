#!/bin/sh
# Trial for A1.5: can a certified flow be kept where the image lets a process write?
#
# The image and the Helm chart run the process in /app as a user that is not root, on a
# root file system that is read-only, with /app/catalogs, /app/data and /app/logs mounted
# writable and /tmp a tmpfs (helm/truejoin/templates/deployment.yaml, values.yaml;
# docker/smoke/docker-compose.yml). No image can be built where this was written (the base
# images cannot be pulled), so this makes the same file system by hand, in a mount namespace
# of its own, and runs the product's own store in it. It is not the image: the image's
# smoke test (A1.5) is what shows that.
#
# Run as root from the repository's root:
#     sh docs/plans/flows/spike/service/readonly_root.sh
set -eu
REPO=$(pwd)
exec unshare --mount sh -eu -c '
  REPO='"$REPO"'
  ROOT=$(mktemp -d); chmod 755 "$ROOT"
  mkdir -p "$ROOT/app/catalogs" "$ROOT/app/data" "$ROOT/app/logs" "$ROOT/writable"
  mount --bind "$ROOT/app" "$ROOT/app"
  mkdir -p "$ROOT/writable/data"; chown -R 1000:1000 "$ROOT/writable"
  mount --bind "$ROOT/writable/data" "$ROOT/app/data"      # the data volume
  mount -o remount,ro,bind "$ROOT/app"                      # the read-only root
  cd "$ROOT/app"
  echo "in /app as uid 1000, root read-only, data mounted writable"
  for where in ./flows ./profiles ./data/flows ./data/profiles; do
    setpriv --reuid 1000 --regid 1000 --clear-groups env PYTHONPATH="$REPO" HOME=/tmp "$REPO/.venv/bin/python" - "$where" "$REPO" <<PY
import sys
from datetime import datetime, timezone
from tests.flows.support import load_world
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
where = sys.argv[1]
now = datetime(2026, 12, 22, tzinfo=timezone.utc)
flow = load_world("tedarik").flows["supply-chain"].certify(by="trial", at=now)
try:
    kept = FileFlowStore(where).save(flow, Fingerprint("sha256:a", "sha256:b"), now)
    back = FileFlowStore(where).get(kept.name)
    print(f"  {where:<16} kept and read back: {back.flow.status}")
except Exception as e:
    print(f"  {where:<16} NOT KEPT: {type(e).__name__}: {str(e)[:90]}")
PY
  done
'
