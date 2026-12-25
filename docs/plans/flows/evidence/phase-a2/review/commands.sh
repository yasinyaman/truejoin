#!/bin/bash
# The commands on own_world.py: places, goal, pictograms, saved positions; what `show` prints certified again. From the checkout.
R=$(cd "$(dirname "$0")" && pwd); ROOT=$PWD; cd /tmp/rev-a2/8871
export PYTHONPATH=$ROOT APP_ENV=development TRUEJOIN_SECRET_KEY=sample-secret-for-the-review-only-0000
tj() { "$ROOT/.venv/bin/truejoin" flow -c config.yaml "$@" 2>&1 | grep -v "INFO\|WARNING"; echo "exit ${PIPESTATUS[0]}"; }
mk() { "$ROOT/.venv/bin/python" -c "import sys, yaml; sys.path.insert(0, '$R'); from own_world import definition; d = definition(); $2; print(yaml.safe_dump(d, sort_keys=False))" > "$1"; }
put() { curl -s -X "$1" "http://127.0.0.1:8871/api/v1/flows/own/layout?database=own" -H 'X-API-Key: sample-screen-admin' ${2:+-d "$2"} | head -c 0; }
rm -f flows/*
mk a.yaml "d['layout']={'icons':{'vendor':'delivery-truck','approved':'checkmark--outline'},'positions':{'requested':[0,0]}}"
echo "== certify"; tj certify -d own -f a.yaml --by me | tail -4
put PUT '{"positions":{"approved":[0,240]},"place_positions":{"warehouse":[0,360]}}'
echo "== show, after a save"; tj show own > shown.yaml; grep -v '^    - \|expr' shown.yaml | sed -n '1,16p;/^goal/p;/^layout/,$p' | head -60
sed -i '/^exit/d' shown.yaml
echo "== what show printed, certified again"; tj certify -d own -f shown.yaml --by me | tail -3
tj show own | sed '/^exit/d' > again.yaml; diff <(grep -v "certified\|at:" shown.yaml) <(grep -v "certified\|at:" again.yaml) && echo "the same but for the certification"
ls flows
echo "== DELETE now goes back to"; put DELETE; tj show own | sed -n '/^  positions/,/^  icons/p' | tr -d '\n'; echo
echo "== other places, another goal: what check says"; mk b.yaml "d['goal']='sent_back'; d['stages'][5].pop('place')"; tj check -d own -f b.yaml | sed -n '1,30p'
echo "== only the goal differs"; mk c.yaml "d['goal']='stored'"; tj check -d own -f c.yaml | grep -i "goal\|note"
for bad in "d['goal']='nope'" "d['goal']=''" "d['goal']=['delivered']" "d['stages'][0]['place']='delivered'" "d['stages'][0]['place']='Ven dor'" "d['stages'][0]['place']=''" "d['layout']={'icons':{'vendor':'rocket'}}" "d['layout']={'icons':{'nope':'box'}}" "d['layout']={'positions':{'requested':[float('nan'),0]}}" "d['layout']={'positions':{'requested':[1e300,0]}}" "d['layout']={'place_positions':{'vendor':[0,0],'warehouse':[0,0]}}" "d['objects']['mv']['table']='tj_moments'" \
 "d['stages']=[{'id':'a','object':'ord','kind':'snapshots','where':\"state = 'open'\"}]; d['late']=[]; d['logs']={}; d['objects']={'ord':d['objects']['ord']}; d['links']={}; d['measures']={}; d['goal']='a'"; do
 mk bad.yaml "$bad"; echo "== ${bad:0:90}"; tj check -d own -f bad.yaml | grep -v "^$" | tail -2 | cut -c1-260; done
rm -f flows/*; mk a.yaml pass; tj certify -d own -f a.yaml --by me | tail -1
