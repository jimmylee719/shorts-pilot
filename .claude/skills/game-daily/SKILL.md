---
name: game-daily
description: 每天讓 Godot 破壞沙盒遊戲（~/Game/wreck-sandbox）照 ROADMAP.md 前進一格（先一塊塊蓋好夏威夷風的人造島，含地下水管、電纜、瓦斯管，再把破壞玩法加上去）：做、測、出版本、錄「建構」和「破壞」兩支實機影片，登記成 AI Builds a Game 的兩個片型、各做一支過品管。每日排程「【每天】遊戲做一點進度＋開發日誌」用；使用者說「遊戲今天做一點」「出一版遊戲」「做開發日誌」也用。
---

# 每天遊戲進度＋開發日誌

使用者 2026-12-20 決定：遊戲每天自動前進一小步，同時產出 AI Builds a Game 的開發日誌片。品管全過＋評審 ≥70 分就進片庫，不用等使用者看。
2026-12-21 使用者再決定：遊戲主題是破壞，但**先慢慢把場景（一整個小鎮）建構完成，再把破壞玩法加上去**；建構過程本身也是上傳素材。所以每天一版出兩支片：`build_v*`（今天蓋的部分一塊塊組起來）和 `devlog_v*`（破壞）。頻道每晚 2 支（`resources/channels.yaml` 的 `per_day`），剛好一天補兩支。
2026-12-22 使用者再決定：世界改成**夏威夷風的人造島（有高樓）**，像城市建造遊戲一樣慢慢蓋，連地下水系統、電力、瓦斯管線都蓋，但主題是破壞；吊車鐵球擺動不自然、吊臂插進大樓這類「看起來假」的東西一律當 bug，先修再加新東西。世界設定和規則寫在遊戲 `ROADMAP.md` 開頭；長期方向見 shorts-pilot `docs/百萬訂閱路線圖.md`。

## 0. 開工前檢查（任何一項不過就停，回報原因）

1. `cd ~/Game/wreck-sandbox && git status --porcelain` 要是空的。有沒 commit 的改動＝遊戲工作階段或使用者正在改，今天不動。
2. `curl -s http://127.0.0.1:8791/api/status`：`running` 不是空的就等它做完再錄影（16GB 同時跑 AI 生成和遊戲錄影會掉格）。不要重啟任何服務。
3. 讀 `ROADMAP.md`、`CHANGELOG.md`、`README.md`、`assets/REQUESTS.md`，知道現在做到哪。
4. 今天已經出過一版（CHANGELOG 最上面日期＝今天）就不做遊戲；但那一版在 `scenes.yaml` 還沒有對應的 `devlog_v*`／`build_v*`（有錄到 `build.mp4` 才登記 build），就直接跳到第 4 步補登記。

## 1. 挑今天的項目（一個就好，錄得出來）

預設：`ROADMAP.md` 由上往下第一個 `- [ ]`。A 階段（建構）全部打勾前不做 B 階段（破壞玩法）。
可以插隊的只有：
1. 觀眾留言點名、而且屬於現在這個階段的（開發日誌結尾都問「Tell me what to blow up next」）：留言紀錄、`docs/爆款趨勢與最佳紀錄.md`、最新的 `~/Desktop/社群經營/趨勢/*-aibuilds.md`。插隊就先把它寫進 ROADMAP 再做。
2. 今天的項目需要、`assets/REQUESTS.md` 還是 ⬜ 的素材（音樂、貼圖、音效）：交 AI 工作室在本機生成，記進 `assets/PROVENANCE.md`。

ROADMAP 快做完（剩 ≤3 格沒勾）時，照同樣格式補下一批項目（一天一格、畫面看得到），在回報裡列出來。

條件：一天做得完、在 19.5 秒的直式錄影裡看得到、不破壞已有功能。大改架構、上 Steam、付費素材都不在每天的範圍，寫進回報讓使用者決定。

## 2. 做、測

- 每次開工先看一眼上一版的 `short.mp4`／`build.mp4` 抽格：有穿模、動作不合物理、東西浮空，就把修正排在今天的項目前面（修好也算今天的版本，CHANGELOG 寫清楚修了什麼）。

- 照 `godot-*` 技能寫（GDScript、Jolt 物理）；全部程式產生，沒有外部素材檔（AI 工作室生成的除外）；不複製 GPL 程式碼。
- 加或改 `tests/` 的測試，跑：
  `/Applications/Godot.app/Contents/MacOS/Godot --headless --path ~/Game/wreck-sandbox --script res://tests/test_structure.gd`（`test_game.gd` 同樣），全部 PASS。
- 改 `scripts/main.gd` 的循環示範（`_loop_demo_physics`），讓新東西在 short（破壞）錄影裡出現；`--build-demo`（建構）錄影要拍到今天新蓋的部分一塊塊組起來。兩支的最後一格都要接回第 1 格。A 階段新加的可見物件都要 `Town.tag(node, "A06")`（項目代號），建構錄影才找得到；B 階段那天沒有新的 A 項目，build.mp4 會重播最新一個 A 項目，這天不登記 `build_v*`。
- 效能：`--bench` 跑一次，fps 不能比上一版掉超過 10%。

## 3. 出版本、錄影

