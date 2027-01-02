---
name: english-story
description: >-
  第四個頻道的英文懸疑故事（3D 動畫電影風、會對嘴、學習小卡、程度對得上 PTE）：選題、劇本、分鏡圖、配音、合成、
  評審不能比以前低、品管全過後自動排程公開。每週 2 支長片＋2 支 Shorts。使用者說「做英文故事」「語言頻道下一集」，或每天 01:00 排程觸發時使用。
---

# 英文故事（每週 2 支長片＋2 支 Shorts）

使用者 2027-01-01：看過試片「很自然了」「整體目前加上最新的對嘴我喜歡」，選定 3D 動畫電影風，頻道要長期自動經營。
使用者 2027-01-02：火焰、眨眼、嘴形都很棒，就這個方向。往後每集要做到：①教學內容精準，程度對得上 PTE 這類國際考試 ②不超過 5 分鐘 ③大人和小孩能一起看，故事有教育意義 ④主題要廣（觀光、餐飲、商業、娛樂…）⑤每週 2 支長片＋2 支 Shorts。
觀眾：想考國際英文考試的學生和大人（B1 起），家裡的小孩也跟得上。一集＝一個小案子，破案線索就是一個文法重點，看完真的學會一件事。

## 0. 開工

1. 讀 `CLAUDE.md`、AI 工作室 `tools/video/storyfilm/README.md`（工具）和 `skill/local-media-studio/references/video.md` §3g（對嘴與小卡），再跑 `python3 -I ~/ai-studio/tools/training/log.py brief image`、`brief video`、`brief voice`：使用者在 AI 工作室練出來的新做法從這裡接過來。
2. `.venv/bin/shorts-pilot turn english-daily-story --wait 9`，印「輪到你了」才開工；沒輪到最多再跑 8 次，還是輪不到就結束（不用記 taskrun）。**04:00 是 Colossal Versus 的時段（號碼牌到那時失效），03:50 前一定要收尾**：長的步驟先估時間，做不完就留到明天。
3. 讀進度 `DATA/story-current.json`（`{"id","title","stage","folder","done":[],"next","started","updated"}`，DATA 路徑見 long-compare 技能）。沒有就從 `resources/story_topics.yaml` 開新的。**每做完一小步就存。**
4. 已經有 2 支做好還沒公開（含等待正式開始的），這次只改進一個弱點就收工。
5. 工作夾 `~/Desktop/社群經營/長片製作/<id>/`；成品夾上架那天建 `~/Desktop/社群經營/<日期>/<id>/`。
6. 看自己的數據：`.venv/bin/shorts-pilot copylab --show --only english`。有數據就照做，沒有就照下面的起點。再看 `~/Desktop/社群經營/趨勢/` 最新的 `-english.md`（每週一掃同類長片）和 `prompts/copy-playbook.en.md` 的 Clue English Stories 段：標題、說明、標籤用觀眾真的在搜的說法，但不照抄別人的標題。

## 1. 階段

下面 `F`＝`~/ai-studio/comfyui/.venv/bin/python ~/ai-studio/tools/video/storyfilm/film.py <工作夾>`。生成腳本會自己排隊，不要同時開兩個。

