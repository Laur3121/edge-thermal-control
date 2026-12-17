#!/bin/bash
# 本番・囲いあり(experiments/20261218_honban_box/README.md)。レオが箱をかぶせたら Claude が experiments/BOX_ON3 を作る → 始める。
# 同定・確認(約 2.3 時間)→ パラメータを決まった順で選ぶ → 遅れ 17 秒(約 12.7 時間)→ 遅れ 0(約 2.4 時間)
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
D=experiments/20261218_honban_box
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
run() {  # $1 出力の名前, $2 シナリオ, $3 パラメータ
  local E=$D/$1
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  sleep 10
  log "start $E ($3)"
  setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/$2 --nodes $NODES --out $E \
    --ambient --ambient-name ハブ２ --control-params $3 > ${E}_run.log 2>&1 < /dev/null &
  local RP=$!
  sleep 15
  setsid nohup $PY scripts/box_watchdog.py --exp $E --limit 50 > ${E}_watchdog.out 2>&1 < /dev/null &
  while kill -0 $RP 2>/dev/null; do sleep 10; done
  pkill -f "box_watchdog.py --exp $E"
  log "end $E: $(tail -1 $E/events.csv)"
  if grep -q "上限超え" ${E}_watchdog.out 2>/dev/null; then log "watchdog stopped $E; next19 aborted"; exit 0; fi
}
until grep -q "next18 done\|next18 aborted" experiments/chain_20261126.log && [ -f experiments/BOX_ON3 ]; do sleep 10; done
log "next19(本番・囲いあり):開始。箱:$(cat experiments/BOX_ON3)"
$PY scripts/circulator.py off >> $D/circ_check.txt 2>&1
$PY scripts/circulator.py status >> $D/circ_check.txt 2>&1
run ident box_ident8.json scripts/control_params_box5.json
# hold4 から後ろ(最後の約 19%)は同定に使わない
$PY scripts/fit_control_params_box.py --exp $D/ident --head-frac 0.80 --out scripts/control_params_box6.json > $D/fit_params6.txt 2>&1
# box5r:7 台は box5 のまま、raspi5 だけ box6(box5 の raspi5 は負荷 0 で同定できていない)
$PY -c "import json;a=json.load(open('scripts/control_params_box5.json'));b=json.load(open('scripts/control_params_box6.json'));a['nodes']['raspi5']=b['nodes']['raspi5'];a['note_raspi5']='box6(12/18 の同定)から';json.dump(a,open('scripts/control_params_box5r.json','w'),ensure_ascii=False,indent=1)"
P=""
for c in box5r box6; do
  $PY scripts/check_params_bias.py scripts/control_params_$c.json $D/ident --phase '^hold[45]' > $D/check_bias_$c.txt 2>&1; B=$?
  $PY scripts/check_params_holdout.py scripts/control_params_$c.json $D/ident > $D/check_holdout_$c.txt 2>&1; H=$?
  log "確認 $c:bias exit $B($(tail -1 $D/check_bias_$c.txt))、holdout exit $H"
  if [ -z "$P" ] && [ $B = 0 ] && [ $H = 0 ]; then P=scripts/control_params_$c.json; fi
done
if [ -z "$P" ]; then log "next19:どちらのパラメータも確認に通らない → 本番は回さない"; log "next19 done"; exit 0; fi
log "next19:使うパラメータ $P"
run box_d17 honban_box_d17.json $P
$PY scripts/judge_honban.py $D/box_d17 > $D/judge_box_d17.txt 2>&1
run box_d0 honban_box_d0.json $P
$PY scripts/judge_honban.py $D/box_d0 > $D/judge_box_d0.txt 2>&1
log "next19 done"
