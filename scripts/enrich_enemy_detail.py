#!/usr/bin/env python3
"""Enrich enemy JSON with traits/abilities/immunities from t_unit.csv.
Usage: enrich_enemy_detail.py <unpacked_dir> <json> [<json>...]
t_unit row = enemy ID + 2. Column mapping verified 2026-12-22 against
known enemies (わんこ white, イノシャシ red, ブラックブンブン floating+black,
メタルカバちゃん metal, 天使ガブリエル angel, エイリワン alien,
ゾンビワン zombie, 古代わんこ ancient+curse, 悪魔王サンタ demon,
超生命体ゼロルーザ colossus, 論の賢者ソラクティス sage,
コアラッキョ wave, デカメガネル weaken, 亡者デブウ slow+omni).
Immunity cols 37/39/40/41/42/60/61/85/86 mapping is 推定 from
日の出わんこ/亡者デブウ/大魔王ニャンダム flag patterns.
"""
import json, sys
from pathlib import Path

TRAIT_COLS = {10: "赤い敵", 13: "浮いてる敵", 14: "黒い敵", 15: "メタルな敵",
              16: "属性を持たない敵", 17: "天使", 18: "エイリアン",
              19: "ゾンビ", 72: "古代種", 93: "悪魔", 94: "超生命体",
              95: "超獣", 104: "超賢者"}
IMMUNE_COLS = {60: "波動", 61: "ふっとばす", 37: "動きを止める",
               39: "動きを遅くする", 40: "攻撃力ダウン", 41: "ワープ",
               42: "古代の呪い", 85: "烈波", 86: "毒撃"}


def abilities(r):
    def v(c):
        return r[c] if c < len(r) else 0
    out = []
    if v(20): out.append({"label": "ふっとばす", "chancePct": v(20)})
    if v(21): out.append({"label": "動きを止める", "chancePct": v(21), "durationFrames": v(22)})
    if v(23): out.append({"label": "動きを遅くする", "chancePct": v(23), "durationFrames": v(24)})
    if v(27): out.append({"label": "波動", "chancePct": v(27), "range": v(28)})
    if v(29): out.append({"label": "攻撃力を下げる", "chancePct": v(29),
                          "durationFrames": v(30), "reductionPct": v(31)})
    if v(35) or v(36):
        out.append({"label": "遠方／全方位範圍", "rangeMin": v(36), "rangeMax": v(35)})
    if v(64): out.append({"label": "バリア", "range": v(64)})
    if v(65): out.append({"label": "ワープ", "chancePct": v(65), "range": v(67)})
    if v(73): out.append({"label": "古代の呪い", "chancePct": v(73), "durationFrames": v(74)})
    if v(75): out.append({"label": "毒撃", "chancePct": v(75), "range": v(76)})
    if v(79): out.append({"label": "烈波", "chancePct": v(79), "range": v(80)})
    if v(81): out.append({"label": "小烈波", "chancePct": v(81), "range": v(84)})
    if v(90): out.append({"label": "シールド", "range": v(90)})
    if v(106): out.append({"label": "爆波", "chancePct": v(106), "range": v(107)})
    if v(111): out.append({"label": "遅延", "chancePct": v(111), "range": v(112)})
    return out


def main():
    unpacked = Path(sys.argv[1])
    rows = [[int(x) if x.lstrip("-").isdigit() else 0 for x in l.split(",")]
            for l in (unpacked / "DataLocal/t_unit.csv").read_text(errors="replace").splitlines() if l.strip()]

    def enrich(e):
        num = e.get("num")
        if num is None or num + 2 >= len(rows):
            return 0
        r = rows[num + 2]
        e["traits"] = [name for c, name in TRAIT_COLS.items() if c < len(r) and r[c] == 1]
        e["abilities"] = abilities(r)
        e["immunities"] = [name for c, name in IMMUNE_COLS.items() if c < len(r) and r[c] == 1]
        e["areaAttack"] = bool(r[11]) if len(r) > 11 else None
        st = e.setdefault("stats", {})
        st["foreswing"] = r[12] if len(r) > 12 else None
        st["interval"] = r[4] if len(r) > 4 else None
        return 1

    for path in sys.argv[2:]:
        data = json.loads(Path(path).read_text())
        extra = data.get("extra") if isinstance(data.get("extra"), dict) else data
        total = sum(enrich(e) for e in extra.get("enemies") or [])
        total += sum(enrich(e) for e in (extra.get("enemyStats") or {}).values())
        Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        print(path, "enemies enriched", total)


if __name__ == "__main__":
    main()
