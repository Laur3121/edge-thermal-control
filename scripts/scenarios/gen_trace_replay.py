#!/usr/bin/env python3
"""公開されているクラスタの CPU 使用率の記録を、8 台の負荷として再生するシナリオを作る(2026-12-15)。

データ:Alibaba cluster-trace-v2018 の machine_usage.csv(約 4000 台・8 日、登録なしで取れる。
  http://aliopentrace.oss-cn-beijing.aliyuncs.com/v2018Traces/machine_usage.tar.gz、1.7 GB)。
  列:machine_id, time_stamp[s], cpu_util_percent[0-100], ...。間隔は中央値 60 秒(10〜640 秒のばらつき、まれに長い欠け)。

切り出しのルール(結果を見る前、12/15 12:40 に決めた。都合のいい区間を選ばないため):
  1. ファイルの先頭 3,000,000 行だけを使う(全部は 1.7 GB で重い。先頭はマシン ID 順)
  2. 台ごとに、開始時刻が 600 秒の倍数で長さ 1800 秒の窓のうち、窓の中の記録の間隔がすべて 120 秒以下のものを「使える窓」とする
  3. 使える窓が 1 つ以上ある台から、rng = numpy.random.default_rng(20261215) で 8 台を重複なく選ぶ(r1〜r8 に順に割り当て)
  4. 各台について、使える窓から同じ rng で 1 つ選ぶ
  5. 60 秒ごとに区切り、区間の平均 cpu_util_percent を 25% 刻みに丸めて stress-ng のワーカー数 0〜4 にする
     (Pi は 4 コア。サーバーの使用率 40% → 2 コア、のように「割合」をそのまま写す。区間に記録がなければ直前の値)

  python scripts/scenarios/gen_trace_replay.py <machine_usage の先頭を切り出した csv> > scripts/scenarios/trace_replay_block.json
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

SEED = 20261215
WIN = 1800
STEP = 600
MAXGAP = 120


def usable_windows(g: pd.DataFrame) -> list[int]:
    t = g.t.to_numpy()
    out = []
    for s in range(int(np.ceil(t.min() / STEP)) * STEP, int(t.max()) - WIN + 1, STEP):
        w = t[(t >= s) & (t < s + WIN)]
        if len(w) < 2:
            continue
        gaps = np.diff(np.concatenate([[s], w, [s + WIN]]))
        if gaps.max() <= MAXGAP:
            out.append(s)
    return out


def main(path: str):
    d = pd.read_csv(path, header=None, usecols=[0, 1, 2], names=["m", "t", "cpu"])
    d = d.dropna().sort_values(["m", "t"])
    wins = {m: usable_windows(g) for m, g in d.groupby("m")}
    ok = sorted(m for m, w in wins.items() if w)
    rng = np.random.default_rng(SEED)
    pick = list(rng.choice(ok, size=8, replace=False))
    series, meta = {}, []
    for i, m in enumerate(pick, 1):
        s = int(rng.choice(wins[m]))
        g = d[(d.m == m) & (d.t >= s) & (d.t < s + WIN)]
        workers, last = [], 0
        for k in range(WIN // 60):
            v = g[(g.t >= s + 60 * k) & (g.t < s + 60 * (k + 1))].cpu
            if len(v):
                last = int(np.clip(np.round(v.mean() / 25), 0, 4))
            workers.append(last)
        series[f"r{i}"] = workers
        meta.append({"role": f"r{i}", "machine": m, "start_s": s, "mean_cpu": round(float(g.cpu.mean()), 1),
                     "workers": workers})
    phases = [{"name": f"trace_{k:02d}", "duration_s": 60, "load": {r: series[r][k] for r in series}}
              for k in range(WIN // 60)]
    print(json.dumps({"source": "Alibaba cluster-trace-v2018 machine_usage(先頭 3,000,000 行)",
                      "rule": f"seed {SEED}、窓 {WIN} 秒・間隔 {MAXGAP} 秒以下、25% 刻み", "eligible_machines": len(ok),
                      "picked": meta, "phases": phases}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
