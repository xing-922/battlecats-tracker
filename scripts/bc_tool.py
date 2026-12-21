#!/usr/bin/env python3
"""Battle Cats 拆包工具: .apkm/.apk -> 解包 -> 解析 -> 兩版 diff 更新分類 JSON.

用法見 README.md。數據只來自包內檔案;推定欄位一律標 inferred。
"""
import argparse, hashlib, json, os, re, sys, zipfile
from pathlib import Path

KEYS = {'jp': ('d754868de89d717fa9e7b06da45ae9e3', '40b2131a9f388ad4e5002a98118f6128'),
        'tw': ('313d9858a7fb939def1d7d859629087d', '0e3743eb53bf5944d1ae7e10c2e54bdf'),
        'en': ('d754868de89d717fa9e7b06da45ae9e3', '40b2131a9f388ad4e5002a98118f6128'),
        'kr': ('d754868de89d717fa9e7b06da45ae9e3', '40b2131a9f388ad4e5002a98118f6128')}
PACKS = ['DataLocal', 'UnitLocal', 'MapLocal', 'resLocal', 'NumberLocal',
         'ImageLocal', 'ImageDataLocal', 'DownloadLocal', 'HtmlLocal']
RARITY = {0: '基本', 1: 'EX', 2: '稀有', 3: '激稀有', 4: '超激稀有', 5: '傳說稀有'}
# unitbuy 欄位(對照已知貓驗證):12=稀有度 13=形態數-1? 53=加入版本 54=等級上限?
UB_RARITY, UB_FORMS, UB_ADDED, UB_MAXLV = 13, 12, 57, 58

# ---------- 解包 ----------
def extract_apkm(path, work):
    """回傳 assets 目錄; .apkm 解 base+split_InstallPack, .apk 直接解。"""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    apks = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if any(n.endswith('.apk') for n in names):  # apkm bundle
            for n in names:
                if n.endswith('.apk') and ('base' in n or 'InstallPack' in n):
                    out = work / Path(n).name
                    out.write_bytes(z.read(n)); apks.append(out)
                if n == 'info.json':
                    (work / 'info.json').write_bytes(z.read(n))
        else:
            apks = [Path(path)]
    assets = work / 'assets'; assets.mkdir(exist_ok=True)
    for apk in apks:
        with zipfile.ZipFile(apk) as z:
            for n in z.namelist():
                if n.startswith('assets/') and (n.endswith('.pack') or n.endswith('.list')):
                    (assets / Path(n).name).write_bytes(z.read(n))
    return assets

def unpack_packs(assets, cc, out):
    from Cryptodome.Cipher import AES
    assets, out = Path(assets), Path(out)
    k, iv = KEYS[cc]; result = {}
    for pack in PACKS:
        lst, data_f = assets / f'{pack}.list', assets / f'{pack}.pack'
        if not lst.exists():
            result[pack] = {'missing': True}; continue
        lk = hashlib.md5(b'pack').digest()[:8].hex().encode()
        dec = AES.new(lk, AES.MODE_ECB).decrypt(lst.read_bytes())
        lines = dec.decode('utf-8', 'ignore').strip().splitlines()
        n = int(lines[0]); data = data_f.read_bytes()
        dest = out / pack; dest.mkdir(parents=True, exist_ok=True); names = []
        for line in lines[1:n + 1]:
            p = line.split(',')
            if len(p) < 3: continue
            name, start, size = p[0], int(p[1]), int(p[2]); names.append(name)
            chunk = data[start:start + size]
            if 'imagedatalocal' not in pack.lower() and chunk and len(chunk) % 16 == 0:
                chunk = AES.new(bytes.fromhex(k), AES.MODE_CBC, bytes.fromhex(iv)).decrypt(chunk)
                pad = chunk[-1]
                if 0 < pad <= 16: chunk = chunk[:-pad]
            (dest / name).write_bytes(chunk)
        result[pack] = {'files': len(names)}
    return result

# ---------- 解析 ----------
def rows(p):
    if not Path(p).exists(): return []
    txt = Path(p).read_bytes().decode('utf-8', 'ignore')
    return [[c.strip() for c in l.split(',')] for l in txt.splitlines() if l.strip()]

def num(v, d=0):
    try: return int(float(v))
    except Exception: return d

