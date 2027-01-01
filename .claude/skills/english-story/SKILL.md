---
name: english-story
description: >-
  第四個頻道的慢速英文懸疑故事長片（3D 動畫電影風、會對嘴、學習小卡）：選題、劇本、分鏡圖、配音、合成、
  評審不能比以前低、品管全過後自動排程公開。每週 2 支。使用者說「做英文故事」「語言頻道下一集」，或每天 01:00 排程觸發時使用。
---

# 英文故事長片（每週 2 支）

使用者 2027-01-01：看過試片「很自然了」「整體目前加上最新的對嘴我喜歡」，選定 3D 動畫電影風，頻道要長期自動經營。
觀眾：想練聽力的初級（A2）成人。一集＝一個小案子，破案線索就是一個文法重點，看完真的學會一件事。

## 0. 開工

1. 讀 `CLAUDE.md`、AI 工作室 `tools/video/storyfilm/README.md`（工具）和 `skill/local-media-studio/references/video.md` §3g（對嘴與小卡）。
2. `.venv/bin/shorts-pilot turn english-daily-story --wait 9`，印「輪到你了」才開工；沒輪到最多再跑 8 次，還是輪不到就結束（不用記 taskrun）。**04:00 是 Colossal Versus 的時段，03:50 前一定要收尾**：長的步驟先估時間，做不完就留到明天。
3. 讀進度 `DATA/story-current.json`（`{"id","title","stage","folder","done":[],"next","started","updated"}`，DATA 路徑見 long-compare 技能）。沒有就從 `resources/story_topics.yaml` 開新的。**每做完一小步就存。**
4. 已經有 2 支做好還沒公開（含等待正式開始的），這次只改進一個弱點就收工。
5. 工作夾 `~/Desktop/社群經營/長片製作/<id>/`；成品夾上架那天建 `~/Desktop/社群經營/<日期>/<id>/`。
6. 看自己的數據：`.venv/bin/shorts-pilot copylab --show --only english`。有數據就照做，沒有就照下面的起點。

## 1. 階段

下面 `F`＝`~/ai-studio/comfyui/.venv/bin/python ~/ai-studio/tools/video/storyfilm/film.py <工作夾>`。生成腳本會自己排隊，不要同時開兩個。

| stage | 做什麼 | 過關 |
|---|---|---|
| `script` | 複製 `example_story.py` 成 `story.py` 改寫，`F times` 看片長和小卡 | 第 2 節全部符合；請一位子代理當 A2 學生讀劇本，說得出誰是小偷、為什麼 |
| `images` | `F images` → `python3 -I ~/ai-studio/scripts/gen-batch.py img.json` → 再 `F images` 收圖 | 每張都看過：人物長相、衣服一致，沒有多手、假字；不對就改提示詞或換 `SEEDS` |
| `fire` | 每張看得到火的圖都填 `FIRE`（座標看圖填）→ `F fire` → `~/ai-studio/comfyui/.venv/bin/python -I ~/ai-studio/scripts/gen-wan-i2v.py fire.json` → 再 `F fire` 收片 | 抽格看：火在動、顏色和原圖接得起來、茶壺和人沒有殘影 |
| `voice` | `F voices` → `AI_OUTPUT=<工作夾> ~/ai-studio/voxcpm-env/bin/python -I ~/ai-studio/scripts/gen-voice-vox.py vox.json`；配樂用 `gen-music-best.py` | `tools/audio/voice_steady.py` 差不超過 2 個半音（偏的刪掉那一個檔、換種子重錄） |
| `prep` | `F prep`，看 `build/faces.jpg` | 每張臉的眼睛、嘴框對；不對就照 README 寫 hint |
| `render` | `F mix` → `F sheet` 抽 12 格 → `python3 -I ~/ai-studio/tools/heavy.py <F> all 成片.mp4` | 小卡不蓋臉；**每句台詞都看得到說話的人、嘴在動**（兩人同框用 `DUO` 並推近） |
| `review` | 第 3 節 | 平均 75 以上，每項不比以前最高分低 |
| `upload` | 第 4 節 | `longform upload` 成功 |

## 2. 劇本

