#!/usr/bin/env python3
"""Extract JP 16.1.1 cat data for the tracker site from the unpacked pack.

Sources (all under ~/workspace/battlecats-apk/jp1611/unpacked):
  DataLocal/unitNNN.csv, DataLocal/unitbuy.csv, DataLocal/SkillAcquisition.csv
  resLocal/Unit_ExplanationN_ja.csv, resLocal/SkillDescriptions.csv, UnitLocal/*.png
Output: ../cats.json + ../img/cats/*.png
Field meanings were cross-checked against known cats (basic cats) and by
correlating columns with ability keywords in every explanation file.
Anything not directly in the files is labelled 推定 in the output.
"""
import csv, json, shutil, struct
from datetime import datetime, timezone, timedelta
from pathlib import Path

HOME = Path.home()
U = HOME / "workspace/battlecats-apk/jp1611/unpacked"
SITE = HOME / "workspace/battlecats-tracker-site"
IMG_OUT = SITE / "img/cats"

TRAIT_COLS = {10: "赤い敵", 16: "浮いてる敵", 17: "黒い敵", 18: "メタルな敵",
              20: "天使", 21: "エイリアン", 22: "ゾンビ", 78: "古代種", 96: "悪魔"}
RARITY = {"0": "基本", "1": "特殊", "2": "稀有", "3": "激稀有", "4": "超激稀有", "5": "傳說稀有"}


def unit_rows(n):
    p = U / f"DataLocal/unit{n:03d}.csv"
    return [[int(x) if x.lstrip("-").isdigit() else x for x in line.split(",")]
            for line in p.read_text(errors="replace").splitlines() if line.strip()]


def expl_rows(n):
    p = U / f"resLocal/Unit_Explanation{n}_ja.csv"
    out = []
    for line in p.read_text(errors="replace").splitlines():
        if not line.strip():
            continue
        f = line.split(",")
        out.append({"name": f[0],
                    "description": [x.strip() for x in f[1:4] if x.strip() and x.strip() != "　"],
                    "reading": f[4] if len(f) > 4 and f[4] else None})
    return out


def abilities(r):
    """Decoded ability params; every entry is 推定 (column semantics inferred
    by keyword correlation across all 892 cats, not documented in the pack)."""
    def v(c):
        return r[c] if c < len(r) and isinstance(r[c], int) else 0
    out = []
    if v(24): out.append({"label": "ふっとばす", "chancePct": v(24), "confidence": "推定"})
    if v(25): out.append({"label": "動きを止める", "chancePct": v(25), "durationFrames": v(26), "confidence": "推定"})
    if v(27): out.append({"label": "動きを遅くする", "chancePct": v(27), "durationFrames": v(28), "confidence": "推定"})
    if v(29): out.append({"label": "打たれ強い", "confidence": "推定"})
    if v(30): out.append({"label": "超ダメージ", "confidence": "推定"})
    if v(31): out.append({"label": "クリティカル", "chancePct": v(31), "confidence": "推定"})
    if v(37): out.append({"label": "攻撃力を下げる", "chancePct": v(37), "durationFrames": v(38),
                          "reductionPct": v(39), "confidence": "推定"})
    if v(42): out.append({"label": "生き残る", "chancePct": v(42), "confidence": "推定"})
    if v(44) or v(45): out.append({"label": "遠方／全方位範圍", "rangeMin": v(44), "rangeMax": v(45), "confidence": "推定"})
    if v(81): out.append({"label": "極ダメージ", "confidence": "推定"})
    if v(84): out.append({"label": "攻撃を無効化", "chancePct": v(84), "durationFrames": v(85), "confidence": "推定"})
    if v(97): out.append({"label": "超生命体特効", "confidence": "推定"})
    if v(113): out.append({"label": "爆波", "chancePct": v(113), "range": v(114), "confidence": "推定"})
    if v(117): out.append({"label": "妨害効果アップ（體力低下時）", "thresholdPct": v(119) if len(r) > 119 else None,
                           "chanceBonusPct": v(121) if len(r) > 121 else None, "confidence": "推定",
                           "note": "欄位逐項語意為對照推定；效果存在由說明文確認"})
    return out


def png_size(p):
    b = p.read_bytes()[:24]
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", b[16:24])


