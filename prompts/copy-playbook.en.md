# Viral Copy Playbook — English channel (living document)

The brain must follow this when writing titles, descriptions and tags for the English channel.
(Chinese notes for the owner are in parentheses. 中文頻道用 `copy-playbook.md`。)

- **Updating:** after the weekly trend scan (`shorts-pilot trends`, every Monday) Claude follows `.claude/skills/trend-review` to update this file; after a `shorts-pilot research` run or a weekly review, Claude rewrites this file from the new data (this is not automatic yet; ask Claude to do it). Each rule carries its evidence and date. When new data overturns a rule, change it and add a line to the changelog.
- **Every rule is tagged:**
  - **[data]** backed by research or our own analytics, with evidence and date.
  - **[unverified]** a common practice, a skill's advice or a single observation. Follow it, but it is not settled; keep or drop it once our own channel has data.
  - **[policy]** a platform rule or an owner decision; not a matter of data.
- **Two kinds of evidence:** other people's viral videos only show what *co-occurs* with high views, not what *causes* it. Our own analytics are the final judge; when they conflict, our data wins.
- **Weekly check:** YouTube Creator Insider and the Shorts help pages.
- **Monetization guardrail (YouTube, 2026-07) [policy]:** "inauthentic content" — near-identical template videos — cannot be monetized. Every video needs real, sourced facts and its own angle; vary hooks, structures and visuals between videos. Never present an AI persona as a doctor, vet, financial or legal expert.

## Title

The old cat-channel research (2026-12-15/17) was removed on 2026-12-22: it was measured on cat Shorts and does not apply to the three channels. Per-channel rules live in "Three-channel notes" below and come from the weekly trend scans.

1. **Length: 35–55 characters of title text [unverified]**; optionally 1 emoji and at most 1–2 hashtags. Total ≤ 100.
   - Top-quartile titles in the 2026-12-20/21 scans ran 34–63 characters depending on the niche; phones cut long titles and the QC lint warns above 50.
2. **One concrete hook:** the object, the matchup or the real measured result ("140 windows", "a toilet", "plasma blade vs plasma blade"). No vague adjectives. **[unverified]**
3. **Never:** clickbait the video doesn't deliver, ALL CAPS words, numbers not in the video, "shocking", "you won't believe". Trademarked names (Lightsaber, LEGO, Star Wars characters, game titles) never go in titles, tags or narration; describe the thing instead ("plasma sword", "toy bricks"). **[policy]**

4. **Our own data decides [policy]** (owner, 2026-12-24): every Monday `shorts-pilot copylab` compares our own videos (views in the first 3 days) per channel. Before writing any title, description or tags, run `shorts-pilot copylab --show` and follow it: proven patterns are mandatory, and each channel tests exactly one title pattern at a time until it is decided (6+ videos on each side, 25%+ gap, unlikely to be luck).

## Shorts format [policy]

- YouTube makes a video a Short by format, not by hashtag: uploaded after 2024-10-15, vertical or square, up to 3 minutes (YouTube Help answer/15424877, checked 2026-12-20). Our videos are 1080×1920 and 15–60 s; QC blocks anything else. After a video goes public, `chanstats` checks that `/shorts/<id>` is not redirected to `/watch`, and the daily report warns if it is.
- `#shorts` is optional. **[data]** 2026-12-20 trend scan: top-quartile use was 73% vs 54% overall for 3D how-it-works, but 19% vs 38% for game devlogs. No consistent effect. It may go in the description hashtags; never sell it as a growth trick.

## Three-channel notes (Wrecktonic / Slicepedia / Colossal Versus)

