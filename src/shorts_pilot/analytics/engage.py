"""留言互動（2026-12-20 使用者：「留言看 prompt」或更好的互動方式）。

做法（設定在 resources/channels.yaml）：
1. 影片公開後頻道自己留第一則留言（私人／排程中的影片不能留言，YouTube 回 403；2026-12-20 測過）：問觀眾「下一支要測什麼／拆什麼／加什麼功能」，按讚最多的變成之後的題目
   （觀眾建議會被 comments.py 分類成 topic_ideas）。API 不能置頂，要置頂就到 Studio 手動。
2. 關鍵字自動回覆：留言裡有 keyword_reply.words 其中一個字（整個字、不分大小寫）就回固定的 reply。
   - 回覆文字是固定的，不拿留言內容去生成，所以陌生人的留言不會變成指令。
   - 每則留言只回一次（DATA/engage.json 記著），每個頻道每天最多 MAX_PER_DAY 則（每則 50 單位配額）。
   - 只看 DATA/published.json 裡的影片（每晚排片上架的），每支最新 50 則。
   - 影片已從 YouTube 刪除（兩個 API 都查無此片）就記進 engage.json 的 gone，以後不再讀。
   - 取消公開的影片（published.json 有 cancelled）不留言也不讀。
"""
import datetime as dt
import json
import os
import re
import threading

from ..paths import DATA
from . import quota

PATH = os.path.join(DATA, "engage.json")
MAX_PER_DAY = 20
MAX_VIDEOS = 20
_lock = threading.Lock()


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"replied": {}, "first": {}, "days": {}}


def _save(d):
    os.makedirs(DATA, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)


def matches(text, words):
    t = (text or "").lower()
    return any(re.search(r"\b" + re.escape(w.lower()) + r"\b", t) for w in words or [])


def _deleted(yt, code, vid, e):
    """讀留言回 404 videoNotFound 時，再用 videos.list 確認影片真的不在了（私人、排程中、留言關閉都不算）。"""
    if getattr(getattr(e, "resp", None), "status", None) != 404 or "videoNotFound" not in str(getattr(e, "error_details", "")):
        return False
    try:
        r = yt.videos().list(part="id", id=vid).execute()
    except Exception:
        return False  # 沒辦法確認就下次再查
    quota.spend("videos.list", channel=code)
    return not r.get("items")


def first_comment(code, vid, yt=None, log=print, text=None):
    """頻道在自己的影片下留第一則留言（每支只留一次）。"""
    from ..engine import channels
    from ..publish import youtube
    text = text or channels.channel(code).get("first_comment")
    if not text:
        return None
    d = _load()
    if vid in d["first"]:
        return d["first"][vid]
    yt = yt or youtube._client(code)
    if quota.remaining(code) < 50:
        raise RuntimeError("今天配額不夠留言")
    r = yt.commentThreads().insert(part="snippet", body={"snippet": {"videoId": vid, "topLevelComment": {
        "snippet": {"textOriginal": text}}}}).execute()
    quota.spend("commentThreads.insert", channel=code)
    d["first"][vid] = r["id"]
    _save(d)
    log(f"  第一則留言：{text}")
    return r["id"]


def run(log=print, client=None, today=None):
    """每個頻道：看最近上架的影片留言，有關鍵字就回。回傳 {頻道: 回了幾則}。"""
    if not _lock.acquire(blocking=False):
        return {}
    try:
        from ..engine import channels
        from ..publish import youtube
        today = today or dt.date.today().isoformat()
        d = _load()
        day = d["days"].setdefault(today, {})
        out = {}
        gone = d.get("gone") or {}
        pubs = [p for p in channels.published() if p.get("video_id") not in gone and not p.get("cancelled")]  # 刪掉、取消公開的不再讀
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        for p in pubs:  # 已經到公開時間、還沒留第一則留言的
            if p.get("video_id") and p["video_id"] not in d["first"] and (p.get("publish_at") or "") <= now:
                try:
                    first_comment(p["channel"], p["video_id"], client(p["channel"]) if client else None, log, p.get("comment"))
                    d = _load()
                    day = d["days"].setdefault(today, {})
                except Exception as e:
                    log(f"{p['video_id']} 第一則留言還留不了（{type(e).__name__}），之後再試")
        for code in {p["channel"] for p in pubs}:
            kr = channels.channel(code).get("keyword_reply") or {}
            if not kr.get("words") or not kr.get("reply"):
                continue
            vids = [p["video_id"] for p in pubs if p["channel"] == code and p.get("video_id")
                    and (p.get("publish_at") or "") <= now][-MAX_VIDEOS:]  # 還沒公開的片讀不到留言，不浪費配額
            yt = client(code) if client else youtube._client(code)
            n = 0
            for vid in reversed(vids):
                if day.get(code, 0) >= MAX_PER_DAY or quota.remaining(code) < 200:
                    break
                try:
                    r = yt.commentThreads().list(part="snippet", videoId=vid, maxResults=50, order="time",
                                                 textFormat="plainText").execute()
                except Exception as e:  # 影片還沒公開、留言關閉：跳過
                    if _deleted(yt, code, vid, e):
                        d.setdefault("gone", {})[vid] = today
                        log(f"{code} {vid} 已從 YouTube 刪除，以後不再讀它的留言")
                        continue
                    log(f"{code} {vid} 讀不到留言（{type(e).__name__}）")
                    continue
                quota.spend("commentThreads.list", channel=code)
                for it in r.get("items", []):
                    cid = it["id"]
                    top = it["snippet"]["topLevelComment"]["snippet"]
                    if cid in d["replied"] or cid == d["first"].get(vid):
                        continue
                    if top.get("authorChannelId", {}).get("value") == it["snippet"].get("channelId"):
                        continue  # 自己的留言
                    if not matches(top.get("textDisplay"), kr["words"]):
                        continue
                    if day.get(code, 0) >= MAX_PER_DAY:
                        break
                    yt.comments().insert(part="snippet", body={"snippet": {"parentId": cid,
                                                                           "textOriginal": kr["reply"]}}).execute()
                    quota.spend("comments.insert", channel=code)
                    d["replied"][cid] = {"video": vid, "at": dt.datetime.now().isoformat(timespec="seconds")}
                    day[code] = day.get(code, 0) + 1
                    n += 1
                    _save(d)
            if n:
                log(f"{channels.channel(code).get('name', code)}：自動回覆 {n} 則")
            out[code] = n
        for old in sorted(d["days"])[:-14]:
            d["days"].pop(old)
        _save(d)
        return out
    finally:
        _lock.release()
