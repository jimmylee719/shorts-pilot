---
name: new-scene
description: >-
  shorts-pilot 三頻道每天自動補新片型：挑片庫最少的頻道，從每週爆款趨勢與觀眾留言選一個熱門題材，
  在 AI 工作室寫新的 Blender 場景腳本（20 秒循環格式），自己檢查畫面、完整做一支過品管，
  登記進片庫後 commit+push。使用者說「做新片型」「補片庫」「找熱門的來做」，或每天排程觸發時使用。
---

# 每天自動補新片型（shorts-pilot × AI 工作室）

使用者 2026-12-20 決定：三個頻道都要像 Impact Lab 一樣每天自己找熱門題材做，不用每支新片型都等他看。
所以這裡的品管關卡代替人工審核；關卡沒過就不進片庫。上傳由引擎每晚照片庫自動做，這個技能不上傳。

## 1. 決定這次做哪個頻道、做什麼

2026-12-22 使用者：3D 原理和物理模擬的題材無邊無際，要多做、做出變化，目標每個頻道 100 萬訂閱。
所以這個技能每天跑 3 次（排程 08:30、15:30、19:30），每次做一個新場景。

- 片庫天數＝**不同場景數**÷每天支數（同一個場景一晚只排 1 支，見 `engine/channels.py` 的 `plan_tonight`；
  變化版不算新場景）。挑天數最少的頻道；同分時 How It Works 3D 優先（使用者要多一點）。
  每個頻道都有 ≥ 5 天份的不同場景就不做，直接結束。
- Impact Lab **也要寫新場景**，不能只靠變化版：變化版只會換重量、塔高，觀眾看起來都一樣（12-22 使用者抱怨「每天都是鐵球撞積木」）。
  新場景要換**物件、玩法或物理現象**，不是換數字。
- AI Builds a Game 的片來自 Godot 遊戲的新版本，由每天 13:00 的技能 `.claude/skills/game-daily` 做（遊戲前進一步＋錄影＋開發日誌片型），這裡跳過這個頻道、不寫假的開發日誌。
- 題材來源，依序：
  1. 最新趨勢報告 `~/Desktop/社群經營/趨勢/<日期>-<頻道>.md`（現在每天掃）的「現在最紅」「正在起來」「新題目」，
     和控制台「靈感」分頁這個頻道的靈感（`DATA/inspire.json` 的 `channels.<頻道>.ideas`）；
  2. 控制台「數據」的觀眾留言點子（`DATA/comments.json`）；
  3. **題庫 `resources/topic_bank.yaml`**：這個頻道 `status: todo`、`priority` 最小的一個。
  第 1、2 項有更紅、做得出來的題目就做那個，並照格式補進題庫（`source: trend` 或 `source: 留言`）；否則照題庫做。
  做的時候把那一項改 `status: doing`，進片庫後改 `done` 並寫 `scene:`；評審沒過改 `tried`，`note` 寫原因。
  題庫這個頻道剩不到 15 個 `todo` 時，照同樣格式再補 10 個（從趨勢、留言、同類爆紅片學角度，不抄標題）。
- 題庫開頭的共同規定一定要照：商標名（Lightsaber、LEGO、遊戲角色）不進標題、標籤、旁白、畫面；
  槍只講擊發機構、一週最多 1 支；what-if 片（電漿劍、機器人打暴龍）在說明寫 simulation, not a real event，數字只寫模擬設定。
- 只挑能用程式建模、而且機構或物理能照真實算出來的題材；要有可查的出處（維基百科或廠商文件）。
  已經做過的（`resources/scenes.yaml`）不要重複，換角度也算重複。

## 2. 寫場景腳本（AI 工作室 `~/local-ai-generated/tools/3d/scenes/`）

- **先看以前錯在哪**：`python3 -I ~/ai-studio/tools/training/log.py brief blender-scene`。這份紀錄和 AI 工作室共用；列出來的重複落差，寫腳本時就先避開，評審時逐項問有沒有再犯。
- 先讀 `skill/local-media-studio/references/blender.md` 的「Shorts 片型：20 秒循環版」和 `prompt-recipes.md` 的認可配方。
- 範本：原理片用 `world_how_pin_lock_v2.py`、`world_how_4stroke_v2.py`，有齒輪的用 `world_how_differential.py`（`gear_solid()` 直接產生會咬合的傘齒輪）；
  旋轉機械或要「切開再合起來」的用 `world_how_jet_engine.py`（`clipped()` 用著色器活切，不用布林，零件先完整亮相、講到再切開，最不容易看不懂）；物理片用 `world_phys_wrecking_v2.py`，大小差很多倍或連鎖反應（自己寫物理、倒帶循環）用 `world_phys_domino_growth.py`。
  一瞬間的連鎖動作（煞車、扳機、氣囊）用 `world_how_elevator_brake.py`：零件位置全寫成物理時間的函數，慢動作和倒帶循環直接有；講「A 停了、B 還在動」時鏡頭固定在 A 的世界裡，不要跟著 B（「看不懂」最常見的原因）。
  同一根軸「有的轉、有的停」（離合器、煞車、變速箱）或需要整台裸底盤車＋街景的用 `world_how_clutch.py`：切掉四分之一的活切、一個踏板量帶動整串零件。
  「看不懂」是最常重複的落差，寫腳本時先排好這三件：①主角零件先完整亮相一次再切開；②講「誰在轉、誰停」的那段用三分側視，兩邊都要有白漆記號（純側剖面看不出轉動）；③講到的零件前面不能有拉桿、支臂擋住。
  共用的東西（材質、PCHIP 鏡頭、`_smooth` 60 格輸出、動態模糊）照抄，不要另寫一套。
