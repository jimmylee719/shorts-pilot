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

1. **Curiosity statement about the viewer's own pet/life, not a question by default. [data]**
   - Patterns that over-performed: "What Your Cat's Tail Is Really Saying", "Your cat doesn't see you as a human", "Cats Knead Because of This", "Why Snakes Can't Beat Cats", "Before Getting a Maine Coon, Watch This".
   - Evidence: 2026-12-15 research, 73 US Shorts — 9 titles were questions (2 of the top-quartile 17). Confirmed 2026-12-17: 60 US Shorts ("cat facts", "why do cats", "cat behavior explained", "cat zoomies"), 6 questions (1 of the top-quartile 13). "Why …" works as a statement without the question mark.
2. **Use "you / your" to put the viewer in the title. [unverified]**
   - Only about a quarter of titles use it, and 4 of the top quartile in both samples (2026-12-15: 4/17, 2026-12-17: 4/13). Use it when it fits; it is not required.
3. **One concrete hook word:** a named breed/body part or a surprising claim ("tail", "13-hour flight"). No vague adjectives. **[unverified]**
   - Numbers in particular are not supported: 1 of 17 and 2 of 13 top-quartile titles had a digit. Don't force a number in.
4. **Length: 35–50 characters of title text [data]**; optionally 1 emoji (🐈 🙀 🐱) and at most 1–2 hashtags. Total ≤ 100.
   - Evidence: median title text 36 characters (2026-12-15) and 39 (2026-12-17); top quartile 37–38. Longer gets cut off on phones; the QC lint warns above 50.
5. **Never:** clickbait the video doesn't deliver, ALL CAPS words, numbers not in the video, "shocking", "you won't believe". **[policy]**

## Shorts format [policy]

- YouTube makes a video a Short by format, not by hashtag: uploaded after 2024-10-15, vertical or square, up to 3 minutes (YouTube Help answer/15424877, checked 2026-12-20). Our videos are 1080×1920 and 15–60 s; QC blocks anything else. After a video goes public, `chanstats` checks that `/shorts/<id>` is not redirected to `/watch`, and the daily report warns if it is.
- `#shorts` is optional. **[data]** 2026-12-20 trend scan: top-quartile use was 73% vs 54% overall for 3D how-it-works, but 19% vs 38% for game devlogs. No consistent effect. It may go in the description hashtags; never sell it as a growth trick.

## Three-channel notes (Impact Lab / How It Works 3D / AI Builds a Game)

Weekly numbers and history: `docs/爆款趨勢與最佳紀錄.md`. The cat-channel rules above were researched on cat Shorts; for these channels they are only a starting point.
- **Impact Lab [unverified]:** first scan 2026-12-21 (99 US Shorts): the top quartile used *fewer* digits (12% vs 34%) and *fewer* "vs" (29% vs 43%), more questions (38% vs 28%) and more emoji (75% vs 59%); 34–61 characters, median length 24.5 s. Our library titles are all "N kg vs N kg vs N kg". One week of other people's videos is not enough to rewrite them. Trying: the next not-yet-uploaded variant keeps its numbers but becomes a question (e.g. "…: which one tips the tower?"); uploaded videos stay as they are.
- **How It Works 3D [unverified]:** top-quartile titles lean to a plain question about the mechanism (41% vs 37–38% overall in both scans, a small gap), 38–63 characters; common words "how … works", "inside", "engine". Trying: our next template title ends with "?".
- **AI Builds a Game [unverified]:** questions were clearly more common in the top quartile in both scans (19% vs 11% on 12-20, 27% vs 12% on 12-21). The number signal did not hold (52% vs 46%, then 45% vs 47%). Real numbers from the build are still fine when they are the hook; they are no longer the reason. Trying (unchanged, one variable): the next devlog title includes one real number; questions come after that test.
- **All three [unverified], week 1 of 3:** questions were more common in the top quartile in all three niches on 2026-12-21. Becomes a multi-week trend observation only after three weeks in the same direction; still not [data] until our own videos show it.
- **All three [policy]:** a number in the title must be in the video; no ALL CAPS words, even when the trend shows them.

## Description

1. **Line 1:** restate the title as a searchable sentence (what people type into search), e.g. "Why do cats push things off tables? Here are 3 reasons backed by science." **[unverified]**
2. **Lines 2–4:** one key point per line. **[unverified]**
3. **Sources:** "Sources:" followed by URLs whenever the video cites research or numbers. **[policy]**
4. **AI line (always):** "Visuals and voice in this video are AI-generated." **[policy]**
5. **Last line:** 3–5 hashtags: topic + format + audience, e.g. `#catfacts #catbehavior #catlovers`. The first 3 show above the title. **[unverified]**

## Tags

- Weak signal (YouTube's own guidance); 8–15 tags, for disambiguation and spelling variants. **[policy]**
- Mix: exact topic ("cat knocking things off table"), broad ("cat behavior", "cat facts"), variants ("cats", "kitty"), audience ("cat owners"). **[unverified]**
- No unrelated trending terms (against YouTube policy). Avoid kids-content tags — our videos are not made for kids. **[policy]**

## IG caption (IG is paused)

- IG is paused since 2026-12 (the Meta account is restricted, so the official API can't be used). The pipeline still writes an IG caption into `文案.md`, but nothing is posted.
- Style: hook first line; 3–6 short lines ending with an easy question; max 5 hashtags. **[unverified]**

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

- 2026-12-21: First weekly review with all three channels (Impact Lab 99, How It Works 91, AI Builds 88 US Shorts). Added Impact Lab notes (fewer digits and "vs" in the top quartile); AI Builds number signal weakened (did not repeat), question signal repeated; cross-channel question observation started (week 1 of 3). Our own videos have been public under a day, so no rule moved to [data].
- 2026-12-20: Added "Shorts format" (classification is by format; #shorts showed no consistent effect across two niches) and "Three-channel notes" from the first weekly trend scan (89 + 87 US Shorts). Weekly scans now run automatically; history lives in `docs/爆款趨勢與最佳紀錄.md`.
- 2026-12-18: Cleanup. Every rule tagged [data] / [unverified] / [policy]. Checked against the 2026-12-17 research (60 US Shorts): "not a question" and title length confirmed; "you/your" and "a number" made [unverified] (top-quartile titles rarely use them); IG marked paused; removed the claim that research and the weekly review rewrite this file automatically (they don't).
- 2026-12-15: Title length tightened to 35–50 characters to match the QC lint (phones truncate longer titles).
- 2026-12-15: First version. Research: 3 queries, 73 US Shorts (last 365 days, region US, language en). Non-English titles in the results (Indonesian, Hindi, Uzbek) were ignored for title rules.
