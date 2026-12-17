#!/usr/bin/env python3
"""パラメータの予測が低めに外れていないかの確認(12/17 追加。12/16 の同定は check_params_holdout を通ったのに本番で 3.8℃ 低かったため)。

記録のうち、先読みの間ずっとファン OFF・負荷一定(1 コア以上。アイドル時の外れは危険がないので見ない)の時刻だけで「実際 − 予測」を見る。次をすべて満たせば OK(終了コード 0):
  8 台合わせた中央値が ±1.5℃ 以内、RMSE 3.0℃ 以下、どの台の中央値も +2.5℃ 以下(低めの外れ)、どの台も 20 点以上

使い方:python scripts/check_params_bias.py <params.json> <実験> [--phase 正規表現] [--hz 45] [--skip raspi5]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from etc.control import ControlConfig, controller_from_dict  # noqa: E402

DT = 5.0
a = argparse.ArgumentParser()
a.add_argument("params"); a.add_argument("exp"); a.add_argument("--phase", default=".")
a.add_argument("--hz", type=float, default=45); a.add_argument("--skip", nargs="*", default=[])
a = a.parse_args()
E, M = Path(a.exp), int(round(a.hz / DT))
P = json.loads(Path(a.params).read_text())["nodes"]
tel, ev, amb = pd.read_csv(E / "raw/telemetry.csv"), pd.read_csv(E / "events.csv"), pd.read_csv(E / "raw/ambient.csv")
amb = amb[amb.name.astype(str).str.contains("ハブ２")].sort_values("ts")
ps = ev[ev.event == "phase_start"]
t0, t1 = ps.ts.iloc[0], ev[ev.event == "phase_end"].ts.max()
n = int((t1 - t0) // DT)
tk = t0 + np.arange(n) * DT + DT / 2
Ta = np.interp(tk, amb.ts, amb.temperature)
phase = ps.phase.to_numpy()[np.searchsorted(ps.ts.to_numpy(), tk, side="right") - 1]
use = pd.Series(phase).str.contains(a.phase).to_numpy()
D = {}
for h, g in tel[(tel.ts >= t0) & (tel.ts < t0 + n * DT)].groupby("host"):
    k = ((g.ts - t0) // DT).astype(int)
    D[h] = g.groupby(k).agg(T=("temp", "mean"), u=("cpu", "mean"), f=("fan", "max"), fm=("fan", "mean"), l0=("load", "min"),
                            l1=("load", "max")).reindex(range(n)).ffill().bfill()
rows = []
for h, nd in P.items():
    if h in a.skip:
        continue
    d = D[h]
    th, u = d["T"].to_numpy() - Ta, d.u.to_numpy() / 100
    nb = np.mean([D[j]["T"].to_numpy() - Ta for j in nd["neighbors"]], axis=0)
    ctl = controller_from_dict("proposed", nd, ControlConfig())  # 実機の制御と同じ KF(H も推定する)
    pred = np.full(n, np.nan)
    for k in range(n):
        ctl.step(tk[k], th[k] + Ta[k], u[k], d.fm.to_numpy()[k], Ta[k], nb[k] + Ta[k])
        pred[k] = ctl.kf.predict_ahead(M, u[k], nbr=nb[k], f=0.0)[0]
    for k in range(1, n - M):
        s = slice(k - 1, k + M + 1)
        if not use[s].all() or d.f.to_numpy()[s].any() or d.l1.to_numpy()[s].max() != d.l0.to_numpy()[s].min() \
                or d.l0.to_numpy()[k] < 1:
            continue
        rows.append((h, th[k + M] - pred[k]))
r = pd.DataFrame(rows, columns=["host", "err"])
print(f"{a.params} を {a.exp}(段階 {a.phase})で確認。{a.hz:.0f} 秒先、ファン OFF・負荷一定(1 コア以上)、n = {len(r)}")
g = r.groupby("host").err.agg(["count", "median"]).reindex([h for h in P if h not in a.skip])
print(g.round(2).to_string())
med, rmse = r.err.median(), float(np.sqrt((r.err ** 2).mean()))
bad = [f"中央値 {med:+.2f}℃"] * (not abs(med) <= 1.5) + [f"RMSE {rmse:.2f}℃"] * (not rmse <= 3.0)
bad += [f"{h} {v:+.2f}℃" for h, v in g["median"].items() if v > 2.5]
bad += [f"{h} 点が足りない" for h, c in g["count"].items() if not c >= 20]
print(f"中央値 {med:+.2f}℃、RMSE {rmse:.2f}℃ → 結果: " + ("NG(" + "、".join(bad) + ")" if bad else "OK"))
sys.exit(1 if bad else 0)
