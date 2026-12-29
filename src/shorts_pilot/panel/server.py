"""shorts-pilot 控制台：本機網頁（http://127.0.0.1:8791），和 Telegram 共用同一份工作清單與 Claude 大腦。

- 只聽 127.0.0.1，只接受本機網址（擋 DNS rebinding）；每個會改東西的請求都要帶這次啟動產生的通行碼。
- 只用 Python 標準庫，不用額外套件。
- 打字交辦和 Telegram 一樣：Claude 只能從固定的動作裡選一個，先給你看要做什麼，按確認才做；改不了程式、刪不了檔。
- 會上傳的只有：你在「做片」勾了上傳，或排程規則設了上傳，而且品管全過。
"""
import datetime as dt
import glob
import json
import mimetypes
import os
import re
import secrets as pysecrets
import subprocess
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from .. import __version__, settings
from ..analytics import quota
from ..analytics import stats as ystats
from ..engine import jobs, schedule
from ..engine.worker import Engine
from ..paths import DATA, SOCIAL_HOME
from . import activity, check, health, library, progress

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("SHORTS_PILOT_PANEL_PORT", "8791"))
LOG = os.path.join(DATA, "panel.log")
TOKEN = pysecrets.token_urlsafe(24)
_pending = {}            # 打字交辦、等你按確認的動作
SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                    "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin"}
VIEWS = {"/api/overview": "build", "/api/bank": "bank_view", "/api/long": "long_view", "/api/learn": "learn_view"}
_cache = {}
_review = {"running": False, "msg": None}
_review_lock = threading.Lock()
REVIEW_DIR = os.path.join(SOCIAL_HOME, "週檢討")
REVIEW_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.md$")


def log(msg):
    os.makedirs(DATA, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


# ---------- 狀態 ----------
def memory():
    try:
        out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True, timeout=5).stdout
        m = re.search(r"free percentage:\s*(\d+)%", out)
        return int(m.group(1)) if m else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def comfy_up():
    import urllib.request
    try:
        urllib.request.urlopen("http://127.0.0.1:8188/system_stats", timeout=1.5)
        return True
    except OSError:
        return False


def engine_running():
    import fcntl
    from ..engine.worker import LOCK
    if not os.path.exists(LOCK):
        return False
    with open(LOCK) as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
            return False
        except BlockingIOError:
            return True


def _tail(path, n=1):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [x.rstrip() for x in f.readlines() if x.strip()]
        return lines[-n:]
    except (OSError, TypeError):
        return []


def job_view(j):
    v = {k: j.get(k) for k in ("id", "kind", "state", "source", "created", "started", "finished", "result",
                                "error", "publish", "published", "cancel", "args")}
    v["label"], v["state_zh"] = jobs.label(j), jobs.STATE_ZH.get(j["state"], j["state"])
    if j["state"] == "running":
        v["tail"] = (_tail(j.get("log")) or [""])[0][-200:]
        v["minutes"] = round((dt.datetime.now() - dt.datetime.fromisoformat(j["started"])).total_seconds() / 60)
        if j.get("kind") == "make":
            v["progress"] = progress.state(j)
            pv = progress.preview(j)
            v["preview"] = {"kind": "video" if pv.endswith(".mp4") else "image",
                            "v": int(os.path.getmtime(pv))} if pv else None
    return v


