<div align="center">

# 🎞️ shorts-pilot

### Run several YouTube Shorts channels on autopilot from one Mac

Finds topics → builds 3D scenes → makes videos overnight → **up to 19 automatic checks, with self-repair** → schedules uploads → learns from the data

![Apple Silicon](https://img.shields.io/badge/Apple%20Silicon-16GB-black?logo=apple)
![Local](https://img.shields.io/badge/media%20generation-100%25%20local-2ea44f)
![YouTube](https://img.shields.io/badge/YouTube-official%20API-red?logo=youtube)
![Models](https://img.shields.io/badge/models-Apache--2.0%20%2F%20MIT-blue)
![License](https://img.shields.io/badge/code-MIT-green)
![Claude Code](https://img.shields.io/badge/brain-Claude%20Code-d97757)

**[中文](README.md)** ・ **[Install guide (Chinese)](docs/INSTALL.md)** ・ **[Detailed setup (Chinese)](docs/安裝與設定教學.md)** ・ **[Panel manual (Chinese)](docs/控制台使用手冊.md)**

![Control panel home](docs/img/panel-home.png)

</div>

> The documentation is written in Traditional Chinese. Every step in it is a command you can paste into Terminal, so it can be followed with a translator. The quick start below is enough to get a first video.

## What it runs today

The author uses it to run English channels, produced and uploaded every night:

| Channel | Content | Where the picture comes from | Max per night |
|---|---|---|---|
| **Wrecktonic** | Physics simulations: wrecking balls, growing dominoes, balloons lifting a cabin, plus a weekly "AI learns one thing" episode (a small robot really trained from scratch) (music and effects only) | Blender physics; captions only state measured results | 2 |
| **Slicepedia** | Machines cut open (locks, engines, zippers) and invisible systems such as AI models | Blender models built in code from public sources, one fixed male narrator | 2 |
| **Colossal Versus** | Epic 3D comparison films: real, public-domain fiction and virtual things on one ruler | Blender models built in code, 16:9, 1080p60 | 2 long films per week, each followed the next day by a vertical teaser Short |
| **Clue English Stories** (in preparation) | English mystery stories where one small word is both the clue and the grammar lesson; level B1 (about PTE 43–58), for learners and families | Local AI stills animated in code with phoneme lip sync, learning cards, Traditional Chinese caption track | 2 long films per week (under 5 minutes), each followed by a vertical Short |

Public Shorts are also posted to **Instagram** as Reels through Buffer's official API, one account per channel, each at its own hour.

A day, in Taiwan time:

| Time | What happens | Run by |
|---|---|---|
| 00:00 | Pick videos from each channel's bank, make them, check them, upload as private with a scheduled publish time | background engine |
| On failure | Re-voice the misread line; if that is not enough, Claude finds the cause, fixes it and the video is remade | engine + Claude Code |
| 01:00 | Continue the current English story: script, grammar-level check, storyboard, voices, lip sync, review | Claude scheduled task |
| Every 30 min | Retry failed uploads, check that each channel has uploaded today, first comment and keyword replies | engine |
| 08:00, 16:00, 19:00 | Pick a topic from trends, comments or the topic bank and build one new 3D scene; it must score at least as high as the channel's best so far and pass every check to enter the bank | Claude scheduled task |
| 04:00, 13:00, 21:00 | Continue the current 3D comparison film; its models and motion must beat the previous best scores; then make a vertical teaser Short that goes public the day after the film | Claude scheduled task |
| Wed, Sat, Sun 07:10 | Once the film is public, set it as the teaser's "Related video" so viewers can tap through | Claude scheduled task + built-in browser |
| 09:00 | Telegram report: last night's results, stats, bank level | engine |
| 16:30 | Scan breakout Shorts for each channel | engine |
| Mon 17:30 | Compare title styles and film traits on real YouTube data; test one title change and one film change per channel each week | engine |
| Weekly | Move rebuildable working files of published videos to the Trash; finished videos, voices and models are never touched | engine |
| Mon 18:00 | Review trends plus own YouTube and Instagram data, update the copy playbook and unpublished titles; fill missing search phrases in a channel's description and keywords (at most once per 28 days, can be undone) | Claude scheduled task |

Production tasks run one after another: each works until the next one starts, saves its progress and hands over. Every channel and Instagram account has its own publishing hour, enforced by a test.

If a channel has not uploaded yet that day, another video from its bank is made instead. At least two videos are held back for the following days when the bank is thin. If the bank is empty, nothing is posted and you are told; substandard videos are never used as filler. Everything is set in [`resources/channels.yaml`](resources/channels.yaml); pausing a channel or choosing 1 or 2 videos per night is a button in the control panel and in Telegram (`/channels`).

You can also just give it a topic and get one finished video on your desktop, not uploaded.

## Why

- **Everything is generated on your Mac.** 3D renders, images, motion, voice and music are made locally through [AI Studio (local-aI-generated)](https://github.com/jimmylee719/local-aI-generated). No paid cloud generation; 16GB of memory is enough. Scripts, scene code and repairs use Claude Code, which needs a Pro or Max plan and a connection.
- **Stable, realistic motion.** Motion prompts follow AI Studio's repeatedly tested "perfect cat" recipe (subject frozen mid-action, small part-by-part movement, identity and light locked), every clip is colour-locked back to its start image to remove the opening colour jump, and gentle touching shots are frame-interpolated to 1.5× slow motion.
- **Fully automatic, but it does not post junk.** Every video must pass 18 automatic checks (19 for Blender scenes) before upload: format, loudness, asset licences, AI disclosure, frozen or black frames, similarity to recent videos, and a word-by-word transcription check of the voice-over. One failure blocks the upload and starts an automatic repair, up to four per video per day, without loosening the checks.
- **It verifies real results.** After upload it reads back YouTube's state, confirms the AI-disclosure flag from the API response and keeps a daily API-quota ledger.
- **It does not repeat itself.** A scene is published once, and a subject that has already been the star of a video is blocked by code, across channels. Hits are studied for why they worked, then applied to a new subject. A clearly weaker publishing slot is replaced automatically.
- **Long films get their own trailer.** Each film is paired with one 15–40 second vertical Short: the same 3D scene re-rendered in 9:16, numbers revealed only when the narrator says them, results side by side at the end, 12 checks before upload.
- **It learns from data.** A weekly review uses YouTube Analytics (views versus the channel median, 3-second hold, half-way and end retention) and names the one thing to fix next; the topic planner reads it.
- **Phone and desktop.** Commission videos from Telegram and receive the result there, or use the local control panel: browse your library like a Shorts feed, upload a finished video (always private) or move it to the Trash, and filter, search or clear the job, activity and system logs.
- **Commercially usable and auditable.** Apache-2.0 and MIT models only. Each video gets a `provenance.json` recording the model, licence and prompt for every asset.
- **No secrets on disk.** All credentials live in the macOS Keychain. The control panel listens on 127.0.0.1 only.

## Quick start

You need an Apple Silicon Mac with 16GB or more, about 80GB of free disk, [Homebrew](https://brew.sh) and [Claude Code](https://claude.com/claude-code) logged in with a Pro or Max plan.

```bash
git clone https://github.com/jimmylee719/shorts-pilot.git ~/AI_Project/shorts-pilot
cd ~/AI_Project/shorts-pilot
zsh scripts/install.sh --check       # what this Mac is missing
zsh scripts/install.sh --studio      # installs AI Studio (~60GB, asks first) and shorts-pilot, then runs the health check
.venv/bin/shorts-pilot make "Why cats knock things off tables" --motion kenburns   # first test video, not uploaded (~15 min)
.venv/bin/shorts-pilot panel --open  # control panel at http://127.0.0.1:8791
```

Next steps: connect YouTube (Google Cloud project, OAuth client, `shorts-pilot auth youtube`), Telegram (`shorts-pilot auth telegram`), background services (`scripts/install-bot-service.sh`, `scripts/install-panel-service.sh`), a Dock button (`scripts/make-app.sh`) and a daily schedule (`shorts-pilot schedule set`). For several channels on full autopilot, set up `resources/channels.yaml` and up to four Claude app scheduled tasks. See [docs/INSTALL.md](docs/INSTALL.md) sections 4–8.

## How a video is made

```
topic
 ├─ 1. research   YouTube Data API: what similar Shorts outperform their channel median
 ├─ 2. script     Claude Code fills a JSON schema (hook, beats, visuals, title, description, search queries, sources)
 ├─ 3. rotation   least-recently-used format and visual style from config/niche.yaml
 ├─ 4. generate   local AI Studio (ComfyUI): Z-Image-Turbo, FastWan2.2 5B image-to-video at 704×1280 (tested prompt recipe + colour lock), VoxCPM2 narration (one fixed AI-made voice; lines with uneven pitch are re-recorded automatically), ACE-Step 1.5
 │                or Blender 3D animation (--motion blender): approved rigged models from resources/blender_models.yaml,
 │                rendered 9:16 by AI Studio's blender_shot.py; CC BY credits are added to the description automatically
 │                or a Blender scene template (--motion scene): a whole procedurally modelled short (layer-by-layer build,
 │                3D exploded view) from AI Studio tools/3d/scenes/, rendered once and reused; narration editable per line
 ├─ 5. edit       ffmpeg: 1080×1920, burned English subtitles, mix, -14 LUFS
 ├─ 6. QC         18 checks (19 for scenes); any failure blocks upload
 ├─ 7. upload     official API: private or scheduled, thumbnail, zh-Hant caption track, AI disclosure
 └─ 8. review     YouTube Analytics: multiple, 3-second hold, half-way, end
```

## Ways to use it

- **Control panel** (`http://127.0.0.1:8791`, or the Dock button). A left-hand menu follows the order of the work, one colour per stage:

  | Stage | Pages | What they show |
  |---|---|---|
  | | Home | the current video and its step, things that need attention, a 24-hour timeline of every automated job, each channel's progress, and a chat box where Claude can only choose from fixed actions that you confirm |
  | Topics | Inspiration, Bank | breakout Shorts ranked by multiple of channel median, topic ideas, finished scenes waiting to be published, open topics, what viewers ask in comments |
  | Production | Make, Long films, Library | start an extra video, the eight stages of the current long film and its judge scores, browse and rate videos, redo one AI beat |
  | Publishing | Channels, Schedule | subscribers, views, monetisation progress, pause a channel or set 1 or 2 videos per night, a two-week calendar |
  | Learning | Stats, Lessons | views and multiples, sorted viewer comments, weekly reviews, title and film experiments, score history, automatic repairs |
  | Checks | Live map, Logs, System | whether each step has really run, full job logs, the public-posting master switch, health check |

  The interface is in Traditional Chinese. Screenshots of every page: [panel manual](docs/控制台使用手冊.md).
- **Telegram:** `/make`, `/fast`, `/status`, `/cancel`, `/topic`, `/plan`, `/channels` (pause a channel or set 1 or 2 videos per night), `/schedule on|off`, `/stats`, `/review`, `/quota`, or plain text such as "make one every night at 1am".
- **Command line:** `shorts-pilot make | youtube upload | review | research | trends | scenes | topics | schedule | panel | bot | doctor`.

For nightly multi-channel production, edit [`resources/channels.yaml`](resources/channels.yaml), [`resources/scenes.yaml`](resources/scenes.yaml) and [`resources/topic_bank.yaml`](resources/topic_bank.yaml); the daily jobs are Claude skills in [`.claude/skills/`](.claude/skills), run as Claude app scheduled tasks. For topic-based videos, edit [`config/niche.yaml`](config/niche.yaml): niche, audience, topic pillars, narrative formats and visual styles. Add `--lang zh` for Chinese videos.

## Rules

- Code is MIT. Models and third-party tools keep their own licences, listed in [docs/工具與技能清單.md](docs/工具與技能清單.md) and [resources/registry.yaml](resources/registry.yaml).
- Official APIs only: YouTube Data API v3, YouTube Analytics API v2 and the Telegram Bot API. No scraping and no downloading other people's videos.
- When writing scripts, planning topics or reading Telegram messages, Claude runs with all tools and plugins disabled and may only return JSON, so instructions hidden in a topic cannot act on your computer.
- Automatic repair and the scheduled tasks are the exception: they change code, so they can edit files, run tests, commit and push. Repair is limited to the tools listed in `pipeline/repair.py` and cannot upload videos.
- Test on a test channel first.

## What it recovers from by itself

- Failed checks, crashes and stuck renders: Claude finds the cause, fixes it and remakes the video (up to 4 tries per scene per day); another video from the bank fills the slot.
- Upload quota or network errors: retried every 30 minutes. Crashed services are restarted by macOS and resume unfinished work.
- Memory-heavy programs queue machine-wide, one at a time. The engine's Claude calls stop at a daily token budget (200,000 by default) and continue the next day; nightly scene videos do not need them.
- Render leftovers (about 4 GB per long film) go to the Trash weekly: Shorts after 7 days, long films 2 days after they go public. Finished videos, models and copy stay.
- **You are still needed** to empty the Trash, after a power cut or reboot (log in to the Mac and keep the Claude app open) and when a Claude or YouTube login expires.

## Limits

- YouTube has no API for a Short's "Related video", and only public videos can be picked, so a Claude scheduled task sets it in the built-in browser, which must stay signed in to YouTube.
- YouTube only for now. The Instagram Reels code exists but is paused.
- AI motion clips are about 4 seconds long and garble on-screen text, so all text is added in post.
- Each AI motion clip takes 10–14 minutes at 704×1280 (a full video 1.5–2 hours). Set `content: {clip_size: "544x960"}` in `config/settings.yaml` for twice the speed and less detail.
- Painted-on effects (holograms, transparency) fade within seconds; very dark shots can look slightly grey after colour lock.
- The quality gates catch format and obvious errors; whether a video is good still needs a human eye.
- About 4 uploads a day fit the default YouTube API quota of 10,000 units per Google Cloud project; the author uses one project per channel.
- New scenes and the weekly review are Claude app scheduled tasks: the app must be open and the Mac awake, and they use your Claude plan's allowance. If they stop, the video bank runs dry.
