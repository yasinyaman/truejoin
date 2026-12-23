# The commands as a person runs them, over PostgreSQL: what they need, write, print and record.
set -u; export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
S=/tmp/security-a1t; W=$S/cli; rm -rf $W; mkdir -p $W/presets $W/data; cd /home/claude/truejoin-sec
export PGPASSWORD=flows; Q="/usr/lib/postgresql/16/bin/psql -q -h 127.0.0.1 -p 5544 -U flows"
$Q -d flows -c "DROP DATABASE IF EXISTS sec_a1t" -c "CREATE DATABASE sec_a1t"
$Q -d sec_a1t -f tests/flows/fixtures/tedarik/schema.sql -f tests/flows/fixtures/tedarik/data.sql
cat > $W/config.yaml <<C
databases: [{name: tedarik, type: postgresql, host: 127.0.0.1, port: 5544, database: sec_a1t, username: flows, password: flows, options: {pool_size: 2, ssl: false}}]
settings:
  auth: {enabled: true, public_paths: ["/health"], api_keys: [{key: made-up-reader-key-0001, name: reader, permissions: [read]}]}
  masking: {enabled: false}
  audit: {enabled: true, file: $W/audit.jsonl}
  catalog: {storage_path: $W/catalogs}
  flows: {storage_path: $W/data/flows, presets_path: $W/presets, min_group: 1}
olap: {temp_directory: $W/data/tmp, terms: "off"}
C
T="uv run --frozen truejoin flow -c $W/config.yaml"
F=tests/flows/fixtures/tedarik/flows/supply-chain.yaml
cp $F $W/f.yaml; echo "preset: firma" >> $W/f.yaml
printf 'preset: firma\nrules: {grace_days: 1}\n' > $W/presets/firma.yaml
echo "== presets: files before/after"; find $W | sort > $W.a; $T presets 2>&1; echo "exit $?"; find $W | sort | diff $W.a - ; echo "audit lines: $(cat $W/audit.jsonl 2>/dev/null | wc -l)"
echo "== with the database down (port 1)"; sed 's/port: 5544/port: 1/' $W/config.yaml > $W/down.yaml; uv run --frozen truejoin flow -c $W/down.yaml presets | tail -1
echo "== check, then the preset changes, then certify"
$T check -d tedarik -f $W/f.yaml 2>&1 | grep -v "^  ok\|^  info"
printf 'preset: firma\nrules: {grace_days: 60, entry: last, backdated: kept}\n' > $W/presets/firma.yaml
$T certify -d tedarik -f $W/f.yaml --by ayse 2>&1 | grep -v "^  ok  "; echo "exit $?"
echo "-- audit"; tail -1 $W/audit.jsonl
echo "-- show"; $T show supply-chain | grep "^#"
echo "== a second certification with the preset changed again: does certify say it differs?"
printf 'preset: firma\nrules: {grace_days: 365}\n' > $W/presets/firma.yaml
$T certify -d tedarik -f $W/f.yaml --by ayse 2>&1 | grep -i "rule\|note\|certified\|replaced"
echo "== one bad file (a 5000-digit hex number) beside a definition that names a packaged preset"
printf "preset: zz\nrules: {grace_days: 0x$(printf 'f%.0s' $(seq 5000))}\n" > $W/presets/zz.yaml
cp $F $W/r.yaml; echo "preset: retail" >> $W/r.yaml
$T check -d tedarik -f $W/r.yaml 2>&1 | tail -2; $T presets 2>&1 | tail -2; rm $W/presets/zz.yaml
echo "== links: existence of a path the command's user can see"
ln -s /etc/passwd $W/presets/a.yaml; ln -s /etc/no-such $W/presets/b.yaml; ln -s /root/.none $W/presets/c.yaml; $T presets | grep "cannot be used"; rm $W/presets/[abc].yaml
for n in a none; do ln -sf /etc/passwd $W/presets/a.yaml; sed "s/preset: firma/preset: $n/" $W/f.yaml > $W/n.yaml; $T check -d tedarik -f $W/n.yaml 2>&1 | tail -1; done; rm $W/presets/a.yaml
echo "== a title with escapes, a flow name with escapes"
printf 'preset: esc\ntitle: "\\e[2J\\e]0;x\\a hi"\n' > $W/presets/esc.yaml; $T presets | grep esc | cat -v; rm $W/presets/esc.yaml
sed 's/^name: supply-chain/name: "a\\e[2Jb"/' $F > $W/e.yaml; $T check -d tedarik -f $W/e.yaml 2>/dev/null | head -1 | cat -v
echo "== the share settings raised: is it anywhere in the certification or the trail?"
sed 's/min_group: 1/min_group: 1, checks: {warn_share: 1, stop_share: 1}/' $W/config.yaml > $W/lax.yaml
$Q -d sec_a1t -c "UPDATE purchase_order SET date_order = date_order + INTERVAL '400 days' WHERE id % 5 <> 0"
$T check -d tedarik -f $F 2>&1 | grep "STOP\|WARN\|stop"
uv run --frozen truejoin flow -c $W/lax.yaml certify -d tedarik -f $F --by mehmet 2>&1 | grep "order_holds\|Certified\|STOP\|WARN\|stop"
tail -1 $W/audit.jsonl; grep -h "accepted\|share\|by:" $W/data/flows/*.yaml
