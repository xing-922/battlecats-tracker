# 自動更新說明

## 已自動（GitHub Actions 每 5 分鐘）
- `scripts/fetch.py` 抓 PONOS 官網新關卡/新敵人/新能力/禮包圖 + App Store 版本號，更新 `data.json` 並自動 commit。
- 新版本出現時（App Store 版本號變新版，如 16.2），fetch.py 自動在 data.json 建該版本區，首頁/區頁入口自動出現，路徑頁 `/jp/162000`（404 loader + 路徑路由）直達，版本頁先有官方區（新關卡/新敵人/新能力/禮包圖）。拆包內容（新貓/本能/聯組/轉蛋/等排/任務）不會自動，仍半自動。

## 半自動（拆包，workflow_dispatch）
APK 拆包無法全自動：APKMirror 有 bot 檢查、不能保證 Actions 下載得到包，也不能繞過。
可行流程（手動觸發）：
1. 在 Actions 跑 `unpack-update` workflow，輸入新包與舊包的直接下載 URL（自己上傳到可直連的位置）。
2. workflow 下載 .apkm、用 `scripts/` 拆包工具解包、兩版 diff、產出 `version-{reg}-{ver}.json` 並 commit。
3. 網站版本頁自動讀該 JSON，照 16.1 格式顯示（貓/聯組/敵人/轉蛋/關卡/等排/任務）。

workflow 檔案內容見 `.github/workflows/unpack.yml`（需星河在 GitHub 網頁手動建立，connector 無法推 workflow 檔）。

## 未來更新固定流程
1. 抓新版 JP 包（1feat/InstallPack variant）+ 上一版完整包。
2. `~/workspace/battlecats-apk/tool/run.sh 新包.apkm 舊包.apkm` 產 diff。
3. 依 diff 產 `version-jp-{ver}.json`（貓數值 50/60 等、圖補齊、敵人 stats+最高倍率+關卡倍率、等排只寫條件獎勵、任務填實際數字與獎勵名稱）。
4. 推上 GitHub，給 `?v=` 連結，手機截圖逐區驗證。

## 新版偵測＋通知（scripts/auto_update.py，Actions 端、不耗 Muse token）
- update workflow 每 5 分鐘跑 fetch.py 後接著跑 auto_update.py：比對 App Store 版本與 automation-state.json。
- 新版出現：嘗試一般 HTTP 抓 APK 站（APKMirror/APKPure 對程式請求回 403 bot 檢查，不能繞，實測 2026-12-22），
  並用 GITHUB_TOKEN 開 Issue 通知 owner（同標題不重開），內含版本頁路徑與抓取結果。
- 官網內容與版本頁入口全自動；拆包內容仍需抓到 1feat 包後跑 unpack-update 或叫拉斐爾雲端抓。
- workflow 需加：permissions issues: write；步驟 `python3 scripts/auto_update.py`（env GITHUB_TOKEN）；
  commit 步驟 git add data.json automation-state.json。workflow 檔 connector 推不了，需星河在 GitHub 網頁改一次。
