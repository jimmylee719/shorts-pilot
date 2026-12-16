# shorts-pilot

在自己的 Mac 上自動經營 YouTube Shorts 的開源系統。給一個主題，系統會在本機完成腳本、生圖、AI 動態畫面、配音、配樂、剪接、字幕，通過自動品管後上傳到 YouTube，再用官方數據每週檢討、調整下一支片。

> **狀態（2026-12-16）：** 做片、品管、上傳、AI 標示、每週檢討、Telegram 窗口（手機交辦、傳回成品）都能用；每天自動做片（排程規則＋主題清單，預設不啟用）、本機控制台（做片、素材庫、排程、打字交辦）都能用；排程週曆、每週自動選題（選題前先自動做週檢討）、Dock 按鈕、控制台的觀看數據與週檢討頁、Telegram `/stats` 都能用。目前只做 YouTube（英文頻道為主），IG 暫停。
>
> - **安裝與設定（從零開始照做）：** [docs/安裝與設定教學.md](docs/安裝與設定教學.md)
> - **用到的工具、模型、授權、裝好沒有：** [docs/工具與技能清單.md](docs/工具與技能清單.md)
> - **架構與決策紀錄：** [docs/設計方案.md](docs/設計方案.md)

---

## 一支片是怎麼做出來的

```
主題
 │
 ├─ 1. 調查     YouTube Data API 找同主題 Shorts，算「贏過自己頻道中位數幾倍」，結果寫進文案守則
 ├─ 2. 腳本     Claude Code 依提示詞＋文案守則寫 JSON（開頭、分段旁白、畫面、動作、標題、說明、搜尋字、來源）
 │              程式用 JSON Schema 驗證，不合格自動重寫
 ├─ 3. 輪替     從 config/niche.yaml 挑最久沒用的「格式」和「畫風」，避免每支片長得一樣
 ├─ 4. 生成     本機 AI 工作室（ComfyUI）：
 │                生圖  Z-Image-Turbo
 │                動態  FastWan2.2 5B 圖生影片（失敗的段落自動改用推鏡平移）
 │                配音  Qwen3-TTS（英文 Ryan、中文 Serena）
 │                配樂  ACE-Step 1.5
 ├─ 5. 剪接     ffmpeg：9:16、1080×1920、燒英文字幕、混音、響度 -14 LUFS
 ├─ 6. 品管     16 項自動檢查，任何一項沒過就不上傳（見下方）
 ├─ 7. 上傳     YouTube 官方 API：私人／排程、封面、繁中可選字幕軌、AI 標示並從回應確認
 └─ 8. 檢討     YouTube Analytics：倍數、3 秒留存、看一半、看到最後，點名「這週最該改的一件事」
```

每一步的輸入輸出都是固定格式的 JSON，AI 只負責填內容，流程由程式控制。

## 自動品管（16 項）

上傳前全部要過，不靠人工審核：

| 類別 | 檢查 |
|---|---|
| 規格 | 1080×1920、H.264／yuv420p、15–60 秒、有 AAC 聲音、檔案小於 50MB、響度 -14 ±1.5 LUFS、結尾沒被切掉 |
| 版權與規範 | 素材授權都在白名單、沒有誇大或禁用詞、事實內容附來源、AI 標示 |
| 內容品質 | AI 動態畫面段數、跟最近 30 支作品不雷同（避免被判定為重複內容）、配音逐段聽寫比對抓唸錯字 |
| 提醒（不擋） | 開頭與標題檢查：第一句長度、有沒有對「你」說、開頭自己先給答案、標題長度、搜尋字有沒有出現在標題和說明、結尾問了幾個問題 |

## 特色

