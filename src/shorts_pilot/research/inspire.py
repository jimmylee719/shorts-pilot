"""靈感：每天自動抓同主題爆紅 Shorts 排行、寵物類熱門影片，再請 Claude 看完提出幾個我們能做的主題。

- 只用 YouTube Data API（官方，youtube.readonly）；不爬網站、不下載別人的影片，縮圖直接連 YouTube 的圖。
- 配額：每個關鍵字約 110–150 單位（search.list 100 + 每個頻道算中位數約 3）；熱門影片 1 單位。
  剩下的配額不夠留 2 次上傳時就不抓。一天最多自動抓一次。
- 結果存在 DATA/inspire.json，控制台「靈感」分頁讀這份。
- 關鍵字在 config/niche.yaml 的 inspire.queries；沒寫就用預設。
"""
import datetime as dt
import json
import os
import threading

from ..paths import DATA

PATH = os.path.join(DATA, "inspire.json")
DEFAULT_QUERIES = ["cat facts", "why do cats", "cat behavior explained"]
MAX_QUERIES = 4
PER_QUERY = 15
RUN = {"running": False, "msg": None}
_lock = threading.Lock()


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PATH)


def load():
    return _load()


def settings():
    from ..pipeline import variety
    cfg = variety.profile().get("inspire") or {}
    q = [x for x in (cfg.get("queries") or DEFAULT_QUERIES) if isinstance(x, str) and x.strip()][:MAX_QUERIES]
    return {"queries": q, "region": cfg.get("region", "US"), "lang": cfg.get("lang", "en"),
            "days": int(cfg.get("days", 90)), "auto": bool(cfg.get("auto", True)), "hour": int(cfg.get("hour", 6))}


def estimate(n_queries):
    """大概會花多少配額單位（給介面顯示）。"""
    return n_queries * 150 + 2


def due(hours=20):
    d = _load()
    if not d.get("fetched_at"):
        return True
    return dt.datetime.now() - dt.datetime.fromisoformat(d["fetched_at"]) > dt.timedelta(hours=hours)


THUMBS = os.path.join(DATA, "thumbs")
VID = __import__("re").compile(r"[A-Za-z0-9_-]{11}")


def thumb(vid):
    """YouTube 縮圖存在本機（DATA/thumbs/<影片ID>.jpg），控制台從這裡讀；只收合法影片 ID、只連 i.ytimg.com。"""
    import urllib.request
    if not VID.fullmatch(vid or ""):
        return None
    p = os.path.join(THUMBS, vid + ".jpg")
    if not os.path.exists(p):
        os.makedirs(THUMBS, exist_ok=True)
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", timeout=10) as r:
                if not (r.headers.get("Content-Type") or "").startswith("image/"):
                    return None
                data = r.read(2_000_000)
        except OSError:
            return None
        with open(p + ".tmp", "wb") as f:
            f.write(data)
        os.replace(p + ".tmp", p)
    return p


def _lang_ok(title, lang):
    """英文頻道只留標題大多是拉丁字母的片（排行常混進印地語、孟加拉語）。"""
    if not lang.startswith("en"):
        return True
    letters = [c for c in title if c.isalpha()]
    return not letters or sum(c.isascii() for c in letters) / len(letters) >= 0.8


def _short(v):
    """search 結果 → 介面要的欄位。"""
    vid = v["url"].rsplit("/", 1)[-1]
    return {"id": vid, "url": v["url"], "title": v["title"], "channel": v["channel"], "views": v["views"],
            "likes": v["likes"], "comments": v["comments"], "multiple": v["multiple"], "seconds": v["seconds"],
            "published_at": v["published_at"], "subscribers": v["subscribers"],
            "thumb": f"/api/thumb?id={vid}"}


def _trending(yt, region):
    """寵物與動物類（分類 15）現在的熱門影片，只留 3 分鐘以內的。1 單位。"""
    from ..analytics import quota
    from .viral import _secs
    r = yt.videos().list(part="snippet,statistics,contentDetails", chart="mostPopular", regionCode=region,
                         videoCategoryId="15", maxResults=50).execute()
    quota.spend("videos.list")
    out = []
    for v in r.get("items", []):
        secs = _secs(v["contentDetails"].get("duration"))
        if secs is None or secs > 180:
            continue
        sn, st = v["snippet"], v["statistics"]
        if not _lang_ok(sn["title"], region.lower() == "us" and "en" or ""):
            continue
        out.append({"id": v["id"], "url": f"https://youtube.com/shorts/{v['id']}", "title": sn["title"],
                    "channel": sn["channelTitle"], "views": int(st.get("viewCount", 0)),
                    "likes": int(st.get("likeCount", 0) or 0), "comments": int(st.get("commentCount", 0) or 0),
                    "multiple": None, "seconds": secs, "published_at": sn["publishedAt"], "subscribers": None,
                    "thumb": f"/api/thumb?id={v['id']}"})
    return out


