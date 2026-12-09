"""r5_fan_soak の判定:ファン ON から 60 秒の温度変化を 1 時間ごとの中央値で出す。基準は実行前に README に書いたもの(12/9 夜、実行前に 150 回・100 回以上 → 60 回・50 回以上に短縮)。

  python scripts/judge_fan_soak.py experiments/20261209_r5_fan_soak/run
"""
import sys
from pathlib import Path

import pandas as pd

exp = Path(sys.argv[1])
ev = pd.read_csv(exp / "events.csv")
tel = pd.read_csv(exp / "raw" / "telemetry.csv", low_memory=False)
on = ev[(ev.event == "phase_start") & ev.phase.astype(str).str.startswith("on#")].ts.to_numpy()
rows = []
for h, g in tel.groupby("host"):
    for t in on:
        a = g[g.ts.between(t - 5, t)]
        b = g[g.ts.between(t + 55, t + 65)]
        if len(a) and len(b):
            rows.append({"host": h, "hour": int((t - on[0]) // 3600), "d60": b.temp.mean() - a.temp.mean(),
                         "failsafe": int(g[g.ts.between(t - 180, t)].failsafe.max())})
d = pd.DataFrame(rows)
tab = d.pivot_table(index="hour", columns="host", values="d60", aggfunc=["median", "max"]).round(1)
print("ファン ON から 60 秒の温度変化 [℃](1 時間ごとの中央値と、一番冷えなかった回)")
print(tab.to_string())
print("OFF の間に強制 ON になった回数:", d.groupby("host").failsafe.sum().to_dict(), " 回数:", d.groupby("host").size().to_dict())
m = d[d.host == "raspi5"].groupby("hour").d60.median()
n = int((d.host == "raspi5").sum())
ok = n >= 50 and (m <= -5).all() and m.iloc[-1] - m.iloc[0] <= 3
print(f"JUDGE={'続いた' if ok else ('回数が足りない' if n < 50 else '続かない')}(r5 {n} 回、最初の 1 時間 {m.iloc[0]:.1f}、最後 {m.iloc[-1]:.1f}、最も弱い 1 時間 {m.max():.1f}℃)")