def unit_names(unpacked):
    """resLocal/Unit_Explanation{no}_ja.csv 第一行=名稱(各形態)。"""
    names = {}
    res = Path(unpacked) / 'resLocal'
    if res.exists():
        for f in res.glob('Unit_Explanation*_ja.csv'):
            m = re.search(r'(\d+)', f.stem)
            if not m: continue
            lines = f.read_bytes().decode('utf-8', 'ignore').splitlines()
            names[int(m.group(1))] = [l.split(',')[0].strip() for l in lines if l.strip()]
    return names

def lv50(base, growth_pct):
    """50等滿寶物: 成長曲線近似 Lv50 = base*(1+growth) 再乘寶物1.5(inferred)。
    growth_pct 取 unitbuy 成長欄;無資料用稀有度預設並標 inferred。"""
    return round(base * (1 + growth_pct / 100) * 1.5)

def parse_units(unpacked):
    dl = Path(unpacked) / 'DataLocal'; names = unit_names(unpacked)
    buy = rows(dl / 'unitbuy.csv'); units = {}
    for i, b in enumerate(buy):
        no = i + 1; f = dl / f'unit{no:03d}.csv'
        if not f.exists(): continue
        forms = []
        for r in rows(f):
            if len(r) < 14: continue
            forms.append({'hpBase': num(r[0]), 'kb': num(r[1]), 'speed': num(r[2]),
                          'atkBase': num(r[3]), 'range': num(r[5]), 'costBase': num(r[6]),
                          'respawnFrames': num(r[7]), 'foreSwingFrames': num(r[13]),
                          'raw': r})
        if not forms: continue
        growth = num(b[45]) if len(b) > 45 else 0  # 成長%欄(inferred)
        for fm in forms:
            fm['hpLv50Treasure'] = lv50(fm['hpBase'], growth)
            fm['atkLv50Treasure'] = lv50(fm['atkBase'], growth)
            fm['lv50Inferred'] = True
        units[no] = {'no': no, 'names': names.get(no, []),
                     'rarity': RARITY.get(num(b[UB_RARITY]), str(num(b[UB_RARITY]))) if len(b) > UB_RARITY else '?',
                     'formCount': len(forms), 'forms': forms,
                     'addedVersion': b[UB_ADDED] if len(b) > UB_ADDED else '',
                     'buyRaw': b}
    return units

def parse_table(unpacked, fname):
    return rows(Path(unpacked) / 'DataLocal' / fname)

def snapshot(unpacked):
    """整包快照:各表列雜湊,供 diff。"""
    dl = Path(unpacked) / 'DataLocal'; snap = {}
    for f in sorted(dl.glob('*.csv')) + sorted(dl.glob('*.tsv')) + sorted(dl.glob('*.json')):
        snap[f.name] = hashlib.md5(f.read_bytes()).hexdigest()
    return snap

def icon_inventory(unpacked):
    inv = {}
    for pack in ['UnitLocal', 'NumberLocal', 'ImageLocal', 'MapLocal']:
        d = Path(unpacked) / pack
        inv[pack] = sorted(p.name for p in d.glob('*.png')) if d.exists() else []
    return inv


# 分類表（參考星河「貓戰重要資訊列表／不重要資訊列表」試算表，只參考分類不抓數據）
STAGE_CATEGORIES = {
 'N':'傳奇關卡','S':'特別關卡','C':'合作關卡','CH':'主篇章','E':'EX關卡',
 'T':'常駐道場','V':'貓咪塔','R':'排行道場','M':'挑戰關卡','NA':'真傳奇關卡',
 'B':'喵力達關卡','D':'傳奇尋寶','A':'強襲關卡','H':'發掘關卡','CA':'合作強襲',
 'Q':'超獸關卡','L':'地底迷宮','ND':'傳奇0（零傳奇）','SR':'競技場',
 'G':'貓咪道檢定','PR':'點數關卡'}
MISSION_CATEGORIES = {'weekly':'每週任務','special':'特別任務','main':'主要任務','monthly':'月間任務'}
# 姊妹表分類：本能/超本列表、本能類組、日版更新日期、重要關卡開放版本、
# 傳奇關卡倍率、三四階預測、特殊本能珠、活動貓加值變更
EXTRA_CATEGORIES = ['本能列表','超本能列表','本能類組','日版更新日期','重要關卡開放版本',
 '傳奇關卡倍率','三四階預測','特殊本能珠','活動貓加值變更']
def stage_category(code):
    """關卡代號（如 ND038）→ (代號, 中文名)，長代號優先。"""
    code=str(code).upper()
    for k in sorted(STAGE_CATEGORIES, key=len, reverse=True):
        if code.startswith(k): return k, STAGE_CATEGORIES[k]
    return code, '未分類'
