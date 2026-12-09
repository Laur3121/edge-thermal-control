#!/usr/bin/env python3
"""実験 B(box_hcheck)の判定。experiments/20261128_box_hcheck/README.md で実行前に決めた決まりをそのまま計算する。
2026-12-09、第 2 段の結果が出る前に書いた。

主:提案の H あり(proposed)と H なし(pnoh)の、80℃ を超えた時間とファン稼働率(r5 を除く 7 台、2 巡の合計)
副:予測のずれ。ファン OFF と判断した時刻のうち、その後 90 秒の負荷がほぼ一定(上がり 0.2 未満)で、ファンも OFF のまま
    だったものの「実際の最高 − 予測」の中央値(pred は先読み 90 秒の間の予測の最大値)

使い方:python scripts/judge_box_hcheck.py experiments/20261128_box_hcheck/ctrl [--exclude raspi5]
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def control_table(exp: Path, exclude):
    tel = pd.read_csv(exp / "raw" / "telemetry.csv")
    tel = tel[~tel.host.isin(exclude)]
    ev = pd.read_csv(exp / "events.csv")
    ps = ev[ev.event == "phase_start"][["ts", "phase"]].reset_index(drop=True)
    ps["end"] = list(ps.ts[1:]) + [ev.ts.max()]
    m = ps.phase.str.extract(r"^c(\d+)_(.+)_s\d+$")
    ps["round"], ps["cond"] = m[0], m[1]
    rows = []
    for (k, cond), s in ps.dropna(subset=["cond"]).groupby(["round", "cond"]):
        t0, t1 = s.ts.min(), s.end.max()
        for h, g in tel[(tel.ts >= t0) & (tel.ts < t1)].groupby("host"):
            g = g.sort_values("ts")
            dt = np.clip(np.diff(g.ts.to_numpy(), append=g.ts.iloc[-1]), 0, 5)
            rows.append(dict(round=int(k), cond=cond, host=h, minutes=(t1 - t0) / 60,
                             duty=float((g.fan.to_numpy() * dt).sum() / dt.sum() * 100),
                             over80_s=float(dt[g.temp.to_numpy() > 80].sum()), max_temp=g.temp.max(),
                             failsafe_s=float(dt[g.failsafe.to_numpy() == 1].sum())))
    return pd.DataFrame(rows)


def bias_table(exp: Path, exclude, H=18):
    """11/27 に open_delay60 で使ったのと同じ方法:control.csv の 5 秒平均で、判断から 90 秒(18 ステップ)の最高と比べる。
    休みの区間も含む。"""
    c = pd.read_csv(exp / "control.csv")
    c = c[~c.host.isin(exclude) & c.pred.notna()].copy()
    c["cond"] = c.phase.str.extract(r"^c\d+_(.+)_(?:s\d+|rest)$")[0]
    out = []
    for (h, cond), g in c.groupby(["host", "cond"]):
        g = g.sort_values("ts")
        ts, T, u, f, fan, pred = (g[k].to_numpy() for k in ("ts", "T", "u", "f", "fan", "pred"))
        for i in range(len(g) - H):
            if ts[i + H] - ts[i] > H * 5 + 10 or fan[i] != 0:
                continue
            if u[i + 1:i + H + 1].max() - u[i] > 0.2 or f[i + 1:i + H + 1].max() >= 0.01:
                continue
            out.append(dict(cond=cond, host=h, T=T[i], err=T[i + 1:i + H + 1].max() - pred[i]))
    return pd.DataFrame(out)


def verdict(P, N):
    """P・N は (80℃ 超えの合計 [s], 稼働率 [%])。README の「主」の決まり。"""
    (op, dp), (on, dn) = P, N
    dd = dp - dn
    if op < 60 and on < 60:
        return "効く" if dd <= -3 else "逆効果" if dd >= 3 else "差なし"
    ratio = op / on if on > 0 else float("inf")
    if (ratio <= 0.7 and dd <= 3) or (0.7 <= ratio <= 1.3 and dd <= -3):
        return "効く"
    if (ratio >= 1.3 and dd <= 0) or (dd >= 3 and op >= on):
        return "逆効果"
    return "差なし"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("exp", type=Path)
    ap.add_argument("--exclude", nargs="*", default=["raspi5"])
    a = ap.parse_args()
    df = control_table(a.exp, a.exclude)
    print(f"# {a.exp}({df.host.nunique()} 台、{', '.join(a.exclude)} を除く)")
    agg = df.groupby("cond").agg(duty=("duty", "mean"), over80_s=("over80_s", "sum"), max_temp=("max_temp", "max"),
                                 failsafe_s=("failsafe_s", "sum"), n=("duty", "size"))
    print(agg.round(2).to_string())
    print("\n巡ごと")
    print(df.groupby(["cond", "round"]).agg(duty=("duty", "mean"), over80_s=("over80_s", "sum"),
                                            minutes=("minutes", "first")).round(2).to_string())
    print("\n台ごとの 80℃ 超え [s](2 巡の合計)")
    print(df.pivot_table(index="host", columns="cond", values="over80_s", aggfunc="sum").round(0).to_string())
    if {"proposed", "pnoh"} <= set(agg.index):
        P, N = [(agg.over80_s[c], agg.duty[c]) for c in ("proposed", "pnoh")]
        print(f"\n主:80℃ 超え P {P[0]:.0f} 秒 / N {N[0]:.0f} 秒 = {P[0] / N[0] if N[0] else float('nan'):.2f} 倍、"
              f"稼働の差 {P[1] - N[1]:+.1f} ポイント → {verdict(P, N)}")
    if "threshold" in agg.index:
        for c in agg.index.drop("threshold"):
            print(f"参考:{c} / しきい値 = {agg.over80_s[c] / max(agg.over80_s['threshold'], 1e-9):.2f} 倍(80℃ 超え)")
    b = bias_table(a.exp, a.exclude)
    if len(b):
        print("\n副:実際の最高 − 予測 [℃](ファン OFF・負荷一定の 90 秒)")
        print(b.groupby("cond").err.describe(percentiles=[.25, .5, .75]).round(2).to_string())


if __name__ == "__main__":
    main()
