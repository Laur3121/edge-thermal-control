#!/bin/bash
# 実験 B のやり直し(12/9 夜)。1 回目は箱の中 50℃ の見張りで第 2 段が止まった(experiments/20261128_box_hcheck/README.md)。
# レオが箱の後ろにすき間を作ったら(Claude が experiments/BOX_GAP を作る)始める。
# 同定は今日の箱のデータだけ(ident2 の前半 6 割)→ ident2 の後半 4 割で確認 → c > 0 が 7 台中 3 台以上 → 制御の比較(ctrl2)。
# そのあと r5_fan_soak(ctrl2 が見張りで止まっていたら回さない)。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
wait_end() { until grep -qE ",(end|aborted|interrupted)," "$1/events.csv" 2>/dev/null && ! pgrep -f "run_experiment.py.*--out $1( |$)" >/dev/null; do sleep 30; done; }
run() {  # $1 フォルダ, $2 シナリオ, $3 パラメータ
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
stop_if_hot() { if grep -q "上限超え" "$1_watchdog.out"; then log "$1 が 50℃ の見張りで止まった → ここで止める"; log "next10 done"; exit 0; fi; }
log "next10(box_hcheck やり直し):すき間を待つ(experiments/BOX_GAP)"
until [ -f experiments/BOX_GAP ]; do sleep 30; done
log "すき間:$(cat experiments/BOX_GAP)"
B=experiments/20261128_box_hcheck
run $B/ident2 scripts/scenarios/box_ident.json scripts/control_params_box3.json
stop_if_hot $B/ident2
$PY scripts/fit_control_params_box.py --exp $B/ident2 --head-frac 0.6 --out scripts/control_params_box4.json > $B/fit_params4.txt 2>&1
# r5 は負荷 0・ファン OFF のままなので係数が決まらない(b < 0 になる)。制御に使わないので box3 の r5 をそのまま入れる
$PY -c "import json;a=json.load(open('scripts/control_params_box4.json'));b=json.load(open('scripts/control_params_box3.json'));a['nodes']['raspi5']=b['nodes']['raspi5'];a['note_raspi5']='box3 から(負荷 0 のため同定できない、制御に使わない)';json.dump(a,open('scripts/control_params_box4.json','w'),ensure_ascii=False,indent=1)" >> $B/fit_params4.txt 2>&1
if ! $PY scripts/check_params_holdout.py scripts/control_params_box4.json $B/ident2 > $B/check_params_box4.txt 2>&1; then
  log "check_params_holdout NG(box4)→ 制御は回さない"; log "next10 done"; exit 0; fi
NC=$($PY -c "import json;P=json.load(open('scripts/control_params_box4.json'))['nodes'];print(sum(1 for h,n in P.items() if h!='raspi5' and n.get('withH',{}).get('c',0)>0))")
log "box4:c > 0 は 7 台中 $NC 台"
if [ "$NC" -lt 3 ]; then log "c > 0 が 3 台未満 → 止める"; log "next10 done"; exit 0; fi
run $B/ctrl2 scripts/scenarios/box_hcheck_d60.json scripts/control_params_box4.json
$PY scripts/judge_box_hcheck.py $B/ctrl2 > $B/judge_ctrl2.txt 2>&1
stop_if_hot $B/ctrl2
R=experiments/20261209_r5_fan_soak/run
for i in 5 7; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
log "start $R"
setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/r5_fan_soak.json --nodes r5=raspi5 r7=raspi7 --out $R \
  --ambient --ambient-name ハブ２ > ${R}_run.log 2>&1 < /dev/null &
sleep 15
setsid nohup $PY scripts/box_watchdog.py --exp $R --limit 50 > ${R}_watchdog.out 2>&1 < /dev/null &
sleep 30
wait_end $R
pkill -f "box_watchdog.py --exp $R( |$)"
$PY scripts/judge_fan_soak.py $R > experiments/20261209_r5_fan_soak/judge.txt 2>&1
log "end $R: $(tail -1 experiments/20261209_r5_fan_soak/judge.txt)"
log "next10 done"
