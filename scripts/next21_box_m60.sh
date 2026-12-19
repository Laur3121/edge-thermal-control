#!/bin/bash
# 囲いあり・提案の最低 ON 60 秒の追加実験(experiments/20261219_box_m60/README.md)。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
D=experiments/20261219_box_m60
P=scripts/control_params_box6.json
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
run() {  # $1 出力の名前, $2 シナリオ
  local E=$D/$1
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  sleep 10
  log "start $E ($P)"
  setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/$2 --nodes $NODES --out $E \
    --ambient --ambient-name ハブ２ --control-params $P > ${E}_run.log 2>&1 < /dev/null &
  local RP=$!
  sleep 15
  setsid nohup $PY scripts/box_watchdog.py --exp $E --limit 50 > ${E}_watchdog.out 2>&1 < /dev/null &
  while kill -0 $RP 2>/dev/null; do sleep 10; done
  pkill -f "box_watchdog.py --exp $E"
  log "end $E: $(tail -1 $E/events.csv)"
  if grep -q "上限超え" ${E}_watchdog.out 2>/dev/null; then log "watchdog stopped $E; next21 aborted"; exit 0; fi
}
log "next21(囲いあり・最低 ON 60 秒):開始"
$PY scripts/circulator.py off >> $D/circ_check.txt 2>&1
run m60_d17 honban_box_m60_d17.json
$PY scripts/judge_box_m60.py $D/m60_d17 > $D/judge_m60_d17.txt 2>&1
log "next21 done"
