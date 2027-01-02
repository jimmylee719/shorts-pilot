---
name: trend-review
description: >-
  shorts-pilot 每個頻道（短片、長片、英文故事）和 IG 的每週爆款趨勢檢討：讀引擎掃好的趨勢報告和自己頻道的數據，
  更新文案守則、趨勢與最佳紀錄，跑隱私檢查後 commit+push。使用者說「趨勢檢討」「爆款分析」
  「更新文案守則」「這週什麼在紅」，或每週排程觸發時使用。
---

# 每週爆款趨勢檢討（shorts-pilot）

引擎每天台灣 16:30 自動掃（`research/trends.py`；Claude 建議只有週一那次有；長片頻道 Colossal Versus、Clue English Stories 只在週一掃，找的是同類長片），這個技能負責「判斷」那一段：
看數據、決定哪些變成守則、寫紀錄、commit+push。不重寫掃描程式，不手動上傳或改影片。

## 步驟

1. **讀資料**（只讀）：
   - 趨勢報告：`~/Desktop/社群經營/趨勢/<日期>-<頻道>.md`（這週的）與 `DATA/trends/history.json`（歷次摘要）。
     DATA 路徑用 `.venv/bin/python -c "from shorts_pilot.paths import DATA; print(DATA)"` 查。
   - 自己的成績：`DATA/channel-stats.json`（`best` 是各頻道歷來觀看最高的片、`recent` 的 `is_short`）。
   - 這週掃描沒成功（配額不夠）的頻道：手動跑 `.venv/bin/shorts-pilot trends --only <代號>`，
     先確認 `quota.remaining(代號)` 夠留 2 次上傳（掃描會自己檢查）。
   - **文案與內容分析**：`~/Desktop/社群經營/週檢討/<今天>-文案.md`（引擎週一 17:30 做好；沒有就跑 `.venv/bin/shorts-pilot copylab`）。
     看每個頻道哪種標題寫法有數據、這週在試哪一個、觀眾搜了什麼；「內容」段看停下來看的比例、
     平均看完幾 %、第幾秒走掉最多人和當時的畫面（留存都在這裡，不用另外跑 `review`）。
   - **IG 分析**：`~/Desktop/社群經營/週檢討/<今天>-IG.md`（引擎和文案分析一起做好；沒有就跑 `.venv/bin/shorts-pilot instagram weekly`）。
     先用內建瀏覽器開 `https://www.instagram.com/<帳號>/`（帳號看 `instagram whoami`），只讀追蹤人數，用 `instagram followers <代號> <人數>` 記下來，
     再跑一次 `instagram weekly` 讓報告有增減。不按讚、不追蹤、不留言、不發文；沒登入或讀不到就寫「這週沒讀到」，不要猜。
   - **AI 工作室週報**：`~/Desktop/AI素材/_weekly/` 最新一份（每週一 10:10 做好）：教學做法、CC0 素材、提示詞技巧。
   - **留言題材**：`DATA/audience.json`（引擎每頻道 7 天更新一次、一天一個、避開週一，看各頻道的 `date`；報告 `趨勢/<日期>-<頻道>-留言題材.md`；不要在週一手動補跑，會用完引擎當天的 Claude 額度）。
     逐題判斷：做得成 3D、有可查的出處、沒重複、沒商標角色的，補進題庫（短片 `resources/topic_bank.yaml`、長片 `resources/long_topics.yaml`、英文故事 `resources/story_topics.yaml`，
     `source: 爆紅片留言 <日期>`，`priority` 最多給 2，讚數特別高才給 1）；不合適的跳過。不抄留言原文、不寫別人的頻道。
2. **判斷**（照 `prompts/copy-playbook.en.md` 的證據分級）：
   - 別人的爆款只能標【unverified】；連續 3 週同方向、而且兩個以上頻道都一樣，才可以寫成
     「趨勢觀察（多週一致）」，仍然是 unverified。
   - 自己頻道的數據（公開滿 48 小時、每組至少 6 支）才能升級成 [data]。
   - Claude 建議和守則衝突（全大寫、編數字、誇大）時，守則贏。