def refresh(channel=None, queries=None, log=print):
    """抓排行與熱門，存檔後請 Claude 想靈感。回傳存好的資料。配額不夠就丟 RuntimeError。"""
    from ..analytics import quota
    from ..publish import youtube as ytmod
    from .viral import search
    from .. import settings as _settings
    channel = channel or _settings.default_channel()
    cfg = settings()
    qs = (queries or cfg["queries"])[:MAX_QUERIES]
    need = estimate(len(qs)) + quota.upload_cost() * 2
    if quota.remaining() < need:
        raise RuntimeError(f"今天的 YouTube 配額只剩 {quota.remaining()}，要留給上傳，靈感明天再抓")
    yt = ytmod._client(channel)
    ranks = []
    for q in qs:
        path = search(q, max_results=PER_QUERY, days=cfg["days"], region=cfg["region"], lang=cfg["lang"],
                      channel=channel, log=log)
        with open(path, encoding="utf-8") as f:
            vids = json.load(f)["videos"]
        quota.spend("channels.list", n=len({v["channel"] for v in vids}) * 3, channel=channel)  # 算頻道中位數的讀取
        ranks.append({"query": q, "videos": [_short(v) for v in vids if _lang_ok(v["title"], cfg["lang"])]})
    if queries:  # 自己查的關鍵字：加在最前面，保留原本的排行
        ranks += [r for r in _load().get("ranks", []) if r["query"] not in qs][:5]
    try:
        trending = _trending(yt, cfg["region"])
    except Exception as e:  # 熱門清單某些地區沒有這個分類，不影響排行
        log(f"熱門影片抓不到：{type(e).__name__}: {e}")
        trending = []
    d = {"fetched_at": dt.datetime.now().isoformat(timespec="seconds"), "region": cfg["region"],
         "days": cfg["days"], "ranks": ranks, "trending": trending, "ideas": [], "ideas_error": None}
    _save(d)
    log(f"靈感：{len(qs)} 個關鍵字、{sum(len(r['videos']) for r in ranks)} 支排行、{len(trending)} 支熱門")
    try:
        d["ideas"] = ideas(d, log=log)
    except Exception as e:
        d["ideas_error"] = f"{type(e).__name__}: {e}"
        log(f"Claude 想靈感失敗：{d['ideas_error']}")
    _save(d)
    return d


def run_bg(channel=None, queries=None, log=print):
    """在背景抓一次（控制台按鈕、引擎每天一次都走這裡）；已經在抓就回 False。"""
    if not _lock.acquire(blocking=False):
        return False
    RUN.update(running=True, msg=None)

    def go():
        try:
            d = refresh(channel, queries, log=log)
            RUN["msg"] = {"ok": True, "text": f"更新好了：{sum(len(r['videos']) for r in d['ranks'])} 支爆紅排行、"
                                              f"{len(d['trending'])} 支熱門、{len(d['ideas'])} 個靈感"}
        except Exception as e:
            RUN["msg"] = {"ok": False, "text": f"沒抓成：{e}"}
            log(f"靈感更新失敗：{type(e).__name__}: {e}")
        finally:
            RUN["running"] = False
            _lock.release()
    threading.Thread(target=go, daemon=True).start()
    return True


def _pool(d, n=40):
    """排行裡倍數最高的影片（去重），給 Claude 看。"""
    seen, out = set(), []
    for v in sorted((v for r in d.get("ranks", []) for v in r["videos"]),
                    key=lambda v: (v["multiple"] or 0, v["views"]), reverse=True):
        if v["id"] not in seen:
            seen.add(v["id"])
            out.append(v)
    return out[:n]


def ideas(d, count=6, log=print, ask=None):
    from ..engine import planner, schedule
    from ..pipeline import variety
    from ..providers.brain import ask_json, load_schema
    ask = ask or ask_json
    pool = _pool(d)
    if not pool:
        return []
    prof = variety.profile()
    done = planner._done_topics()
    queued = [t["topic"] for t in schedule.topics()]
    lines = "\n".join(f"{i}. [{v['multiple'] or '?'}x their channel median, {v['views']:,} views] {v['title']}"
                      for i, v in enumerate(pool, 1))
    pillars = "\n".join(f"- {p['id']}: {p['name']}" for p in prof.get("pillars", []))
    prompt = f"""You find video ideas for a YouTube Shorts channel by studying what is working right now.

Channel: {prof.get('niche')}
Audience: {prof.get('audience')}
Pillars:
{pillars}

Shorts in our niche that beat their own channel's usual views (numbered):
{lines}

Already made or queued (do NOT repeat these or close variants):
{chr(10).join('- ' + t for t in (done + queued)[:100]) or '- (none)'}

Give {count} topics our channel could make. Rules:
- Learn the pattern (the question people care about, the surprise, the hook), never copy a title, never name a creator or brand.
- Each topic is one specific question or claim, in English, answerable in 30–45 seconds with checkable science or vet consensus. No medical diagnosis or treatment advice.
- why: one short sentence in Traditional Chinese (zh-Hant) explaining what made you pick this. Describe the inspiring videos by their subject (e.g. 「尾巴語言那支破千萬觀看」), never by their list number.
- inspired_by: the numbers of up to 3 videos above that inspired it.
Output JSON only."""
    out = ask(prompt, load_schema("inspire_ideas.v1.json"), retries=1, timeout=300, model="sonnet", purpose="inspire")
    res = []
    for it in out["ideas"]:
        t = it["topic"].strip()
        if planner.too_similar(t, done + queued + [r["topic"] for r in res]):
            log(f"靈感跳過（跟做過或清單裡的太像）：{t}")
            continue
        refs = [pool[i - 1] for i in it.get("inspired_by", []) if 0 < i <= len(pool)]
        res.append({"topic": t, "pillar": it["pillar"], "angle": it["angle"], "why": it["why"],
                    "refs": [{"title": r["title"], "url": r["url"], "thumb": r["thumb"], "multiple": r["multiple"]} for r in refs]})
    log(f"Claude 提了 {len(res)} 個靈感")
    return res
