"""YouTube Data API 配額記帳：每天（太平洋時間午夜重置）預設 10,000 單位。

API 不會告訴你今天用了多少，所以每次呼叫自己記在 DATA/quota.json。
單價照官方配額表（developers.google.com/youtube/v3/determine_quota_cost）；上傳以 1,600 保守估。
Analytics API 是另一套配額，不算在這裡。
"""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

from ..paths import DATA

DAILY = 10_000
COST = {"videos.insert": 1600, "captions.insert": 400, "thumbnails.set": 50, "videos.update": 50,
        "videos.delete": 50, "search.list": 100, "videos.list": 1, "channels.list": 1, "playlistItems.list": 1,
        "commentThreads.list": 1}
PATH = os.path.join(DATA, "quota.json")


def _today():
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def _load():
    if os.path.exists(PATH):
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def spend(call, n=1, channel=None):
    if not channel:
        from .. import settings
        channel = settings.default_channel()
    d = _load()
    day = d.setdefault(_today(), {"units": 0, "calls": {}})
    day["units"] += COST[call] * n
    key = f"{channel}:{call}"
    day["calls"][key] = day["calls"].get(key, 0) + n
    for old in sorted(d)[:-30]:  # 只留 30 天
        d.pop(old)
    os.makedirs(DATA, exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2, sort_keys=True)


def used_today():
    return _load().get(_today(), {"units": 0, "calls": {}})


def remaining():
    return DAILY - used_today()["units"]


def upload_cost(n_captions=1):
    return COST["videos.insert"] + COST["thumbnails.set"] + COST["captions.insert"] * n_captions + 3
