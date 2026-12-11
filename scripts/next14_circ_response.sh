#!/bin/bash
# サーキュレーターの応答(experiments/20261211_circ_response/README.md)。next13 が終わり、レオが箱を外して
# サーキュレーターを置いたら(Claude が experiments/CIRC_READY を作る)始める。約 2 時間。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
E=experiments/20261211_circ_response/resp
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
until grep -q "next13 done" experiments/chain_20261126.log; do sleep 60; done
log "next14(circ_response):置き終わるのを待つ(experiments/CIRC_READY)"
until [ -f experiments/CIRC_READY ]; do sleep 30; done
log "置いた:$(cat experiments/CIRC_READY)"
$PY scripts/circulator.py off >> experiments/20261211_circ_response/circ_check.txt 2>&1
$PY scripts/circulator.py status >> experiments/20261211_circ_response/circ_check.txt 2>&1
for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
log "start $E"
setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/circ_response.json --nodes $NODES --out $E \
  --no-settle --ambient --ambient-name ハブ２ > ${E}_run.log 2>&1 < /dev/null &
RP=$!
setsid nohup $PY scripts/circulator.py follow --exp $E > ${E}_circ.out 2>&1 < /dev/null &
while kill -0 $RP 2>/dev/null; do sleep 10; done
sleep 20
$PY scripts/circulator.py off >> ${E}_circ.out 2>&1
log "end $E: $(tail -1 $E/events.csv)"
$PY scripts/judge_circ_response.py $E > experiments/20261211_circ_response/judge.txt 2>&1
log "end judge: $(grep 判定 experiments/20261211_circ_response/judge.txt)"
log "next14 done"
