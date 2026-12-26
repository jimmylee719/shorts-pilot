"""素材庫：掃 社群經營/<日期>/<主題>/，整理每支片的成品、封面、品管、文案、發在哪個平台。只讀。"""
import datetime as dt
import json
import os
import re

from ..paths import SOCIAL_HOME

DATE_DIR = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _rel(path, home):
    return os.path.relpath(path, home)


def youtube_state(rec, now=None):
    """上傳紀錄 → 給人看的狀態。紀錄是上傳當下的快照，排程時間過了就顯示「應已公開」。"""
    if not rec:
        return None
    now = now or dt.datetime.now(dt.timezone.utc)
    at = rec.get("publishAt")
    privacy = rec.get("privacyStatus")
    if at:
        t = dt.datetime.fromisoformat(at.replace("Z", "+00:00"))
        local = t.astimezone()
        if t <= now:
            return {"label": f"應已公開（排程 {local:%m/%d %H:%M}）", "tone": "ok", "publish_at": at}
        return {"label": f"排程 {local:%m/%d %H:%M} 公開", "tone": "busy", "publish_at": at}
    return {"label": {"private": "私人", "public": "公開", "unlisted": "不公開"}.get(privacy, privacy or "已上傳"),
            "tone": "ok" if privacy == "public" else "mute", "publish_at": None}


def episode(ep, home=SOCIAL_HOME, full=False):
    """一支片的資料；沒有成品的資料夾回傳 None。"""
    video, wide = os.path.join(ep, "final_9x16.mp4"), False
    if not os.path.exists(video):
        video, wide = os.path.join(ep, "final_16x9.mp4"), True      # 長片（pipeline/longform.py）
        if not os.path.exists(video):
            return None
    work = os.path.join(ep, "工作檔")
    pub = _json(os.path.join(work, "publish.json"), {}) or {}
    script = _json(os.path.join(work, "script.json"), {}) or {}
    qc = _json(os.path.join(work, "qc.json"), []) or []
    yt = _json(os.path.join(work, "youtube.json"))
    cover = os.path.join(ep, "cover.jpg")
    title = (pub.get("youtube") or {}).get("title") or script.get("topic") or os.path.basename(ep)
    out = {
        "id": _rel(ep, home), "date": os.path.basename(os.path.dirname(ep)), "slug": os.path.basename(ep),
        "title": title, "topic": script.get("topic"), "lang": script.get("lang"), "wide": wide, "scene": script.get("scene"),
        "video": _rel(video, home), "cover": _rel(cover, home) if os.path.exists(cover) else None,
        "mtime": os.path.getmtime(video),
        "qc": {"ok": sum(1 for c in qc if c.get("ok")), "all": len(qc)},
        "platforms": {
            "youtube": ({"state": youtube_state(yt), "url": yt.get("url"), "channel": yt.get("channel_code"),
                         "video_id": yt.get("id"),
                         "uploaded_at": yt.get("uploaded_at")} if yt else None),
            "instagram": None,
        },
    }
    if full:
        out["qc_items"] = qc
        copy = os.path.join(ep, "文案.md")
        if os.path.exists(copy):
            with open(copy, encoding="utf-8") as f:
                out["copy"] = f.read()
        out["rotation"] = script.get("rotation")
        out["pillar"] = script.get("pillar")
    return out


def scan(home=SOCIAL_HOME):
    """全部作品，新的在前。只看日期資料夾（略過 _畫風測試、週檢討）。"""
    items = []
    if not os.path.isdir(home):
        return items
    for day in os.listdir(home):
        dpath = os.path.join(home, day)
        if not DATE_DIR.match(day) or not os.path.isdir(dpath):
            continue
        for slug in os.listdir(dpath):
            e = episode(os.path.join(dpath, slug), home)
            if e:
                items.append(e)
    items.sort(key=lambda e: (e["date"], e["mtime"]), reverse=True)
    return items


def safe_path(rel, home=SOCIAL_HOME):
    """只允許 社群經營 裡面的檔案（擋 ../ 和符號連結跑出去）。"""
    root = os.path.realpath(home)
    p = os.path.realpath(os.path.join(root, rel or ""))
    if p != root and not p.startswith(root + os.sep):
        return None
    return p