- 格式（使用者認可，不改）：468 格左右（約 19.5 秒）、第 1 格就在動、真實情境開場 → 剖面（切面亮橘）→ 一次講一個因果 →
  最後 2–3 秒最好看的一幕 → 最後一格的鏡位接回第 1 格。
- 記得：`frame_set` 到目前的格不會觸發 handler，渲染前要自己呼叫一次 update（`world_how_4stroke_v2.py` 的寫法）。
- 目標畫面：先用 AI 工作室生一張「引擎內實機截圖」風格的目標圖（`local-media-studio` 的圖片流程），或拿相近的已認可片型當底。

## 3. 自己檢查（代替人工審核的關卡）

1. 渲關鍵格（第 1 格、每段中間、最後一格）拼成一張圖看；最後一格和第 1 格的平均差距要 < 5（灰階 0–255）。
   在 `scenes.json` 寫 `framing`（主體至少占畫面多寬、不能出畫），跑 `python3 -I ~/ai-studio/tools/3d/scenes/framing_check.py <代號>`（約 10–30 秒，同時查過曝）通過再送評審。
2. 開一個子代理當評審：只給目標圖和渲染圖，分項打分（構圖、機構看不看得懂、材質、光、有沒有穿模或出畫），
   列最大的 5 個落差，改最大的落差再評。**分數還在升（比上一輪多 3 分以上）就繼續修，最多 6 輪**；
   連續兩輪沒升、或 6 輪仍低於 70 才放棄（12-21 機械錶 40→50→55 還在升就停，白做了）。70 分的門檻不降。
   放棄後這一次可以再換**一個**題目做（題庫下一個，挑機構比較單純的），紀錄寫原因；兩個都沒過就結束。
   卡住時（分數不升、機構看不懂、品管一直不過）先去查再改：看真實機器的 YouTube 影片頁與說明、維基、期刊或廠商文件怎麼畫剖面、怎麼動
   （只看做法和原理，不下載、不抄畫面），把查到的來源寫進 `sources`（2026-12-22 使用者：要找到解法，不要停）。
   評審子代理第 2 輪起用 SendMessage 接著問同一個，只給新的渲染圖，不要每輪重開（省一半以上 token，標準也一致）。
3. 共面閃爍：`python3 -I ~/ai-studio/tools/3d/scenes/zfight_check.py <代號>`（約半分鐘，要先登記在 `scenes.json`；結束代碼 2＝有閃爍，看標記圖修好再繼續）。
   正式渲染前 `render_scene.py` 也會自動查，有閃爍就不渲（使用者 12-19：飛機跑道閃爍「以後不要發生」）。不要加 `--allow-flicker` 跳過。
4. 在 `resources/scenes.yaml` 加片型（`channel:` 設好；旁白每句要符合 `scene.check_lines` 的字數；數字只能用模擬或出處裡有的；
   標題照 `prompts/copy-playbook.en.md` 和這週趨勢），在 AI 工作室 `scenes.json` 登記同名一段並標 `trial`。
5. 完整做一支不上傳：`.venv/bin/shorts-pilot make "<主題>" --motion scene --scene <代號>`。品管要全部通過（現在 19 項），
   沒過就照「怎麼修」修好重做；修不好就把 scenes.yaml 的 `channel:` 拿掉（不進片庫），在紀錄寫原因。

進了片庫以後，每晚做片時品管沒過，引擎會自動修（`pipeline/repair.py`：Claude 改片型或流程、commit+push、重做、照原排程上傳，每支片型每天最多 4 次，還是不過就由 `channels.guard` 換片庫另一支補，每頻道每天至少上傳 1 支），結果寫在 09:00 日報。這裡進片庫前的驗收一樣要自己修到全過，不要把沒過的片型丟給夜間自動修。


## 4. 收尾

- 最後一定要記一筆（控制台「運作圖」靠這個判斷排程有沒有真的跑）：`.venv/bin/shorts-pilot taskrun shorts-daily-new-scene --note "<一句話：做了什麼或為什麼沒做>"`，沒做成加 `--ok no`。
- **記進共用訓練紀錄**（成功、失敗都要）：`python3 -I ~/ai-studio/tools/training/log.py add '{"kind":"blender-scene","name":"<代號>","by":"shorts-pilot","scores":[每輪分數],"gaps":["落差標籤"],"result":"passed 或 failed","lesson":"一句話，下次怎麼做"}'`（標籤用 `log.py tags` 看）。
  它說「第 3 次了」的落差，這次就要做成自動檢查或改進範本，不要只再寫一條文字。細節教訓照舊寫進 AI 工作室 `blender.md`。
- 兩個 repo 都跑測試（shorts-pilot：`.venv/bin/python -m pytest -q`、`bash scripts/check-private.sh`），commit 訊息
  「新片型 <代號>：…」，結尾加 `Co-Authored-By`（照系統給的那行），兩邊都 push。
- 在 `docs/爆款趨勢與最佳紀錄.md` 的「試過的改法」記一行：哪天、哪個頻道、做了什麼題材、評審分數、品管結果。
- 不重啟服務、不上傳、不改系統設定；不把頻道 ID、影片 ID 寫進 repo。
- 最後用 3 行繁體中文告訴使用者：做了什麼片型、進了哪個頻道的片庫、哪天晚上會被排到。