1. 版本號：小功能 +0.0.1（0.2.0 → 0.2.1），一週累積成一個大更新再 +0.1。
2. `CHANGELOG.md` 最上面寫一段（英文，格式照舊）：版本、日期、新增什麼、**Best moment**；有 `## Unreleased` 段（別的工作階段先做好、還沒出版的修正）就併進這一段、刪掉 Unreleased 標題；`ROADMAP.md` 那一格改成 `- [x]` 並寫上版本。
3. 改 `project.godot` 的 `config/version` → commit（訊息寫中文、說明新增什麼）→ `git tag v<版本>`。推到 GitHub（公開 repo jimmylee719/wreck-sandbox）：`git push && git push --tags`。
4. `zsh ~/Game/wreck-sandbox/tools/record_release.sh <版本>`（約 3 分鐘）。
5. 驗收 `media/releases/<版本>/`：`release.json` 的測試全 PASS；`short.mp4` 和 `build.mp4` 都是 1080×1920 60 fps 約 19.5 秒、循環 PSNR > 40 dB（`build` 段的數字也要有）；抽幾格看（ffmpeg 截圖），今天的新東西兩支都要看得到。不過就修，修不好今天就停在這一步並回報。

## 4. 兩個片型：建構＋破壞

在 `resources/scenes.yaml` 加兩個，都照最新一個 `devlog_v*` 的格式：
- `build_v<版本去點>`：`footage:` 指到這版的 `build.mp4`。賣點是「AI 一天一天蓋一座島，最後全部炸掉」（系列標題用 "Day N"，N＝ROADMAP 這格是第幾個打勾的 A 項目，數字一定要是真的）：開頭一句說今天蓋什麼、第幾天；地下管線那幾天建構錄影要開 X 光透視，用 `release.json` 的 `build` 段數字（`part`／`title` 今天蓋的項目、`pieces_added` 今天加了幾塊、`town_pieces` 全鎮共幾塊、`loop_psnr_db`）；`part` 不是這版打勾的項目（重播舊的）就不登記；結尾邀留言「下一個要蓋什麼／最後要怎麼炸掉它」。
- `devlog_v<版本去點>`：`footage:` 指到這版的 `short.mp4`（破壞）。

兩個都要：
- `channel: aibuilds`。
- 標籤、旁白只寫這版真的有、`release.json` 量到的事（斷了幾條連結、幾個音效）；不寫沒做的功能、不編數字。
- 旁白每句要塞得進時段（約 2.5 字／秒），結尾一句邀留言點下一個要炸什麼。
- 標題 ≤50 字、照 `prompts/copy-playbook.en.md` 和最新 aibuilds 趨勢報告；說明寫「Real gameplay recorded in Godot. Code and sounds are AI-generated, the voice is AI-generated.」。
- `scene.check_lines` 要過。

然後：
1. 子代理評審（照 `.claude/skills/new-scene` 第 3 步的評審做法）≥70 分，幾輪停也照那裡的規則（還在升就繼續，最多 6 輪）。開始前先看 `python3 -I ~/ai-studio/tools/training/log.py brief game-video`。兩支標題不能太像（同一晚會一起上）。
2. 各完整做一支不上傳：`.venv/bin/shorts-pilot make "<topic>" --motion scene --scene <片型>`，品管要全過；不過就修，修不好就拿掉那支的 `channel:`。

進了片庫以後，每晚做片時品管沒過，引擎會自動修（`pipeline/repair.py`：Claude 改片型或流程、commit+push、重做、照原排程上傳，每支片型每天最多 4 次，還是不過就由 `channels.guard` 換片庫另一支補，每頻道每天至少上傳 1 支），結果寫在 09:00 日報。這裡進片庫前的驗收一樣要自己修到全過，不要把沒過的片型丟給夜間自動修。


## 5. 收尾

0. 最後一定要記一筆（控制台「運作圖」靠這個判斷排程有沒有真的跑）：`.venv/bin/shorts-pilot taskrun shorts-daily-game-devlog --note "<一句話>"`，沒做成加 `--ok no`。
1. `.venv/bin/python -m pytest -q`、`bash scripts/check-private.sh`。
2. shorts-pilot commit（「遊戲 <版本> 開發日誌：…」）＋push；遊戲 repo commit＋push（含 tag）。遊戲 repo 是公開的：commit 前 `git grep` 確認沒有信箱、頻道 ID、`/Users/` 路徑。
3. `docs/爆款趨勢與最佳紀錄.md`「試過的改法」記一行：日期、版本、功能、兩個片型代號。評審分數、落差、教訓用 `log.py add` 記進共用訓練紀錄（`kind` 寫 `game-video`，寫法見 new-scene 第 4 步）；這筆在 `~/local-ai-generated`，要另外 commit＋push。
4. 回報 3 行：遊戲做了什麼（版本、ROADMAP 哪一格）、兩個片型進了片庫沒（評審分數、品管結果）、明天 ROADMAP 下一格是什麼；最後一行寫改了哪些檔案。

## 不要做

- 不上傳影片、不改已上架的影片、不改系統設定。
- 不在遊戲 repo 有別人沒 commit 的改動時動手。
- 頻道 ID、影片 ID、Cloud 專案 ID、信箱不寫進任何 repo。
