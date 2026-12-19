#!/usr/bin/env python3
"""囲いあり・最低 ON 60 秒の追加実験の判定(experiments/20261219_box_m60/README.md、12/19 実行前に固定)。

judge_honban.py の table・agg を使う。違いはしきい値が 3 点(th75・th70・th65)あること:
方式の稼働をはさむ隣り合う 2 点の直線から 80℃ 超えを読む(2 点の決まりは judge_honban.py と同じ)。
もう 1 つの判定:pr0p5m60 の ON/OFF の切り替えが pr0p5 の 0.7 倍以下なら「減る」、1.0 倍以上なら「減らない」、間は「はっきりしない」。

使い方:python scripts/judge_box_m60.py experiments/20261219_box_m60/m60_d17
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_honban import agg, table  # noqa: E402

TH = ["th75", "th70", "th65"]


def verdict(a, c):
    t = a.loc[[x for x in TH if x in a.index]].sort_values("duty")
    d, o = a.loc[c, "duty"], a.loc[c, "over80_s"]
    if not t.duty.min() <= d <= t.duty.max():
        return f"{c}:稼働 {d:.1f}% はしきい値の範囲 {t.duty.min():.1f}〜{t.duty.max():.1f}% の外 → 比は使わず並べる({c} {o:.0f} 秒)"
    i = int(np.searchsorted(t.duty.to_numpy(), d, side="left"))
    lo, hi = t.iloc[max(i - 1, 0)], t.iloc[min(i, len(t) - 1)]
    pair = t.iloc[[max(i - 1, 0), min(i, len(t) - 1)]]
    r = float(np.interp(d, pair.duty, pair.over80_s))
    names = "・".join(pair.index)
    if r < 60:
        return f"{c}:同じ稼働のしきい値({names}){r:.0f} 秒(60 秒未満)→ 比は使わない({c} {o:.0f} 秒)"
    q = o / r
    v = "差なし(125 秒未満)" if abs(o - r) < 125 else "良くなる" if q <= 0.7 else "良くならない" if q >= 1 else "はっきりしない"
    return f"{c}:{o:.0f} 秒 / 同じ稼働({d:.1f}%)のしきい値({names}){r:.0f} 秒、比 {q:.2f} → {v}"


def main(exp):
    d = table(Path(exp))
    print(f"# {exp}  記録の最大の途切れ {d.max_gap.max():.1f} 秒\n")
    a = agg(d, "cond")
    print("合計\n", a.round(1).to_string(), "\n")
    print("負荷ごと\n", agg(d, ["load", "cond"]).round(1).to_string(), "\n")
    print("巡ごと\n", agg(d, ["cond", "round"])[["duty", "over80_s", "switches"]].round(1).to_string(), "\n")
    for c in ("pr0p5", "pr0p5m60"):
        if c in a.index:
            print("判定(合計)", verdict(a, c))
    if {"pr0p5", "pr0p5m60"} <= set(a.index):
        s = a.loc["pr0p5m60", "switches"] / a.loc["pr0p5", "switches"]
        v = "減る" if s <= 0.7 else "減らない" if s >= 1 else "はっきりしない"
        print(f"切り替え:pr0p5m60 {a.loc['pr0p5m60', 'switches']:.0f} 回 / pr0p5 {a.loc['pr0p5', 'switches']:.0f} 回、{s:.2f} 倍 → {v}")
    print("\n台ごとの 80℃ 超え [秒]\n", d.pivot_table(index="host", columns="cond", values="over80_s", aggfunc="sum").to_string())


if __name__ == "__main__":
    main(sys.argv[1])
