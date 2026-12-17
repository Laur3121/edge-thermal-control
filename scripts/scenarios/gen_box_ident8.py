#!/usr/bin/env python3
"""囲いあり・8 台の同定(12/18 朝)。open_ident のランダム 60 分の後に、負荷を長く続ける区間を足す。

12/16 の同定はランダム負荷 + 60 秒ごとのファンだけで、長く続く負荷の温度上昇を表せなかった(honban の原因調べ)。
長い区間:1 区間 12 分(ファン OFF 8 分 → ON 4 分)、台ごとに 1〜3 コア(seed 20261218)。
  hold1〜3(36 分)は同定に使い、hold4〜5(24 分)は確認だけに使う。

  python scripts/scenarios/gen_box_ident8.py > scripts/scenarios/box_ident8.json
"""
import json
import random
from pathlib import Path

sc = json.loads((Path(__file__).parent / "open_ident.json").read_text())
R = [f"r{i}" for i in range(1, 9)]
rng = random.Random(20261218)
hold = []
for k in range(1, 6):
    load = {r: rng.choice([1, 2, 3]) for r in R}
    hold += [{"name": f"hold{k}_off", "duration_s": 480, "load": load, "fan": {r: 0 for r in R}},
             {"name": f"hold{k}_on", "duration_s": 240, "load": load, "fan": {r: 1 for r in R}}]
ph = sc["phases"]
assert not any(ph[-1]["load"].values()), "最後の段階は休みのはず"
sc["phases"] = ph[:-1] + hold
sc["description"] = "囲いあり・8 台の同定:open_ident のランダム 60 分 + 長く続く負荷 60 分(hold4〜5 は確認だけに使う)"
print(json.dumps(sc, indent=1, ensure_ascii=False))
