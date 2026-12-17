#!/usr/bin/env python3
"""本番の判定(experiments/20261216_honban/README.md で 12/16 11:50、実行前に固定した決まり)。

負荷リスク(H あり、pr0p5)の稼働で、しきい値 2 点(th75・th70)の直線から 80℃ 超えを読み、比 = 負荷リスク / しきい値。
8 台(r5 を含む)・2 巡の合計。主はランダム + 再生の合計、負荷ごとにも出す。稼働は時間で重み付けした平均。
しきい値 2 点の稼働の範囲外なら比は使わない。読んだ値が 60 秒未満なら比は使わない。差 125 秒未満は「差なし」。

使い方:python scripts/judge_honban.py experiments/20261216_honban/open_d17
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def table(exp: Path) -> pd.DataFrame:
    tel = pd.read_csv(exp / "raw" / "telemetry.csv")
    ev = pd.read_csv(exp / "events.csv")
    ps = ev[ev.event == "phase_start"][["ts", "phase"]].reset_index(drop=True)
    ps["end"] = list(ps.ts[1:]) + [ev.ts.max()]
    m = ps.phase.str.extract(r"^c(?P<round>\d)_(?P<cond>.+?)(?P<tr>tr)?_s\d+$")
    ps = ps.join(m).dropna(subset=["cond"])
    rows = []
    for (k, c, tr), s in ps.groupby(["round", "cond", ps.tr.notna()]):
        t0, t1 = s.ts.min(), s.end.max()
        for h, g in tel[(tel.ts >= t0) & (tel.ts < t1)].groupby("host"):
            g = g.sort_values("ts")
            raw = np.diff(g.ts.to_numpy(), append=g.ts.iloc[-1])
            dt = np.clip(raw, 0, 5)  # analyze_box_control.py と同じ
            f = g.fan.to_numpy()
            rows.append(dict(round=int(k), cond=c, load="再生" if tr else "ランダム", host=h, sec=dt.sum(),
                             block_s=t1 - t0, on_s=(f * dt).sum(), over80_s=dt[g.temp.to_numpy() > 80].sum(),
                             max_temp=g.temp.max(), failsafe_s=dt[g.failsafe.to_numpy() == 1].sum(),
                             switches=int((np.diff(f) != 0).sum()), max_gap=raw.max()))
    return pd.DataFrame(rows)


def agg(d, by):
    g = d.groupby(by)
    a = g.agg(on_s=("on_s", "sum"), sec=("sec", "sum"), over80_s=("over80_s", "sum"), max_temp=("max_temp", "max"),
              failsafe_s=("failsafe_s", "sum"), switches=("switches", "sum"), n=("sec", "size"))
    a.insert(0, "duty", a.on_s / a.sec * 100)
    return a.drop(columns=["on_s", "sec"])


def verdict(a, c="pr0p5"):
    if not {"th75", "th70", c} <= set(a.index):
        return "しきい値 2 点がないので比は出さない"
    t = a.loc[["th75", "th70"]].sort_values("duty")
    d, o = a.loc[c, "duty"], a.loc[c, "over80_s"]
    if not t.duty.min() <= d <= t.duty.max():
        return (f"稼働 {d:.1f}% はしきい値の範囲 {t.duty.min():.1f}〜{t.duty.max():.1f}% の外 → 比は使わず並べる"
                f"({c} {o:.0f} 秒 / th75 {a.loc['th75', 'over80_s']:.0f} 秒 / th70 {a.loc['th70', 'over80_s']:.0f} 秒)")
    r = float(np.interp(d, t.duty, t.over80_s))
    if r < 60:
        return f"同じ稼働のしきい値 {r:.0f} 秒(60 秒未満)→ 比は使わない({c} {o:.0f} 秒)"
    q = o / r
    v = "差なし(125 秒未満)" if abs(o - r) < 125 else "良くなる" if q <= 0.7 else "良くならない" if q >= 1 else "はっきりしない"
    return f"{c} {o:.0f} 秒 / 同じ稼働({d:.1f}%)のしきい値 {r:.0f} 秒、比 {q:.2f} → {v}"


def main(exp: Path):
    d = table(exp)
    (exp / "results").mkdir(exist_ok=True)
    d.round(3).to_csv(exp / "results" / "honban_summary.csv", index=False)
    print(f"# {exp}(8 台・2 巡)  記録の最大の途切れ {d.max_gap.max():.1f} 秒、ブロックに対する記録 最小 {(d.sec / d.block_s).min() * 100:.1f}%")
    a = agg(d, "cond")
    print("\n合計\n" + a.round(1).to_string())
    print("\n負荷ごと\n" + agg(d, ["load", "cond"]).round(1).to_string())
    print("\n巡ごと\n" + agg(d, ["cond", "round"])[["duty", "over80_s"]].round(1).to_string())
    print("\n主の判定(合計):" + verdict(a))
    for l, g in d.groupby("load"):
        print(f"  {l}:" + verdict(agg(g, "cond")))
    print("参考(r5 を除く 7 台):" + verdict(agg(d[d.host != "raspi5"], "cond")))
    for c in ("proposed", "prn0p5"):
        if c in a.index:
            print(f"参考 {c}:" + verdict(a, c))
    print("\n台ごとの 80℃ 超え [秒]\n" + d.pivot_table(index="host", columns="cond", values="over80_s", aggfunc="sum").round(0).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]))
