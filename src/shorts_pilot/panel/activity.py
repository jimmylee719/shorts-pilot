"""操作紀錄：控制台上每一個會改東西的動作（做片、取消、改設定、評分、上傳、刪除、清紀錄…），
一行一筆存在 DATA/activity.jsonl。只記發生了什麼和結果，不記金鑰、權杖。"""
import datetime as dt
import json
import os
import threading

from ..paths import DATA

PATH = os.path.join(DATA, "activity.jsonl")
KEEP = 2000            # 超過就只留最新的這麼多筆
_lock = threading.Lock()


def add(what, detail="", ok=True, source="panel"):
    rec = {"at": dt.datetime.now().isoformat(timespec="seconds"), "what": str(what)[:120],
           "detail": str(detail or "")[:400], "ok": bool(ok), "source": source}
    with _lock:
        os.makedirs(DATA, exist_ok=True)
        new = not os.path.exists(PATH)
        with open(PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        if new:
            try:
                os.chmod(PATH, 0o600)
            except OSError:
                pass
        _trim()
    return rec


def _trim():
    try:
        with open(PATH, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return
    if len(lines) > KEEP * 1.2:
        tmp = PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.writelines(lines[-KEEP:])
        os.replace(tmp, PATH)


def read(n=300, q=None):
    """最新的在前。q：關鍵字（比對動作和內容）。"""
    try:
        with open(PATH, encoding="utf-8") as f:
            lines = f.readlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if q and q.lower() not in (r.get("what", "") + " " + r.get("detail", "")).lower():
            continue
        out.append(r)
        if len(out) >= n:
            break
    return out


def clear():
    with _lock:
        n = len(read(KEEP * 2))
        try:
            os.remove(PATH)
        except FileNotFoundError:
            pass
    return n