Weekly numbers and history: `docs/爆款趨勢與最佳紀錄.md`.
- **Wrecktonic [unverified]:** week 2 scan 2026-12-28 (99 US Shorts): questions still lean to the top quartile (33% vs 25%) and "vs" still leans away (33% vs 54%). The "fewer digits" signal faded (12% vs 34% → 42% vs 47%), so digits are no longer something to avoid. Titles 28–62 characters. Our own early numbers do not agree with "questions win": the most-viewed video has a plain statement title. Trying: question vs statement, one title at a time, until both sides have 6+ measured videos.
- **Slicepedia [unverified]:** plain questions about the mechanism lean slightly to the top quartile (41% vs 38%, then 30% vs 26%); 43–62 characters in the 2026-12-28 scan; common words "inside", "works", "engine", "heart". Trying: title length, 45 characters or fewer vs 46–60; everything else stays the same.
- **Slicepedia, invisible systems [policy]:** AI, internet, body topics are simplified models. Line 2 of the description says `Simplified 3D model, not to scale.`; never say an AI "understands" or "wants"; body topics explain the mechanism only, no health advice.
- **Colossal Versus [policy]:** real numbers need a source in the description; label fiction as fiction and simulations as simulations (with the assumptions); no trademarked characters, no tragedies, never invent the winner of an AI-vs-AI matchup.
- **Wrecktonic + Slicepedia [unverified], week 2 of 3:** questions were again more common in the top quartile (33% vs 25%, 30% vs 26%); the gaps are small and the two 30-day scan windows overlap. Colossal Versus is scanned again from 2027-01-04, against long videos instead of Shorts. One more week in the same direction makes it a multi-week trend observation; still not [data] until our own videos show it.
- **Clue English Stories [policy]:** title = conflict + level, e.g. `One Small Word Caught the Thief | English Mystery Story (B1)`; never reveal the thief or the clue word; never promise an exam result, never write "official PTE" or "for kids"; the description states the level and `Not affiliated with Pearson.`
- **Clue English Stories [unverified]:** lead line 1 with what learners type into search ("learn English through story", "English listening practice", plus the grammar point). First trend scan of similar long videos: Monday 2027-01-04.
- **All channels [policy]:** a number in the title must be in the video; no ALL CAPS words, even when the trend shows them.

## Description

1. **Line 1:** restate the title as a searchable sentence (what people type into search), e.g. "How does a toilet flush without a pump? Here is the siphon, cut open in 3D." **[unverified]**
2. **Lines 2–4:** one key point per line. **[unverified]**
3. **Sources:** "Sources:" followed by URLs whenever the video cites research or numbers. **[policy]**
4. **AI line (always):** "Visuals and voice in this video are AI-generated." **[policy]**
5. **Last line:** 3–5 hashtags: topic + format + audience, e.g. `#howitworks #engineering #3danimation`. The first 3 show above the title. **[unverified]**

## Tags

