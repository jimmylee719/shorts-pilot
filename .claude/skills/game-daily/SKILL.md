---
name: game-daily
description: 每天讓 Godot 破壞沙盒遊戲（~/Game/wreck-sandbox）前進一小步：做一個看得到的小功能、測試、出一個新版本、錄實機影片，再登記成 AI Builds a Game 的開發日誌片型、完整做一支過品管。每日排程「【每天】遊戲做一點進度＋開發日誌」用；使用者說「遊戲今天做一點」「出一版遊戲」「做開發日誌」也用。
---

# 每天遊戲進度＋開發日誌

使用者 2026-12-20 決定：遊戲每天自動前進一小步，同時產出 AI Builds a Game 的開發日誌片。品管全過＋評審 ≥70 分就進片庫，不用等使用者看。

## 0. 開工前檢查（任何一項不過就停，回報原因）

1. `cd ~/Game/wreck-sandbox && git status --porcelain` 要是空的。有沒 commit 的改動＝遊戲工作階段或使用者正在改，今天不動。
2. `curl -s http://127.0.0.1:8791/api/status`：`running` 不是空的就等它做完再錄影（16GB 同時跑 AI 生成和遊戲錄影會掉格）。不要重啟任何服務。
3. 讀 `CHANGELOG.md`、`README.md`、`assets/REQUESTS.md`，知道現在做到哪。
4. 今天已經出過一版（CHANGELOG 最上面日期＝今天）就不做。

## 1. 挑今天的功能（一個就好，錄得出來）

優先順序：
1. 觀眾留言點名的（開發日誌結尾都問「Tell me what to blow up next」）：`.venv/bin/shorts-pilot` 的留言紀錄、`docs/爆款趨勢與最佳紀錄.md`、最新的 `~/Desktop/社群經營/趨勢/*-aibuilds.md` 建議。
2. `assets/REQUESTS.md` 還是 ⬜ 的素材（音樂、貼圖、音效）：交 AI 工作室在本機生成，記進 `assets/PROVENANCE.md`。
3. 讓破壞更好看的玩法：新的可破壞物（車、橋、水塔、玻璃大樓）、新工具（推土機、隕石、地震）、新的結構材質。

條件：一天做得完、在 19.5 秒的直式錄影裡看得到、不破壞已有功能。大改架構、上 Steam、付費素材都不在每天的範圍，寫進回報讓使用者決定。

## 2. 做、測

- 照 `godot-*` 技能寫（GDScript、Jolt 物理）；全部程式產生，沒有外部素材檔（AI 工作室生成的除外）；不複製 GPL 程式碼。
- 加或改 `tests/` 的測試，跑：
  `/Applications/Godot.app/Contents/MacOS/Godot --headless --path ~/Game/wreck-sandbox --script res://tests/test_structure.gd`（`test_game.gd` 同樣），全部 PASS。
- 改 `scripts/main.gd` 的循環示範（`_loop_demo_physics`），讓新功能在 short 錄影裡出現；最後 0.6 秒倒帶回第 1 格的設計不能壞。
- 效能：`--bench` 跑一次，fps 不能比上一版掉超過 10%。

## 3. 出版本、錄影

1. 版本號：小功能 +0.0.1（0.2.0 → 0.2.1），一週累積成一個大更新再 +0.1。
2. `CHANGELOG.md` 最上面寫一段（英文，格式照舊）：版本、日期、新增什麼、**Best moment**。
3. 改 `project.godot` 的 `config/version` → commit（訊息寫中文、說明新增什麼）→ `git tag v<版本>`。推到 GitHub（公開 repo jimmylee719/wreck-sandbox）：`git push && git push --tags`。
4. `zsh ~/Game/wreck-sandbox/tools/record_release.sh <版本>`（約 3 分鐘）。
5. 驗收 `media/releases/<版本>/`：`release.json` 的測試全 PASS、循環 PSNR > 40 dB、short 1080×1920 60 fps 19.5 秒；看 `contact_short.png`，新功能要看得到。不過就修，修不好今天就停在這一步並回報。

## 4. 開發日誌片型

在 `resources/scenes.yaml` 加 `devlog_v<版本去點>`，照最新一個 `devlog_v*`（`footage:` 指到這版的 `short.mp4`）的格式：
- `channel: aibuilds`。
- 標籤、旁白只寫這版真的有、`release.json` 量到的事（斷了幾條連結、幾個音效）；不寫沒做的功能、不編數字。
- 旁白每句要塞得進時段（約 2.5 字／秒），結尾一句邀留言點下一個要炸什麼。
- 標題 ≤50 字、照 `prompts/copy-playbook.en.md` 和最新 aibuilds 趨勢報告；說明寫「Real gameplay recorded in Godot. Code and sounds are AI-generated, the voice is AI-generated.」。
- `scene.check_lines` 要過。

然後：
1. 子代理評審（照 `.claude/skills/new-scene` 第 3 步的評審做法）≥70 分，最多改 3 輪。
2. 完整做一支不上傳：`.venv/bin/shorts-pilot make "<topic>" --motion scene --scene devlog_v<版本>`，品管要全過；不過就修，修不好就拿掉 `channel:`。

## 5. 收尾

1. `.venv/bin/python -m pytest -q`、`bash scripts/check-private.sh`。
2. shorts-pilot commit（「遊戲 <版本> 開發日誌：…」）＋push；遊戲 repo commit＋push（含 tag）。遊戲 repo 是公開的：commit 前 `git grep` 確認沒有信箱、頻道 ID、`/Users/` 路徑。
3. `docs/爆款趨勢與最佳紀錄.md`「試過的改法」記一行：日期、版本、功能、片型代號。
4. 回報 3 行：遊戲做了什麼（版本）、開發日誌片型進了片庫沒（評審分數、品管結果）、明天建議做什麼；最後一行寫改了哪些檔案。

## 不要做

- 不上傳影片、不改已上架的影片、不改系統設定。
- 不在遊戲 repo 有別人沒 commit 的改動時動手。
- 頻道 ID、影片 ID、Cloud 專案 ID、信箱不寫進任何 repo。
