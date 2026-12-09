#!/usr/bin/env python3
"""煙突効果の判定(experiments/20261210_chimney/README.md で実行前に決めた決まり。2026-12-09 夜、実行前に作成)。

上昇 = 負荷の最後 60 秒の平均温度 − 負荷の直前 60 秒の平均温度 − 同じ時間の室温(ハブ 2)の変化(analyze_pattern.py と同じ)
回ごと:up = 下に負荷のとき、上の 4 台(休み)の上昇の平均 / down = 上に負荷のとき、下の 4 台(休み)の上昇の平均
A = mean(up) − mean(down)(3 回ずつ)。差の符号は、k 回目の up − k 回目の down で 3 回見る。

使い方:python scripts/judge_chimney.py experiments/20261210_chimney/vertical [experiments/20261210_chimney/horizontal]
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_pattern import load, rise  # noqa: E402


def one(exp: Path):
    sc = json.loads((exp / "config.json").read_text())["scenario"]
    lower = [f"raspi{r[1:]}" for r in sc["lower"]]
    upper = [f"raspi{r[1:]}" for r in sc["upper"]]
    tel, ev, amb, phases = load(exp)
    rows = []
    for name, span in phases.items():
        if not re.fullmatch(r"k\d+_[LU]_load", str(name)):
            continue
        k, g = name.split("_")[:2]
        for h in lower + upper:
            r, raw, droom = rise(tel, amb, h, span)
            loaded = (h in lower) == (g == "L")
            rows.append(dict(k=int(k[1:]), group=g, host=h, loaded=loaded, rise=r, raw=raw, d_room=droom,
                             max_temp=tel[(tel.host == h) & tel.ts.between(*span)].temp.max(),
                             failsafe_n=int((tel[(tel.host == h) & tel.ts.between(*span)].failsafe == 1).sum())))
    d = pd.DataFrame(rows)
    idle = d[~d.loaded]
    up = idle[idle.group == "L"].groupby("k").rise.mean()     # 下に負荷 → 上の上昇
    down = idle[idle.group == "U"].groupby("k").rise.mean()   # 上に負荷 → 下の上昇
    A = up.mean() - down.mean()
    signs = (up - down).dropna()
    verdict = "上に昇る(煙突効果あり)" if A >= 1.0 and (signs > 0).all() and len(signs) == 3 else "はっきりした差なし"
    return d, up, down, A, signs, verdict


def main():
    res = {}
    for p in sys.argv[1:]:
        exp = Path(p)
        d, up, down, A, signs, v = one(exp)
        res[exp.name] = A
        print(f"# {exp}")
        print("台ごとの上昇 [℃](休みの台、回ごと)")
        print(d[~d.loaded].pivot_table(index="host", columns=["group", "k"], values="rise").round(2).to_string())
        print("負荷の台の上昇の平均 [℃]:", d[d.loaded].groupby("group").rise.mean().round(2).to_dict(),
              " 最高温度:", round(d.max_temp.max(), 1), " 室温の変化の範囲:", round(d.d_room.min(), 2), "〜", round(d.d_room.max(), 2))
        print("強制 ON(82℃)の記録の数(負荷の台、1 秒ごと):", d[d.loaded].groupby("host").failsafe_n.sum().to_dict())
        print(f"上の 4 台(下に負荷):{up.round(2).to_dict()}  下の 4 台(上に負荷):{down.round(2).to_dict()}")
        print(f"A = {A:.2f}℃、回ごとの差 {signs.round(2).to_dict()} → {v}\n")
    if {"vertical", "horizontal"} <= set(res):
        diff = res["horizontal"] - res["vertical"]
        v = "横置きで強まる" if diff >= 1.0 else "横置きで弱まる" if diff <= -1.0 else "置き方で変わらない"
        print(f"横置き − 縦置き = {diff:.2f}℃ → {v}")


if __name__ == "__main__":
    main()
