"""工作清單：每件工作一個 JSON 檔（DATA/jobs/<id>.json），任何程式都能加、能讀，重開機也不會掉。

狀態：queued 排隊中 → running 做片中 → done 完成／failed 失敗／cancelled 已停止。
notify 記要通知哪裡（例如 telegram），delivered 記已經通知過的地方，通知的程式自己負責補發。
kind="notice" 是給你的一則通知（例如主題清單空了），不用做，直接算完成。
"""
import contextlib
import datetime as dt
import fcntl
import json
import os
import re
import uuid

from ..paths import DATA

DIR = os.path.join(DATA, "jobs")
FINISHED = ("done", "failed", "cancelled")
STATE_ZH = {"queued": "排隊中", "running": "做片中", "done": "完成", "failed": "失敗", "cancelled": "已停止"}


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _private_dirs():
    """工作清單、紀錄裡有主題、檔案路徑：資料夾設成只有自己的帳號讀得到（0700）。"""
    for d in (os.path.dirname(DIR), DIR):
        os.makedirs(d, exist_ok=True)
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass


@contextlib.contextmanager
def _locked():
    _private_dirs()
    with open(os.path.join(DIR, ".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def _path(jid):
    if not re.fullmatch(r"[0-9A-Za-z-]{1,60}", str(jid or "")):
        raise ValueError("工作編號格式不對")
    return os.path.join(DIR, f"{jid}.json")


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(job):
    tmp = _path(job["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(job["id"]))


def add(kind, args=None, source="cli", notify=(), publish=None, text=None):
    """加一件工作。args：make 用 topic／motion／seconds／lang。publish：品管全過後要不要上傳（見 worker）。"""
    # 編號照時間排（含微秒），同一秒加的工作也照順序做
    job = {"id": f"{dt.datetime.now():%Y%m%d-%H%M%S-%f}-{uuid.uuid4().hex[:3]}", "kind": kind, "args": args or {},
           "source": source, "notify": list(notify), "publish": publish, "state": "queued", "created": _now(),
           "started": None, "finished": None, "pid": None, "log": None, "result": None, "error": None,
           "cancel": False, "delivered": {}}
    if kind == "notice":
        job.update(state="done", text=text, finished=job["created"])
    with _locked():
        _write(job)
    return job


def get(jid):
    try:
        return _read(_path(jid))
    except ValueError:
        return None


def all_jobs():
    """全部工作，舊的在前。"""
    if not os.path.isdir(DIR):
        return []
    out = [_read(os.path.join(DIR, n)) for n in sorted(os.listdir(DIR)) if n.endswith(".json")]
    return [j for j in out if j]


def update(jid, **fields):
    with _locked():
        job = get(jid)
        if job is None:
            return None
        job.update(fields)
        _write(job)
        return job


def work():
    """要做的工作（不含通知），舊的在前。"""
    return [j for j in all_jobs() if j["kind"] != "notice"]


def queued():
    return [j for j in work() if j["state"] == "queued"]


def running():
    return next((j for j in work() if j["state"] == "running"), None)


def cancel(jid):
    """排隊中的直接取消；做片中的做記號，由引擎用 Ctrl-C 的方式停（讓流水線收尾、放掉生成鎖）。"""
    with _locked():
        job = get(jid)
        if not job or job["state"] in FINISHED:
            return None
        if job["state"] == "queued":
            job.update(state="cancelled", finished=_now())
        else:
            job["cancel"] = True
        _write(job)
        return job


def _drop(job):
    """刪掉一件已結束工作的紀錄（JSON 和它的 .log）。成品不在這裡，不會動到。"""
    os.remove(_path(job["id"]))
    lp = job.get("log")
    if lp and os.path.realpath(lp).startswith(os.path.realpath(DIR) + os.sep):
        with contextlib.suppress(OSError):
            os.remove(lp)


def _clearable(job):
    """已結束，而且該送的通知（例如 Telegram）都送出了，才能刪；不然手機會收不到成品。"""
    sent = job.get("delivered") or {}
    return job["state"] in FINISHED and all(sent.get(t) for t in job.get("notify") or [])


def remove(jid):
    """刪一筆紀錄。只刪已結束、通知已送出的（排隊中、做片中的要先取消）。回傳被刪的工作或 None。"""
    with _locked():
        job = get(jid)
        if not job or not _clearable(job):
            return None
        _drop(job)
        return job


def clear_finished():
    """清掉所有已結束的紀錄（完成、失敗、已停止、通知）；排隊中、做片中、通知還沒送出的留著。回傳刪了幾筆。"""
    n = 0
    with _locked():
        for job in all_jobs():
            if _clearable(job):
                _drop(job)
                n += 1
    return n


MOTIONS = ("kenburns", "i2v", "blender", "scene")
MOTION_ZH = {"kenburns": "推鏡", "i2v": "AI 動態", "blender": "Blender 動畫", "scene": "Blender 場景"}


def label(job):
    a = job.get("args") or {}
    if job["kind"] == "make":
        m = a.get("motion")
        return (f"「{a.get('topic')}」" + (f"（{MOTION_ZH[m]}）" if m in ("kenburns", "blender", "scene") else "")
                + (f"・{a['note']}" if a.get("note") else ""))
    if job["kind"] == "repair":
        return f"自動修「{a.get('scene') or a.get('topic')}」"
    return job["kind"]


def argv(job):
    """對應的 shorts-pilot 指令。"""
    a = job.get("args") or {}
    if job["kind"] == "repair":  # 品管沒過的自動修（pipeline/repair.py）
        return ["repair", a["job"]]
    if job["kind"] != "make":
        raise ValueError(f"引擎只做片和自動修，不跑 {job['kind']}")
    out = ["make"]
    for k in ("motion", "seconds", "lang", "day", "scene"):
        if a.get(k):
            out += [f"--{k}", str(a[k])]
    if a.get("lines"):
        out += ["--lines-json", json.dumps(a["lines"], ensure_ascii=False)]
    return out + ["--", a["topic"]]  # 「--」之後一律當主題，主題寫成 --xxx 也不會被當成參數