| stage | 做什麼 | 過關 |
|---|---|---|
| `script` | 複製 `example_story.py` 成 `story.py` 改寫，`F times` 看片長和小卡 | 第 2 節全部符合；第 2b 節查證全過；請一位子代理分別當 10 歲小孩和準備 PTE 的學生讀劇本：小孩說得出誰是小偷、為什麼、學到什麼道理，學生說得出學到哪三個 B1 以上的用法 |
| `images` | `F images` → `python3 -I ~/ai-studio/scripts/gen-batch.py img.json` → 再 `F images` 收圖 | 每張都看過：人物長相、衣服一致，沒有多手、假字；不對就改提示詞或換 `SEEDS` |
| `fire` | 每張看得到火的圖都填 `FIRE`（座標看圖填）→ `F fire` → `~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/scripts/gen-wan-i2v.py fire.json` → 再 `F fire` 收片 | 抽格看：火在動、顏色和原圖接得起來、茶壺和人沒有殘影 |
| `voice` | `F voices` → `AI_OUTPUT=<工作夾> ~/ai-studio/voxcpm-env/bin/python -I ~/ai-studio/scripts/gen-voice-vox.py vox.json`；配樂用 `gen-music-best.py` | `tools/audio/voice_steady.py` 差不超過 2 個半音（偏的刪掉那一個檔、換種子重錄） |
| `prep` | `F prep`，看 `build/faces.jpg` | 每張臉的眼睛、嘴框對；不對就照 README 寫 hint |
| `render` | `F mix` → `F sheet` 抽 12 格 → `python3 -I ~/ai-studio/tools/heavy.py <F> all 成片.mp4` | 小卡不蓋臉；**每句台詞都看得到說話的人、嘴在動**（兩人同框用 `DUO` 並推近） |
| `review` | 第 3 節 | 平均 75 以上，每項不比以前最高分低 |
| `upload` | 第 4 節 | `longform upload` 成功 |
| `short` | 第 4b 節 | `longform teaser` 品管全過（長片隔天由引擎自動公開） |
| `cards` | 第 4c 節 | `longform cards` 品管全過（IG 由引擎自動發） |

## 2. 劇本

- 骨架：①15 秒內說出出事了＋「一個小小的字會抓到那個人」②人物、地點、不見的東西 ③兩到三個人的說法，線索聽得到但不解釋 ④停 5 秒讓觀眾猜 ⑤Nora 說破，這時才出文法卡（`"focus":True`）⑥為什麼這麼做、原諒 ⑦同一個重點聽、看、跟著說 ⑧最關鍵的兩三句用原速、沒有字幕再播一次（`kind:"replay"`）⑨第 2 集起，開頭用一句話複習上一集。
- **線索要公平**：只靠那一個字不夠定罪，要再有一個看得到的證據，而且要能拆穿謊話（第一集：她說茶「還很燙」，可是沒有熱氣；原本寫「茶涼了」，沒有熱氣就不算證據，英文老師那一關才抓到）。全片事實前後一致，寫完自己逐句對一次。
- **長度**：`F times` 要在 300 秒以內（品管會擋），目標 4 分 30 秒–4 分 55 秒。超過就刪句子，不加快語速。
- **兩層**：故事和線索簡單，小孩靠畫面和對話就懂；小卡放大人和考生要的用法。道理（題庫的 `lesson`）用劇情演出來，不說教。畫面不嚇人，小偷最後都認錯、補償。
- **主題輪流**：照題庫順序，`story.py` 寫 `THEME="…"`（種類在 `pipeline/story.py` 的 `THEMES`），不能和前兩支一樣；那個主題的實用單字和說法至少放 3 個（觀光：登機、入住；商業：簽約、面試…）。
- 用字：常用字為主，一句 12 字以內為主，語速 `SLOW=.9`。教學那幾句單句每分鐘 180 字以內（配音太快就換種子重錄）。
- 小卡：單字、片語、文法、時態、連音、常見錯誤都要有，每分鐘最多 3 張、至少停 4.6 秒；會洩漏線索的卡等說破後才出；有臉的那一側不放（`"left":True`）。
- 繁中字幕寫自然的中文，不逐字翻。
- Nora 的樣子、聲音（`nora`）、旁白（`documentary_male`）固定；配角用 `VOICES` 的描述加種子。
- 提示詞不寫片廠、導演、真人名字；不寫 `no text`。不用真實品牌、真實案件，不寫死亡和暴力。

## 2b. 程度和查證（使用者要求精準，品管會擋）