def copy_images(no, form_idx):
    """form_idx 0/1/2 -> suffix c/f/s. Returns dict or None if not in pack."""
    suffix = "cfs"[form_idx]
    found = {}
    for kind, src_name in (("icon", f"uni{no}_{suffix}00.png"), ("deploy", f"udi{no}_{suffix}.png")):
        src = U / "UnitLocal" / src_name
        if src.exists():
            dst_name = f"{no}-form{form_idx + 1}-{kind}.png"
            IMG_OUT.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, IMG_OUT / dst_name)
            size = png_size(IMG_OUT / dst_name)
            found[kind] = {"path": f"img/cats/{dst_name}", "sourceFile": src_name,
                           "pngVerified": size is not None,
                           "width": size[0] if size else None, "height": size[1] if size else None}
    return found or None


buy = list(csv.reader(open(U / "DataLocal/unitbuy.csv")))
skill_desc = {r["textID"]: r["テキスト内容"].replace("<br>", "／")
              for r in csv.DictReader(open(U / "resLocal/SkillDescriptions.csv"))}
skill_rows = {r["ID"]: r for r in csv.DictReader(open(U / "DataLocal/SkillAcquisition.csv"))}


def talents(no):
    """SkillAcquisition ID = cat no - 1. limit=1 slots are ultra talents (推定)."""
    r = skill_rows.get(str(no - 1))
    if not r:
        return [], []
    normal, ultra = [], []
    for s in "ABCDEFGHIJK":
        if r.get(f"abilityID_{s}", "0") in ("0", "", None):
            continue
        tid = r.get(f"textID_{s}") or r.get("tFxtID_F")
        params = {k: int(v) for k, v in r.items()
                  if (k.startswith((f"min_{s}", f"max_{s}"))) and v not in ("0", "", None)}
        item = {"slot": s, "description": skill_desc.get(tid),
                "maxLevel": int(r[f"MAXLv_{s}"]) if r.get(f"MAXLv_{s}", "0") not in ("0", "") else 1,
                "rawParams": params, "confidence": "推定",
                "note": "說明文為包內原文（確認）；min/max 參數語意未在包內標明，勿直接顯示"}
        (ultra if r.get(f"limit_{s}") == "1" else normal).append(item)
    return normal, ultra


def cat_entry(no, focus_form=None):
    rows, expl = unit_rows(no), expl_rows(no)
    forms = []
    for i, r in enumerate(rows):
        e = expl[i] if i < len(expl) else {"name": None, "description": [], "reading": None}
        placeholder = i == 2 and len(rows) > 2 and rows[2] == rows[1] and not e["reading"]
        forms.append({
            "form": i + 1, "name": e["name"], "reading": e["reading"],
            "description": e["description"],
            "isPlaceholder": placeholder,
            "placeholderNote": "第3行數值與第2形態完全相同且無讀音，推定三階尚未實裝，前端應隱藏" if placeholder else None,
            "stats": {
                "hpBase": r[0], "knockbacks": r[1], "speed": r[2], "attackBase": r[3],
                "tbaFrames": r[4], "range": r[5], "baseCost": r[6],
                "costDisplayEstimate": round(r[6] * 1.5),
                "respawnFrames": max(60, r[7]*2-264), "respawnSecEstimate": round(max(60, r[7]*2-264) / 30, 2),
                "foreswingFrames": r[13],
                "areaAttack": bool(r[12]) if len(r) > 12 else None,
                "areaAttackConfidence": "推定（col12；說明文寫範囲攻撃者全數 col12=1，但 col12=1 不全寫）",
                "confidence": "推定（欄位對照見 meta.fieldMap；hp/attack 為基礎值非滿級）",
            },
            "traits": [name for c, name in TRAIT_COLS.items() if c < len(r) and r[c] == 1],
            "traitsConfidence": "推定（欄位與說明文對屬關鍵字交叉驗證）",
            "abilities": abilities(r),
            "images": copy_images(no, i),
            "imageNote": None,
        })
        if forms[-1]["images"] is None:
            forms[-1]["imageNote"] = "本包 UnitLocal 無此形態圖（未複製）"
    normal, ultra = talents(no)
    entry = {
        "no": no,
        "rarity": {"label": RARITY.get(buy[no - 1][13]), "confidence": "推定（unitbuy col13 對照基本貓/傳說貓分佈）"},
        "addedVersionRaw": buy[no - 1][57],
        "focusForm": focus_form,
        "forms": forms,
        "talents": normal, "ultraTalents": ultra,
        "sourceRaw": {"note": "僅供核對，前端勿顯示", "unitRows": rows, "unitbuyRow": buy[no - 1]},
    }
    return entry


