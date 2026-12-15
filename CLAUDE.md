# 給 Claude：shorts-pilot 的開發規則

這是 YouTube Shorts＋IG Reels 自動經營系統。先讀 `docs/設計方案.md`（架構的唯一依據）。

## 使用者的規則（全程遵守）

- 繁體中文，先講結論。
- 不要直接代改 OpenClaw 設定或系統設定：給指令讓使用者自己貼，你負責驗證。寫程式、改 repo、commit、push 由你做。
- 金鑰、token、密碼、OAuth 授權由使用者自己輸入，不經過你、不印出來。讀設定檔要遮掉這些欄位。金鑰一律放 macOS 鑰匙圈。
- 使用者的個人資料（信箱、自己的 GitHub Pages 網址、頻道 ID、OAuth 用戶端 ID、Google Cloud 專案 ID）永遠不進 repo。教學一律用「你的GitHub帳號」這類佔位字，請讀者自己申請。提交前的 hook（`scripts/check-private.sh`）會比對 `config/private-patterns.txt` 擋下。
- 刪除或覆蓋既有檔案、任何對外動作（上傳、發文、發訊息、把 repo 改成公開），先問。系統上線後的發佈改由自動品管閘門決定（使用者 2026-12-15 決定要全自動，不做人工審核關卡）；但開發測試期間由 Claude 手動執行的上傳、發文、改影片設定仍要先問。
- 每一步都查實際狀態（ffprobe、讀回檔案、查 API 回傳），不要只看指令有沒有報錯。先在沙盒（測試頻道、測試 IG 帳號）測，再上正式。
- 交給使用者做的步驟一次只給一步：在哪裡貼、貼什麼、應該看到什麼。

## 架構重點

- 流水線每一步的輸入輸出都是 JSON，格式在 `src/shorts_pilot/schemas/`。AI 只填 JSON，程式負責驗證與執行。
- 生成一律呼叫 AI 工作室（`~/ai-studio`，公開版 github.com/jimmylee719/local-aI-generated）的既有腳本，不重寫。用 `AI_OUTPUT` 環境變數把輸出導到每支片的資料夾。
- 16GB 不能同時跑 ComfyUI 和 Ollama 的 9b：本機生成前要暫停 Argus gateway（設定開啟時）、`ollama stop`，並拿 `studio.lock`（見設計方案 14-4）。
- 素材授權白名單在 `resources/registry.yaml`，不在名單內的一律拒用；每支片要寫 `provenance.json`。
- 不用任何非官方 API（例如 instagrapi）。不抓 Dcard、不下載別人的影片。
- 不把 GPL／AGPL／fair-code 的程式碼複製進來（Postiz、n8n、RedditVideoMakerBot 等），本 repo 維持 MIT。