- Weak signal (YouTube's own guidance); 8–15 tags, for disambiguation and spelling variants. **[policy]**
- Mix: exact topic ("how a toilet flushes"), broad ("how it works", "3d animation"), variants ("toilet siphon", "flush valve"), audience ("engineering"). **[unverified]**
- Clean-up is automatic at upload (`copylab.tune_tags`): duplicates and spam tags (viral, fyp, shorts…) are dropped, and phrases viewers really searched are added only when every content word fits the video. **[policy]**
- **[data]** 2026-12-24, last 28 days: about 97% of Wrecktonic and Slicepedia views came from the Shorts feed and about 2% from search, and most search phrases had nothing to do with us. Spend the effort on the title and the first second, not on tags.
- No unrelated trending terms (against YouTube policy). Avoid kids-content tags — our videos are not made for kids. **[policy]**

## IG caption

- Reels go out through Buffer. The caption you write is the base; at posting time `analytics/iglab.py` adds or drops fixed lines (what it is, a question, a reason to follow) and tests one of them at a time per account. **So write only: line 1 the hook, then one or two lines of concrete facts from the video, and at most one closing question.** Do not write follow or topic lines yourself. **[policy]**
- Line 1 is what people see before "more": a concrete claim or puzzle, 60 characters or fewer, naming the searchable thing (wheel, stairs, toilet), not just "Same hit, heavier ball". **[unverified]**
- Line 2: what to watch for, e.g. "Watch the green cam: slot, ledge, slot, ledge." It gives a reason to watch to the end. **[unverified]**
- Hashtags: 3–5, all about this video: 1 exact topic, 1–2 field (#physics, #engineering), 1 format (#3danimation, #blender3d). Instagram reportedly limits captions to 5 (since 2025-12) and its head said hashtags do not raise reach. No #viral, #fyp, #explore; a wrong-topic tag is an error. **[policy]**
- Never ask people to tag a friend, like or share for the sake of it; do not write a YouTube @handle (on Instagram it may be someone else) or a URL (not clickable). **[policy]**
- What Instagram says it ranks Reels on (official, 2023): how likely people are to reshare it, watch it through, like it, and open the audio page; most Reels viewers do not follow you. Shown less when low-resolution, watermarked, muted, with borders, or mostly text; reposts of other people's videos are not recommended.
- So what earns reach is mainly the clip: a result people want to send someone, and no dead seconds. Judge a caption by reach, shares and saves, not likes. **[unverified]**

## Script voice

- Plain, warm, conversational American English. Short sentences, one idea each. Contractions are fine. **[unverified]**
- Hook in the first 2 seconds: a surprising fact, a "you've been misreading this" angle, or a concrete fact. No "Hey guys", no "In this video". **[unverified]** (the banned openers are enforced by the QC lint)
- End with a callback to the opening or a question that invites comments. No "like and subscribe". **[unverified]**

## Posting time (for live operation; ignored while testing)

- Sample publish times were spread across the day with no clear peak. **[unverified]**
- Initial plan: around 18:00–20:00 US Eastern (Taipei 07:00–09:00 next day). Replace with our own "When your viewers are on YouTube" data after 30+ public videos.

## AI label [policy]

- Every pipeline video: `containsSyntheticMedia: true`. Don't write "real footage" or anything implying it was filmed.

## Length [data]

- Median of both samples: 37 s (most 20–60 s). Default 40–45 s.

## Changelog

- 2027-01-02: added Clue English Stories; viral phrases shared by two or more channels are now listed in `copylab --show` and may be added to tags only when every word already fits the video.
- 2026-12-28: Week 2 review. Dropped "fewer digits" for Wrecktonic (did not repeat); question signal repeated but small (week 2 of 3); removed the outdated "all our titles are N kg vs N kg" note. Nothing moved to [data]: only 3 videos per channel have 3-day numbers for the title comparison.
- 2026-12-24: Weekly copy lab added for all three channels (one title test at a time, own data decides, automatic tag clean-up). First run had no video old enough to compare.
- 2026-12-22: Removed the cat-channel title research (rules 1–3 and their evidence); title rules are now general plus per-channel notes. Added the trademark rule (no Lightsaber/LEGO/etc. in copy).
- 2026-12-21: First weekly review with all three channels (Wrecktonic 99, Slicepedia 91, AI Builds 88 US Shorts). Added Wrecktonic notes (fewer digits and "vs" in the top quartile); AI Builds number signal weakened (did not repeat), question signal repeated; cross-channel question observation started (week 1 of 3). Our own videos have been public under a day, so no rule moved to [data].
- 2026-12-20: Added "Shorts format" (classification is by format; #shorts showed no consistent effect across two niches) and "Three-channel notes" from the first weekly trend scan (89 + 87 US Shorts). Weekly scans now run automatically; history lives in `docs/爆款趨勢與最佳紀錄.md`.
- 2027-01-01: IG caption section rewritten for live Reels (official ranking notes, 5-hashtag limit, fixed lines tested weekly by `iglab`). The style advice is still [unverified]: none of our own Reels has data yet.
- 2026-12-18: Cleanup. Every rule tagged [data] / [unverified] / [policy]. Checked against the 2026-12-17 research (60 US Shorts): "not a question" and title length confirmed; "you/your" and "a number" made [unverified] (top-quartile titles rarely use them); IG marked paused; removed the claim that research and the weekly review rewrite this file automatically (they don't).
- 2026-12-15: Title length tightened to 35–50 characters to match the QC lint (phones truncate longer titles).
- 2026-12-15: First version. Research: 3 queries, 73 US Shorts (last 365 days, region US, language en). Non-English titles in the results (Indonesian, Hindi, Uzbek) were ignored for title rules.
