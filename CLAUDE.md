# 給 Claude：shorts-pilot

這是在 Apple Silicon Mac 上全自動經營 YouTube Shorts 的系統（IG Reels 透過 Buffer 發，測試中）。使用者通常不是工程師，請用繁體中文、白話回覆。

## 使用者說「下載並啟用」「幫我安裝」時

完整步驟在 `docs/INSTALL.md`，照它做。重點：

1. Homebrew（要輸入密碼）、Claude Code 的 `/login`、Google 授權頁按「允許」、Telegram 機器人權杖，只能請使用者自己做；不要代輸密碼或權杖、不要用 sudo、不要改系統設定。
2. 已經在這個 repo 裡就不用再 clone。先跑 `zsh scripts/install.sh --check`，把結果用白話告訴使用者。
3. AI 工作室（`~/ai-studio`）還沒裝：說明要下載約 60GB（軟體 8GB＋模型 51GB），**使用者同意後**才裝。照 https://github.com/jimmylee719/local-aI-generated 的 `docs/INSTALL.md` 第 3 部分做（`git clone` → `zsh setup/install.sh` → `python3 -I setup/download_models.py`），模型下載時間長，用背景執行。
4. `zsh scripts/install.sh`：Homebrew 套件、Python 環境、字型、資料夾，最後環境檢查要 `30/30 項通過`。有 ❌ 照那一行的修法處理後重跑。
5. 問使用者頻道要做什麼主題，幫他改 `config/niche.yaml`（預設是英文貓咪知識頻道）。
6. 做一支不上傳的測試片：`.venv/bin/shorts-pilot make "<主題>" --motion kenburns`（約 15 分鐘，用背景執行），完成後告訴他成品位置。
7. YouTube、Telegram、背景服務、Dock 按鈕、排程：照 `docs/INSTALL.md` 第 4–7 步（多頻道全自動是第 8 步），一次給一步指令讓使用者自己貼，你負責驗證結果。Google Cloud 的畫面怎麼點在 `docs/安裝與設定教學.md` B 部分。

---

# 開發規則

先讀 `docs/設計方案.md`（架構的唯一依據）。

## 使用者的規則（全程遵守）

- 繁體中文，先講結論。
- 不要直接代改 OpenClaw 設定或系統設定：給指令讓使用者自己貼，你負責驗證。寫程式、改 repo、commit、push 由你做。
- 金鑰、token、密碼、OAuth 授權由使用者自己輸入，不經過你、不印出來。讀設定檔要遮掉這些欄位。金鑰一律放 macOS 鑰匙圈。
- 使用者的個人資料（信箱、自己的 GitHub Pages 網址、頻道 ID、OAuth 用戶端 ID、Google Cloud 專案 ID）永遠不進 repo。教學一律用「你的GitHub帳號」這類佔位字，請讀者自己申請。提交前的 hook（`scripts/check-private.sh`）會比對 `config/private-patterns.txt` 擋下。
- 刪除或覆蓋既有檔案、任何對外動作（上傳、發文、發訊息、把 repo 改成公開），先問。系統上線後的發佈改由自動品管閘門決定（使用者 2026-12-15 決定要全自動，不做人工審核關卡）；但開發測試期間由 Claude 手動執行的上傳、發文、改影片設定仍要先問。
- 系統核心是完全自動化（使用者 2026-12-21）：驗收沒過就自動改（`pipeline/repair.py`），改好回到排程上傳，Telegram 日報說清楚改了什麼和上傳結果。新功能都要照這個原則設計：不要停在「等使用者處理」，除非真的需要使用者決定（金鑰、付費、對外的新動作）。
- 每一步都查實際狀態（ffprobe、讀回檔案、查 API 回傳），不要只看指令有沒有報錯。先在沙盒（測試頻道、測試 IG 帳號）測，再上正式。
- 交給使用者做的步驟一次只給一步：在哪裡貼、貼什麼、應該看到什麼。

## 架構重點

- 控制台（`panel/`）：單一 HTML 頁，每頁的標題、說明、導覽、使用說明都來自 `index.html` 的 `PAGES`，加頁先改那裡；首頁、題庫、長片、學到的事的資料在 `panel/overview.py`（只讀，讀不到的部分列進 `errors`，不能讓整頁空白）。每個按鈕要在 `HELP` 有說明（有測試）。改了畫面要更新 `docs/控制台使用手冊.md` 和 `docs/img/` 的截圖，截圖不能有私人資料。頻道暫停和每晚支數（控制台和 Telegram `/channels` 共用）存 `DATA/channel-control.json`，由 `engine/channels.py` 的 `config()` 併入，排片一律用 `active()`。
- 流水線每一步的輸入輸出都是 JSON，格式在 `src/shorts_pilot/schemas/`。AI 只填 JSON，程式負責驗證與執行。
- 使用者說「用 Blender 做動畫／3D」：用 `--motion blender`（控制台、排程、Telegram 都有），照 AI 工作室 `local-media-studio` 的 Blender 配方（SKILL.md §7c-2、references/blender.md）。新 3D 模型先找現成的 CC0，下載前列檔名、大小、授權給使用者核准，再加進 `resources/blender_models.yaml`。AI 工作室持續訓練的模型用 `*_v*.glb` 登記、標 `trained: true`，自動用最新版；每支 Blender 片檢討後，把教訓寫進 `prompts/blender_shots.md` 的 Lessons。
- 不要重複題材（使用者 2026-12-30）：一個場景只上架一次，換參數的變化版也算同一個；每個場景寫 `subject`（畫面主角英文名），做過的主角程式會擋（`pipeline/fresh.py`）。挑題前跑 `shorts-pilot fresh`，看起來像做過的也不做；長片同一把尺加同一種問法算重複。物理片文案只寫模擬量到的事。
- 英文故事頻道（代號 `english`，2027-01-01）：照 `.claude/skills/english-story`，品管在 `pipeline/story.py`；`longform.hold: true` 時程式不准上傳，只有使用者同意才拿掉（2027-01-02 已同意，正式開始）。
- 生成一律呼叫 AI 工作室（`~/ai-studio`，公開版 github.com/jimmylee719/local-aI-generated）的既有腳本，不重寫。用 `AI_OUTPUT` 環境變數把輸出導到每支片的資料夾。
- 16GB 不能同時跑 ComfyUI 和 Ollama 的 9b：本機生成前要暫停 Argus gateway（設定開啟時）、`ollama stop`，並拿 `studio.lock`（見設計方案 14-4）。
- 素材授權白名單在 `resources/registry.yaml`，不在名單內的一律拒用；每支片要寫 `provenance.json`。
- 不用任何非官方 API（例如 instagrapi）。不抓 Dcard、不下載別人的影片。
- 不把 GPL／AGPL／fair-code 的程式碼複製進來（Postiz、n8n、RedditVideoMakerBot 等），本 repo 維持 MIT。