def status():
    from ..analytics import quota
    from ..pipeline import gate
    work = jobs.work()
    nxt = schedule.next_run()
    q = _cached("quota", 30, quota.used_today)
    try:
        from ..bot.telegram import CHAT_KEY
        from .. import secrets
        tg = _cached("tg", 300, lambda: bool(secrets.get(CHAT_KEY)))
    except Exception:
        tg = False
    return {
        "engine": engine_running(), "comfy": _cached("comfy", 5, comfy_up), "memory_free": _cached("mem", 10, memory),
        "console_busy": _cached("console", 10, gate.console_busy),
        "running": next((job_view(j) for j in work if j["state"] == "running"), None),
        "queued": [job_view(j) for j in work if j["state"] == "queued"],
        "recent": [job_view(j) for j in reversed(work) if j["state"] in jobs.FINISHED][:30],
        "quota": {"used": q["units"], "daily": quota.DAILY, "uploads_left": quota.remaining() // quota.upload_cost()},
        "next_run": nxt.isoformat(timespec="minutes") if nxt else None,
        "nightly_at": _nightly_at(), "channel_names": _channel_names(),
        "topics": len(schedule.topics()), "telegram": tg, "public_allowed": settings.public_allowed(),
        "default_channel": settings.default_channel(),
    }


def _nightly_at():
    """下一次每晚排片的時間；頻道都暫停或沒綁定就是 None。"""
    from ..engine import channels
    from . import automap
    if not channels.active():
        return None
    return _iso(automap._next_daily(dt.datetime.now(), str(channels.config().get("nightly_at", "00:00"))))


def _channel_names():
    from ..engine import channels
    return {k: v.get("name", k) for k, v in (channels.config().get("channels") or {}).items()}


def schedule_view():
    p = schedule.planner()
    return {"rules": [dict(r, text=schedule.describe(r)) for r in schedule.rules()], "topics": schedule.topics(),
            "planner": dict(p, text=schedule.describe_planner(p)),
            "next_run": _iso(schedule.next_run()),
            "channels": _channels()}


def _iso(t):
    return t.isoformat(timespec="minutes") if t else None


def _channels():
    from .. import settings
    return list(settings.load().get("youtube", {}).get("channels", {}))


def calendar(days=14):
    """週曆：排程做片（預計主題）、每週選題、已排好的公開時間、排隊中指定公開時間的片。"""
    now = dt.datetime.now().astimezone()
    end = now + dt.timedelta(days=days)
    evs = schedule.upcoming(days)
    for e in lib():
        y = e["platforms"]["youtube"]
        at = y and y["state"].get("publish_at")
        if at:
            t = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
            if now <= t < end:
                evs.append({"at": t.replace(tzinfo=None).isoformat(timespec="minutes"), "kind": "publish",
                            "text": "YouTube 公開：" + e["title"], "id": e["id"]})
    for j in jobs.work():
        at = (j.get("publish") or {}).get("at_iso")
        if at and j["state"] in ("queued", "running"):
            t = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone()
            evs.append({"at": t.replace(tzinfo=None).isoformat(timespec="minutes"), "kind": "publish",
                        "text": f"YouTube 公開（做好後）：{jobs.label(j)}"})
    evs += _auto_events(now, end, {(e["at"], e["kind"]) for e in evs})
    evs.sort(key=lambda e: e["at"])
    return {"from": now.date().isoformat(), "days": days, "events": evs}


def _auto_events(now, end, have):
    """週曆的多頻道部分：每晚排片（今晚那場附片名）、素材庫看不到的公開（長片）、還沒有片的公開時段。"""
    from ..engine import channels
    from ..pipeline import teaser
    from . import overview
    out, errs = [], []
    plan, first = overview._safe(overview.tonight, ({}, None), errs, "今晚的排片")
    for m in errs:
        log("週曆：" + m)
    if first and channels.active():
        t = first
        while t < end.replace(tzinfo=None):
            out.append({"at": _iso(t), "kind": "make", "text": "每晚做片", "missing": 0,
                        "topics": [x["title"] for v in plan.values() for x in v] if t == first else []})
            t += dt.timedelta(days=1)
    films = {**{f["id"]: f["title"] for f in overview._long()["history"]}, **teaser.titles()}
    for code in channels.managed():
        name, busy = channels.channel(code).get("name", code), channels.taken(code)
        for p in channels.published():
            if p.get("channel") == code and p.get("publish_at"):
                t = overview._local(p["publish_at"])
                if now.replace(tzinfo=None) <= t < end.replace(tzinfo=None) and (_iso(t), "publish") not in have:
                    out.append({"at": _iso(t), "kind": "publish", "text": f"{name}：{films.get(p['scene'], p['scene'])}"})
        if channels.channel(code).get("paused"):
            continue
        for t, _ in channels.slot_times(code, days=(end - now).days):
            iso = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if t > now and iso not in busy:
                out.append({"at": _iso(overview._local(iso)), "kind": "slot", "text": f"{name} 的空時段"})
    return out


def lib():
    """素材庫＋最新 YouTube 數據（公開狀態以 YouTube 回傳為準）。"""
    return ystats.merge(library.scan())


def insights(name=None):
    """數據分頁：每支上傳過的片的觀看數、倍數，加上週檢討。"""
    d = ystats.load()
    items = ystats.merge(library.scan(), d)
    rows, uploaded = [], 0
    for e in items:
        y = e["platforms"]["youtube"]
        if not y:
            continue
        uploaded += 1
        st = y.get("stats") or {}
        rows.append({"id": e["id"], "title": e["title"], "date": e["date"], "cover": e["cover"], "url": y.get("url"),
                     "state": y["state"], "channel": y.get("channel"), "has": "views" in st,
                     **{k: st.get(k) for k in ("views", "likes", "comments", "multiple")}})
    rows.sort(key=lambda r: (r["views"] is not None, r["views"] or 0), reverse=True)
    names = sorted((os.path.basename(p) for p in glob.glob(os.path.join(REVIEW_DIR, "*.md"))
                    if REVIEW_NAME.match(os.path.basename(p))), reverse=True)
    pick = name if name in names else (names[0] if names else None)
    text = None
    if pick:
        with open(os.path.join(REVIEW_DIR, pick), encoding="utf-8") as f:
            text = f.read()
    return {"fetched_at": d.get("fetched_at"), "errors": d.get("errors", {}), "medians": d.get("medians", {}),
            "rows": rows, "uploaded": uploaded, "channels": _channels(),
            "quota": {"used": quota.used_today()["units"], "daily": quota.DAILY},
            "review": {"name": pick, "text": text, "all": names, "running": _review["running"], "msg": _review["msg"]}}


def _run_review(channel, days):
    from ..analytics.review import review
    try:
        p = review(days, channel, log=lambda m: log("週檢討：" + m))
        _review["msg"] = {"ok": True, "text": f"週檢討完成（{os.path.basename(p)}）"}
    except Exception as e:
        _review["msg"] = {"ok": False, "text": f"週檢討失敗：{type(e).__name__}: {e}"}
    finally:
        _review["running"] = False


def comments_action(body):
    """數據分頁的「觀眾在說什麼」：更新留言、把觀眾想看的主題加進主題清單（只接受 Claude 整理出來的那幾個）。"""
    from ..analytics import comments
    act = body.get("action")
    if act == "refresh":
        if not _channels():
            return {"error": "還沒綁定 YouTube 頻道"}
        if not comments.refresh_bg(log=lambda m: log("留言：" + m)):
            return {"error": "已經在更新留言了"}
        return {"ok": True, "msg": "開始抓留言，有新留言會請 Claude 分類（約 1 分鐘）"}
    if act == "add_topic":
        t = str(body.get("topic") or "").strip()
        if t not in [i["topic"] for i in comments.view()["topic_ideas"]]:
            return {"error": "這不是觀眾留言整理出來的主題"}
        try:
            n = schedule.add_topic(t, source="comments")
        except ValueError as e:
            return {"error": str(e)}
        return {"ok": True, "msg": f"已加進主題清單（第 {n} 個）"}
    return {"error": "不認得的動作"}


def system_view():
    """系統分頁：預設頻道、做片時暫停 Argus、素材空間。"""
    from ..pipeline import argus
    from . import overview, storage
    return {"channels": [{"code": c, "title": (settings.load().get("youtube", {}).get("channels", {}).get(c) or {}).get("channel_title")}
                         for c in _channels()],
            "default_channel": settings.default_channel(),
            "voice": overview.voice(),
            "argus": {"enabled": argus.enabled(), "available": argus.available(), "paused_now": os.path.exists(argus.FLAG)},
            "storage": storage.usage()}


def settings_action(body):
    """控制台「系統」分頁的開關：公開發文（打開要帶 confirm="公開"）、預設頻道、做片時暫停 Argus、清理素材空間。"""
    act = body.get("action")
    if act == "default_channel":
        try:
            code = settings.set_default_channel(body.get("channel"))
        except (OSError, ValueError, RuntimeError) as e:
            return {"error": str(e)}
        return {"ok": True, "msg": f"預設頻道改成「{code}」：之後沒指定頻道的上傳、數據、靈感都用它。"}
    if act == "argus":
        try:
            on = settings.set_pause_openclaw(body.get("on"))
        except (OSError, RuntimeError) as e:
            return {"error": str(e)}
        return {"ok": True, "msg": "已打開：之後做片會先暫停 Argus，做完開回來。" if on else "已關閉：做片時 Argus 照常運作。"}
    if act == "clean":
        from . import storage
        busy = bool(jobs.running())
        try:
            r = storage.clean(days=int(body.get("days") or 7), busy=busy)
        except RuntimeError as e:
            return {"error": str(e)}
        mb = r["bytes"] / 1e6
        return {"ok": not r["errors"], "msg": f"已把 {r['moved']} 個中間檔資料夾移到垃圾桶，約 {mb:,.0f} MB。清空垃圾桶前都救得回來。"
                + (f"（{len(r['errors'])} 個沒搬成功）" if r["errors"] else "")}
    if act != "public":
        return {"error": "不認得的設定"}
    on = bool(body.get("on"))
    if on and body.get("confirm") != "公開":
        return {"error": "要打開公開發文，請在確認框輸入「公開」"}
    try:
        settings.set_public(on)
    except (OSError, RuntimeError) as e:
        return {"error": str(e)}
    return {"ok": True, "public_allowed": on,
            "msg": "已打開：之後排程規則和做片可以選「排程公開」；已經上傳的私人影片不會自動變公開。" if on
            else "已關閉：之後任何影片都只會是私人，排程公開會被拒絕。"}


def inspire_view(code=None):
    from ..engine import channels as chs
    from ..research import inspire
    codes = inspire.channels()
    code = code if code in codes else (codes[0] if codes else None)
    d, cfg = inspire.load(code), inspire.settings(code)
    return {**d, "settings": cfg, "running": inspire.RUN["running"], "msg": inspire.RUN["msg"],
            "cost": inspire.estimate(len(cfg["queries"])), "quota_left": quota.remaining(code) if code else 0,
            "channels": _channels(), "channel": code,
            "insp_channels": [{"code": c, "name": chs.channel(c).get("name", c)} for c in codes]}


def inspire_action(body):
    from ..research import inspire
    act = body.get("action")
    if act == "refresh":
        codes = inspire.channels()
        if not codes:
            return {"error": "還沒有經營中的頻道（channels.yaml 要有 per_day 和 trends，頻道要綁定），抓不到排行"}
        code = body.get("channel") if body.get("channel") in codes else codes[0]
        q = body.get("query")
        queries = None
        if q is not None:
            q = str(q).strip()
            if not 2 <= len(q) <= 60:
                return {"error": "關鍵字要 2–60 個字"}
            queries = [q]
        if not inspire.run_bg(code, queries, log=lambda m: log("靈感：" + m)):
            return {"error": "已經在抓了，等一下"}
        return {"ok": True, "msg": f"開始抓 {inspire.settings(code)['name']} 了，大約 1–2 分鐘（花這個頻道的一點 YouTube 配額，只讀，不會改任何影片）"}
    if act == "topic":
        try:
            n = schedule.add_topic(str(body.get("topic") or "").strip(), source="inspire")
        except ValueError as e:
            return {"error": str(e)}
        return {"ok": True, "msg": f"已加進主題清單（第 {n} 個）"}
    return {"error": "不認得的動作"}


def insights_action(body):
    act = body.get("action")
    if act == "refresh":
        did, msg = ystats.refresh(log=lambda m: log("數據：" + m))
        return {"ok": True, "msg": msg, "fetched": did}
    if act == "review":
        chans = _channels()
        ch = body.get("channel") or (chans[0] if chans else None)
        if ch not in chans:
            return {"error": "這個頻道代號還沒綁定"}
        days = body.get("days", 7)
        if not isinstance(days, int) or not 1 <= days <= 90:
            return {"error": "天數要在 1 到 90 之間"}
        with _review_lock:
            if _review["running"]:
                return {"error": "週檢討已經在產生了"}
            _review.update(running=True, msg=None)
        threading.Thread(target=_run_review, args=(ch, days), daemon=True).start()
        return {"ok": True, "msg": "週檢討產生中，大約 1 分鐘（只讀數據，不會改影片）"}
    return {"error": "不認得的動作"}


# ---------- 會改東西的動作 ----------
def _publish_spec(p):
    """做片表單的上傳設定 → 工作的 publish 欄位；回傳 (spec, 錯誤)。"""
    mode = (p or {}).get("mode", "off")
    if mode == "off":
        return None, None
    if mode not in ("private", "scheduled"):
        return None, "上傳方式只有不上傳、私人、排程公開"
    ch = p.get("channel") or settings.default_channel()
    if ch not in _channels():
        return None, f"頻道代號「{ch}」還沒綁定"
    spec = {"channel": ch, "at": None}
    if mode == "scheduled" and not settings.public_allowed():
        return None, settings.HOLD_MSG
    if mode == "scheduled":
        try:
            local = dt.datetime.fromisoformat(p.get("at_local", "")).astimezone()
        except ValueError:
            return None, "排程公開要給日期和時間"
        if local < dt.datetime.now().astimezone() + dt.timedelta(hours=1):
            return None, "排程公開時間至少要在一小時後（做片也要時間）"
        spec["at_iso"] = local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return spec, None


def scenes_view():
    from ..pipeline import scene
    out = []
    for k, t in scene.templates().items():
        out.append({"id": k, "menu": t["menu"], "title": t["title"], "summary": t["summary"], "topic": t["topic"],
                    "seconds": t["seconds"], "est_min": t.get("est_min"), "kind": t["kind"],
                    "narration": [{"at": n["at"], "text": n["text"], "window": w, "max_words": scene.max_words(w)}
                                  for n, w in zip(t["narration"], scene.windows(t))],
                    "youtube_title": t["youtube"]["title"], "ready": t.get("ready", True), "check": t.get("check", "")})
    return {"scenes": out}


def make(body):
    if body.get("motion") == "scene":   # Blender 程式場景：主題、長度、語言都由範本決定，只收旁白
        from ..pipeline import scene
        try:
            t = scene.get(str(body.get("scene") or ""))
            lines = scene.check_lines(t, body.get("lines"))
        except ValueError as e:
            return {"error": str(e)}
        args = {"topic": t["topic"], "motion": "scene", "scene": t["id"]}
        if lines != [n["text"] for n in t["narration"]]:
            args["lines"] = lines
        body = {"publish": body.get("publish")}
    else:
        topic = (body.get("topic") or "").strip()
        if len(topic) < 3:
            return {"error": "主題太短"}
        args = {"topic": topic}
        if body.get("motion") in ("kenburns", "i2v", "blender"):
            args["motion"] = body["motion"]
    if body.get("seconds"):
        sec = int(body["seconds"])
        if not 20 <= sec <= 60:
            return {"error": "長度要在 20–60 秒"}
        args["seconds"] = sec
    if body.get("lang") in ("en", "zh"):
        args["lang"] = body["lang"]
    spec, err = _publish_spec(body.get("publish"))
    if err:
        return {"error": err}
    ahead = len(jobs.queued()) + (1 if jobs.running() else 0)
    j = jobs.add("make", args, source="panel", notify=["telegram"], publish=spec)
    log(f"排進 {jobs.label(j)}（上傳：{spec}）")
    return {"ok": True, "job": job_view(j), "ahead": ahead}


def ask(text):
    """打字交辦：交給 Claude 轉成固定動作，回傳要做什麼和確認用的 key。"""
    from ..bot.server import intent_prompt
    from ..providers.brain import BrainError, ask_json, load_schema
    try:
        it = ask_json(intent_prompt(text), load_schema("bot_intent.v1.json"), retries=1, timeout=120,
                      model="sonnet", purpose="panel-intent")
    except BrainError as e:
        return {"reply": f"Claude 沒有回應：{e}"}
    act = it["action"]
    if act in ("make", "topic") and not it.get("topic"):
        act = "none"
    plan = None
    if act == "make":
        a = {"topic": it["topic"]}
        for k in ("motion", "seconds"):
            if it.get(k):
                a[k] = it[k]
        plan = {"kind": "make", "args": a, "text": f"做一支片：{jobs.label({'kind': 'make', 'args': a})}，不上傳"}
    elif act == "topic":
        plan = {"kind": "topic", "topic": it["topic"], "text": f"加進主題清單：{it['topic']}"}
    elif act == "schedule_set":
        rule, cur, err = schedule.rule_from_intent(it)
        if err:
            return {"reply": f"這樣設不行：{err}"}
        warn = "（會自動上傳，品管全過才傳）" if rule["publish"]["mode"] != "off" else ""
        plan = {"kind": "schedule_set", "rule": rule,
                "text": f"排程存成：{schedule.describe(rule)}{warn}" + (f"\n目前：{schedule.describe(cur)}" if cur else "")}
    elif act in ("schedule_on", "schedule_off"):
        plan = {"kind": act, "text": "啟用主題清單排程" if act == "schedule_on" else "暫停主題清單排程"}
    elif act == "channel_set":
        from ..engine import channels
        try:
            p = channels.control_from_intent(it)
        except ValueError as e:
            return {"reply": f"{e}。也可以到「頻道」頁直接按。"}
        plan = {"kind": act, "control": p, "text": p["text"]}
    out = {"reply": it["reply"], "action": act}
    if plan:
        key = uuid.uuid4().hex[:10]
        _pending[key] = plan
        out.update(key=key, plan=plan["text"])
    return out


def confirm(key):
    plan = _pending.pop(key, None)
    if not plan:
        return {"error": "這個確認已經過期了"}
    k = plan["kind"]
    if k == "make":
        j = jobs.add("make", plan["args"], source="panel", notify=["telegram"])
        return {"ok": True, "msg": f"已排進佇列：{jobs.label(j)}"}
    if k == "topic":
        n = schedule.add_topic(plan["topic"], source="panel")
        return {"ok": True, "msg": f"已加進主題清單（第 {n} 個）"}
    if k == "schedule_set":
        schedule.set_rule(plan["rule"])
        return {"ok": True, "msg": "排程已存：" + schedule.describe(plan["rule"])}
    if k == "channel_set":
        from ..engine import channels
        return {"ok": True, "msg": channels.apply_control(plan["control"])}
    for r in schedule.rules():
        schedule.enable(r["id"], k == "schedule_on")
    return {"ok": True, "msg": "已啟用排程" if k == "schedule_on" else "已暫停排程"}


def schedule_action(body):
    act = body.get("action")
    if act == "set":
        r = body.get("rule") or {}
        rule = {"id": r.get("id") or "nightly", "enabled": bool(r.get("enabled", True)), "days": r.get("days") or [],
                "time": r.get("time"), "count": int(r.get("count") or 1), "motion": r.get("motion") or "kenburns",
                "seconds": int(r.get("seconds") or 40), "publish": r.get("publish") or {"mode": "off"}}
        if not rule["publish"].get("channel"):
            rule["publish"]["channel"] = settings.default_channel()
        if rule["publish"]["mode"] != "off" and rule["publish"]["channel"] not in _channels():
            return {"error": f"頻道代號「{rule['publish']['channel']}」還沒綁定"}
        schedule.set_rule(rule)
        return {"ok": True, "msg": "已存：" + schedule.describe(rule)}
    if act in ("on", "off"):
        if not schedule.enable(body.get("id") or "nightly", act == "on"):
            return {"error": "沒有這條規則"}
        return {"ok": True}
    if act == "topic_add":
        n = schedule.add_topic(body.get("topic"), source="panel")
        return {"ok": True, "msg": f"已加入，第 {n} 個"}
    if act == "plan":
        from ..engine import planner
        added = planner.plan(min(max(int(body.get("count") or 7), 1), 14), log=lambda m: log("選題：" + m))
        return {"ok": True, "msg": (f"加進 {len(added)} 個：" + "、".join(added)) if added else "想的都跟做過的太像，沒有加新的"}
    if act == "planner":
        p = schedule.set_planner(day=body.get("day"), time=body.get("time"), count=body.get("count"),
                                 enabled=body.get("enabled"))
        return {"ok": True, "msg": "已存：" + schedule.describe_planner(p)}
    if act == "topic_rm":
        return {"ok": True, "msg": "已刪掉：" + schedule.remove_topic(int(body.get("index")))}
    return {"error": "不認得的動作"}


# ---------- HTTP ----------
class Handler(BaseHTTPRequestHandler):
    server_version = "shorts-pilot-panel"

    def log_message(self, fmt, *args):  # 不把每個請求印出來
        pass

    def host_ok(self):
        """只接受本機網址（擋 DNS rebinding），也擋其他網站從你的瀏覽器偷發來的請求（含 <video src> 這種內嵌）。"""
        if (self.headers.get("Host") or "").split(":")[0] not in ("127.0.0.1", "localhost"):
            return False
        return self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, {"error": "只接受本機"})
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
                    html = f.read().replace("__TOKEN__", TOKEN).replace("__VERSION__", __version__)
                return self.send(200, html, "text/html; charset=utf-8",
                                 {"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                             "script-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                                             "media-src 'self'; frame-ancestors 'none'"})
            if u.path == "/api/status":
                return self.send(200, status())
            if u.path == "/api/library":
                return self.send(200, lib())
            if u.path == "/api/episode":
                p = library.safe_path(q.get("id"))
                e = library.episode(p, full=True) if p else None
                e = ystats.merge([e])[0] if e else None
                if e:
                    e["uploading"] = _uploads.get(e["id"])
                return self.send(200, e) if e else self.send(404, {"error": "找不到這支片"})
            if u.path == "/api/schedule":
                return self.send(200, schedule_view())
            if u.path == "/api/inspire":
                return self.send(200, inspire_view(q.get("channel")))
            if u.path == "/api/health":
                return self.send(200, health.run())
            if u.path == "/api/system":
                return self.send(200, system_view())
            if u.path == "/api/check":
                v = check.view(q.get("id", ""))
                return self.send(200, v) if v else self.send(404, {"error": "找不到這支片"})
            if u.path == "/api/comments":
                from ..analytics import comments
                return self.send(200, comments.view())
            if u.path == "/api/lessons":
                from ..pipeline import lessons
                return self.send(200, {**lessons.load(), "running": lessons.RUN["running"], "msg": lessons.RUN["msg"]})
            if u.path == "/api/thumb":
                from ..research import inspire
                p = inspire.thumb(q.get("id", ""))
                return self.send_file(p) if p else self.send(404, {"error": "沒有這張縮圖"})
            if u.path == "/api/insights":
                return self.send(200, insights(q.get("review")))
            if u.path == "/api/calendar":
                return self.send(200, calendar(min(int(q.get("days", 14)), 42)))
            if u.path in VIEWS:
                from . import overview
                return self.send(200, getattr(overview, VIEWS[u.path])())
            if u.path == "/api/voice":      # 現在用的英文旁白聲音（固定那一個檔案，不吃網址給的路徑）
                from ..pipeline import studio
                return self.send_file(studio.NARRATOR) if os.path.exists(studio.NARRATOR) else self.send(404, {"error": "找不到聲音檔"})
            if u.path == "/api/automap":
                from . import automap
                return self.send(200, automap.build())
            if u.path == "/api/channels":
                from ..analytics import chanstats
                return self.send(200, chanstats.view())
            if u.path == "/api/scenes":
                return self.send(200, scenes_view())
            if u.path == "/api/jobs":
                return self.send(200, {"jobs": jobs_list(q.get("state"), (q.get("q") or "")[:80])})
            if u.path == "/api/activity":
                return self.send(200, {"items": activity.read(min(int(q.get("n", 300)), 2000), (q.get("q") or "")[:80])})
            if u.path == "/api/syslog":
                return self.send(200, syslog(min(int(q.get("n", 200)), 2000)))
            if u.path == "/api/log":
                j = jobs.get(q.get("id", "")) if re.fullmatch(r"[0-9A-Za-z-]{1,60}", q.get("id", "")) else None
                if not j:
                    return self.send(404, {"error": "沒有這件工作"})
                return self.send(200, {"lines": _tail(j.get("log"), int(q.get("n", 200)))})
            if u.path.startswith("/media/"):
                return self.media(unquote(u.path[len("/media/"):]))
            if u.path == "/api/preview":  # 執行中那支片最新的畫面（路徑由伺服器自己找，不吃網址給的路徑）
                j = jobs.get(q.get("id", "")) if re.fullmatch(r"[0-9A-Za-z-]{1,60}", q.get("id", "")) else None
                p = progress.preview(j) if j and j.get("state") == "running" else None
                return self.send_file(p) if p else self.send(404, {"error": "還沒有畫面"})
            return self.send(404, {"error": "沒有這個網址"})
        except Exception as e:
            log(f"GET {u.path} 出錯：{type(e).__name__}: {e}")
            return self.send(500, {"error": str(e)})

    def media(self, rel):
        p = library.safe_path(rel)
        if not p or not os.path.isfile(p):
            return self.send(404, {"error": "找不到檔案"})
        return self.send_file(p)

    def send_file(self, p):
        size = os.path.getsize(p)
        ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        start, end = 0, size - 1
        if rng and (rng.group(1) or rng.group(2)):
            if rng.group(1):
                start = int(rng.group(1))
                end = int(rng.group(2)) if rng.group(2) else size - 1
            else:
                start = max(0, size - int(rng.group(2)))
            end = min(end, size - 1)
            if start > end:
                return self.send(416, b"", extra={"Content-Range": f"bytes */{size}"})
        length = end - start + 1
        self.send_response(206 if rng and (rng.group(1) or rng.group(2)) else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(length))
        if rng and (rng.group(1) or rng.group(2)):
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with open(p, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    def do_POST(self):
        if not self.host_ok():
            return self.send(403, {"error": "只接受本機"})
        if self.headers.get("X-Panel-Token") != TOKEN:
            return self.send(403, {"error": "通行碼不對（重新整理頁面）"})
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            return self.send(403, {"error": "只接受本機"})
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 64 * 1024:
                return self.send(413, {"error": "內容太大"})
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self.send(415, {"error": "只收 JSON"})
            body = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(body, dict):
                return self.send(400, {"error": "格式不對"})
            if u.path == "/api/make":
                r = make(body)
            elif u.path == "/api/cancel":
                j = jobs.cancel(body.get("id", ""))
                r = {"ok": True} if j else {"error": "這件工作已經結束或不存在"}
            elif u.path == "/api/ask":
                r = ask((body.get("text") or "").strip()[:500])
            elif u.path == "/api/confirm":
                r = confirm(body.get("key", ""))
            elif u.path == "/api/schedule":
                r = schedule_action(body)
            elif u.path == "/api/inspire":
                r = inspire_action(body)
            elif u.path == "/api/check":
                r = check.action(body)
            elif u.path == "/api/settings":
                r = settings_action(body)
            elif u.path == "/api/comments":
                r = comments_action(body)
            elif u.path == "/api/lessons":
                from ..pipeline import lessons
                if body.get("action") == "dismiss":
                    r = {"ok": True, "msg": "刪掉了，之後不會再加回來"} if lessons.dismiss(str(body.get("id"))) else {"error": "沒有這條規則"}
                elif body.get("action") == "distill":
                    r = {"ok": True, "msg": "重新整理中，約 1 分鐘"} if lessons.distill_bg() else {"error": "已經在整理了"}
                else:
                    r = {"error": "不認得的動作"}
            elif u.path == "/api/channel-control":
                from ..engine import channels as _chs
                got = _chs.set_control(str(body.get("channel") or ""), body.get("paused"), body.get("per_day"))
                r = {"ok": True, **got, "msg": _chs.control_text(body["channel"])}
            elif u.path == "/api/channels":
                from ..analytics import chanstats
                threading.Thread(target=chanstats.refresh, kwargs={"log": log}, daemon=True).start()
                r = {"ok": True, "msg": "更新中，約 10 秒後重新整理"}
            elif u.path == "/api/trends":
                from ..engine import channels as _chs
                from ..research import trends as _tr

                def _scan_all():
                    for code in _chs.active():
                        try:
                            res = _tr.scan(code, log=log)
                            jobs.add("notice", source="trends", notify=["telegram"], text=_tr.telegram_text(res))
                        except Exception as e:
                            log(f"趨勢 {code} 沒掃成：{type(e).__name__}: {e}")
                threading.Thread(target=_scan_all, daemon=True).start()
                r = {"ok": True, "msg": "掃描中，每個頻道約 1–3 分鐘，好了會發 Telegram"}
            elif u.path == "/api/insights":
                r = insights_action(body)
            elif u.path == "/api/jobs":
                r = jobs_action(body)
            elif u.path == "/api/activity":
                r = activity_action(body)
            elif u.path == "/api/syslog":
                r = syslog_clear()
            elif u.path == "/api/episode":
                r = episode_action(body)
            elif u.path == "/api/reveal":
                p = library.safe_path(body.get("id"))
                if not p or not os.path.exists(p):
                    r = {"error": "找不到"}
                else:
                    subprocess.run(["open", "-R", p], timeout=10)
                    r = {"ok": True}
            else:
                return self.send(404, {"error": "沒有這個網址"})
            try:
                record(u.path, body, r)
            except Exception as e:
                log(f"操作紀錄寫不進去：{e}")
            return self.send(400 if "error" in r else 200, r)
        except ValueError as e:
            return self.send(400, {"error": str(e)})
        except Exception as e:
            log(f"POST {u.path} 出錯：{type(e).__name__}: {e}")
            return self.send(500, {"error": str(e)})


# ---------- 紀錄分頁：工作紀錄、操作紀錄、系統紀錄 ----------
PATH_ZH = {"/api/make": "做片", "/api/cancel": "停止／取消工作", "/api/confirm": "確認打字交辦",
           "/api/schedule": "排程", "/api/inspire": "靈感", "/api/check": "影片檢查", "/api/settings": "系統設定",
           "/api/comments": "留言", "/api/lessons": "做片規則", "/api/insights": "數據", "/api/channels": "頻道數據", "/api/trends": "爆款趨勢",
           "/api/channel-control": "頻道開關"}
ACT_ZH = {"feedback": "評分", "redo": "重做一段", "still": "改成推鏡", "unstill": "改回動態", "set": "改規則",
          "on": "啟用", "off": "暫停", "topic_add": "加主題", "topic_rm": "刪主題", "plan": "請 Claude 想主題",
          "planner": "改每週選題", "refresh": "重新抓", "add_topic": "加進主題清單", "topic": "加進主題清單",
          "review": "做週檢討", "dismiss": "刪掉規則", "distill": "重新整理規則", "default_channel": "改預設頻道",
          "argus": "做片時暫停 Argus", "clean": "清理中間檔", "public": "公開發文開關"}
DETAIL_KEYS = ("topic", "motion", "seconds", "id", "beat", "stars", "comment", "channel", "on", "text", "index", "days", "paused", "per_day")


def record(path, body, r):
    """會改東西的請求都記一筆操作紀錄（只記主題、編號這類欄位，不記整包內容）。"""
    if path not in PATH_ZH:
        return
    act = body.get("action")
    what = PATH_ZH[path] + (f"：{ACT_ZH.get(act, act)}" if act else "")
    parts = [f"{k}={str(body[k])[:60]}" for k in DETAIL_KEYS if body.get(k) not in (None, "", [], {})]
    if path == "/api/cancel" and body.get("id"):
        j = jobs.get(body["id"])
        parts = [jobs.label(j)] if j else parts
    res = r.get("error") or r.get("msg") or ""
    activity.add(what, " · ".join(parts + ([str(res)[:200]] if res else [])), ok="error" not in r)


def jobs_list(state=None, q=None):
    out = []
    for j in reversed(jobs.all_jobs()):
        if state == "active" and j["state"] not in ("queued", "running"):
            continue
        if state and state not in ("active", "all") and j["state"] != state:
            continue
        v = job_view(j)
        if j.get("kind") == "notice":
            v["label"] = "通知：" + (j.get("text") or "")
        v["clearable"] = jobs._clearable(j)
        if q and q.lower() not in (v["label"] + " " + (j.get("error") or "") + " " + j["id"]).lower():
            continue
        out.append(v)
    return out


def jobs_action(body):
    act = body.get("action")
    if act == "remove":
        j = jobs.remove(body.get("id", ""))
        if not j:
            return {"error": "只能刪已結束、通知也送出的工作（排隊中、做片中的先取消）"}
        activity.add("刪除一筆工作紀錄", jobs.label(j) + f" · {j['id']}")
        return {"ok": True, "msg": "刪掉這筆紀錄了（成品不會動）"}
    if act == "clear":
        n = jobs.clear_finished()
        activity.add("清除已結束的工作紀錄", f"{n} 筆")
        return {"ok": True, "msg": f"清掉 {n} 筆已結束的紀錄；排隊中、做片中的留著，成品不會動。"}
    return {"error": "不認得的動作"}


def activity_action(body):
    if body.get("action") != "clear":
        return {"error": "不認得的動作"}
    n = activity.clear()
    activity.add("清除操作紀錄", f"清掉 {n} 筆")
    return {"ok": True, "msg": f"清掉 {n} 筆操作紀錄"}


def syslog(n=200):
    return {"lines": _tail(LOG, n)}


def syslog_clear():
    try:
        size = os.path.getsize(LOG)
        os.remove(LOG)
    except FileNotFoundError:
        size = 0
    activity.add("清除系統紀錄", f"{size / 1024:,.0f} KB")
    log("系統紀錄已清除")
    return {"ok": True, "msg": "系統紀錄清掉了"}


# ---------- 素材庫：手動上傳（私人）、移到垃圾桶 ----------
_uploads = {}   # 作品 id → {"state": running/done/failed, "msg", "url", "at"}
_uploads_lock = threading.Lock()


def _busy_with(ep):
    from ..pipeline.run import _slug
    slug = os.path.basename(ep)
    return any(_slug(j.get("args", {}).get("topic") or "") == slug
               for j in jobs.work() if j["state"] in ("queued", "running"))


def episode_action(body):
    from ..publish import youtube as yt
    rel = body.get("id") or ""
    ep = library.safe_path(rel)
    e = library.episode(ep) if ep and os.path.isdir(ep) else None
    if not e:
        return {"error": "找不到這支片"}
    act = body.get("action")
    if act == "upload":
        if e["platforms"]["youtube"]:
            return {"error": "這支已經上傳過了"}
        if e.get("wide"):
            return {"error": "長片由每天的長片排程上架（要先過長片的品管和評審關卡），不從這裡傳"}
        if e["qc"]["ok"] != e["qc"]["all"]:
            return {"error": f"品管 {e['qc']['ok']}/{e['qc']['all']}，沒全過的不上傳"}
        if quota.remaining() < quota.upload_cost():
            return {"error": "今天的 YouTube 配額不夠了，明天（太平洋時間午夜後）再傳"}
        with _uploads_lock:
            if (_uploads.get(rel) or {}).get("state") == "running":
                return {"error": "正在上傳了"}
            _uploads[rel] = {"state": "running", "msg": "上傳中…", "at": dt.datetime.now().isoformat(timespec="seconds")}
        ch = settings.default_channel()

        def run():
            lines = []
            try:
                res = yt.upload(ep, None, ch, log=lines.append)
                _uploads[rel] = {"state": "done", "msg": "已上傳（私人）", "url": res.get("url")}
                activity.add("上傳 YouTube（私人）", f"{e['title']} · 頻道 {ch} · {res.get('url')}")
            except Exception as err:
                _uploads[rel] = {"state": "failed", "msg": f"{type(err).__name__}: {err}"}
                activity.add("上傳 YouTube（私人）", f"{e['title']} · {err}", ok=False)
            log("手動上傳 " + rel + "：" + _uploads[rel]["msg"] + ("｜" + " / ".join(lines[-5:]) if lines else ""))

        threading.Thread(target=run, daemon=True).start()
        activity.add("開始上傳 YouTube（私人）", f"{e['title']} · 頻道 {ch}")
        return {"ok": True, "msg": "開始上傳（一律私人，只有你看得到），約 1–3 分鐘；好了這裡會顯示網址。"}
    if act == "trash":
        if _busy_with(ep):
            return {"error": "這支片還在佇列裡，做完或取消後再刪"}
        if (_uploads.get(rel) or {}).get("state") == "running":
            return {"error": "正在上傳，傳完再刪"}
        from . import storage
        os.makedirs(storage.TRASH, exist_ok=True)
        name = f"shorts-pilot {e['date']} {e['slug']} {dt.datetime.now():%Y%m%d-%H%M%S}"
        dst = os.path.join(storage.TRASH, name)
        import shutil
        shutil.move(ep, dst)
        yt_note = "；YouTube 上的影片沒有刪，要刪請到 YouTube Studio" if e["platforms"]["youtube"] else ""
        activity.add("把作品移到垃圾桶", f"{e['title']} · {rel}{yt_note}")
        return {"ok": True, "msg": f"移到垃圾桶了（清空垃圾桶前都救得回來）{yt_note}。"}
    return {"error": "不認得的動作"}


def main(open_browser=False):
    eng = Engine(log=lambda m: log("引擎：" + m))
    eng.busy = lambda: any(u.get("state") == "running" for u in list(_uploads.values()))
    started = eng.start_thread()
    log("控制台啟動；" + ("引擎在控制台裡執行" if started else "引擎已經在別的程式裡執行"))
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}/"
    print(f"shorts-pilot 控制台：{url}（只有這台 Mac 打得開；Ctrl-C 關閉）", flush=True)
    if open_browser:
        threading.Timer(0.8, lambda: subprocess.run(["open", url])).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        return 0