four_row = [n for n in range(1, 893) if len(unit_rows(n)) >= 4]
data = {
    "meta": {
        "version": "JP 16.1.1",
        "generatedAt": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "source": "battlecats-apk/jp1611/unpacked（DataLocal/unit*.csv、unitbuy.csv、SkillAcquisition.csv、resLocal/Unit_Explanation*_ja.csv、SkillDescriptions.csv、UnitLocal 圖）",
        "notes": [
            "hpBase/attackBase 為 csv 基礎值（Lv1 相當），非滿級顯示值；成長倍率不在本檔推定。",
            "costDisplayEstimate = baseCost×1.5（推定，對照基本貓顯示成本）；respawnSecEstimate = 幀/30（推定）。",
            "攻擊頻率無法由 csv 算出：前搖在 col13，後搖在動畫檔（本包未拆），tbaFrames（col4）為攻擊間隔參數（推定）。",
            "16.0.4 包缺 InstallPack，無法 diff；新貓由 unitbuy 加入版本 160100 確認，三階/本能/超本能為公開推定＋包內存在確認。",
            "編號 no 為圖鑑號；sourceRaw 僅供核對，前端勿顯示內部欄位。",
        ],
        "fieldMap": {
            "unitCsv": {"0": "體力基礎值", "1": "擊退次數 KB", "2": "速度", "3": "攻擊基礎值",
                        "4": "攻擊間隔參數 TBA（幀，推定）", "5": "射程", "6": "基礎成本",
                        "7": "再生產（幀）", "10": "對屬：赤い敵", "12": "範圍攻擊旗標（推定）",
                        "13": "前搖（幀）", "16": "對屬：浮いてる敵", "17": "對屬：黒い敵",
                        "18": "對屬：メタルな敵", "20": "對屬：天使", "21": "對屬：エイリアン",
                        "22": "對屬：ゾンビ", "24": "擊退機率%", "25/26": "停止機率%/幀",
                        "27/28": "緩速機率%/幀", "29": "打たれ強い", "30": "超ダメージ",
                        "31": "クリティカル機率%", "37/38/39": "降攻機率%/幀/%",
                        "44/45": "遠方/全方位範圍 min/max", "78": "對屬：古代種（推定）",
                        "81": "極ダメージ", "84/85": "攻擊無效機率%/幀", "96": "對屬：悪魔（推定）",
                        "97": "超生命体特効", "113/114": "爆波機率%/範圍",
                        "117-122": "妨害効果アップ參數（推定，僅889）"},
            "basis": "基本貓已知數值對照（ネコ HP100/攻擊8/射程140/速度10/KB3/成本50）＋全892隻說明文關鍵字與欄位共現率交叉驗證（如緩速 col27/28 共現100%、降攻 col37-39 共現100%、對屬各欄與說明文對屬一致）。未解讀欄位保留在 sourceRaw。",
            "unitbuy": {"13": "稀有度（推定）", "57": "加入版本（889-892=160100，全表最大）"},
            "skillAcquisition": "ID = 圖鑑號-1；limit=1 欄位推定為超本能；說明文對照 SkillDescriptions.csv textID（確認原文）",
        },
        "counts": {},
    },
    "categories": {
        "new": [cat_entry(n) for n in (889, 890, 891, 892)],
        "form3": [cat_entry(452, focus_form=3)],
        "form4": [],
        "talent": [cat_entry(683)],
        "ultra": [cat_entry(317)],
        "statChanges": {"status": "未知", "items": [],
                        "note": "缺 16.0 資料包（無 InstallPack），unit csv 無法 diff，不推測"},
    },
}
data["meta"]["form4Note"] = (
    f"全圖鑑 {len(four_row)} 隻有 4 行 unit 資料（既有四階：{four_row}）；"
    "本包無證據顯示 16.1 新增四階，公開推定亦無 → 新四階 0 隻（推定，非 diff 確認）")
data["meta"]["counts"] = {k: (len(v) if isinstance(v, list) else len(v["items"]))
                          for k, v in data["categories"].items()}

out = SITE / "cats.json"
out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
print("wrote", out, "counts", data["meta"]["counts"])
for cat in data["categories"].values():
    if isinstance(cat, list):
        for c in cat:
            for f in c["forms"]:
                print(c["no"], f["form"], f["name"], f["stats"]["hpBase"], f["stats"]["attackBase"],
                      "traits", f["traits"], "img", bool(f["images"]), "placeholder", f["isPlaceholder"])
