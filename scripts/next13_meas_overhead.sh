#!/bin/bash
# 計測プログラムの影響(experiments/20261211_meas_overhead/README.md)。
# 計測間隔 1 秒(A、普段どおり)と 30 秒(B)を W(慣らし、間隔 1 秒)→ A → B → B → A の順に 30 分ずつ。
# ブロックごとに etc-agent.env の AGENT_ARGS を書き換えて再起動し、エージェントの CPU 時間を 2 分後と 28 分後に読む。
cd ~/edge-thermal-control
PY=~/sotuken/venv/bin/python
NODES="r1=raspi1 r2=raspi2 r3=raspi3 r4=raspi4 r5=raspi5 r6=raspi6 r7=raspi7 r8=raspi8"
E=experiments/20261211_meas_overhead
log() { echo "$(date '+%F %T') $*" >> experiments/chain_20261126.log; }
setargs() { for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i \
  "sed -i 's/^AGENT_ARGS=.*/AGENT_ARGS=$1/' ~/etc-agent.env"; done; }
restore() { setargs "--fan-mode poe"; log "next13:AGENT_ARGS を --fan-mode poe に戻した"; }
trap restore EXIT
cpu() {  # ts,block,host,utime,stime,cutime,cstime,clk_tck(/proc/<pid>/stat の 14〜17 番目)
  for i in 1 2 3 4 5 6 7 8; do
    r=$(ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i 'p=$(systemctl show -p MainPID --value etc-agent); s=$(cat /proc/$p/stat); s=${s##*) }; set -- $s; echo "$(date +%s.%N),${12},${13},${14},${15},$(getconf CLK_TCK)"')
    echo "${r%%,*},$1,raspi$i,${r#*,}" >> $E/agent_cpu.csv
  done; }
block() {  # block 名, 計測間隔 [s]
  local exp=$E/$1
  setargs "--fan-mode poe --interval $2"
  for i in 1 2 3 4 5 6 7 8; do ssh -o ConnectTimeout=5 -o BatchMode=yes ubuntu@192.168.0.5$i "sudo -n systemctl restart etc-agent"; done
  log "start $exp(計測間隔 $2 秒)"
  setsid nohup $PY scripts/run_experiment.py --scenario scripts/scenarios/meas_idle.json --nodes $NODES --out $exp \
    --no-settle --ambient --ambient-name ハブ２ > ${exp}_run.log 2>&1 < /dev/null &
  local rp=$!
  sleep 15
  setsid nohup $PY scripts/box_watchdog.py --exp $exp --limit 50 > ${exp}_watchdog.out 2>&1 < /dev/null &
  sleep 105; cpu $1
  sleep 1560; cpu $1
  while kill -0 $rp 2>/dev/null; do sleep 10; done
  pkill -f "box_watchdog.py --exp $exp( |$)"
  log "end $exp: $(tail -1 $exp/events.csv)"
  if grep -q "上限超え" ${exp}_watchdog.out; then log "$exp が 50℃ の見張りで止まった → ここで止める"; exit 0; fi
}
pgrep -f run_experiment.py >/dev/null && { log "next13:別の実験が動いているので始めない"; exit 1; }
mkdir -p $E
echo "ts,block,host,utime,stime,cutime,cstime,clk_tck" > $E/agent_cpu.csv
log "next13(meas_overhead)開始"
block W 1
block A1 1
block B1 30
block B2 30
block A2 1
$PY scripts/judge_meas_overhead.py $E > $E/judge.txt 2>&1
log "end judge $E: $(grep 判定 $E/judge.txt)"
log "next13 done"