PTE 和 GSE 同一把尺（Pearson 官方：A2＝30–42、B1＝43–58、B2＝59–75；2027-01-02 查）。多數學校要 50–65，所以全片 A2 不夠。
- `LEVEL` 至少 `"B1"`。文法、時態、常見錯誤卡每張寫 `gse`：到 https://www.english.com/gse/teacher-toolkit/user/grammar 搜尋那個用法，抄查到的分數，**查不到就換一個用法，不要自己猜**。43 以上至少 4 張、50 以上至少 2 張；線索那張可以低。
- 已查過可直接用：was/were 32、past continuous 40、May I 41、since/for 44、had to 46、形容詞＋to 46、been to／gone to 47、must 推論 49、現在完成被動 52、過去完成 54、I wish 54、unless 55、although 56、should have 58、第三條件句 58、need＋被動不定詞 59、後悔過去的 wish 62、過去完成被動 64。
- 小卡說明要短，但不能說錯：有例外就寫 often、usually（例：was 是「說過去」，不是「一定結束了」）。及物動詞要有受詞；線索用到的「事實」旁白不能說謊（第一集原本說「每位客人都有一壺茶」，但其中一壺是空的）。
- 每張文法卡至少看一個可靠來源（British Council LearnEnglish、Cambridge Dictionary、Merriam-Webster、Purdue OWL），網址記進 `review.json` 的 `language.sources`。
- 劇本定稿前，請一位子代理當英文考試老師，逐句挑錯（文法、自然度、小卡說明、繁中翻譯），全部改完，`language.errors` 才能是空的。
- 標題、說明不能寫「保證考過」、冒充 PTE 官方；說明可以寫 `Level: B1 (about PTE Academic 43–58), with B2 stretch points`，並註明 `Not affiliated with Pearson.`
- 頻道設定是「非兒童專屬」：大人小孩都能看，但主要對象是學英文、考試的人。標題、封面、標籤不寫 for kids，也不用玩具、幼兒卡通當主角，不然 YouTube 會要求改標兒童內容。

## 3. 評審

送評審前自己先逐張看圖（第一集評審抓到的，都是圖一生出來就該看到的）：背景有沒有多出來的人（說「只有兩位客人」就只能有兩位）；頭髮、耳朵、手有沒有長怪東西；兇手第一次出場的表情有沒有先露餡（要平靜有禮貌，慌張留到說溜嘴之後）；小卡的字和台詞一模一樣；封面上的鐘錶數字（AI 寫不好，用程式重畫）。圖有小地方要改：用 `~/ai-studio/scripts/gen-inpaint.py` 只重畫那一塊，存成 `<圖名>_00002_.png`，臉的位置沒動就複製原本的 `.face.json`（改 `image` 欄），不用重新對嘴。

開一個子代理，給它：12 格總覽、4 組對話連續 6 格、字幕全文、封面，以及上一支的同一組圖和分數（`~/Desktop/社群經營/英文故事_評審基準/`，第一支沒有就先建）。六項各 0–100：`story` 故事抓人、`acting` 角色自然、`picture` 畫面、`learning` 學得到、`clarity` 聽得懂、`family` 大人小孩都適合、有教育意義。不告訴它幾分才過。
沒過就修它排第一的問題再評，最多 6 輪；還沒過就把 `next` 寫清楚換什麼做法，下一場接著修。**不可以改分數、改門檻、寫 `user_approved`。** 聽不到聲音這件事要講明，聲音只用聽寫、音高、響度判斷。

## 4. 上架

1. 成品夾：`final_16x9.mp4`、`cover.jpg`、`工作檔/`（`longform.json`、`review.json`、`subs.zh-Hant.srt`、`cover-spec.json`）。
   `F meta 工作檔/longform.json` → `F heard final_16x9.mp4 工作檔/longform.json` → 再補 `id`、`format`（已填 story）、`level`、`title`、`description`、`tags`。
2. 標題：衝突＋線索＋程度，70 字內，例 `One Small Word Caught the Thief | English Mystery Story (B1)`（不要把線索那個字寫進標題，觀眾會提早知道答案）。說明：前兩句講案子和這集學什麼、章節（第一章 0:00）、單字表、寫明「Made with AI: pictures, voices and music」。標題不能先說出誰是小偷。
3. 封面照 long-compare 技能「封面」做 3 個不同想法：一張臉的強烈表情＋不見的東西，最多 3 個英文字，不洩漏答案；評審 70 以上。
4. `.venv/bin/shorts-pilot longform qc <成品夾>` 全過 → `.venv/bin/shorts-pilot longform upload <成品夾> --channel english`。
   2027-01-02 起正式開始，品管全過就直接上傳。印「還沒正式開始」＝有人把 `hold` 加回去了：**不要自己拿掉**，把片留著、進度改 `ready`，開下一集。
