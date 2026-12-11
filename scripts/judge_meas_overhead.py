#!/usr/bin/env python3
"""計測プログラムの影響の判定(experiments/20261211_meas_overhead/README.md で実行前に決めた決まり。2026-12-11 作成)。

ブロック A1・A2(計測間隔 1 秒、普段どおり)と B1・B2(30 秒)の、最後の 15 分の CPU 温度の平均を台ごとに出し、
d = A の平均 − B の平均。8 台の d の中央値で判定する。W(慣らし)は使わない。
エージェントの CPU 使用率は agent_cpu.csv(2 分後と 28 分後の /proc/<pid>/stat、子プロセスの vcgencmd を含む)から。

使い方:python scripts/judge_meas_overhead.py experiments/20261211_meas_overhead
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TAIL_S = 900
A, B = ["A1", "A2"], ["B1", "B2"]


def block_means(exp: Path) -> pd.DataFrame:
    rows = []
    for b in A + B:
        t = pd.read_csv(exp / b / "raw" / "telemetry.csv")
        t = t[t.ts >= t.ts.max() - TAIL_S]
        for h, g in t.groupby("host"):
            rows.append({"block": b, "host": h, "temp": g.temp.mean(), "n": len(g)})
        amb = exp / b / "raw" / "ambient.csv"
        if amb.exists():
            a = pd.read_csv(amb)
            a = a[a.ts >= a.ts.max() - TAIL_S]
            for name, g in a.groupby("name"):
                rows.append({"block": b, "host": f"[温度計] {name}", "temp": g.temperature.mean(), "n": len(g)})
    return pd.DataFrame(rows)


def agent_cpu(exp: Path) -> pd.DataFrame:
    c = pd.read_csv(exp / "agent_cpu.csv")
    c["cpu_s"] = (c.utime + c.stime + c.cutime + c.cstime) / c.clk_tck
    out = []
    for (b, h), g in c.groupby(["block", "host"]):
        if len(g) < 2:
            continue
        g = g.sort_values("ts")
        d_cpu, d_t = g.cpu_s.iloc[-1] - g.cpu_s.iloc[0], g.ts.iloc[-1] - g.ts.iloc[0]
        out.append({"block": b, "host": h, "cpu_pct_of_1core": 100 * d_cpu / d_t if d_t > 0 else np.nan})
    return pd.DataFrame(out)


def main(exp: Path):
    m = block_means(exp)
    p = m.pivot(index="host", columns="block", values="temp")[A + B]
    print(f"# {exp}:各ブロックの最後の {TAIL_S // 60} 分の平均 [℃]")
    print(p.round(2).to_string())
    nodes = p[~p.index.str.startswith("[")]
    d = nodes[A].mean(axis=1) - nodes[B].mean(axis=1)
    print("\nd = A(1 秒)− B(30 秒)[℃]")
    print(d.round(2).to_string())
    med = float(d.median())
    v = "無視できる" if med < 0.3 else "影響あり" if med >= 0.5 else "小さい"
    print(f"\n判定:d の中央値 {med:.2f}℃(範囲 {d.min():.2f}〜{d.max():.2f})→ {v}")
    c = agent_cpu(exp)
    if len(c):
        c["cond"] = c.block.str[0]
        print("\nエージェントの CPU 使用率 [1 コアに対する %](2〜28 分、vcgencmd を含む)")
        print(c.pivot_table(index="host", columns="cond", values="cpu_pct_of_1core").round(2).to_string())
        print(c.groupby("cond").cpu_pct_of_1core.median().round(2).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