3. **寫回唯一正確的地方**：
   - 標題、說明、hashtag、長度的規則 → `prompts/copy-playbook.en.md`（各頻道一節）＋最下面變更紀錄。
   - 每週摘要、最佳紀錄（名人堂）、試過有效／沒效的改法 → `docs/爆款趨勢與最佳紀錄.md`（新的寫最上面）。
   - **內容**：每個頻道寫一行「觀眾在哪種畫面走掉、下週新場景怎麼改」。做法有了結論（報告寫「有數據」）→ 改 `new-scene`（短片）或 `long-compare`（長片）技能那一條，
     標 [data] 和支數；推翻舊規則就刪舊的。樣本不夠只寫觀察。
   - 畫面、節奏、題目方向的建議 → 同一份紀錄的「給 AI 工作室」段；被使用者認可後才寫進 AI 工作室配方。
   - **每個頻道每週都要動手改文案**（使用者 2026-12-24：根據每週分析優化文案，包含標籤）：把片庫裡還沒上傳的片型
     （`resources/scenes.yaml` 只改 youtube 欄）逐支看過，照 `copylab --show` 改標題、說明第一行、標籤；
     長片頻道改的是做好、還沒上傳的成品夾 `工作檔/longform.json` 的標題、說明、標籤，和 `長片製作/<id>/` 裡直式短片的 `spec.json`（改完重跑品管）。
     `copylab --show` 列的「爆款在用的字詞」一支最多用一個，而且片子真的有那個東西才用。沒有數據時只改這週在試的那一項，讓「有」和「沒有」的支數接近。數字、結果要和片子一致。已上架的不動。
     在紀錄寫：改了幾支、改之前和改之後的標題各一例。
   - 標題寫法有了結論（文案分析寫「有數據」）→ 寫進 `copy-playbook.en.md` 那個頻道，標 [data] 和支數；推翻舊規則就刪舊的。
   - **頻道形象**（使用者 2027-01-02：每週分析也要回頭修改頻道形象、引用爆款相關的關鍵字）：跑 `.venv/bin/shorts-pilot brand`，
     看每個頻道的介紹、頻道關鍵字還缺哪些「觀眾搜過、爆款在用」的字詞。缺的字真的符合我們的內容、而且那個頻道「這次可以改」才改：
     寫一份 `{"description", "keywords", "reason"}`（介紹第一行先講看得到什麼，保留原本的連結），`shorts-pilot brand <代號> --set <檔案>`。
     程式會擋：28 天內改過、蹭流量的字、沒有理由、還沒正式開始的頻道。一週最多改一個頻道，才看得出有沒有效；改完 4 週後訂閱和搜尋占比沒變好就 `--undo`。
     頻道名稱、大頭貼、橫幅不自動換：真的拖累點閱才在紀錄寫建議和理由，等使用者決定。
   - **IG 每週都要動手改**（使用者 2027-01-01：每週優化也要包含 IG 的貼文寫法、標記、觸及和追蹤）：
     1. 看 `instagram plan` 接下來要發的和 `週檢討/<日期>-IG.md`。把還沒排的成品逐支改 IG 文案：改那支 `工作檔/publish.json` 的 `instagram`，
        還沒做成片的改 `resources/scenes.yaml` 的 `instagram`。第一行和標籤優先用 `copylab --show` 裡貼題的搜尋字詞和爆款字詞。照 `copy-playbook.en.md`「IG caption」：第一行講清楚是什麼東西、第二行叫人看哪裡、標籤全部貼題。
        只有一句話的要補第二行；數字和結果要和片子一致。已經排進 Buffer 或發出去的不動。
     2. 寫法的結論只看報告：「有數據」才改守則並標 [data] 和支數；固定句（`channels.yaml` 的 about_line／question_line／follow_line）一個月最多換一次，換了要寫日期，不然前後不能比。
     3. 觸及前 3 名和後 3 名排在一起，寫一行：分享、收藏、平均看幾秒差在哪，下週 IG 先發哪一類（`skip` 可以排除某類）。
     4. 追蹤有沒有跟著觸及增加；觸及高但追蹤沒動，先改個人簡介或追蹤那句，不是改影片。
     5. 每週只提一個要使用者用手機做的事（置頂最好的 3 支、改連結、回覆留言），寫在最後的回報裡。
     6. 每滿 12 支有數據的 Reels，看一次時段；要換就改 `channels.yaml` 的 `instagram.slots`，一次只換一個帳號。
   - **長片封面**：把公開滿 7 天的長片，封面想法、封面評審分數、封面點閱率（`週檢討/<日期>-文案.md` 有列，曝光滿 200 次才算）、頭 7 天觀看排在一起寫進紀錄；滿 6 支才下結論，結論寫進 `long-compare` 技能「封面」。
