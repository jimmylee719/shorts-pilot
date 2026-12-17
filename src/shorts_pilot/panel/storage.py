"""素材空間：每支片的中間檔（工作檔/build）和重做留下的舊版（素材/_舊版）佔多少，可以一鍵移到垃圾桶。

- 只動這兩種資料夾：build 是剪接的中間檔，每次剪接都會重新產生；_舊版 是重做前的舊片段。
  成品、封面、文案、素材（圖、配音、配樂、AI 片段）、工作檔裡的腳本與紀錄都不動。
- 只清「已經有成品、而且超過 N 天沒改」的片；有工作在做時整個拒絕。
- 移到 macOS 垃圾桶（~/.Trash），清空垃圾桶前都救得回來。
"""
import datetime as dt
import os
import shutil
import time

from ..paths import SOCIAL_HOME
from . import library

KINDS = {"build": ("工作檔", "build"), "old": ("素材", "_舊版")}
TRASH = os.path.expanduser("~/.Trash")


def _size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def _targets(home=SOCIAL_HOME, days=7, now=None):
    """可以清的資料夾：[(作品, 種類, 路徑, 大小)]。只算已有成品、而且最後修改超過 days 天的作品。"""
    now = now or time.time()
    out = []
    for e in library.scan(home):
        ep = os.path.join(home, e["id"])  # scan 只回傳已有成品的作品
        if now - e["mtime"] < days * 86400:
            continue
        for kind, (a, b) in KINDS.items():
            p = os.path.join(ep, a, b)
            if os.path.isdir(p) and not os.path.islink(p):
                out.append((e, kind, p, _size(p)))
    return out


def usage(home=SOCIAL_HOME, days=7):
    total = _size(home) if os.path.isdir(home) else 0
    t = _targets(home, days)
    free = shutil.disk_usage(os.path.expanduser("~")).free
    return {"total": total, "free": free, "days": days, "cleanable": sum(s for *_, s in t),
            "episodes": len({e["id"] for e, *_ in t}),
            "by_kind": {k: sum(s for _, kk, _, s in t if kk == k) for k in KINDS}}


def clean(home=SOCIAL_HOME, days=7, busy=False, trash=TRASH):
    """把可以清的資料夾移到垃圾桶。回傳 {moved, bytes, errors}。有工作在做（busy）就不動。"""
    if busy:
        raise RuntimeError("有工作正在做，做完再清（避免搬走正在用的檔案）")
    os.makedirs(trash, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    moved, freed, errors = 0, 0, []
    for e, kind, p, size in _targets(home, days):
        name = f"shorts-pilot {e['date']} {e['slug']} {KINDS[kind][1]} {stamp}"
        dst = os.path.join(trash, name)
        n = 1
        while os.path.exists(dst):
            n += 1
            dst = os.path.join(trash, f"{name} {n}")
        try:
            shutil.move(p, dst)
            moved += 1
            freed += size
        except OSError as err:
            errors.append(f"{p}：{err}")
    return {"moved": moved, "bytes": freed, "errors": errors}
