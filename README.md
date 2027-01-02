<div align="center">

# 🎞️ shorts-pilot

### 一台 Mac，全自動經營多個 YouTube 頻道（Shorts＋長片）和 Instagram

自己找題材 → 寫 3D 場景 → 每晚做片 → **最多 19 項自動品管，沒過就自動修** → 排程上傳 → 看數據再改進

![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-16GB-black?logo=apple)
![Local](https://img.shields.io/badge/%E7%B4%A0%E6%9D%90%E7%94%9F%E6%88%90-100%25%20%E6%9C%AC%E6%A9%9F-2ea44f)
![YouTube](https://img.shields.io/badge/YouTube-%E5%AE%98%E6%96%B9%20API-red?logo=youtube)
![Models](https://img.shields.io/badge/%E6%A8%A1%E5%9E%8B-Apache--2.0%20%2F%20MIT-blue)
![License](https://img.shields.io/badge/%E7%A8%8B%E5%BC%8F%E7%A2%BC-MIT-green)
![Claude Code](https://img.shields.io/badge/%E5%A4%A7%E8%85%A6-Claude%20Code-d97757)

**[English](README.en.md)** ・ **[安裝教學](docs/INSTALL.md)** ・ **[控制台使用手冊](docs/控制台使用手冊.md)** ・ **[詳細設定教學](docs/安裝與設定教學.md)** ・ **[工具與授權](docs/工具與技能清單.md)** ・ **[經營手冊](docs/三頻道經營手冊.md)** ・ **[整體流程](docs/整體流程與邏輯.md)**

![控制台首頁](docs/img/panel-home.png)

</div>

> Local-first autopilot that runs several YouTube Shorts channels from one 16GB Apple Silicon Mac: it picks topics, writes Blender scenes, renders and voices them overnight, runs up to 19 quality checks, repairs failures, schedules uploads through the official API and learns from the results.

## 現在實際在跑的

作者用這套系統經營英文頻道，每晚自動做片、自動上傳：

| 頻道 | 內容 | 畫面怎麼來 | 每晚最多 |
|---|---|---|---|
| **Wrecktonic** | 物理模擬：破壞球撞塔、骨牌放大鏈、氣球吊木屋；每週 1～2 集「AI 學會一件事」（小機器人真的從零練起）（沒有旁白，只有配樂和音效） | Blender 物理模擬，文案只寫量到的結果 | 2 支 |
| **Slicepedia** | 機械剖開（鎖、引擎、差速器），加上看不見的系統（AI 模型、網路、免疫系統），不限領域 | Blender 程式建模，照公開資料的真實機構，固定男聲旁白 | 2 支 |
| **Colossal Versus** | 史詩 3D 比較長片：真實、公版故事、虛擬用同一把尺量（繞地球一圈要多久） | Blender 程式建模，16:9、1080p60 | 長片每週 2 支，隔天各配 1 支直式預告 |
| **Clue English Stories** | 英文懸疑故事：破案線索就是一個文法重點，程度 B1（約 PTE 43–58），大人小孩一起看 | 本機生圖＋程式對嘴，角色會說話、眨眼，附學習小卡和繁中字幕 | 長片每週 2 支（5 分鐘內），隔天各配 1 支 Shorts |

**Instagram**：已公開的 Shorts 透過 Buffer 自動發成 Reels，每個頻道一個帳號、時段各自分開。英文故事另外每集發一組文法小卡（多圖貼文）。

**一天的流程**（台灣時間）：

| 時間 | 自動做什麼 | 由誰做 |
|---|---|---|
| 00:00 | 每個頻道從片庫挑片 → 做片 → 品管 → 上傳成私人並排好公開時間 | 背景引擎 |
| 沒過時 | 先重配唸錯的那句；還是不行就請 Claude 找原因、改好、重做 | 背景引擎＋Claude Code |
| 01:00 | 英文故事接著做一段：劇本、查證文法程度、分鏡、配音、對嘴、評審 | Claude 排程 |
| 每 30 分鐘 | 補傳失敗的、檢查每個頻道今天有沒有上傳、第一則留言與關鍵字回覆 | 背景引擎 |
| 08:00、16:00、19:00 | 看路線圖、趨勢、留言、題庫，挑一個**沒做過的主角**寫新 3D 場景，評審分數不低於這個頻道以前最高分、品管全過才進片庫 | Claude 排程 |
| 09:00 | Telegram 日報：昨晚每支片的結果、數據、片庫存量 | 背景引擎 |
| 04:00、13:00、21:00 | 3D 比較長片接著做一段（每週固定 2 支）；評審的模型和動作要高過以前最高分、其他項不能退步，品管全過才上架；接著做一支隔天公開的直式預告 | Claude 排程 |
| 週三、六、日 07:10 | 長片公開後，把它設成直式預告的「相關影片」，觀眾點一下就能看完整版 | Claude 排程＋內建瀏覽器 |
| 16:30 | 掃各頻道同類的爆紅 Shorts（長片頻道每週一掃同類長片） | 背景引擎 |
| 週一 17:30 | 文案與內容分析：用 YouTube 真實數據看標題、畫面、節奏、聲音哪種有效、第幾秒走掉最多人，每週各只試一項；找觀眾真的搜過的字詞補標籤 | 背景引擎 |
| 每週一次 | 清做片暫存：只清已公開、能重做的，成品和模型不動；硬碟快滿會提醒 | 背景引擎 |
| 週一 18:00 | 看趨勢和 YouTube、IG 的數據，更新文案守則，改還沒上架的標題、說明、標籤；頻道介紹和關鍵字缺了觀眾在搜的字就補（28 天最多一次、可還原） | Claude 排程 |

- **每天至少上傳 1 支**：某個頻道今天還沒上傳成功，就自動換片庫裡的另一支補上。
- **時間全部錯開**：製作排程一棒接一棒，時間到就存進度交棒，吃記憶體的程式一次只跑一個；每個頻道、每個 IG 帳號各用一個公開時段，有測試擋著不讓它重疊。
- **公開時段會自己換**：某個時段明顯比較差（每個時段滿 6 支才比）就自動換一個，並發 Telegram。
- **存糧**：每晚做完，片庫至少留 2 支給後面幾天；不夠就少上。片庫空了那天就會沒有片，系統會通知你，不拿不合格的湊數。
- 頻道、支數、時段、存糧都在 [`resources/channels.yaml`](resources/channels.yaml)；想暫停一個頻道或改每晚 1／2 支，在控制台「頻道」或 Telegram `/channels` 按一下就好。

只想偶爾做一支片也可以：給一個主題，它會寫腳本、生圖、配音、配樂、上字幕，做好放在桌面，不上傳。

## 為什麼選這套

- **影片全部在你的 Mac 上做**：3D 渲染、生圖、動態畫面、配音、配樂都在本機（透過 [AI 工作室](https://github.com/jimmylee719/local-aI-generated)），不用付費的雲端生成服務，16GB 記憶體就能跑。寫腳本、寫場景和自動修用 Claude Code（要 Pro 或 Max 方案，需要連網）。
- **自己補題材**：看爆紅趨勢、觀眾留言和題庫，自己寫新的 3D 場景；同一個場景只上架一次、同一個主角不做第二次，程式會擋。
- **全自動，但不亂發**：上傳前跑最多 19 項自動品管（規格、響度、授權、AI 標示、卡頓、黑畫面、跟舊片太像、配音唸錯字…），任何一項沒過就不上傳。
- **沒過會自己修**：每支片型每天最多自動修 4 次，還不過隔天換做法接著修，不准放寬品管標準；日報會寫清楚改了什麼。當掉、卡住、斷線、被重開打斷，也會自己接著做或補傳。
- **每一步都查實際結果**：上傳後讀回 YouTube 的實際狀態；AI 標示從 YouTube 的回應確認；每天記帳 API 配額，不夠就不送。
- **會從數據學**：每天掃同類爆紅 Shorts，每週用自己的觀看、留存數據更新文案和做片方式；和 AI 工作室共用同一份訓練紀錄：你在工作室練出來的做法，下一支片就會用到。
- **手機、電腦都能操作**：Telegram 打一句話就能交辦做片、收成品；Mac 上有本機控制台，打開就看到今天 24 小時的節目表和每個頻道的進度，像滑 Shorts 一樣看素材庫，「運作圖」看每一步是不是真的有在跑。
- **可以商用、可以稽核**：只用 Apache-2.0／MIT 模型；每支片寫 `provenance.json` 記下每個素材的模型、授權、提示詞。
- **金鑰不落地**：所有授權存 macOS 鑰匙圈，不寫進任何檔案；控制台只開在本機，別人連不進來。

## 能做什麼

| | 功能 | 怎麼用 |
|---|---|---|
| 🌙 | 多頻道每晚自動做片、上傳，片庫不夠自動補題材 | `resources/channels.yaml` 設定，控制台「運作圖」看進度 |
| 🧊 | Blender 程式場景：物理模擬、機械剖面、逐層搭建，60 格輸出 | `shorts-pilot scenes` 看有哪些、`make x --motion scene --scene <代號>` |
| 🎞️ | 每支長片配一支直式預告 Shorts：同一個 3D 場景直式重算、數字等旁白唸到才揭曉、結尾並排結果，12 項品管全過自動上傳 | `shorts-pilot longform teaser <資料夾>` |
| 📖 | 英文故事長片＋直式 Shorts：3D 動畫電影風、角色對嘴、學習小卡、繁中字幕軌；文法程度對照 GSE／PTE 分數、附查證來源，逐句聽寫驗收，過了才上傳 | 技能 `english-story`、`shorts-pilot longform qc <資料夾>` |
| 🎬 | 一句主題做成一支 9:16 短片（英文配音＋燒字幕，另附繁中可選字幕軌） | `shorts-pilot make "主題"`、Telegram `/make`、控制台「做片」 |
| 🧪 | 自動品管（一般片 18 項、場景片 19 項），沒全過不上傳，並自動修 | 每支片自動跑 |
| 📤 | 上傳 YouTube：私人或排程公開、封面、繁中字幕軌、AI 標示 | `shorts-pilot youtube upload`，或排程自動上傳 |
| ⏰ | 單一頻道的簡單排程：每天幾點做幾支＋主題清單，Claude 可以幫忙想主題 | Telegram 打字設定、控制台「排程」 |
| 📱 | Telegram 窗口：手機交辦、查進度、收成品與文案 | `/make`、`/status`、`/stats`、直接打字 |
| 🖥️ | 本機控制台 13 頁：今天的節目表、題庫、長片進度、素材庫、頻道暫停開關、兩週週曆、數據、學到的事、紀錄 | 點 Dock 上的 Shorts Pilot |
| 📊 | 觀看數據與每週檢討：倍數、3 秒留存、看一半、看到最後 | 控制台「數據」、Telegram `/stats`、`/review` |
| 🔍 | 調查同主題爆紅 Shorts、每天掃各頻道的爆款趨勢、每週從爆紅片的留言找題材 | `shorts-pilot research "關鍵字"`、`shorts-pilot trends`、`shorts-pilot audience` |
| 🪪 | 頻道形象：介紹和頻道關鍵字還缺哪些觀眾在搜的字，可以改、可以還原 | `shorts-pilot brand` |

---

> 🛠 **安裝：看 [完整安裝教學](docs/INSTALL.md)**（哪些步驟要你自己做、哪些交給 AI、全部手動的指令）。
> 📘 **每個畫面怎麼點**（Google Cloud、同意畫面、Telegram 機器人）：看 [詳細設定教學](docs/安裝與設定教學.md)。

## 快速開始

需要：Apple Silicon Mac（16GB 以上）、約 80GB 硬碟、[Homebrew](https://brew.sh)（要你自己裝，需輸入密碼）、[Claude Code](https://claude.com/claude-code)（Pro 或 Max，要你自己登入）。

### 交給 Claude 安裝

在 Claude Code 裡說：

> 請把 https://github.com/jimmylee719/shorts-pilot 下載到 ~/AI_Project/shorts-pilot 並完整啟用，照 docs/INSTALL.md 做，下載大檔前先問我

### 手動安裝（不用 Claude 也可以）

```bash
git clone https://github.com/jimmylee719/shorts-pilot.git ~/AI_Project/shorts-pilot
cd ~/AI_Project/shorts-pilot
zsh scripts/install.sh --check       # 檢查這台 Mac 缺什麼
zsh scripts/install.sh --studio      # 安裝 AI 工作室（約 60GB，會先問你）＋ shorts-pilot，最後跑環境檢查
.venv/bin/shorts-pilot make "Why cats knock things off tables" --motion kenburns   # 第一支測試片（不上傳，約 15 分鐘）
.venv/bin/shorts-pilot panel --open  # 開控制台 http://127.0.0.1:8791
```

裝好之後，照 [安裝教學](docs/INSTALL.md) 往下做，需要哪個做哪個：

| 步驟 | 做完可以 | 大約多久 |
|---|---|---|
| 第 1–3 步 | 在自己的 Mac 做出短片 | 軟體 15–30 分鐘＋下載模型 |
| 第 4 步 接 YouTube | 品管全過就自動上傳 | 30 分鐘 |
| 第 5 步 接 Telegram | 手機交辦、收成品和日報 | 5 分鐘 |
| 第 6 步 控制台 | 開機自動跑、Dock 一鍵打開 | 2 分鐘 |
| 第 7 步 每天自動做片 | 單一頻道照主題清單每天做一支 | 5 分鐘 |
| 第 8 步 多頻道全自動 | 每晚自動排片、自己補新場景、每週檢討 | 每個頻道約 30 分鐘 |

---

## 一支片是怎麼做出來的

**每晚自動做的場景片**

```
題材（趨勢／留言／題庫）→ Claude 寫 Blender 場景 → 評審不低於最高分 → 品管全過 → 片庫
                                                                                      │ 每晚 00:00
        ┌─────────────────────────────────────────────────────────────────────────────┘
        └→ 渲染（有快取就直接用）→ 配音、配樂、音效 → 合成、字幕 → 品管 19 項 ─┬→ 全過 → 上傳、排程公開 → 留言互動、數據
                                                                  └→ 沒過 → 自動修 → 重做
```

**給一個主題做的片**

```
主題
 │
 ├─ 1. 調查     YouTube Data API 找同主題 Shorts，算「贏過自己頻道中位數幾倍」，結果寫進文案守則
 ├─ 2. 腳本     Claude Code 依提示詞＋文案守則寫 JSON（開頭、分段旁白、畫面、動作、標題、說明、搜尋字、來源）
 │              程式用 JSON Schema 驗證，不合格自動重寫
 ├─ 3. 輪替     從 config/niche.yaml 挑最久沒用的「格式」和「畫風」，避免每支片長得一樣
 ├─ 4. 生成     本機 AI 工作室（ComfyUI）：
 │                生圖  Z-Image-Turbo
 │                動態  FastWan2.2 5B 圖生影片 704×1280（貓咪完美版提示詞＋color_lock 鎖色；
 │                      失敗的段落自動改用推鏡平移）
 │                或 Blender 3D 動畫（--motion blender）：核准過的 3D 貓模型做動作、鏡頭繞著拍，
 │                      AI 工作室 blender_shot.py 直式渲染；模型清單 resources/blender_models.yaml
 │                配音  VoxCPM2（英文，固定男聲，忽高忽低的句子自動重錄）、Qwen3-TTS（中文 Serena）
 │                配樂  ACE-Step 1.5
 ├─ 5. 剪接     ffmpeg：9:16、1080×1920、燒英文字幕、混音、響度 -14 LUFS
 ├─ 6. 品管     18 項自動檢查，任何一項沒過就不上傳（見下方）
 ├─ 7. 上傳     YouTube 官方 API：私人／排程、封面、繁中可選字幕軌、AI 標示並從回應確認
 └─ 8. 檢討     YouTube Analytics：倍數、3 秒留存、看一半、看到最後，點名「這週最該改的一件事」
```

每一步的輸入輸出都是固定格式的 JSON，AI 只負責填內容，流程由程式控制。

## 自動品管（一般片 18 項、場景片 19 項）

| 類別 | 檢查 |
|---|---|
| 規格 | 1080×1920、H.264／yuv420p、15–60 秒、有 AAC 聲音、檔案小於 50MB、響度 -14 ±1.5 LUFS、結尾沒被切掉、字幕每句不超過 30 字元 |
| 版權與規範 | 素材授權都在白名單、沒有誇大或禁用詞、事實內容附來源、AI 標示 |
| 內容品質 | 畫面不卡、沒有黑畫面、場景片要原生 60 格（只有場景片查）、AI 動態畫面段數、跟最近 30 支作品不雷同（避免被判定為重複內容）、配音逐段聽寫比對抓唸錯字 |
| 提醒（不擋） | 開頭與標題檢查：第一句長度、有沒有對「你」說、開頭自己先給答案、標題長度、搜尋字有沒有出現在標題和說明、結尾問了幾個問題 |

## 三種操作方式

### 🖥️ 本機控制台

點 Dock 上的 **Shorts Pilot**（或打開 `http://127.0.0.1:8791`），只有這台 Mac 打得開：

左邊選單照做片順序分組，每組一個顏色：

| 組 | 分頁 | 做什麼 |
|---|---|---|
| | **首頁** | 正在做的片做到哪一步、要注意的事、今天 24 小時的節目表、三個頻道的進度、跟 AI 說 |
| 找題材 | **靈感** | 各頻道同類的爆紅 Shorts（依倍數排）、Claude 想的題目，一鍵做片 |
| | **題庫** | 做好等上架的場景、還沒做的題目、觀眾在留言裡問的 |
| 製作 | **做片** | 自己加做一支：Blender 程式場景、圖片推鏡、3D 動畫、AI 圖生影片；可以試聽旁白的聲音 |
| | **長片** | 3D 比較長片做到八個階段的哪一個、每支的評審分數 |
| | **素材庫** | 像滑 Shorts 一樣看片，評分、重做某一段、每一項品管結果 |
| 上架 | **頻道** | 訂閱、觀看、營利進度；暫停頻道、改每晚 1 或 2 支 |
| | **排程** | 接下來兩週哪支片幾點公開、哪些時段還沒有片 |
| 學習 | **數據** | 每支片的觀看和倍數、觀眾留言分類、每週檢討 |
| | **學到的事** | 做片規則、數據實驗、評審分數變化、自動修過的問題 |
| 查看 | **運作圖、紀錄、系統** | 每個環節真的有沒有在跑、工作經過、公開發文總開關、健康檢查 |

| 題庫 | 長片 |
|---|---|
| ![題庫](docs/img/panel-bank.png) | ![長片](docs/img/panel-long.png) |
| **素材庫** | **頻道** |
| ![素材庫](docs/img/panel-library.png) | ![頻道](docs/img/panel-channels.png) |

每一頁怎麼用、每個開關會影響什麼：看 [控制台使用手冊](docs/控制台使用手冊.md)。

「跟 AI 說」的打字框：例如「做一支 Blender 的電梯怎麼運作」，Claude 只能從固定動作裡選，按確認才做；問問題（例如「為什麼昨晚的片都長一樣」）它會看三個頻道的片庫和最近幾晚的做片紀錄照實回答。

### 📱 Telegram

| 傳 | 做什麼 |
|---|---|
| `/make 主題`、`/fast 主題` | 做一支片（AI 動態約 1.5–2 小時；推鏡約 15 分鐘） |
| `/status`、`/cancel` | 進度、停掉正在做的 |
| `/topic 主題`、`/topics`、`/plan` | 加主題、看清單、請 Claude 想 7 個 |
| `/channels` | 每個頻道下次做哪支；按按鈕暫停、恢復，或改每晚最多 1／2 支。也可以打字「先暫停 Slicepedia」，按確認才改 |
| `/schedule`、`/schedule on`、`/schedule off` | 看、啟用、暫停主題清單的排程；也可以打字「每天凌晨 1 點做一支推鏡的」 |
| 打字「用 Blender 做一支貓為什麼愛睡覺的片」 | 自動選 Blender 3D 動畫模式，按確認才做 |
| `/stats`、`/review` | 觀看數前 5 名、這週的檢討 |
| `/quota`、`/doctor` | 今天的 API 配額、環境檢查 |

### ⌨️ 命令列

```bash
.venv/bin/shorts-pilot doctor                                   # 環境檢查
.venv/bin/shorts-pilot research "hydraulic press vs"           # 調查同主題爆紅 Shorts
.venv/bin/shorts-pilot make "Why cats knock things off tables"  # 做一支片（不上傳）
.venv/bin/shorts-pilot make "..." --motion kenburns             # 快速版：圖片推鏡平移
.venv/bin/shorts-pilot make "..." --motion blender              # Blender 3D 動畫（核准過的 3D 模型）
.venv/bin/shorts-pilot scenes                                    # 列出 Blender 程式場景範本
.venv/bin/shorts-pilot make x --motion scene --scene turntable_exploded   # 用範本做整支片（主題跟著範本）
.venv/bin/shorts-pilot youtube upload <作品資料夾>               # 品管全過才上傳（預設私人）
.venv/bin/shorts-pilot review --days 7                          # 每週檢討
.venv/bin/shorts-pilot quota                                    # 今天用了多少 API 配額
.venv/bin/shorts-pilot topics plan                              # 請 Claude 想 7 個新主題
.venv/bin/shorts-pilot schedule set --time 01:00 --on           # 每天 01:00 自動做一支（預設不上傳）
.venv/bin/shorts-pilot panel --open                             # 控制台
.venv/bin/shorts-pilot bot                                      # Telegram 窗口（前景）
```

做好的片放在 `~/Desktop/社群經營/<日期>/<主題>/`：成品 `final_9x16.mp4`、封面、`文案.md`（標題、說明、tag 一頁看完）、`工作檔/`（腳本、品管、上傳紀錄）、`素材/`。

---

## 改成你自己的頻道

**多頻道每晚自動做**：在 [`resources/channels.yaml`](resources/channels.yaml) 設每個頻道的定位、每晚支數、公開時段；場景片在 [`resources/scenes.yaml`](resources/scenes.yaml)，題目在 [`resources/topic_bank.yaml`](resources/topic_bank.yaml)。每天寫新場景、做長片、週檢討的步驟寫成 Claude 技能，放在 [`.claude/skills/`](.claude/skills)，用 Claude App 的排程任務執行。怎麼設定看 [安裝教學第 8 步](docs/INSTALL.md#8-多頻道全自動選用)。

**給一個主題做一支**：預設是英文貓咪知識頻道。改 [`config/niche.yaml`](config/niche.yaml) 就好，不用改程式：頻道定位、觀眾、主題分類、敘事格式、畫風、開頭禁用句、相似度門檻。做中文片加 `--lang zh`，或在 `config/settings.yaml` 設 `content: {lang: zh}`。

## 規則與安全

- 程式碼採 [MIT 授權](LICENSE)；模型與第三方軟體各依其授權，見 [工具與技能清單](docs/工具與技能清單.md) 和 [`resources/registry.yaml`](resources/registry.yaml)。
- 只用官方 API（YouTube Data API v3、YouTube Analytics API v2、Telegram Bot API）；不用非官方 API、不爬網頁、不下載別人的影片。
- 不在 `resources/registry.yaml` 白名單的素材一律拒用；每支片寫 `provenance.json`。
- 控制台、Telegram 窗口、AI 工作室、ComfyUI 都只聽 `127.0.0.1`；會改東西的請求要帶控制台每次啟動產生的通行碼，跨網站請求一律拒絕。
- 寫腳本、選題、讀 Telegram 訊息時，Claude 的工具與外掛全部關掉，只能回 JSON，就算主題裡藏了指令也動不了你的電腦。
- 自動修和 Claude 排程任務例外：它們要改程式，所以能讀寫檔案、跑測試、commit 和 push。自動修只開列在 `pipeline/repair.py` 的工具，不能上傳影片。
- 16GB 同時只跑一個生成；和 AI 工作室共用生成鎖，輪流用。
- 先用測試頻道測，確定沒問題才換正式頻道。

## 已知限制

- YouTube 的「相關影片」沒有 API，只能選已公開的影片：由 Claude 排程用內建瀏覽器設，瀏覽器要保持登入 YouTube。Shorts 說明和留言裡的網址點不了，所以寫片名加 @帳號。
- 以 YouTube 為主；Instagram Reels 透過 [Buffer](https://buffer.com) 的官方 API 發（免費版就夠，不用 Facebook；最多 3 個帳號，第 4 個起要付費；各有自己的時段，每週自動分析寫法）。自動排程預設關著，在 `resources/channels.yaml` 打開。
- AI 動態畫面一段約 4 秒，畫面裡的字會變亂碼，所以字幕都是後製燒上去。
- AI 動態畫面一段要 10–14 分鐘（704×1280）；趕時間可在 `config/settings.yaml` 加 `content: {clip_size: "544x960"}`，快一倍但細節較少。
- 全像、透明這類「畫上去的特效」影片模型撐不住，幾秒內會被擦掉；暗部很多的畫面鎖色後可能稍微偏灰。
- 補新場景、做長片、設相關影片、週檢討是 Claude App 的排程任務：App 要開著、Mac 不能睡眠或關機，也會用掉 Claude 方案的用量。沒跑的話片庫會慢慢用完。
- 數據正常不代表片好看：品管擋得住規格與明顯錯誤，好不好看仍要人判斷。
- 每個 Google Cloud 專案每天約 4 支上傳（YouTube API 配額 10,000 單位）；作者的三個頻道各用一個專案。

### 哪些問題它自己會處理，哪些要你來

| 狀況 | 怎麼處理 |
|---|---|
| 品管沒過、做片當掉或做太久 | 請 Claude 找原因、改好、重做，每支片型一天最多 4 次；當天改用片庫別支補上 |
| YouTube 配額不夠、斷線 | 每 30 分鐘自動補傳 |
| 控制台或機器人當掉 | macOS 背景服務自動重開，做到一半的片接著做 |
| 兩個吃記憶體的程式同時要跑 | 全機排隊，一次只跑一個 |
| 做片暫存越積越多（一支長片約 4GB） | 每週自動移到垃圾桶：短片放 7 天、長片公開滿 2 天才清；成品、模型、文案不動 |
| 引擎當天的 Claude 額度（預設 20 萬 token）用完 | 選題、留言整理等隔天再做；每晚的場景片用寫好的文案，不受影響 |
| **硬碟空間** | **垃圾桶要你清空**，空間才會真的空出來 |
| **停電或重開機** | **要你登入 Mac，並確認 Claude App 開著**；開了 FileVault 就不能自動登入 |
| **Claude、YouTube 登入失效** | **要你重新登入或授權**（內建瀏覽器的 YouTube 登出時，相關影片會設不了，Telegram 會說） |

## 目錄

| 路徑 | 內容 |
|---|---|
| `scripts/install.sh` | 一鍵安裝與檢查 |
| `scripts/install-bot-service.sh`、`install-panel-service.sh`、`make-app.sh` | Telegram、控制台背景服務；Dock 按鈕 |
| `src/shorts_pilot/pipeline/` | 做片流程：`run.py`（主流程）、`studio.py`（呼叫 AI 工作室）、`assemble.py`（剪接）、`qc.py`（品管）、`scene.py`（Blender 場景片）、`fresh.py`（不重複題材）、`repair.py`（自動修）、`variety.py`（輪替、相似度、開頭標題檢查）、`cache.py`（素材指紋）、`gate.py`（生成鎖） |
| `src/shorts_pilot/engine/` | 共用的工作清單、做片引擎（一次一支）、多頻道排片與保底（`channels.py`）、排程規則、主題清單、自動選題 |
| `src/shorts_pilot/bot/` | Telegram 窗口 |
| `src/shorts_pilot/panel/` | 本機控制台 |
| `src/shorts_pilot/publish/` | YouTube 上傳、排程、AI 標示 |
| `src/shorts_pilot/analytics/` | 每週檢討、觀看數據、日報、留言互動、API 配額記帳 |
| `src/shorts_pilot/research/` | 爆紅短片調查、每日趨勢、靈感 |
| `src/shorts_pilot/schemas/` | 腳本、選題、Telegram 指令的 JSON Schema |
| `prompts/` | 腳本提示詞、文案守則 |
| `config/niche.yaml` | 給主題做片時的頻道定位 |
| `resources/channels.yaml`、`scenes.yaml`、`topic_bank.yaml` | 多頻道設定、場景片、題庫 |
| `.claude/skills/` | 每天補新場景、做長片、週檢討的 Claude 技能 |
| `resources/registry.yaml` | 素材授權白名單 |
| `docs/` | 安裝教學、控制台使用手冊、詳細設定教學、經營手冊、整體流程、工具清單、設計方案、隱私權政策網頁範本 |

安裝後才會出現、不進 git 的：`.venv/`、`config/settings.yaml`（頻道綁定）、`~/Library/Application Support/shorts-pilot/`（工作紀錄、排程、數據）、`~/Desktop/社群經營/`（成品）。