- **本機生成、免費為主。** 影音全部在 Mac 上用 [local-aI-generated](https://github.com/jimmylee719/local-aI-generated)（AI 工作室）做，只用 Apache-2.0／MIT 授權的模型。16GB 記憶體就能跑。
- **全自動，但每一步都查實際結果。** 上傳後讀回 YouTube 的處理狀態；AI 標示從寫入回應確認；每天記帳 API 配額，不夠就不送。
- **留住觀眾的規則寫進程式。** 開頭前 3 秒、換重點要提示、答案不拖到最後、首尾呼應、搜尋字覆蓋等規則，整理自 YouTube 經營技能，寫在 `prompts/` 和品管檢查裡。
- **不重複做白工。** 每段素材記指紋（`beats.lock.json`），只改一段就只重做那一段；舊檔移到 `_舊版/` 不刪除。
- **官方 API。** YouTube Data API v3、YouTube Analytics API v2。不用非官方 API、不爬網頁、不下載別人的影片。
- **版權可稽核。** 每支片寫 `provenance.json`，記下每個素材的模型、授權、提示詞；不在 `resources/registry.yaml` 白名單的素材直接拒用。
- **金鑰不落地。** OAuth 權杖存 macOS 鑰匙圈，不寫進任何檔案；個人資料（頻道 ID、信箱）不進 repo，提交前有 hook 擋。

## 常用指令

```bash
.venv/bin/shorts-pilot doctor                                   # 環境檢查（26 項）
.venv/bin/shorts-pilot research "cat facts"                     # 調查同主題爆紅 Shorts
.venv/bin/shorts-pilot make "Why cats knock things off tables"  # 做一支片（不上傳）
.venv/bin/shorts-pilot make "..." --motion kenburns             # 快速版：圖片推鏡平移，不用 AI 動態
.venv/bin/shorts-pilot youtube upload <作品資料夾>               # 品管全過才上傳（預設私人）
.venv/bin/shorts-pilot review --days 7                          # 每週檢討
.venv/bin/shorts-pilot quota                                    # 今天用了多少 API 配額
.venv/bin/shorts-pilot bot                                      # Telegram 窗口＋做片引擎（先 auth telegram；背景服務用 scripts/install-bot-service.sh）
.venv/bin/shorts-pilot panel --open                             # 本機控制台 http://127.0.0.1:8791（背景服務用 scripts/install-panel-service.sh，Dock 按鈕用 scripts/make-app.sh）
.venv/bin/shorts-pilot topics plan                              # 請 Claude 想 7 個新主題（避開做過的）
.venv/bin/shorts-pilot topics add "Why cats knead blankets"     # 加進主題清單
.venv/bin/shorts-pilot schedule set --time 01:00 --on            # 每天 01:00 自動做一支（預設只做片、不上傳）
```

做好的片放在 `~/Desktop/社群經營/<日期>/<主題>/`：成品 mp4、`文案.md`、`工作檔/`（腳本、品管結果、上傳紀錄）、`素材/`。

## 需求

- Apple 晶片 Mac、16GB 記憶體以上、硬碟空 80GB（AI 工作室約 65GB）
- [local-aI-generated](https://github.com/jimmylee719/local-aI-generated)（AI 工作室，裝在 `~/ai-studio`）
- Homebrew、`uv`、`ffmpeg-full`、whisper.cpp、OpenCC
- Claude Code（寫腳本的「大腦」）
- Google 帳號（YouTube 頻道＋Google Cloud 專案，免費）

完整步驟見 [安裝與設定教學](docs/安裝與設定教學.md)，約 1.5 小時（大多是等模型下載）。

## 資料夾

| 路徑 | 內容 |
|---|---|
| `src/shorts_pilot/pipeline/` | 做片流程：`run.py`（主流程）、`studio.py`（呼叫 AI 工作室）、`assemble.py`（剪接）、`qc.py`（品管）、`variety.py`（輪替、相似度、開頭標題檢查）、`cache.py`（素材指紋） |
| `src/shorts_pilot/engine/` | 共用的工作清單、做片引擎（一次一支）、排程規則與主題清單 |
| `src/shorts_pilot/bot/` | Telegram 窗口 |
| `src/shorts_pilot/panel/` | 本機控制台（`server.py`、`library.py` 素材庫、`index.html` 畫面） |
| `src/shorts_pilot/publish/` | YouTube 上傳、排程、AI 標示 |
| `src/shorts_pilot/analytics/` | 每週檢討、觀看數據（`stats.py`，給控制台與 `/stats`）、API 配額記帳 |
| `src/shorts_pilot/research/` | 爆紅短片調查 |
| `src/shorts_pilot/schemas/` | 腳本的 JSON Schema |
| `prompts/` | 腳本提示詞、文案守則（活文件，依數據更新） |
| `config/niche.yaml` | 頻道定位：主題支柱、格式、畫風、相似度門檻 |
| `resources/registry.yaml` | 素材授權白名單 |
| `docs/` | 教學、工具清單、設計方案 |

## 授權

MIT。用到的第三方程式與模型各有授權，見 [resources/registry.yaml](resources/registry.yaml) 和 [工具與技能清單](docs/工具與技能清單.md)。

---

**English:** shorts-pilot is an open-source, local-first pipeline that researches, scripts, generates (images, AI motion, voice, music), edits, quality-checks and publishes YouTube Shorts from a 16GB Apple Silicon Mac. It uses only commercially usable open models and official APIs, gates every upload behind 16 automatic checks instead of manual review, and reviews its own retention data weekly.
