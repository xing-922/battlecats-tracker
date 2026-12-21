#!/usr/bin/env python3
"""Enrich pool/cats JSON with traits, abilities, immunities, area, MAXLv
from unpacked unit*.csv + unitbuy.csv. Usage:
  enrich_cat_detail.py <unpacked_dir> <json> [<json>...]
JSON may be pool.json ({cats:{no:{forms:[...]}}}) or version file
({cats:{categories:{...}}, pool:{cats:{...}}}) or cats.json.
Cat "no" = unit file number (display dex no = no-1).
Immunity cols verified 2026-12-22 against known cats:
 46 wave, 48 knockback, 49 freeze, 50 slow (889 form2 gains it),
 51 weaken, 52 warp, 75 poison, 79 curse, 91 surge,
 117 delay (only 197f4/402f4/889 forms), 116 explosion (推定).
MAXLv = unitbuy col50 + col51 (889: 60+70, matches screenshot).
"""
import json, sys
from pathlib import Path

TRAIT_COLS = {10: "赤い敵", 16: "浮いてる敵", 17: "黒い敵", 18: "メタルな敵",
              19: "属性を持たない敵", 20: "天使", 21: "エイリアン", 22: "ゾンビ", 78: "古代種", 96: "悪魔"}
IMMUNE_COLS = {46: "波動", 48: "ふっとばす", 49: "動きを止める", 50: "動きを遅くする",
               51: "攻撃力ダウン", 52: "ワープ", 75: "毒撃", 79: "古代の呪い",
               91: "烈波", 116: "爆波", 117: "遅延"}


def abilities(r):
    def v(c):
        return r[c] if c < len(r) else 0
    out = []
    if v(23): out.append({"label": "めっぽう強い"})
    if v(24): out.append({"label": "ふっとばす", "chancePct": v(24)})
    if v(25): out.append({"label": "動きを止める", "chancePct": v(25), "durationFrames": v(26)})
    if v(27): out.append({"label": "動きを遅くする", "chancePct": v(27), "durationFrames": v(28)})
    if v(29): out.append({"label": "打たれ強い"})
    if v(30): out.append({"label": "超ダメージ"})
    if v(31): out.append({"label": "クリティカル", "chancePct": v(31)})
    if v(37): out.append({"label": "攻撃力を下げる", "chancePct": v(37),
                          "durationFrames": v(38), "reductionPct": v(39)})
    if v(42): out.append({"label": "生き残る", "chancePct": v(42)})
    if v(44) or v(45): out.append({"label": "遠方／全方位範圍", "rangeMin": v(44), "rangeMax": v(45)})
    if v(81): out.append({"label": "極ダメージ"})
    if v(84): out.append({"label": "攻撃を無効化", "chancePct": v(84), "durationFrames": v(85)})
    if v(97): out.append({"label": "超生命体特効"})
    if v(105): out.append({"label": "超獣特効"})
    if v(113): out.append({"label": "爆波", "chancePct": v(113), "range": v(114)})
    if len(r) > 121 and v(119):
        out.append({"label": "妨害効果アップ（體力低下時）", "thresholdPct": v(119),
                    "chanceBonusPct": v(121)})
    # dedupe by label keep first
    seen, ded = set(), []
    for a in out:
        if a["label"] not in seen:
            seen.add(a["label"]); ded.append(a)
    return ded


def main():
    unpacked = Path(sys.argv[1])
    buy = [l.split(",") for l in (unpacked / "DataLocal/unitbuy.csv").read_text().splitlines() if l.strip()]

    def unit_rows(no):
        p = unpacked / f"DataLocal/unit{no:03d}.csv"
        if not p.exists():
            return []
        return [[int(x) if x.lstrip("-").isdigit() else 0 for x in l.split(",")]
                for l in p.read_text(errors="replace").splitlines() if l.strip()]

    def enrich_cat(cat):
        no = cat.get("no")
        if not no:
            return 0
        rows = unit_rows(no)
        if not rows:
            return 0
        brow = buy[no - 1] if no - 1 < len(buy) else []
        if len(brow) > 51:
            cat["maxLv"] = int(brow[50]); cat["maxPlus"] = int(brow[51])
        n = 0
        for i, f in enumerate(cat.get("forms") or []):
            if i >= len(rows):
                break
            r = rows[i]
            f["traits"] = [name for c, name in TRAIT_COLS.items() if c < len(r) and r[c] == 1]
            f["abilities"] = abilities(r)
            f["immunities"] = [name for c, name in IMMUNE_COLS.items() if c < len(r) and r[c] == 1]
            f["areaAttack"] = bool(r[12]) if len(r) > 12 else None
            n += 1
        return n

    for path in sys.argv[2:]:
        data = json.loads(Path(path).read_text())
        total = 0
        pools = []
        if isinstance(data.get("cats"), dict) and "categories" not in data["cats"]:
            pools.append(data["cats"])
        if isinstance(data.get("pool"), dict):
            pools.append(data["pool"].get("cats") or {})
        for pool_cats in pools:
            for cat in pool_cats.values():
                total += enrich_cat(cat)
        cats_obj = data.get("cats") if isinstance(data.get("cats"), dict) else data
        for lst in (cats_obj.get("categories") or {}).values():
            if isinstance(lst, list):
                for cat in lst:
                    total += enrich_cat(cat)
        Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        print(path, "forms enriched", total)


if __name__ == "__main__":
    main()
