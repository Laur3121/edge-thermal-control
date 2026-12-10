#!/bin/bash
# box_hcurve(experiments/20261210_box_hcurve/README.md)。next11(煙突効果の縦置き)が終わり、レオが箱をかぶせたら
# (Claude が experiments/BOX_ON2 を作る)始める。同定 → 確認 → 制御(負荷リスク ε × H あり/なし)→ 判定。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
wait_end() { until grep -qE ",(end|aborted|interrupted)," "$1/events.csv" 2>/dev/null && ! pgrep -f "run_experiment.py.*--out $1( |$)" >/dev/null; do sleep 30; done; }
run() {
  local exp=$1
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  log "start $exp ($3)"
  setsid nohup $PY scripts/run_experiment.py --scenario "$2" --nodes $NODES --out $exp --ambient --ambient-name ハブ２ \
    --control-params "$3" > ${exp}_run.log 2>&1 < /dev/null &
  sleep 15
  setsid nohup $PY scripts/box_watchdog.py --exp $exp --limit 50 > ${exp}_watchdog.out 2>&1 < /dev/null &
  sleep 30
  wait_end $exp
  pkill -f "box_watchdog.py --exp $exp( |$)"
  log "end $exp: $(tail -1 $exp/events.csv)"
}
stop_if_hot() { if grep -q "上限超え" "$1_watchdog.out"; then log "$1 が 50℃ の見張りで止まった → ここで止める"; log "next12 done"; exit 0; fi; }
until grep -q "next11 done" experiments/chain_20261126.log; do sleep 60; done
log "next12(box_hcurve):箱を待つ(experiments/BOX_ON2)"
until [ -f experiments/BOX_ON2 ]; do sleep 30; done
log "箱をかぶせた:$(cat experiments/BOX_ON2)"
E=experiments/20261210_box_hcurve
mkdir -p $E
run $E/ident scripts/scenarios/box_ident.json scripts/control_params_box4.json
stop_if_hot $E/ident
$PY scripts/fit_control_params_box.py --exp $E/ident --head-frac 0.6 --out scripts/control_params_box5.json > $E/fit_params5.txt 2>&1
$PY -c "import json;a=json.load(open('scripts/control_params_box5.json'));b=json.load(open('scripts/control_params_box4.json'));a['nodes']['raspi5']=b['nodes']['raspi5'];a['note_raspi5']='box4 から(負荷 0 のため同定できない、制御に使わない)';json.dump(a,open('scripts/control_params_box5.json','w'),ensure_ascii=False,indent=1)" >> $E/fit_params5.txt 2>&1
if ! $PY scripts/check_params_holdout.py scripts/control_params_box5.json $E/ident > $E/check_params_box5.txt 2>&1; then
  log "check_params_holdout NG(box5)→ 制御は回さない"; log "next12 done"; exit 0; fi
NC=$($PY -c "import json;P=json.load(open('scripts/control_params_box5.json'))['nodes'];print(sum(1 for h,n in P.items() if h!='raspi5' and n.get('withH',{}).get('c',0)>0))")
log "box5:c > 0 は 7 台中 $NC 台"
if [ "$NC" -lt 3 ]; then log "c > 0 が 3 台未満 → 止める"; log "next12 done"; exit 0; fi
run $E/ctrl scripts/scenarios/box_hcurve_d60.json scripts/control_params_box5.json
$PY scripts/judge_box_hcurve.py $E/ctrl > $E/judge.txt 2>&1
log "end judge $E: $(grep 判定 $E/judge.txt)"
log "next12 done"
