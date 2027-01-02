# 完整安裝教學

這份教學分成三部分，挑一種做就好：

1. **只有你能做的步驟**：要輸入密碼、登入帳號、按「允許」授權。AI 不能也不該代做。
2. **交給 AI 安裝**：貼一段話給 Claude Code，它照 repo 裡的 `CLAUDE.md` 做完，下載大檔前會先問你。
3. **不用 AI，全部手動**：每一行指令都列出來，照著貼就能裝好、啟用。

裝好之後，做片全部在你的 Mac 上完成，不用付費的雲端生成服務。

> 想先看每一步在做什麼、每個畫面長怎樣？看 [安裝與設定教學（詳細版）](安裝與設定教學.md)。本頁是精簡的指令版，兩份步驟一樣。

---

## 0. 需要什麼

| 項目 | 需求 |
|---|---|
| 電腦 | Apple Silicon Mac（M1 以後），**16GB 記憶體以上** |
| 硬碟 | 至少 **80GB** 可用（AI 工作室的軟體和模型約 65GB，其餘放成品） |
| 系統 | macOS 14 以後 |
| 網路 | 安裝時下載約 60GB（大多是模型）；做片時要連網給 Claude 寫腳本、上傳 YouTube |
| 帳號 | Claude Pro 或 Max（寫腳本的大腦）；Google 帳號（YouTube 頻道與 Google Cloud，免費）；GitHub 帳號（放隱私權政策網頁，免費）；Telegram（選用，在手機交辦做片） |
| 時間 | 軟體 15–30 分鐘；模型下載看網速（100Mbps 約 1–1.5 小時）；YouTube 設定約 30 分鐘 |

除了 Claude 方案，不需要其他付費服務。

