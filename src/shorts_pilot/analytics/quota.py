"""YouTube Data API 配額記帳：每天（太平洋時間午夜重置）每個 Google Cloud 專案 10,000 單位。

配額是「每個 Cloud 專案」各算各的：頻道綁定時若用了自己的用戶端（自己的專案），
settings.yaml 的 youtube.channels.<代號>.project 會記專案 ID，各頻道依專案分開算；沒記的都算同一個（default）。

API 不會告訴你今天用了多少，所以每次呼叫自己記在 DATA/quota.json。
單價照官方配額表（developers.google.com/youtube/v3/determine_quota_cost）；上傳以 1,600 保守估。
Analytics API 是另一套配額，不算在這裡。
"""
import datetime as dt
import fcntl
import json
import os
from zoneinfo import ZoneInfo

from ..paths import DATA

DAILY = 10_000
COST = {"videos.insert": 1600, "captions.insert": 400, "thumbnails.set": 50, "videos.update": 50,
        "videos.delete": 50, "search.list": 100, "videos.list": 1, "channels.list": 1, "playlistItems.list": 1,
        "commentThreads.list": 1, "commentThreads.insert": 50, "comments.insert": 50,
        "channelBanners.insert": 50, "channels.update": 50}
PATH = os.path.join(DATA, "quota.json")


def _today():
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).date().isoformat()


def _load():
    """壞掉或空的紀錄當成沒有：記帳檔壞了不能讓當晚的片全部傳不上去（真的超過配額 YouTube 會拒絕，引擎會補傳）。"""
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def spend(call, n=1, channel=None):
    if not channel:
        from .. import settings
        channel = settings.default_channel()
    os.makedirs(DATA, exist_ok=True)
    with open(PATH + ".lock", "w") as lock:      # 控制台、窗口、指令會同時記帳：排隊寫，不互相蓋掉
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = _load()
        day = d.setdefault(_today(), {"units": 0, "calls": {}})
        day["units"] += COST[call] * n
        key = f"{channel}:{call}"
        day["calls"][key] = day["calls"].get(key, 0) + n
        for old in sorted(d)[:-30]:  # 只留 30 天
            d.pop(old)
        with open(PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(PATH + ".tmp", PATH)          # 寫好才換上：中途被打斷也不會留下空檔（2026-12-24 發生過）


def _projects():
    from .. import settings
    chans = (settings.load().get("youtube") or {}).get("channels") or {}
    return {c: (info or {}).get("project") or "default" for c, info in chans.items()}


def used_today(channel=None):
    """今天這個頻道所屬 Cloud 專案用了多少（同專案的頻道合計）。calls 的鍵是「頻道:呼叫」。"""
    from .. import settings
    channel = channel or settings.default_channel()
    proj = _projects()
    mine = proj.get(channel, "default")
    day = _load().get(_today(), {"units": 0, "calls": {}})
    calls = {k: n for k, n in day.get("calls", {}).items() if proj.get(k.split(":", 1)[0], "default") == mine}
    units = sum(COST.get(k.split(":", 1)[-1], 0) * n for k, n in calls.items())
    return {"units": units, "calls": calls, "project": mine}


def remaining(channel=None):
    return DAILY - used_today(channel)["units"]


def upload_cost(n_captions=1):
    return COST["videos.insert"] + COST["thumbnails.set"] + COST["captions.insert"] * n_captions + 3


def reserved_for_others(channel):
    """沙盒（不在每晚自動經營名單的頻道，例如 test）和正式頻道共用 Cloud 專案時，要先留給正式頻道當天的上傳量。
    2026-12-20 test 頻道 4 支私人測試片吃掉共用專案的配額，Impact Lab 當晚 2 支都傳不上去。"""
    from ..engine import channels
    act = channels.active()
    if channel in act:
        return 0
    proj = _projects()
    mine = proj.get(channel, "default")
    day = _load().get(_today(), {"calls": {}}).get("calls", {})
    need = 0
    for c in act:
        if proj.get(c, "default") != mine:
            continue
        done = day.get(f"{c}:videos.insert", 0)
        want = int((channels.channel(c) or {}).get("per_day") or 0)
        need += max(0, want - done) * upload_cost()
    return need
