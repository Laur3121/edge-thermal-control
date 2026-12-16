#!/bin/bash
# 本番・囲いなし(experiments/20261216_honban/README.md)。遅れ 17 秒(主)→ 遅れ 0(対照)。約 15 時間。12/16 11:50 開始。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
P=scripts/control_params_open_1216.json
D=experiments/20261216_honban
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
log "next17(本番・囲いなし):開始"
$PY scripts/circulator.py off >> $D/circ_check.txt 2>&1
$PY scripts/circulator.py status >> $D/circ_check.txt 2>&1
for X in open_d17 open_d0; do
  E=$D/$X
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  sleep 10
  log "start $E"
  setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/honban_$X.json --nodes $NODES --out $E \
    --ambient --ambient-name ハブ２ --control-params $P > ${E}_run.log 2>&1 < /dev/null &
  RP=$!
  sleep 15
  setsid nohup $PY scripts/box_watchdog.py --exp $E --limit 50 > ${E}_watchdog.out 2>&1 < /dev/null &
  while kill -0 $RP 2>/dev/null; do sleep 10; done
  pkill -f "box_watchdog.py --exp $E"
  log "end $E: $(tail -1 $E/events.csv)"
  if grep -q "上限超え" ${E}_watchdog.out 2>/dev/null; then log "watchdog stopped $E; next17 aborted"; exit 0; fi
done
log "next17 done"
