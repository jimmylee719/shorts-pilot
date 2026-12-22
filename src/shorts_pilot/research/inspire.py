"""靈感：每個經營中的頻道各自抓同主題爆紅 Shorts 排行、同分類熱門影片，再請 Claude 照那個頻道的定位提出能做的主題。

- 只用 YouTube Data API（官方，youtube.readonly）；不爬網站、不下載別人的影片，縮圖直接連 YouTube 的圖。
- 配額：每個關鍵字約 110–150 單位（search.list 100 + 每個頻道算中位數約 3）；熱門影片 1 單位。
  剩下的配額不夠留 2 次上傳時就不抓。一天最多自動抓一次。
- 結果存在 DATA/inspire.json（{"channels": {頻道代號: 一份結果}}），控制台「靈感」分頁可切頻道看。
- 關鍵字、分類、定位都跟著頻道走（2026-12-22 使用者：靈感要照各頻道主題找，以後開新頻道也一樣）：
  resources/channels.yaml 每個頻道的 trends（前 4 個當關鍵字）、category（熱門影片的分類）、about（給 Claude 的定位）。
  開新頻道只要在 channels.yaml 寫好這三項，靈感就會自動照那個頻道找。地區、語言、天數、自動時間在 config/niche.yaml 的 inspire。
"""
import datetime as dt
import json
import os
import threading

from ..paths import DATA

PATH = os.path.join(DATA, "inspire.json")
DEFAULT_QUERIES = ["physics simulation", "how it works 3d animation", "godot devlog"]
MAX_QUERIES = 4
PER_QUERY = 25     # 和 trends.py 一樣：兩邊共用同一次搜尋
RUN = {"running": False, "msg": None}
_lock = threading.Lock()
_file_lock = threading.Lock()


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


def channels():
    """有靈感可抓的頻道：經營中、channels.yaml 有寫 trends 關鍵字的，依設定檔順序。"""
    from ..engine import channels as chs
    act = set(chs.active())
    return [c for c, v in (chs.config().get("channels") or {}).items() if c in act and v.get("trends")]


def load(code=None):
    """某個頻道的靈感（沒指定就第一個頻道）；舊版只有一份、沒分頻道的資料當作沒抓過。"""
    d = _load().get("channels") or {}
    code = code or (channels() or [None])[0]
    return d.get(code) or {}


def settings(code=None):
    from ..engine import channels as chs
    from ..pipeline import variety
    cfg = variety.profile().get("inspire") or {}
    ch = chs.channel(code) if code else {}
    q = [x for x in (ch.get("trends") or cfg.get("queries") or DEFAULT_QUERIES)
         if isinstance(x, str) and x.strip()][:MAX_QUERIES]
    return {"queries": q, "region": cfg.get("region", "US"), "lang": cfg.get("lang", "en"),
            "days": int(cfg.get("days", 30)), "auto": bool(cfg.get("auto", True)), "hour": int(cfg.get("hour", 6)),
            "category": str(ch.get("category") or "28"), "name": ch.get("name", code or ""), "about": ch.get("about", "")}


def estimate(n_queries):
    """大概會花多少配額單位（給介面顯示）。"""
    return n_queries * 150 + 2


def due(code, hours=20):
    d = load(code)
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


def _trending(yt, region, category="28", channel=None):
    """頻道所屬分類（channels.yaml 的 category，例如 28 科技、20 遊戲）現在的熱門影片，只留 3 分鐘以內的。1 單位。"""
    from ..analytics import quota
    from .viral import _secs
    r = yt.videos().list(part="snippet,statistics,contentDetails", chart="mostPopular", regionCode=region,
                         videoCategoryId=str(category), maxResults=50).execute()
    quota.spend("videos.list", channel=channel)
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