def mission_category(name='', mission_id=None):
    """任務分類：月間 ID 17001 段、名稱含活動字樣歸特別，其餘主要。"""
    try:
        if mission_id is not None and 17001 <= int(mission_id) <= 17999: return 'monthly', MISSION_CATEGORIES['monthly']
    except Exception: pass
    if any(w in str(name) for w in ['周年','バレンタイン','イベント','招待','記念']): return 'special', MISSION_CATEGORIES['special']
    return 'main', MISSION_CATEGORIES['main']

# ---------- diff ----------
def diff(old_dir, new_dir):
    old_u, new_u = parse_units(old_dir), parse_units(new_dir)
    out = {'newCats': [], 'newForm3': [], 'newForm4': [], 'statChanges': [],
           'newCombos': [], 'newEnemies': [], 'gatya': [], 'stages': {},
           'rankRewards': [], 'missions': [], 'changedTables': []}
    for no, u in new_u.items():
        brief = {'no': no, 'names': u['names'], 'rarity': u.get('rarity',''), 'forms': u['forms']}
        if no not in old_u: out['newCats'].append(brief)
        else:
            o = old_u[no]
            if u['formCount'] > o['formCount']:
                (out['newForm4'] if u['formCount'] >= 4 else out['newForm3']).append(brief)
            elif [f['raw'] for f in u['forms']] != [f['raw'] for f in o['forms']]:
                out['statChanges'].append({'no': no, 'names': u['names'],
                    'old': [{k: f[k] for k in ('hpBase', 'atkBase')} for f in o['forms']],
                    'new': [{k: f[k] for k in ('hpBase', 'atkBase')} for f in u['forms']]})
    def new_rows(fname):
        o = {tuple(r) for r in parse_table(old_dir, fname)}
        return [r for r in parse_table(new_dir, fname) if tuple(r) not in o]
    out['newCombos'] = new_rows('NyancomboData.csv')
    out['rankRewards'] = new_rows('rankGift.csv')
    out['missions'] = new_rows('Mission_Data.csv')
    out['missionsByCategory'] = {}
    for r in out['missions']:
        k,l = mission_category('', r[0] if r else None)
        out['missionsByCategory'].setdefault(f'{k} {l}', []).append(r)
    # 敵人: enemy_dictionary_list 新增列
    out['newEnemies'] = new_rows('enemy_dictionary_list.csv')
    # 轉蛋: GatyaDataSetR* 池內容依稀有度分組(池=列,貓號)
    for ds in ['GatyaDataSetR1.csv', 'GatyaDataSetR2.csv', 'GatyaDataSetR3.csv',
               'GatyaDataSetN1.csv', 'GatyaDataSetE1.csv']:
        for r in new_rows(ds):
            pool = {}
            for v in r:
                no = num(v, -1)
                if no > 0 and no in new_u:
                    pool.setdefault(new_u[no]['rarity'], []).append(
                        {'no': no, 'names': new_u[no]['names']})
            if pool: out['gatya'].append({'dataset': ds, 'poolByRarity': pool})
    # 關卡: MapData_* 新增列,依檔名分類
    dl_new, dl_old = Path(new_dir) / 'DataLocal', Path(old_dir) / 'DataLocal'
    for f in sorted(dl_new.glob('MapData_*.csv')):
        o = {tuple(r) for r in rows(dl_old / f.name)}
        added = [r for r in rows(f) if tuple(r) not in o]
        if added: out['stages'][f.name] = added
    so, sn = snapshot(old_dir), snapshot(new_dir)
    out['changedTables'] = sorted(k for k in sn if so.get(k) != sn[k])
    return out

def report_md(d, title):
    L = [f'# {title}', '']
    def sec(name, items, fmt=lambda x: f'- {x}'):
        L.append(f'## {name} ({len(items)})'); L.extend([fmt(x) for x in items] or ['- 無']); L.append('')
    cat = lambda u: f"- #{u['no']} {' → '.join(u['names']) or '(無名)'} [{u.get('rarity','')}]"
    sec('新貓', d['newCats'], cat); sec('新三階', d['newForm3'], cat)
    sec('新四階', d['newForm4'], cat); sec('數值變更', d['statChanges'], cat)
    sec('新聯組', d['newCombos']); sec('新敵人', d['newEnemies'])
    sec('新轉蛋池', d['gatya'], lambda g: f"- {g['dataset']}: " +
        ', '.join(f"{k}{len(v)}" for k, v in g['poolByRarity'].items()))
    sec('關卡分類', list(d['stages'].items()), lambda kv: f'- {kv[0]}: {len(kv[1])} 列')
    sec('新等排獎勵', d['rankRewards'])
    sec('新任務分類', list(d.get('missionsByCategory',{}).items()), lambda kv: f'- {kv[0]}: {len(kv[1])} 筆')
    sec('新任務', d['missions'])
    sec('變更的表', d['changedTables'])
    return '\n'.join(L)