4. **不寫進 repo**：頻道 ID、影片 ID、別人的頻道名稱、信箱、Cloud 專案 ID。別人的標題最多引用 3 個、
   每個都要是說明規律必要的例子。
5. **收尾**：`.venv/bin/python -m pytest -q`、`bash scripts/check-private.sh`，
   commit 訊息寫「每週趨勢檢討 <日期>：…」，結尾加 Co-Authored-By，push。
   最後用 3–5 行繁體中文告訴使用者：這週什麼在紅、改了哪條守則、下週要試什麼。

## 已知事實（2026-12-20 查證）

- **Shorts 怎麼判定：** 2024-10-15 以後上傳、直式或正方形、3 分鐘以內就自動是 Shorts，
  不靠 #shorts（YouTube 說明 answer/15424877）。我們的片 1080×1920、15–60 秒，品管會擋。
  公開後 `chanstats` 會用 `/shorts/<id>` 有沒有被轉去 `/watch` 再確認一次，日報會警告。
- **#shorts 標籤：** 2026-12-20 兩個頻道的前 1/4 方向相反（Slicepedia 73% vs 全部 54%；
  AI Builds a Game 19% vs 38%），沒有一致關係。可以放在說明欄的 hashtag 裡，不當成爆紅手段。

## 收尾：記一筆

最後一定要執行 `.venv/bin/shorts-pilot taskrun shorts-weekly-trend-review --note "<一句話>"`（沒做成加 `--ok no`），控制台「運作圖」靠這個判斷排程有沒有真的跑。

- 每週跑一次 `python3 -I ~/ai-studio/tools/training/log.py brief blender-scene` 、`brief 3d-model`、`brief image`、`brief video`、`brief voice`：使用者在 AI 工作室練出來的新做法也在裡面。看哪些落差一再出現、首輪分數有沒有進步，寫一行進這週的「給 AI 工作室」段。
- **題材方向**：跑 `.venv/bin/shorts-pilot direction`，把賣座的片為什麼好看寫進紀錄（標推測），給新題材學；**不排續作**（使用者 2026-12-30：不要重複題材）。
  路線圖每個短片頻道一定要有一行「- 接下來先做：…」（格式固定，新場景排程用程式讀這一行）：放 1–3 個具體題目，做過的拿掉，每個都要在題庫有一題，而且 `shorts-pilot fresh "主角"` 要是 ✅。
- **題庫不重複**：對照 `shorts-pilot fresh` 的清單看一遍 `todo`，和做過的、或彼此看起來一樣的改 `status: dropped`，`note` 寫和誰重複。
- **公開時段**：引擎會自己換（`analytics/slots.py`），這裡只在紀錄寫這週有沒有換、換完的成績，不要手動改 `channels.yaml` 的 slots。
- 每週也看一次 `docs/百萬訂閱路線圖.md`：照這週的趨勢和我們自己的數據，更新各頻道「接下來要做的」，有數據的改【有數據】，被推翻的直接刪。
- **Colossal Versus（長片）**：看 `DATA/longform.json`（每支評審分數）和 `DATA/channel-stats.json` 的 `aibuilds`。每週寫一行：這週上架幾支（目標 2 支，少了要寫原因）、模型和動作分數有沒有比上一支高、觀看和留言。觀眾留言點名的比較題補進 `resources/long_topics.yaml`（`source: 留言`、`priority: 1`）；題庫剩不到 6 題（3 週份）就補到 12 題。
- **英文故事（`english`）**：看 `DATA/longform.json` 裡 `format: story` 的分數和 `channel-stats.json` 的 `english`。每週寫一行：上架幾支（目標 2 支）、哪一項分數最低、觀看與平均看完幾 %；留存掉得快就縮短片長。直式短片另外看（週檢討的文案報告有「直式短片」段）。`resources/story_topics.yaml` 剩不到 6 題就補，文法線索不能重複、主題輪流、每題查好 GSE 分數。`channels.yaml` 還寫 `hold: true` 就只寫「還沒正式開始」，不要自己拿掉。
- **建模功力**：`log.py brief 3d-model` 看哪種落差一再出現，加上 AI 工作室週報「Blender 本週練習題」的教學做法，挑一項寫成「本週練習題」（做法一句話＋來源網址），放進 `long-compare` 技能第 3 節「還欠的練習」；已經過關的刪掉。