- 骨架：①15 秒內說出出事了＋「一個小小的字會抓到那個人」②人物、地點、不見的東西 ③兩到三個人的說法，線索聽得到但不解釋 ④停 5 秒讓觀眾猜 ⑤Nora 說破，這時才出文法卡（`"focus":True`）⑥為什麼這麼做、原諒 ⑦同一個重點聽、看、跟著說 ⑧最關鍵的兩三句用原速、沒有字幕再播一次（`kind:"replay"`）⑨第 2 集起，開頭用一句話複習上一集。
- **線索要公平**：只靠那一個字不夠定罪，要再有一個看得到的證據（試片是茶沒有冒煙）。全片事實前後一致，寫完自己逐句對一次。
- **長度**：起點 5–8 分鐘（試片 4 分 48 秒）。有留存數據後再決定加長或縮短；不為了長度灌水。
- 用字：A2，一句 12 字以內為主，語速 `SLOW=.9`，每分鐘約 110 字以內。文法一定要對，例句要自然；拿不準的用法先查字典或文法網站。
- 小卡：單字、片語、文法、時態、連音、常見錯誤都要有，每分鐘最多 3 張、至少停 4.6 秒；會洩漏線索的卡等說破後才出；有臉的那一側不放（`"left":True`）。
- 繁中字幕寫自然的中文，不逐字翻。
- Nora 的樣子、聲音（`nora`）、旁白（`documentary_male`）固定；配角用 `VOICES` 的描述加種子。
- 提示詞不寫片廠、導演、真人名字；不寫 `no text`。不用真實品牌、真實案件，不寫死亡和暴力。

## 3. 評審

開一個子代理，給它：12 格總覽、4 組對話連續 6 格、字幕全文、封面，以及上一支的同一組圖和分數（`~/Desktop/社群經營/英文故事_評審基準/`，第一支沒有就先建）。五項各 0–100：`story` 故事抓人、`acting` 角色自然、`picture` 畫面、`learning` 學得到、`clarity` 聽得懂。不告訴它幾分才過。
沒過就修它排第一的問題再評，最多 6 輪；還沒過就把 `next` 寫清楚換什麼做法，下一場接著修。**不可以改分數、改門檻、寫 `user_approved`。** 聽不到聲音這件事要講明，聲音只用聽寫、音高、響度判斷。

## 4. 上架

1. 成品夾：`final_16x9.mp4`、`cover.jpg`、`工作檔/`（`longform.json`、`review.json`、`subs.zh-Hant.srt`、`cover-spec.json`）。
   `F meta 工作檔/longform.json` → `F heard final_16x9.mp4 工作檔/longform.json` → 再補 `id`、`format`（已填 story）、`level`、`title`、`description`、`tags`。
2. 標題：衝突＋線索＋程度，70 字內，例 `Only the Thief Said "Was" | Slow English Mystery (A2)`。說明：前兩句講案子和這集學什麼、章節（第一章 0:00）、單字表、寫明「Made with AI: pictures, voices and music」。標題不能先說出誰是小偷。
3. 封面照 long-compare 技能「封面」做 3 個不同想法：一張臉的強烈表情＋不見的東西，最多 3 個英文字，不洩漏答案；評審 70 以上。
4. `.venv/bin/shorts-pilot longform qc <成品夾>` 全過 → `.venv/bin/shorts-pilot longform upload <成品夾> --channel english`。
   印「還沒正式開始」＝`resources/channels.yaml` 的 `hold` 還開著：**不要自己拿掉**，把片留著、進度改 `ready`，開下一集。使用者同意後 `hold` 會拿掉，下一場先把 `ready` 的依序上傳。
5. 上傳後：題庫改 `done`，評審圖和分數加進基準，刪掉 `story-current.json`。

## 5. 收尾（每次）

- 新教訓：畫面、聲音、對嘴寫回 AI 工作室 `video.md` §3g 或 `storyfilm/README.md`；標題有數據才寫進 `prompts/copy-playbook.en.md`。
- 改了 repo：測試和 `bash scripts/check-private.sh` 都過才 commit＋push，只 add 自己的檔案。
- 一定要跑：`.venv/bin/shorts-pilot taskrun english-daily-story --note "<片名：做到哪一步、分數>"`（沒進展加 `--ok no`）。
- 最後 3–4 行：做到哪一步、分數、下一步、預計哪天上架。