shorts-pilot 會用到另一個開源專案 **[AI 工作室（local-aI-generated）](https://github.com/jimmylee719/local-aI-generated)** 在本機生圖、做動態畫面、配音、配樂。下面的步驟會一起裝好它，裝在 `~/ai-studio`。

---

## 1. 只有你能做的步驟（約 10 分鐘，一次就好）

打開「終端機」（應用程式 → 工具程式 → 終端機），依序做：

### 1-1. 安裝 Homebrew（需要輸入你的 Mac 密碼）

到 <https://brew.sh> 複製首頁那一行安裝指令，貼到終端機執行。輸入密碼時畫面不會顯示字，這是正常的。系統跳出「安裝命令列開發者工具」的視窗的話，按「安裝」。

裝完後，照終端機最後的「Next steps」把 brew 加進 PATH（通常是兩行 `echo ... >> ~/.zprofile` 和 `eval ...`），然後確認：

```bash
brew --version
```

**應該看到：** `Homebrew 4.x.x` 之類的版本號。

### 1-2. 安裝 Claude Code 並登入

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

裝好後輸入 `claude`，在它的畫面裡輸入 `/login`，用瀏覽器登入你的 Claude 帳號（Pro 或 Max）。登入完輸入 `/exit` 離開。

**應該看到：** 輸入 `claude --version` 印出版本號。做片時系統會在背景呼叫它，不用開著視窗。

### 1-3. 之後還有幾件要你自己按的

這些在第 4 步以後才會用到，到時候照著做：

- Google 登入頁按「允許」，授權系統上傳到你的頻道（4-3）
- 跟 Telegram 的 @BotFather 拿機器人權杖（5-1）
- 第一次跑背景服務時，macOS 問「python 想要使用鑰匙圈」，按「永遠允許」

> 密碼、權杖、授權都只存在你的 Mac 鑰匙圈，不寫進任何檔案，也**不要貼進任何 AI 對話**。

---

## 2. 交給 AI 安裝（推薦）

1. 在 Finder 建一個空資料夾（例如「shorts」），用 Claude Code 打開它。
2. 貼上這段話：

```text
請把 https://github.com/jimmylee719/shorts-pilot 下載到 ~/AI_Project/shorts-pilot 並完整啟用：
照 repo 裡的 CLAUDE.md 和 docs/INSTALL.md，先跑 zsh scripts/install.sh --check 告訴我這台 Mac 缺什麼，
AI 工作室還沒裝的話，把要下載的大小列給我確認後再裝，
裝好後跑環境檢查、做一支不上傳的測試片，告訴我結果和成品位置。
YouTube 和 Telegram 的授權一次給我一步，我自己貼。
```

3. Claude 會依序做這些事，每一步都會回報：

| 步驟 | 內容 | 你要做的事 |
|---|---|---|
| 檢查 | `zsh scripts/install.sh --check`：晶片、記憶體、硬碟、缺什麼 | 缺 Homebrew 或 Claude 登入時回到第 1 步 |
| AI 工作室 | 下載程式、裝軟體環境、列出模型（約 51GB） | **確認後回答「同意」** |
| shorts-pilot | `zsh scripts/install.sh`：Homebrew 套件、Python 環境、字型、資料夾、環境檢查 | 等就好 |
| 測試片 | 做一支推鏡版的測試片（約 15 分鐘，不會上傳） | 看看成品 |
| YouTube、Telegram、控制台 | 一次給你一步指令 | 自己貼、自己在 Google 頁面按「允許」 |

---

## 3. 全部手動安裝（不用 AI）

每一段都是一行指令，貼到終端機按 Enter，等它跑完再貼下一段。

### 3-1. 下載 shorts-pilot

```bash
git clone https://github.com/jimmylee719/shorts-pilot.git ~/AI_Project/shorts-pilot
```

### 3-2. 檢查這台 Mac

```bash
cd ~/AI_Project/shorts-pilot && zsh scripts/install.sh --check
```

**應該看到：** 每一項是 ✓ 或 !（! 是還沒裝、等一下會裝）。有 ✗ 的話照它後面寫的做。

### 3-3. 安裝 AI 工作室（生圖、配音、配樂的引擎）

```bash
cd ~/AI_Project/shorts-pilot && zsh scripts/install.sh --studio
```

它會下載 AI 工作室到 `~/ai-studio`、裝軟體環境（約 8GB），列出模型清單後**問你要不要下載**（約 51GB，回答 `y`）。下載可以中斷，重跑同一行會接著下載，下載完會逐檔驗證。

> 想自己一步一步裝：照 [AI 工作室的安裝教學](https://github.com/jimmylee719/local-aI-generated/blob/main/docs/INSTALL.md) 第 3 部分做，裝在 `~/ai-studio`。

### 3-4. 安裝 shorts-pilot

3-3 已經一起裝好了。之後要重裝或更新，跑：

```bash
cd ~/AI_Project/shorts-pilot && zsh scripts/install.sh
```

它會裝 Homebrew 套件（uv、ffmpeg、ffmpeg-full、OpenCC、whisper-cpp、gh）、Python 環境、字幕字型 Noto Sans TC、成品資料夾 `~/Desktop/社群經營`，最後跑環境檢查。

**應該看到：** 環境檢查最後一行是 `30/30 項通過`。YouTube、Telegram、控制台那幾行標「選用」，還沒設定是正常的。

### 3-5. 改成你自己的頻道定位

預設是一個英文貓咪知識頻道。打開 `config/niche.yaml`，改：

- `niche`：頻道在講什麼
- `audience`：給誰看
- `pillars`：主題分類
- `formats`：敘事格式
- `styles`：畫風

改完存檔就好，不用重裝。

```bash
open -e ~/AI_Project/shorts-pilot/config/niche.yaml
```

### 3-6. 做第一支測試片（不會上傳）

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot make "Why cats knock things off tables" --motion kenburns
```

約 15 分鐘（`--motion kenburns` 是圖片推鏡，比較快；拿掉就是 AI 動態畫面，約 1.5–2 小時；`--motion blender` 是用 Blender 把 3D 貓模型做成動畫，需要先裝 Blender）。

**應該看到：** 最後印出「品管 18/18 通過」，`~/Desktop/社群經營/今天日期/<主題>/final_9x16.mp4` 就是成品。

### 3-7. 開控制台

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot panel --open
```

**應該看到：** 瀏覽器打開 `http://127.0.0.1:8791`，素材庫裡有剛做好的片。在終端機按 Ctrl-C 關掉。要讓它開機自動跑、放到 Dock，見第 6 步。

每一頁怎麼用，看 [控制台使用手冊](控制台使用手冊.md)。

到這裡，做片已經可以用了。下面是上傳 YouTube、手機交辦、每天自動做片。

---

## 4. 接上 YouTube（約 30 分鐘，一次就好）

這段大多在 Google 的網頁上點選，沒辦法只靠指令完成。每個畫面怎麼點，看詳細版的 B 部分。

| 步驟 | 做什麼 | 詳細步驟 |
|---|---|---|
| 4-1 | 開一個測試頻道（先在測試頻道試，確定沒問題才換正式頻道） | [B1](安裝與設定教學.md#b1-開一個測試頻道) |
| 4-2 | 建 Google Cloud 專案、打開 YouTube Data API v3、YouTube Analytics API 和 YouTube Reporting API（封面點閱率）；設定同意畫面並發布（要一個隱私權政策網頁，用 `docs/site-template/` 放到 GitHub Pages） | [B2](安裝與設定教學.md#b2-建-google-cloud-專案打開-youtube-api)、[B3](安裝與設定教學.md#b3-設定同意畫面並發布成正式版) |
| 4-3 | 下載「電腦版應用程式」的 OAuth 用戶端 JSON，授權給系統 | [B4](安裝與設定教學.md#b4-下載用戶端檔案)、[B5](安裝與設定教學.md#b5-授權系統使用你的測試頻道) |

4-3 的授權指令（把路徑換成你下載的 JSON 檔）：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot auth youtube --channel test --client-file ~/Downloads/client_secret.json
```

瀏覽器打開 Google 登入頁，選你的測試頻道，按「允許」。

**應該看到：** `✅ 代號「test」已綁定頻道：…`。用戶端和權杖都存進鑰匙圈，下載的 JSON 檔可以刪掉。

試傳一支（先設成私人，只有你看得到）：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot youtube upload ~/Desktop/社群經營/<日期>/<主題> --channel test
```

**應該看到：** 先問「確定要上傳到代號「test」的頻道嗎？」，輸入 `yes` 才上傳；最後印出上傳紀錄（含影片網址），YouTube Studio 裡是「私人」。品管沒全過的片會拒絕上傳。

---

## 5. 接上 Telegram（選用，約 5 分鐘）

在手機上交辦做片、查進度，做好的成品和文案直接傳到手機。

### 5-1. 建機器人

手機 Telegram 搜尋 **@BotFather** → 傳 `/newbot` → 取名字 → 取一個 `bot` 結尾的使用者名稱。它會回一串權杖（像 `123456789:AA...`），**不要貼給任何人**。

### 5-2. 存進鑰匙圈、登記你自己

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot auth telegram
```

貼上權杖（畫面不顯示是正常的）→ 用手機找你的機器人按「開始」→ 確認是你本人輸入 `yes`。

**應該看到：** `✅ 已登記你的聊天 ID`，手機收到「✅ 登記完成」。

### 5-3. 裝成背景服務（開機自動啟動）

```bash
cd ~/AI_Project/shorts-pilot && scripts/install-bot-service.sh
```

**應該看到：** `✅ Telegram 窗口已在背景執行`，手機收到「窗口上線了」。跳出鑰匙圈視窗就按「永遠允許」。之後傳 `/help` 看用法。

---

## 6. 控制台開機自動跑、放到 Dock

```bash
cd ~/AI_Project/shorts-pilot && scripts/install-panel-service.sh
```

```bash
cd ~/AI_Project/shorts-pilot && scripts/make-app.sh
```

**應該看到：** `✅ 控制台已在背景執行` 和 `✅ 已建立：…/Applications/Shorts Pilot.app`。在 Finder 按 ⌘⇧H，打開「應用程式」（Applications）資料夾，把 **Shorts Pilot** 拖到 Dock。之後點它就會打開控制台。

第一次打開會帶你一頁一頁看過（可以跳過）。之後每一頁怎麼用，看 [控制台使用手冊](控制台使用手冊.md)。

控制台和 Telegram 窗口都只在這台 Mac 上跑（127.0.0.1），別台電腦、網路上的人連不到。

---

## 7. 每天自動做片（選用）

預設沒有任何排程，不會自己動。跑順了再開：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot topics plan
```

請 Claude 依你的頻道定位想 7 個主題，加進主題清單。

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot schedule set --time 01:00 --motion kenburns --on
```

每天 01:00 從主題清單拿一個做成片（只做片、不上傳）。也可以直接跟 Telegram 說「每天凌晨 1 點做一支推鏡的」，或在控制台「排程」最下面的「主題清單排程」設定。

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot schedule planner --day sun --time 10:00 --count 7 --on
```

每週日 10:00 先做週檢討，再請 Claude 想 7 個新主題。

品管全過就自動上傳、排程公開，見詳細版 [E3](安裝與設定教學.md#e3-品管全過就自動上傳跑順了再開)。

---

## 8. 多頻道全自動（選用）

第 7 步是「一個頻道、照主題清單做」。這一步是作者自己在用的做法：好幾個頻道、每晚自動排片、自己寫新的 3D 場景、每週檢討。先把前面幾步跑順再做。

### 8-1. 安裝 Blender（約 5 分鐘）

到 <https://www.blender.org/download/> 下載 macOS Apple Silicon 版，拖進「應用程式」。免費。確認：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot scenes
```

**應該看到：** 列出 repo 附的程式場景。挑一個代號試做一支，不會上傳：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot make x --motion scene --scene turntable_exploded
```

第一次要渲染 15–40 分鐘，之後重做約 5 分鐘。

### 8-2. 綁定每個頻道

每個頻道取一個英文代號，各開一個 Google Cloud 專案，上傳額度才不會互搶。做法看詳細版的 [多個頻道](安裝與設定教學.md#b-部分加碼多個頻道各用自己的-cloud-專案)。

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot auth youtube --channel 你的代號 --client-file ~/Downloads/client_secret.json
```

**應該看到：** `✅ 代號「你的代號」已綁定頻道：…`。

### 8-3. 設定頻道

```bash
open -e ~/AI_Project/shorts-pilot/resources/channels.yaml
```

`channels:` 下面換成你自己的，代號要和 8-2 一樣：

| 欄位 | 意思 |
|---|---|
| `name`、`about` | 頻道名稱和定位。Claude 選題時會照 `about` 判斷 |
| `per_day` | 每晚最多幾支（1 或 2）。**還沒準備好先寫 0**，就不會自動做 |
| `slots` | 公開時段，美東時間 |
| `trends` | 找同類爆紅片的英文關鍵字，前 4 個（長片頻道找同類長片，每週一一次） |
| `instagram` | 這個頻道的 IG 帳號什麼時候發（見 8-7）；不發就不用寫 |
| `category` | YouTube 分類編號（28 科學與科技） |
| `first_comment`、`keyword_reply` | 上架後的第一則留言、關鍵字自動回覆 |

> **不要直接上傳 repo 附的場景。** [`resources/scenes.yaml`](../resources/scenes.yaml) 是作者頻道的片庫，已經公開過。拿來當範本學寫法可以；同一支片很多人上傳，YouTube 會當成重複內容。把 `channel:` 是你代號的場景換成自己做的，再把 `per_day` 改成 1。

> **時段不要重疊。** 每個頻道、每個 IG 帳號各用一個小時。改完跑 `.venv/bin/python -m pytest -q tests/test_schedule.py`，撞到會直接告訴你是哪一個（頻道代號改成你自己的之後，測試裡的代號也要一起換）。

題目放在 [`resources/topic_bank.yaml`](../resources/topic_bank.yaml)，換成你頻道的題目。

### 8-4. 打開公開發文

預設所有影片都是私人。先私人跑幾天，看過成品沒問題，再到控制台「系統」按「打開公開發文」，輸入「公開」確認。

### 8-5. 建立 Claude 排程（自動補新場景、每週檢討）

在 Claude 桌面 App 用 Claude Code 打開 `~/AI_Project/shorts-pilot`，貼上這段：

```text
請幫我建立下面的排程任務，工作資料夾都是 ~/AI_Project/shorts-pilot，名稱要完全一樣：
1. shorts-daily-new-scene：每天 08:00、16:00、19:00。內容：照 CLAUDE.md 和 .claude/skills/new-scene/SKILL.md 做一次「自動補新場景」，沒有人在旁邊，不要停下來問；不上傳影片、不改系統設定；最後一定要跑技能收尾的 shorts-pilot taskrun。
2. shorts-weekly-trend-review：每週一 18:00。內容：照 CLAUDE.md 和 .claude/skills/trend-review/SKILL.md 做每週檢討，其他規則同上。
建立完列出每個任務的名稱和下次執行時間給我看。
```

要做長片頻道的話，再加一個 `shorts-daily-long-compare`：每天 04:00、13:00、21:00，照 `.claude/skills/long-compare/SKILL.md`。

要做英文故事頻道的話，再加一個 `english-daily-story`：每天 01:00，照 `.claude/skills/english-story/SKILL.md`；正式上傳前把 `resources/channels.yaml` 的 `english` 改成你的頻道，並拿掉 `hold: true`。每集配一支直式 Shorts，隔天自動公開。

**製作排程的時間要錯開**：上面的時間是一棒接一棒的，每一場只做到下一場開始，做不完會存進度、下一場接著做。你改了時間，[`src/shorts_pilot/panel/automap.py`](../src/shorts_pilot/panel/automap.py) 的 `TASKS` 也要改成一樣，號碼牌才知道什麼時候該交棒。

長片做完會自動配一支直式預告，隔天公開。要讓觀眾從預告一點就到長片，再加第四個任務，貼上這段：

```text
請幫我建立排程任務 shorts-teaser-related，每週三、六、日 07:10，工作資料夾 ~/AI_Project/shorts-pilot。內容：
1. 跑 .venv/bin/shorts-pilot related，列出「長片已公開、還沒設相關影片」的預告；只處理它列出的。
2. 用內建瀏覽器開清單上的編輯頁，確認標題相符，在「相關影片」搜尋並選片名完全相符的長片，按儲存。只改這一欄；找不到就關掉，不可以選別支代替。
3. 重新載入，看到選好的長片才跑 .venv/bin/shorts-pilot related --done <影片ID>。
4. 遇到登入頁或驗證碼不要輸入任何東西，當作沒做成。
5. 最後一定要跑 .venv/bin/shorts-pilot taskrun shorts-teaser-related --note "結果"，沒做成加 --ok no。沒有要設的時候只確認 YouTube 工作室有登入。
```

建好後先在 Claude App 的內建瀏覽器登入 YouTube 工作室，把任務權限改成 Auto，再按一次 Run now。Telegram 收到「沒有要設的，工作室登入正常」就對了。公開日和預設的不一樣的話，時間改成長片公開後、直式短片公開前。

- 名稱要一樣，控制台「運作圖」才認得出有沒有跑過。
- 每個任務第一次跑時會問權限。到任務設定（Edit）把權限模式改成 Auto，不然半夜會停在那裡等你。
- App 要開著、Mac 不能睡眠，也會用掉 Claude 方案的用量。
- 任務會改程式並 commit。要保留在自己的 GitHub，先 fork 這個 repo，再把 `origin` 改成你的。

### 8-6. 每週分析怎麼回頭改內容

不用另外設定，8-5 的每週檢討會做：

1. 引擎先用 YouTube、IG 的真實數據算出哪種標題、畫面、片長有效，再加上爆款在用的字詞。
2. Claude 照結果改還沒上架的標題、說明、標籤、IG 文案和題庫，並寫進文案守則。
3. 頻道介紹和頻道關鍵字缺了觀眾在搜的字就補上。想先看不想改，跑這行：

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot brand
```

一個頻道 28 天最多改一次，改錯了可以還原：`.venv/bin/shorts-pilot brand <代號> --undo`。不想讓它改，就在排程任務的內容加一句「不要改頻道介紹和關鍵字，只寫建議」。

### 8-7. 接 Instagram（選用）

已公開的 Shorts 自動發成 Reels，透過 Buffer 的官方 API（免費方案可接 3 個帳號）。步驟在詳細版的 [IG（D 部分）](安裝與設定教學.md)：建帳號 → 切成專業帳號 → 連 Buffer → 存金鑰 → 綁定頻道。最後把 `channels.yaml` 那個頻道的 `instagram.auto` 改成 `true`。還沒建帳號的頻道，時段可以先寫好放著，`auto: false` 就不會發。

### 8-8. 確認真的會動

打開控制台：

1. **首頁**：「三個頻道」列出你的頻道，上面寫著下一次做片的時間和要做哪支。
2. **題庫**：你的場景狀態是「等上架」。
3. **運作圖**：隔天早上回來看，「每晚排片」「做片」「上傳」都有「上次」的時間。
4. **Telegram**：早上 9 點收到日報。

想停一個頻道：控制台「頻道」按「暫停這個頻道」，或在 Telegram 傳 `/channels` 按「暫停」。

---

## 9. 確認全部裝好

```bash
cd ~/AI_Project/shorts-pilot && .venv/bin/shorts-pilot doctor
```

**應該看到：** 最後一行 `30/30 項通過`，有設定的選用項目（YouTube、Telegram、控制台、做片引擎）也都是 ✅。

---

## 10. 常見問題

| 狀況 | 解法 |
|---|---|
| `brew: command not found` | Homebrew 沒裝好或沒加進 PATH：重看 1-1 最後的「Next steps」 |
| `claude: command not found` 或做片時說 Claude 沒回應 | 重做 1-2，記得在 `claude` 裡輸入 `/login` |
| 環境檢查有 ❌ | 那一行 `→` 後面就是修法，照著做完再跑一次 |
| AI 工作室模型下載中斷 | 重跑 `cd ~/ai-studio && python3 -I setup/download_models.py`，會從斷點續傳 |
| 做片很慢、卡住 | 16GB 一次只能跑一個生成：關掉其他吃記憶體的 App，Ollama 的模型先卸載（`ollama stop <模型>`） |
| AI 動態畫面某一段失敗 | 不用處理，那一段會自動改用推鏡，整支片照樣完成 |
| 環境檢查說沒有 `color_lock.py` | AI 工作室太舊：`cd ~/ai-studio && git pull`。沒更新也能做片，只是不會去掉開頭跳色 |
| AI 動態太慢 | `config/settings.yaml` 加 `content: {clip_size: "544x960"}`，快一倍、細節少一點 |
| 上傳說「授權失效」或「少了新權限」 | 重跑 4-3 的授權指令 |
| 上傳說配額不夠 | YouTube 每天 10,000 單位，一支約 2,050，一天最多約 4 支；太平洋時間午夜重置 |
| Telegram 沒反應 | `tail -n 30 ~/Library/Application\ Support/shorts-pilot/bot-service.log` 看錯誤；重跑 5-3 |
| 控制台打不開 | 重跑第 6 步的第一行；或前景跑 `.venv/bin/shorts-pilot panel --open` 看錯誤 |

更多問題見詳細版的[常見問題](安裝與設定教學.md#常見問題)。

---

## 11. 更新與移除

**更新：**

```bash
cd ~/AI_Project/shorts-pilot && git pull && zsh scripts/install.sh
```

AI 工作室也要一起更新（影片鎖色、提示詞配方都在那邊）：

```bash
cd ~/ai-studio && git pull
```

背景服務閒著時會在幾分鐘內自己換新版。想馬上生效，先確認沒有片在做，再跑一次 `scripts/install-bot-service.sh` 和 `scripts/install-panel-service.sh`。

**移除：**

```bash
cd ~/AI_Project/shorts-pilot && scripts/install-bot-service.sh uninstall; scripts/install-panel-service.sh uninstall
```

再把這些移到垃圾桶：

- `~/AI_Project/shorts-pilot`
- `~/Applications/Shorts Pilot.app`
- `~/Library/Application Support/shorts-pilot`（工作紀錄、排程、主題清單）

鑰匙圈裡 `shorts-pilot` 開頭的項目，到「鑰匙圈存取」App 搜尋刪除。成品在 `~/Desktop/社群經營`，要不要留由你決定。AI 工作室的移除見它自己的教學。

---

## 12. 授權與規則摘要

- shorts-pilot 的程式碼是 MIT 授權。生成用的模型（透過 AI 工作室）全部是 Apache-2.0 或 MIT，成品可以商用；每支片的素材來源與授權記在該片的 `provenance.json`。
- 只用官方 API（YouTube Data API v3、YouTube Analytics API v2、YouTube Reporting API v1、Telegram Bot API），不用非官方 API、不爬網頁、不下載別人的影片。
- 上傳一律先經過自動品管（一般片 18 項、場景片 19 項）；YouTube 的「經過修改或合成的內容」（AI 標示）會自動勾選，並從 YouTube 的回應確認。
