#!/bin/bash
# 煙突効果の縦置き(experiments/20261210_chimney/README.md)。next10 が終わり、レオが箱を外したら(Claude が experiments/BOX_OFF を作る)始める。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
until grep -q "next10 done" experiments/chain_20261126.log; do sleep 60; done
log "next11(chimney 縦置き):箱を外すのを待つ(experiments/BOX_OFF)"
until [ -f experiments/BOX_OFF ]; do sleep 30; done
log "箱を外した:$(cat experiments/BOX_OFF)"
E=experiments/20261210_chimney/vertical
mkdir -p experiments/20261210_chimney
for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
log "start $E"
$PY scripts/run_experiment.py --scenario scripts/scenarios/chimney_vertical.json --nodes $NODES --out $E --ambient --ambient-name ハブ２ \
  > ${E}_run.log 2>&1 < /dev/null
$PY scripts/judge_chimney.py $E > experiments/20261210_chimney/judge_vertical.txt 2>&1
log "end $E: $(tail -1 experiments/20261210_chimney/judge_vertical.txt)"
log "next11 done"
