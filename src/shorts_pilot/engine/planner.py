"""每週選題：請 Claude 依頻道定位想出新主題，避開做過的和清單裡已經有的，加進主題清單。

- 依據：config/niche.yaml（定位、觀眾、主題支柱）、最近做過的片、主題清單、最新一份週檢討的結論、觀眾留言裡在問的主題。
- 不花 YouTube 配額（不做爆紅調查；要調查請自己跑 shorts-pilot research）。
- 跟做過的或清單裡的主題太像（字面相似度 ≥ 0.75）就不加。
"""
import difflib
import glob
import os
import re

from ..paths import SOCIAL_HOME
from . import schedule

SIMILAR = 0.75


def _norm(t):
    return re.sub(r"[^a-z0-9一-鿿 ]+", " ", (t or "").lower()).strip()


def too_similar(topic, existing):
    a = _norm(topic)
    return any(difflib.SequenceMatcher(None, a, _norm(e)).ratio() >= SIMILAR for e in existing if e)


def _done_topics(limit=80):
    from ..panel import library
    out = []
    for e in library.scan()[:limit]:
        out += [e.get("topic"), e.get("title")]
    return [t for t in out if t]


def _review_summary(max_chars=1500):
    files = glob.glob(os.path.join(SOCIAL_HOME, "週檢討", "*.md"))
    if not files:
        return ""
    with open(max(files, key=os.path.getmtime), encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"## 這週的結論\n(.*?)(\n## |\Z)", text, re.S)
    return (m.group(1) if m else "").strip()[:max_chars]


def prompt(count, prof, done, queued, review, viewers=""):
    pillars = "\n".join(f"- {p['id']}: {p['name']}" for p in prof.get("pillars", []))
    return f"""You plan topics for a YouTube Shorts channel.

Channel: {prof.get('niche')}
Audience: {prof.get('audience')}
Content pillars (spread the topics across them, roughly evenly):
{pillars}

Already made (do NOT repeat these or close variants):
{chr(10).join('- ' + t for t in done[:80]) or '- (none yet)'}

Already waiting in the topic list (do NOT repeat):
{chr(10).join('- ' + t for t in queued) or '- (empty)'}

What last week's review concluded (use it to lean toward what worked; may be empty):
{review or '(no review yet)'}

What viewers asked for in comments (prefer these when they fit the channel; may be empty):
{viewers or '(no viewer requests yet)'}

Give {count} new topics. Rules:
- Each topic is one specific question or claim a curious owner would search, written in English, e.g. "Why cats knead soft blankets".
- Concrete and answerable in 30–45 seconds with real, checkable science or vet consensus. No medical diagnosis or treatment advice.
- No trend-chasing, no other creators' names, no brands.
- pillar is one of the pillar ids above; angle is one sentence on the surprising point the video will make.
Output JSON only."""


def plan(count=7, log=print, ask=None):
    """想 count 個主題並加進清單；回傳加進去的主題。"""
    from ..pipeline import variety
    from ..providers.brain import ask_json, load_schema
    ask = ask or ask_json
    prof = variety.profile()
    done = _done_topics()
    queued = [t["topic"] for t in schedule.topics()]
    from ..analytics import comments
    out = ask(prompt(count, prof, done, queued, _review_summary(), comments.planner_hint()), load_schema("topic_plan.v1.json"),
              retries=1, timeout=300, model="sonnet", purpose="topic-plan")
    added = []
    for item in out["topics"]:
        t = item["topic"].strip()
        if too_similar(t, done + queued + added):
            log(f"跳過（跟做過或清單裡的太像）：{t}")
            continue
        try:
            schedule.add_topic(t, source="plan")
            added.append(t)
        except ValueError as e:
            log(f"跳過：{t}（{e}）")
        if len(added) >= count:
            break
    log(f"加進主題清單 {len(added)} 個")
    return added