def refresh(code, queries=None, log=print, fresh=True):
    """抓這個頻道的排行與熱門，存檔後請 Claude 照這個頻道的定位想靈感。回傳這個頻道存好的資料。配額不夠就丟 RuntimeError。
    用這個頻道自己的 YouTube 授權和配額。"""
    from ..analytics import quota
    from ..publish import youtube as ytmod
    from .viral import search
    cfg = settings(code)
    qs = (queries or cfg["queries"])[:MAX_QUERIES]
    need = estimate(len(qs)) + quota.upload_cost() * 2
    if quota.remaining(code) < need:
        raise RuntimeError(f"{cfg['name']} 今天的 YouTube 配額只剩 {quota.remaining(code)}，要留給上傳，靈感明天再抓")
    yt = ytmod._client(code)
    ranks = []
    for q in qs:
        path = search(q, max_results=PER_QUERY, days=cfg["days"], region=cfg["region"], lang=cfg["lang"],
                      channel=code, log=log, fresh=fresh)
        with open(path, encoding="utf-8") as f:
            vids = json.load(f)["videos"]
        quota.spend("channels.list", n=len({v["channel"] for v in vids}) * 3, channel=code)  # 算頻道中位數的讀取
        ranks.append({"query": q, "videos": [_short(v) for v in vids if _lang_ok(v["title"], cfg["lang"])]})
    if queries:  # 自己查的關鍵字：加在最前面，保留原本的排行
        ranks += [r for r in load(code).get("ranks", []) if r["query"] not in qs][:5]
    try:
        trending = _trending(yt, cfg["region"], cfg["category"], channel=code)
    except Exception as e:  # 熱門清單某些地區沒有這個分類，不影響排行
        log(f"熱門影片抓不到：{type(e).__name__}: {e}")
        trending = []
    d = {"fetched_at": dt.datetime.now().isoformat(timespec="seconds"), "region": cfg["region"],
         "days": cfg["days"], "ranks": ranks, "trending": trending, "ideas": [], "ideas_error": None}
    _put(code, d)
    log(f"靈感（{cfg['name']}）：{len(qs)} 個關鍵字、{sum(len(r['videos']) for r in ranks)} 支排行、{len(trending)} 支熱門")
    try:
        d["ideas"] = ideas(d, code=code, log=log)
    except Exception as e:
        d["ideas_error"] = f"{type(e).__name__}: {e}"
        log(f"Claude 想靈感失敗：{d['ideas_error']}")
    _put(code, d)
    return d


def _put(code, d):
    with _file_lock:
        all_ = _load()
        all_.setdefault("channels", {})[code] = d
        all_.pop("ranks", None)  # 舊版沒分頻道的資料，第一次存新版就清掉
        _save({"channels": all_["channels"]})


def run_bg(codes, queries=None, log=print, fresh=True):
    """在背景依序抓這些頻道（控制台按鈕、引擎每天一次都走這裡）；已經在抓就回 False。"""
    if isinstance(codes, str):
        codes = [codes]
    if not codes or not _lock.acquire(blocking=False):
        return False
    RUN.update(running=True, msg=None)

    def go():
        done, bad = [], []
        try:
            for code in codes:
                try:
                    d = refresh(code, queries, log=log, fresh=fresh)
                    done.append(f"{settings(code)['name']} {sum(len(r['videos']) for r in d['ranks'])} 支排行、{len(d['ideas'])} 個靈感")
                except Exception as e:
                    bad.append(f"{code}：{e}")
                    log(f"靈感更新失敗（{code}）：{type(e).__name__}: {e}")
            RUN["msg"] = {"ok": not bad, "text": "更新好了：" + "；".join(done) if done and not bad
                          else "；".join((["更新好了：" + "；".join(done)] if done else []) + ["沒抓成：" + "；".join(bad)])}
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


def _channel_done(code):
    """這個頻道片庫裡已經有的題材（片型的 topic），給 Claude 避開。"""
    try:
        from ..pipeline import scene
        return [t.get("topic", k) for k, t in scene.templates().items() if t.get("channel") == code]
    except Exception:
        return []


def ideas(d, count=6, log=print, ask=None, code=None):
    from ..engine import planner, schedule
    from ..providers.brain import ask_json, load_schema
    ask = ask or ask_json
    pool = _pool(d)
    if not pool:
        return []
    cfg = settings(code) if code else {"name": "", "about": "", "queries": []}
    done = planner._done_topics() + (_channel_done(code) if code else [])
    queued = [t["topic"] for t in schedule.topics()]
    lines = "\n".join(f"{i}. [{v['multiple'] or '?'}x their channel median, {v['views']:,} views] {v['title']}"
                      for i, v in enumerate(pool, 1))
    prompt = f"""You find video ideas for one YouTube Shorts channel by studying what is working right now in its niche.

Channel: {cfg['name']}
What this channel makes: {cfg['about'] or ', '.join(cfg['queries'])}
Niche keywords: {', '.join(cfg['queries'])}

Shorts in this niche that beat their own channel's usual views (numbered):
{lines}

Already made or queued (do NOT repeat these or close variants):
{chr(10).join('- ' + t for t in (done + queued)[:100]) or '- (none)'}

Give {count} topics this channel could make. Rules:
- Stay inside what this channel makes (see above). Learn the pattern (the question people care about, the surprise, the hook), never copy a title, never name a creator, brand or trademarked character/product.
- Each topic is one specific matchup, mechanism or question, in English, that fits a 20-second looping Short and whose result can be computed or checked (real physics, a real mechanism with a public source, or a real feature in our game).
- pillar: this channel's code ("{code or 'general'}").
- why: one short sentence in Traditional Chinese (zh-Hant) explaining what made you pick this. Describe the inspiring videos by their subject (e.g. 「油壓機壓東西那支破千萬觀看」), never by their list number.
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
