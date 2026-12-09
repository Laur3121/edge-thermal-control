#!/bin/bash
# 実験 B(next7)が終わったら、r5 のファンの効きが一晩続くかを確かめる(12/9、experiments/20261209_r5_fan_soak/README.md)。
# B が箱の中 50℃ の見張りで止まっていたら回さない。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
R=experiments/20261209_r5_fan_soak/run
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
until grep -q "next7 done" experiments/chain_20261126.log; do sleep 60; done
if grep -q "上限超え" experiments/20261128_box_hcheck/*_watchdog.out; then log "B が 50℃ の見張りで止まった → r5_fan_soak は回さない"; log "next9 done"; exit 0; fi
for i in 5 7; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
log "start $R"
setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/r5_fan_soak.json --nodes r5=raspi5 r7=raspi7 --out $R \
  --ambient --ambient-name ハブ２ > ${R}_run.log 2>&1 < /dev/null &
sleep 15
setsid nohup $PY scripts/box_watchdog.py --exp $R --limit 50 > ${R}_watchdog.out 2>&1 < /dev/null &
sleep 30
until grep -qE ",(end|aborted|interrupted)," $R/events.csv 2>/dev/null && ! pgrep -f "run_experiment.py.*$R" >/dev/null; do sleep 30; done
pkill -f "box_watchdog.py --exp $R"
$PY scripts/judge_fan_soak.py $R > experiments/20261209_r5_fan_soak/judge.txt 2>&1
log "end $R: $(tail -1 experiments/20261209_r5_fan_soak/judge.txt)"
log "next9 done"
