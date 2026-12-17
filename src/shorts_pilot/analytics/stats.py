"""每支已上傳影片的最新數據（觀看、讚、留言、實際公開狀態），存在 DATA/stats.json 給控制台看。

- 只用 videos.list（每 50 支 1 單位配額），只查素材庫裡上傳過的影片，不掃整個頻道。
- 引擎每 6 小時自動更新一次；控制台可以手動按「更新數據」（10 分鐘內不重抓）。
- 倍數＝這支的觀看數 ÷ 同頻道公開影片觀看中位數（跟週檢討同一個算法，但這裡只看素材庫裡的片）。
- 只讀，不改任何影片。
"""
import datetime as dt
import json
import os
import statistics
import threading

from ..paths import DATA
from . import quota
from .. import settings

PATH = os.path.join(DATA, "stats.json")
AUTO_EVERY = 6 * 3600   # 引擎自動更新的間隔
MIN_GAP = 10 * 60       # 手動更新的最短間隔
_lock = threading.Lock()


def _now():
    return dt.datetime.now(dt.timezone.utc)


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"fetched_at": None, "videos": {}, "errors": {}}


def _save(d):
    os.makedirs(DATA, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PATH)


def age(d=None, now=None):
    """距離上次更新幾秒；從沒更新過回傳 None。"""
    d = d or load()
    if not d.get("fetched_at"):
        return None
    return ((now or _now()) - dt.datetime.fromisoformat(d["fetched_at"])).total_seconds()


def uploaded(items=None):
    """素材庫裡上傳過的影片：{頻道代號: [影片 ID, ...]}。"""
    if items is None:
        from ..panel import library
        items = library.scan()
    out = {}
    for e in items:
        y = (e.get("platforms") or {}).get("youtube")
        if y and y.get("video_id"):
            out.setdefault(y.get("channel") or settings.default_channel(), []).append(y["video_id"])
    return out


def _fetch(yt, ids, channel):
    got = {}
    for i in range(0, len(ids), 50):
        part = ids[i:i + 50]
        r = yt.videos().list(part="statistics,status,snippet", id=",".join(part)).execute()
        quota.spend("videos.list", channel=channel)
        for v in r.get("items", []):
            s, st = v.get("statistics", {}), v.get("status", {})
            got[v["id"]] = {
                "channel": channel, "title": v["snippet"]["title"],
                "views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                "comments": int(s.get("commentCount", 0)),
                "privacy": st.get("privacyStatus"), "publish_at": st.get("publishAt"),
                "published_at": v["snippet"].get("publishedAt"),
            }
        for vid in part:  # 查不到＝已刪除或不在這個帳號底下
            got.setdefault(vid, {"channel": channel, "missing": True})
    return got


def with_multiples(videos):
    """幫每支公開影片算倍數（同頻道公開影片觀看中位數）。"""
    medians = {}
    for ch in {v.get("channel") for v in videos.values()}:
        views = [v["views"] for v in videos.values()
                 if v.get("channel") == ch and v.get("privacy") == "public" and "views" in v]
        medians[ch] = statistics.median(views) if views else 0
    for v in videos.values():
        m = medians.get(v.get("channel"))
        v["multiple"] = round(v["views"] / m, 2) if m and v.get("privacy") == "public" and "views" in v else None
    return medians


def refresh(log=print, force=False, items=None, client=None):
    """抓最新數據。回傳 (是否真的有抓, 訊息)。同一時間只跑一個。"""
    if not _lock.acquire(blocking=False):
        return False, "已經在更新了"
    try:
        d = load()
        a = age(d)
        if not force and a is not None and a < MIN_GAP:
            return False, ("剛剛才更新過" if a < 60 else f"{int(a // 60)} 分鐘前才更新過") + "，數字已經是最新的"
        targets = uploaded(items)
        if not targets:
            return False, "素材庫裡還沒有上傳過的影片"
        from ..publish import youtube as ytmod
        videos, errors = {}, {}
        for ch, ids in targets.items():
            try:
                yt = client(ch) if client else ytmod._client(ch)
                videos.update(_fetch(yt, ids, ch))
            except Exception as e:  # 一個頻道授權壞掉不影響其他頻道
                errors[ch] = f"{type(e).__name__}: {e}"
                for vid in ids:  # 沿用上次的數字
                    if vid in d.get("videos", {}):
                        videos[vid] = d["videos"][vid]
        medians = with_multiples(videos)
        _save({"fetched_at": _now().isoformat(timespec="seconds"), "videos": videos,
               "medians": medians, "errors": errors})
        n = sum(1 for v in videos.values() if not v.get("missing"))
        msg = f"更新了 {n} 支影片的數據" + (f"（{len(errors)} 個頻道失敗）" if errors else "")
        log(msg)
        return True, msg
    finally:
        _lock.release()


def due(now=None):
    a = age(now=now)
    return a is None or a >= AUTO_EVERY


def merge(items, d=None):
    """把數據掛到素材庫每支片的 platforms.youtube.stats 上；實際公開狀態以 YouTube 回傳為準。"""
    d = d or load()
    vids = d.get("videos", {})
    for e in items:
        y = (e.get("platforms") or {}).get("youtube")
        if not y or y.get("video_id") not in vids:
            continue
        s = vids[y["video_id"]]
        y["stats"] = s
        if s.get("missing"):
            y["state"] = {"label": "YouTube 上查不到（可能已刪除）", "tone": "bad", "publish_at": None}
        elif s.get("privacy") == "public":
            y["state"] = {"label": "公開", "tone": "ok", "publish_at": None}
        elif s.get("privacy") == "private" and not s.get("publish_at"):
            y["state"] = {"label": "私人", "tone": "mute", "publish_at": None}
    return items
