"""Claude App 排程的號碼牌：做新場景、做長片一次只准一個在做。

2026-12-25：Mac 重開後，漏掉的排程會在同一秒一起補跑，錯開時間擋不住，所以開工先領號碼牌。
- 領到才做事；taskrun（收尾一定會跑）把號碼牌還掉。
- 有效到「下一場開始」為止（2027-01-02：13:00 的長片做到 18:00，16:00 那場整場沒排到）：時間到要存進度、交棒，不能延到別人的時段。
  做的那個工作階段當掉也不會永遠卡住；電腦重開過，之前的號碼牌一律作廢。
- 這裡管「誰可以開工」；「誰可以用 Blender」由 AI 工作室 tools/heavy.py 管（全機、所有專案）。
"""
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import time

from ..paths import DATA

PATH = os.path.join(DATA, "task-turn.json")
SPARE = 20                    # 離下一場不到幾分鐘就不開工


def booted():
    try:
        r = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5).stdout
        return dt.datetime.fromtimestamp(int(re.search(r"sec = (\d+)", r).group(1)))
    except (OSError, AttributeError, subprocess.TimeoutExpired):
        return dt.datetime.min


def _edit(fn):
    """鎖住檔案、讀出目前的號碼牌，寫回 fn 的結果。"""
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            cur = json.loads(f.read() or "{}")
        except ValueError:
            cur = {}
        new = fn(cur)
        f.seek(0)
        f.truncate()
        f.write(json.dumps(new, ensure_ascii=False))


def valid(cur, now=None):
    now = now or dt.datetime.now()
    try:
        return dt.datetime.fromisoformat(cur["until"]) > now and dt.datetime.fromisoformat(cur["at"]) >= booted()
    except (KeyError, ValueError):
        return False


def starts():
    """全天的開工時間 [(時:分, 排程)]：控制台 automap.TASKS 裡吃資源的排程，加上引擎每晚排片。"""
    from ..panel.automap import TASKS
    from .channels import config
    out = [(t, k) for k, v in TASKS.items() if v.get("heavy") for t in [v["at"], *v.get("more", [])]]
    return sorted(out + [(str(config().get("nightly_at", "00:00")), "引擎每晚排片")])


def deadline(now=None):
    """(這一場做到幾點, 下一場是誰)。"""
    now = now or dt.datetime.now()
    rows = [(dt.datetime.combine(now.date() + dt.timedelta(days=d), dt.time(*map(int, t.split(":")))), k) for d in (0, 1) for t, k in starts()]
    return min(r for r in rows if r[0] > now)


def take(task, extend=False):
    """領號碼牌；別人（或同一個排程的另一次）還在做就回傳那一張，領到回傳 None。
    有效到下一場開始；離下一場不到 SPARE 分鐘就不開工（回傳下一場）。extend＝自己的牌過期了、後面也沒人領，再續到下一場。"""
    busy = {}

    def fn(cur):
        if valid(cur) and not (extend and cur["task"] == task):
            busy.update(cur)
            return cur
        now = dt.datetime.now()
        end, nxt = deadline(now)
        if end - now < dt.timedelta(minutes=SPARE):
            busy.update({"task": nxt, "at": now.isoformat(timespec="seconds"), "until": end.isoformat(timespec="seconds")})
            return cur
        return {"task": task, "at": now.isoformat(timespec="seconds"), "until": end.isoformat(timespec="seconds")}
    _edit(fn)
    return busy or None


def give_back(task):
    _edit(lambda cur: {} if cur.get("task") == task else cur)


def wait(task, minutes=0, extend=False, poll=15):
    end = time.time() + minutes * 60
    while True:
        busy = take(task, extend)
        if not busy or time.time() >= end:
            return busy
        time.sleep(min(poll, max(0.1, end - time.time())))
