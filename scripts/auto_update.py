#!/usr/bin/env python3
"""GitHub Actions 端自動偵測新版（不耗 Muse token）。

流程：讀 data.json 的 App Store 版本 → 與 automation-state.json 比對 →
新版出現時：嘗試以一般 HTTP 從公開 APK 站抓包（不繞 bot 檢查，403 就放棄）、
抓到含 InstallPack 的包且有舊包時跑拆包 diff 產 version json、
最後用 GITHUB_TOKEN 開 Issue 通知（GitHub 會推播給 repo owner），同標題不重開。
"""
import json, os, subprocess, sys, urllib.request, urllib.error, zipfile

STATE = "automation-state.json"
SOURCES = {
    "jp": ["https://www.apkmirror.com/apk/ponos/%e3%81%ab%e3%82%83%e3%82%93%e3%81%93%e5%a4%a7%e6%88%a6%e4%ba%89/",
           "https://apkpure.net/%E3%81%AB%E3%82%83%E3%82%93%E3%81%93%E5%A4%A7%E6%88%A6%E4%BA%89/jp.co.ponos.battlecats/download"],
    "tw": ["https://www.apkmirror.com/apk/ponos/%e8%b2%93%e5%92%aa%e5%a4%a7%e6%88%a6%e7%88%ad/"],
}

def short(v):
    p = (v or "").split(".")
    return ".".join(p[:2]) if len(p) >= 2 else v

def try_download(region, ver):
    """一般請求嘗試；被 bot 檢查擋（403）就回報，不繞過。"""
    for url in SOURCES.get(region, []):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read(200000)
            return f"{url} 回 {r.status}（頁面可達，但直連包需人工確認 variant）"
        except Exception as e:
            last = f"{url} 失敗：{e}"
    return last

def notify_issue(title, body):
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not token or not repo:
        print("無 GITHUB_TOKEN，略過 Issue（本地測試）:", title)
        return
    def api(path, data=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}{path}",
            data=json.dumps(data).encode() if data else None,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    existing = api("/issues?state=all&per_page=100")
    if any(i["title"] == title for i in existing):
        print("Issue 已存在，不重開:", title); return
    api("/issues", {"title": title, "body": body})
    print("已開 Issue 通知:", title)

def main():
    data = json.load(open("data.json"))
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"known": {}}
    changed = False
    for region, info in (data.get("versions") or {}).items():
        ver = short(info.get("version"))
        if not ver or state["known"].get(region) == ver:
            continue
        print(f"偵測到新版 {region} {ver}（舊 {state['known'].get(region)}）")
        result = try_download(region, ver)
        code = ver.replace(".", "") + "000"
        notify_issue(f"貓戰 {region.upper()} {ver} 新版已偵測",
            f"官網資料已自動更新，版本頁：https://xing-922.github.io/battlecats-update/{region}/{code}\n\n"
            f"APK 自動抓取嘗試結果：{result}\n\n"
            "拆包內容（新貓/本能/聯組/轉蛋/等排/任務）需抓到 1feat 包後跑 unpack-update workflow，"
            "或叫拉斐爾雲端抓包比對。")
        state["known"][region] = ver
        changed = True
    if changed:
        json.dump(state, open(STATE, "w"), ensure_ascii=False, indent=1)
    print("done, changed =", changed)

if __name__ == "__main__":
    main()
