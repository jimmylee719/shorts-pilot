"""爆紅短片調查：用 YouTube Data API（官方）找同主題的 Shorts，算出每支片「贏過自己頻道中位數幾倍」。

做法參考 yt-viral 技能：原始觀看數只反映頻道大小，倍數才反映這支片本身。
- 不爬網頁、不用非官方 API，只用已授權的 youtube.readonly。
- 配額：search.list 一次 100 單位，其餘每次 1 單位。一個關鍵字大約花 110 單位。
輸出：DATA/research/viral-<日期>-<關鍵字>.json，交給大腦分析標題、說明、tag、發佈時間。
"""
import datetime as dt
import json
import os
import re
import statistics

from ..paths import DATA
from ..publish import youtube as ytmod

_DUR = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def _secs(iso):
    m = _DUR.fullmatch(iso or "")
    if not m:
        return None
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def _videos(yt, ids):
    out = []
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50])).execute()
        out += r.get("items", [])
    return out


def _channel_median(yt, channel_id, n=15):
    ch = yt.channels().list(part="contentDetails,statistics", id=channel_id).execute().get("items", [])
    if not ch:
        return None, None
    uploads = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    subs = int(ch[0]["statistics"].get("subscriberCount", 0) or 0)
    items = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=n).execute().get("items", [])
    ids = [it["contentDetails"]["videoId"] for it in items]
    views = [int(v["statistics"].get("viewCount", 0)) for v in _videos(yt, ids)] if ids else []
    if len(views) < 4:
        return None, subs
    return statistics.median(views), subs


def _path(query, long=False):
    safe = re.sub(r"[^\w]+", "_", query)[:40] + ("-long" if long else "")
    return os.path.join(DATA, "research", f"viral-{dt.date.today().isoformat()}-{safe}.json")


def cached(query, days, region, lang, long=False):
    """今天已經用同樣條件抓過就回傳檔案路徑（靈感和趨勢共用，不重複花配額），沒有就 None。"""
    p = _path(query, long)
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return p if (d.get("query"), d.get("days"), d.get("region"), d.get("lang")) == (query, days, region, lang) else None


def search(query, max_results=25, days=365, region="TW", lang="zh-Hant", channel=None, log=print, fresh=True, long=False):
    """fresh=False：今天同樣條件抓過就直接用。long=True：找 4～20 分鐘的長片（長片頻道用），不是 Shorts。"""
    hit = None if fresh else cached(query, days, region, lang, long)
    if hit:
        return hit
    from .. import settings
    channel = channel or settings.default_channel()
    yt = ytmod._client(channel)
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = yt.search().list(part="id", q=query, type="video", videoDuration="medium" if long else "short", order="viewCount",
                         regionCode=region, relevanceLanguage=lang, publishedAfter=after,
                         maxResults=max_results).execute()
    ids = [it["id"]["videoId"] for it in r.get("items", [])]
    from ..analytics import quota
    quota.spend("search.list", channel=channel)
    quota.spend("videos.list", n=max(1, len(ids) // 50 + 1), channel=channel)
    rows, medians = [], {}
    for v in _videos(yt, ids):
        sn, st = v["snippet"], v["statistics"]
        secs = _secs(v["contentDetails"].get("duration"))
        if secs is None or (secs <= 180) == long:
            continue
        cid = sn["channelId"]
        if cid not in medians:
            medians[cid] = _channel_median(yt, cid)
        med, subs = medians[cid]
        views = int(st.get("viewCount", 0))
        rows.append({
            "url": f"https://youtube.com/{'watch?v=' if long else 'shorts/'}{v['id']}", "channel": sn["channelTitle"], "subscribers": subs,
            "title": sn["title"], "description": sn.get("description", ""), "tags": sn.get("tags", []),
            "published_at": sn["publishedAt"], "seconds": secs, "views": views,
            "likes": int(st.get("likeCount", 0) or 0), "comments": int(st.get("commentCount", 0) or 0),
            "channel_median": med, "multiple": round(views / med, 1) if med else None,
            "language": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage"),
        })
    rows.sort(key=lambda x: (x["multiple"] or 0, x["views"]), reverse=True)
    out_dir = os.path.join(DATA, "research")
    os.makedirs(out_dir, exist_ok=True)
    path = _path(query, long)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"query": query, "region": region, "lang": lang, "days": days,
                   "fetched_at": dt.datetime.now().isoformat(timespec="seconds"), "videos": rows},
                  f, ensure_ascii=False, indent=2)
    log(f"✅ {query}：{len(rows)} 支{"長片" if long else " Shorts"} → {path}")
    return path
