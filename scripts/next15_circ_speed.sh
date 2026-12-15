#!/bin/bash
# サーキュレーターの風量を変えた応答(experiments/20261215_circ_speed/README.md)。next14 が終わったら続けて回す。
# 風量 25 → 50 の順に 1 回ずつ(各約 55 分)。置き方・部屋は next14 のまま変えない。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
D=experiments/20261215_circ_speed
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
# 12/15 の 1 回目は etc-agent を起動し直さずに回して、データが 0 行だった(README)。やり直しは別フォルダ retry_sp* に出す
log "next15(circ_speed やり直し):開始"
for SP in 25 50; do
  E=$D/retry_sp$SP
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  sleep 10
  $PY scripts/circulator.py off >> $D/circ_check.txt 2>&1
  $PY scripts/circulator.py status >> $D/circ_check.txt 2>&1
  log "start $E"
  setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/circ_speed.json --nodes $NODES --out $E \
    --no-settle --ambient --ambient-name ハブ２ > ${E}_run.log 2>&1 < /dev/null &
  RP=$!
  setsid nohup $PY scripts/circulator.py follow --exp $E --speed $SP > ${E}_circ.out 2>&1 < /dev/null &
  while kill -0 $RP 2>/dev/null; do sleep 10; done
  sleep 20
  $PY scripts/circulator.py off >> ${E}_circ.out 2>&1
  log "end $E: $(tail -1 $E/events.csv)"
  $PY scripts/judge_circ_response.py $E > $D/judge_retry_sp$SP.txt 2>&1
  log "end judge sp$SP: $(grep 判定 $D/judge_retry_sp$SP.txt)"
done
log "next15 done"