5. 上傳後：題庫改 `done`，評審圖和分數加進基準，刪掉 `story-current.json`。

## 4b. 直式 Short（每集一支，長片隔天自動公開，所以每週 2 支）

- 開頭、二選一、結尾都要同時看到兩個嫌疑人：用 `STACK` 上下並排兩張特寫，不要用橫的遠景硬裁（第一集第一版開頭只裁到壁爐，評審 62 分）。大字壓在兩張臉中間，倒數放下面字幕區，不要蓋到臉。兩個人的表情要一樣可疑（一個笑、一個愁，答案就猜到了）；要比較的兩句話各放在說話的人那一格（`quotes`）。封面另外存一張沒有字幕的。開頭鉤子後面的問話要短（3 秒內）或切到聽的人的反應，不要同一個畫面停 6 秒。結尾也不能拍到藏東西的地方。

1. `<工作夾>/short/`：把 `shots fire voice music` 連結進來，`story.py` 照 `storyfilm/example_short.py` 改：開頭 2 秒內說出出事了，放兩個人的關鍵句、讓觀眾猜 3 秒、教會一個用法，**不說出誰是小偷**，結尾帶去看完整版。15–50 秒。
2. 一樣跑 `voices`（只有新台詞要錄）→ `prep` → `mix` → `sheet` → `all short/short.mp4`（路徑從工作夾算）。看：臉沒有被裁掉、大字不蓋臉、字幕在按鈕上方。
3. 封面抽一格存 `cover.jpg`（1080×1920）。寫 `spec.json`（欄位見 `pipeline/story.py` 的 `build_short`），`description` 和 `comment` 都要有完整版片名和 `{handle}`；請評審看過，`score` 75 以上。
4. `.venv/bin/shorts-pilot longform teaser <長片成品夾>` 全過就好，上傳由引擎做。

## 4c. IG 文法小卡（每集一組，使用者 2027-01-02：「做小卡」）

不生成新素材，不用排 Blender，約 10 分鐘：用這集的畫面和查證過的小卡排成 8 張圖（封面、5 張文法、總整理、結尾問題）。

1. 寫 `<工作夾>/cards/spec.json`，照第一集那份改（欄位在 `pipeline/storycards.py` 開頭）。挑 5 張**離開影片也有用**的卡，B1 以上優先；線索那張不能用，揭曉以後才出現的畫面不能用（程式會擋）。能讓人猜到小偷的搭配也不要：例句、圖片不要暗示是哪一位（第一集初版結尾圖裡小偷抱著藏東西的茶壺，被評審抓到；改成兩位嫌疑人各一張臉並排、一樣大）。封面先講出了什麼事，不要只寫「5 個片語」。
2. 每張卡寫一句生活例句 `real`（跟故事無關、觀眾明天就用得到）；例句要看得出為什麼（`He must be sleeping. His light is off.`）。影片裡的解釋太短、單看不懂時用 `note` 改寫清楚，總整理用的短意思寫 `mean`。
3. `.venv/bin/shorts-pilot longform cards <長片成品夾>` 先出圖，逐張看：臉沒被裁掉、字在手機上看得清楚。
4. 請一位子代理同時當英文考試老師（逐字挑錯，有爭議的查 British Council 或 Cambridge）和 IG 觀眾（打分）：錯的全部改完，`language.errors` 寫 `[]`；分數寫 `score`，75 以上才會發，不可以自己改分數。改完重跑一次。

## 5. 收尾（每次）

- 新教訓：畫面、聲音、對嘴寫回 AI 工作室 `video.md` §3g 或 `storyfilm/README.md`；標題有數據才寫進 `prompts/copy-playbook.en.md`。
- 記一筆訓練紀錄：`log.py add`，`kind` 用 `video`（畫面、對嘴）或 `voice`（配音），`name` 寫集名，`by` 寫 `shorts-pilot`。
- 改了 repo：測試和 `bash scripts/check-private.sh` 都過才 commit＋push，只 add 自己的檔案。
- 一定要跑：`.venv/bin/shorts-pilot taskrun english-daily-story --note "<片名：做到哪一步、分數>"`（沒進展加 `--ok no`）。
- 最後 3–4 行：做到哪一步、分數、下一步、預計哪天上架。
