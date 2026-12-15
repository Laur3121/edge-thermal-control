#!/bin/bash
# 本番(囲いなし)と同じ日の同定(experiments/20261216_open_ident/README.md)。next15(風量のやり直し)が終わったら続けて回す。約 75 分。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
N=20261216_open_ident
E=experiments/$N
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
until grep -q "next15 done" <(sed -n '/next15(circ_speed やり直し):開始/,$p' experiments/chain_20261126.log); do sleep 30; done
log "next16(open_ident):開始"
$PY scripts/circulator.py off >> $E/circ_check.txt 2>&1
$PY scripts/circulator.py status >> $E/circ_check.txt 2>&1
for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
sleep 10
log "start $N"
setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/open_ident.json --nodes $NODES --out $E/run --ambient --ambient-name ハブ２ \
  --control-params scripts/control_params_open.json > $E/run.log 2>&1 < /dev/null &
RP=$!
sleep 15
setsid nohup $PY scripts/box_watchdog.py --exp $E/run --limit 50 > $E/watchdog.out 2>&1 < /dev/null &
while kill -0 $RP 2>/dev/null; do sleep 10; done
pkill -f "box_watchdog.py --exp $E/run"
log "end $N: $(tail -1 $E/run/events.csv)"
$PY scripts/fit_control_params_box.py --exp $E/run --head-frac 0.6 --out scripts/control_params_open_1216.json > $E/fit_params.txt 2>&1
$PY scripts/check_params_holdout.py scripts/control_params_open_1216.json $E/run > $E/check_holdout.txt 2>&1
log "check_holdout($N): exit $? $(tail -1 $E/check_holdout.txt)"
log "next16 done"
