"""素材空間：每支片的中間檔（工作檔/build）和重做留下的舊版（素材/_舊版）佔多少，每週自動（也可以一鍵）移到垃圾桶。

- 短片只動這兩種資料夾：build 是剪接的中間檔，每次剪接都會重新產生；_舊版 是重做前的舊片段。
  成品、封面、文案、素材（圖、配音、配樂、AI 片段）、工作檔裡的腳本與紀錄都不動。
- 長片（2026-12-29：每支留下 3–4GB 逐格圖，一週 2 支）：公開滿 LONG_DAYS 天，才搬 長片製作/<id>/ 的逐格圖 frames、
  剪接暫存，以及和成品一樣大的重複檔。模型、腳本、旁白、評審圖都不動；正在做的那支不動。
- 只清「已經有成品、而且超過 N 天沒改」的片；有工作在做時整個拒絕。
- 移到 macOS 垃圾桶（~/.Trash），清空垃圾桶前都救得回來。
"""
import datetime as dt
import os
import re
import shutil
import time

from ..paths import SOCIAL_HOME
from . import library

KINDS = {"build": ("工作檔", "build"), "old": ("素材", "_舊版")}
TRASH = os.path.expanduser("~/.Trash")
LONG_DAYS = 2         # 長片公開滿幾天才清
AUTO_DAYS = 7         # 每幾天自動清一次
LONG_TMP = re.compile(r"^(v|c\d+)\.mp4$")
FRAMES = re.compile(r"^frames(_?v?\d+)?$")      # frames、frames2、frames_v2：逐格圖，都能從腳本重算
LOW_FREE = 40e9       # 剩不到 40GB 就改成每天清，並在 Telegram 提醒


def _size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
            except OSError:
                pass
    return total


def _long_targets(e, home, now):
    """一支公開滿 LONG_DAYS 天的長片，製作資料夾裡可以清的東西：[(作品, "long", 路徑, 大小)]。看不出公開時間就不清。"""
    from ..pipeline import longform
    from ..engine.turn import DATA
    busy = {(longform._load(p) or {}).get("id") for p in (longform.CURRENT, os.path.join(DATA, "story-current.json"))}
    ep = os.path.join(home, e["id"])
    sid = (library._json(os.path.join(ep, "工作檔", "longform.json")) or {}).get("id") or ""
    rec = library._json(os.path.join(ep, "工作檔", "youtube.json")) or {}
    if not re.fullmatch(r"\w[\w-]*", sid) or sid in busy:
        return []
    try:
        public = dt.datetime.fromisoformat(rec["publishAt"].replace("Z", "+00:00")).timestamp()
    except (KeyError, AttributeError, ValueError):
        return []
    d = os.path.join(home, "長片製作", sid)
    if now - public < LONG_DAYS * 86400 or not os.path.isdir(d) or os.path.islink(d):
        return []
    final, out = os.path.getsize(os.path.join(ep, "final_16x9.mp4")), []
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if os.path.islink(p):
            continue
        old = lambda f: now - os.path.getmtime(f) > LONG_DAYS * 86400
        if FRAMES.match(n) and os.path.isdir(p):
            out.append((e, "long", p, _size(p)))
        elif n == "build" and os.path.isdir(p) and os.path.exists(os.path.join(d, "story.py")) and old(p):
            out.append((e, "long", p, _size(p)))          # 英文故事的對嘴、混音暫存：film.py 會從圖和配音重做
        elif n in ("teaser", "short") and os.path.isdir(p):   # 直式短片的暫存：做好的在自己的作品資料夾
            for m in sorted(os.listdir(p)):
                f = os.path.join(p, m)
                if (FRAMES.match(m) or (n == "short" and m == "build")) and os.path.isdir(f) and not os.path.islink(f) and old(f):
                    out.append((e, "long", f, _size(f)))
        elif os.path.isfile(p) and (LONG_TMP.match(n) or (n.endswith("_final.mp4") and os.path.getsize(p) == final)):
            out.append((e, "long", p, os.path.getsize(p)))
    return out


def _targets(home=SOCIAL_HOME, days=7, now=None):
    """可以清的資料夾：[(作品, 種類, 路徑, 大小)]。只算已有成品、而且最後修改超過 days 天的作品。"""
    now = now or time.time()
    out = []
    for e in library.scan(home):
        ep = os.path.join(home, e["id"])  # scan 只回傳已有成品的作品
        if e["wide"]:
            out += _long_targets(e, home, now)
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
            "by_kind": {k: sum(s for _, kk, _, s in t if kk == k) for k in (*KINDS, "long")}}


def clean(home=SOCIAL_HOME, days=7, busy=False, trash=TRASH):
    """把可以清的資料夾移到垃圾桶。回傳 {moved, bytes, errors}。有工作在做（busy）就不動。"""
    if busy:
        raise RuntimeError("有工作正在做，做完再清（避免搬走正在用的檔案）")
    os.makedirs(trash, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    moved, freed, errors = 0, 0, []
    for e, kind, p, size in _targets(home, days):
        name = f"shorts-pilot {e['date']} {e['slug']} {os.path.basename(p)} {stamp}"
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


def auto(state, busy=False, now=None, free=None, **kw):
    """每 AUTO_DAYS 天自動清一次；硬碟剩不到 LOW_FREE 就每天清（引擎每 30 分鐘問一次）。state＝存上次日期的 dict，會被改。回傳要發的通知，沒事回傳 None。"""
    today = (now or dt.datetime.now()).date()
    last = state.get("clean")
    free = shutil.disk_usage(os.path.expanduser("~")).free if free is None else free
    low = free < LOW_FREE
    if busy or (last and (today - dt.date.fromisoformat(last)).days < (1 if low else AUTO_DAYS)):
        return None
    r = clean(**kw)
    state["clean"] = today.isoformat()
    warn = f"\n⚠️ 硬碟只剩 {free / 1e9:.0f} GB：請清空垃圾桶（Finder → 清空垃圾桶），空間才會回來。" if low else ""
    if not r["moved"] and not r["errors"]:
        return ("🧹 沒有可以再清的做片暫存。" + warn) if low else None
    return (f"🧹 每週清理：{r['moved']} 份做片暫存（{r['bytes'] / 1e9:.1f} GB）移到垃圾桶，成品、模型、文案都沒動。清空垃圾桶後空間才會真的空出來。"
            + (f"\n⚠️ {len(r['errors'])} 份沒搬成：{r['errors'][0][:120]}" if r["errors"] else "") + warn)