def resolve_index(label):
    """用 INDEX.json 快取解析 jp1611 等標籤，避免重掃目錄。"""
    import json as _j
    idxp = Path(__file__).resolve().parent.parent / 'INDEX.json'
    if idxp.exists() and not Path(label).exists():
        idx = _j.loads(idxp.read_text())
        for u in idx.get('unpacked', []):
            if label in (u['dir'], u['version'], u.get('alias','')):
                d = idxp.parent / u['dir']
                return str(d / 'unpacked') if (d / 'unpacked').exists() else str(d)
    return label

# ---------- CLI ----------
def main():
    ap = argparse.ArgumentParser(description='Battle Cats 拆包工具')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('unpack', help='解包 .apkm/.apk')
    p.add_argument('pkg'); p.add_argument('-o', '--out', required=True)
    p.add_argument('--cc', default='jp', choices=list(KEYS))
    p = sub.add_parser('diff', help='兩版已解包目錄 diff')
    p.add_argument('old'); p.add_argument('new'); p.add_argument('-o', '--out', default='diff.json')
    p = sub.add_parser('update', help='一鍵:新包(+舊包) -> 解包+diff JSON/MD')
    p.add_argument('new_pkg'); p.add_argument('--old-pkg'); p.add_argument('--old-unpacked')
    p.add_argument('-o', '--out', default='out'); p.add_argument('--cc', default='jp', choices=list(KEYS))
    p = sub.add_parser('icons', help='圖示清單')
    p.add_argument('unpacked'); p.add_argument('-o', '--out', default='icons.json')
    a = ap.parse_args()

    if a.cmd == 'unpack':
        assets = extract_apkm(a.pkg, Path(a.out) / '_work')
        print(json.dumps(unpack_packs(assets, a.cc, a.out), ensure_ascii=False, indent=1))
    elif a.cmd == 'diff':
        d = diff(resolve_index(a.old), resolve_index(a.new))
        Path(a.out).write_text(json.dumps(d, ensure_ascii=False, indent=1))
        Path(a.out).with_suffix('.md').write_text(report_md(d, '版本 diff'))
        print(report_md(d, '版本 diff'))
    elif a.cmd == 'icons':
        inv = icon_inventory(resolve_index(a.unpacked))
        Path(a.out).write_text(json.dumps(inv, ensure_ascii=False, indent=1))
        print({k: len(v) for k, v in inv.items()})
    elif a.cmd == 'update':
        out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
        assets = extract_apkm(a.new_pkg, out / '_work_new')
        info = unpack_packs(assets, a.cc, out / 'unpacked_new')
        print('解包:', {k: v.get('files', 'missing') for k, v in info.items()})
        if not (out / 'unpacked_new/DataLocal/unitbuy.csv').exists():
            print('警告:缺 DataLocal(InstallPack 未帶?),無法解析貓表', file=sys.stderr)
        old_dir = resolve_index(a.old_unpacked) if a.old_unpacked else None
        if a.old_pkg:
            oa = extract_apkm(a.old_pkg, out / '_work_old')
            unpack_packs(oa, a.cc, out / 'unpacked_old'); old_dir = str(out / 'unpacked_old')
        units = parse_units(out / 'unpacked_new')
        (out / 'units.json').write_text(json.dumps(
            {str(k): {x: v[x] for x in ('no', 'names', 'rarity', 'formCount', 'addedVersion', 'forms')}
             for k, v in units.items()}, ensure_ascii=False, indent=1))
        (out / 'icons.json').write_text(json.dumps(icon_inventory(out / 'unpacked_new'),
                                                   ensure_ascii=False, indent=1))
        print(f'貓 {len(units)} 隻 -> units.json / icons.json')
        if old_dir:
            d = diff(old_dir, out / 'unpacked_new')
            (out / 'diff.json').write_text(json.dumps(d, ensure_ascii=False, indent=1))
            (out / 'report.md').write_text(report_md(d, '更新分類'))
            print(report_md(d, '更新分類'))

if __name__ == '__main__':
    main()
