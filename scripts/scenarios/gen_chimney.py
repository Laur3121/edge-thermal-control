#!/usr/bin/env python3
"""煙突効果(下の熱が上に昇るか)を、ラックの縦置き・横置きで測るシナリオ(2026-12-09 夜、experiments/20261210_chimney)。

下の 4 台に負荷(上は休み)と、上の 4 台に負荷(下は休み)を交互に 3 回ずつ。ファンは全台 OFF(82℃ で強制 ON)。
負荷 2 コア 600 秒 → 休み 720 秒(20261125_pattern_open と同じ)。順番は L U / U L / L U(ゆっくりした温まりの影響を打ち消す)。
「下」「上」は、その日の置き方で物理的に低い 4 台・高い 4 台(README に書く)。

使い方:python scripts/scenarios/gen_chimney.py --name chimney_vertical --lower r5 r6 r7 r8 --upper r1 r2 r3 r4 > ...json
"""
import argparse
import json

ROLES = [f"r{i}" for i in range(1, 9)]
LOAD_S, REST_S, CORES, STAGE = 600, 720, 2, 4


def ph(name, dur, loaded=()):
    return {"name": name, "duration_s": dur, "load": {r: (CORES if r in loaded else 0) for r in ROLES},
            "fan": {r: 0 for r in ROLES}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--lower", nargs=4, required=True)
    ap.add_argument("--upper", nargs=4, required=True)
    a = ap.parse_args()
    assert sorted(a.lower + a.upper) == ROLES
    phases = [{**ph("p0_baseline", 300), "fan_stage": {r: STAGE for r in ROLES}}]
    for k, order in enumerate(["LU", "UL", "LU"], 1):
        for g in order:
            loaded = a.lower if g == "L" else a.upper
            phases += [ph(f"k{k}_{g}_load", LOAD_S, loaded), ph(f"k{k}_{g}_rest", REST_S)]
    total = sum(p["duration_s"] for p in phases)
    sc = {"name": a.name,
          "description": f"煙突効果。下 {a.lower} / 上 {a.upper} に交互に {CORES} コア(ファン OFF)、3 回ずつ。"
                         f"合計 {total / 3600:.1f} 時間(落ち着き待ちを除く)",
          "lower": a.lower, "upper": a.upper,
          "settle": {"window_s": 120, "max_slope_c_per_min": 0.2, "timeout_s": 1800}, "phases": phases}
    print(json.dumps(sc, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
