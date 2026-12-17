#!/usr/bin/env python3
"""同じ記録に別のパラメータを当てて、ファン OFF・負荷一定の区間で「実際 − 予測」を比べる(12/17、本番の結果を見た後の原因調べ。判定には使わない)。

使い方:python scripts/replay_params.py <実験> <先読み秒> <params.json> [<params.json> ...]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from etc.control import ControlConfig, controller_from_dict  # noqa: E402

exp, hz = Path(sys.argv[1]), float(sys.argv[2])
t = pd.read_csv(exp / "raw/telemetry.csv")
c = pd.read_csv(exp / "control.csv")
for pf in sys.argv[3:]:
    J = json.load(open(pf))
    nodes = J.get("nodes", J)
    out = []
    for h, g in c.groupby("host"):
        s = t[t.host == h].sort_values("ts")
        ts, ld, fa = s.ts.values, s.load.values, s.fan.values
        cl = np.r_[0, np.cumsum(np.diff(ld) != 0)]
        cf = np.r_[0, np.cumsum(fa != 0)]
        sm = s.temp.rolling(3, center=True, min_periods=1).mean().values
        ctl = controller_from_dict("proposed", nodes.get(h) or nodes["r" + h[-1]], ControlConfig())
        m, last = int(round(hz / ctl.p.dt)), None
        for r in g.sort_values("ts").itertuples():
            if last is None or r.ts - last > 30:
                ctl.kf, ctl.prev = None, None  # 間が空いたら作り直す
            last = r.ts
            ctl.step(r.ts, r.T, r.u, r.f, r.T_amb, None if r.T_nbr != r.T_nbr else r.T_nbr)
            pred = ctl.kf.predict_ahead(m, r.u, nbr=ctl.prev[2], f=0.0)[0] + r.T_amb
            a, b = np.searchsorted(ts, [r.ts - 5, r.ts + m * ctl.p.dt]).clip(0, len(ts) - 1)
            if cl[a] == cl[b] and cf[a] == cf[b] and fa[a] == 0:
                out.append((h, ld[b], sm[b] - pred))
    d = pd.DataFrame(out, columns=["host", "load", "err"])
    print(f"\n## {pf}  先読み {hz:.0f} 秒、n = {len(d)}、RMSE {np.sqrt((d.err ** 2).mean()):.2f}")
    print(d.pivot_table(index="host", columns="load", values="err", aggfunc="median", margins=True).round(1).to_string())
