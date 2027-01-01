"""控制台的總覽、題庫、長片、學到的事：把散在各處的實際紀錄整理成一頁看得懂的資料。

只讀檔案，不改任何東西、不花 API 配額。每一塊各自失敗、各自說明（_safe），一個檔案壞掉不會讓整頁空白。
"""
import datetime as dt
import json
import os

import yaml

from .. import settings
from ..paths import DATA
from . import automap

ROOT = automap.REPO
TASK_MIN = 60          # Claude 排程一場大約多久，只用來畫色塊寬度（沒有開始時間的紀錄）
STAGES = [("topic", "題目查證"), ("craft", "建模"), ("motion", "動作"), ("scene", "場景燈光"), ("audio", "旁白配樂"),
          ("render", "正式渲染"), ("review", "評審"), ("upload", "上架")]
STATUS_ZH = {"todo": "還沒做", "doing": "製作中", "fixing": "修改中", "done": "做好了", "tried": "試過沒過", "dropped": "重複不做"}


def _safe(fn, default, errors, what):
    try:
        return fn()
    except Exception as e:
        errors.append(f"{what}讀不到：{type(e).__name__}: {e}")
        return default


def _local(iso):
    """UTC ISO → 本機時間（不帶時區）。"""
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


def _iso(t):
    return t.isoformat(timespec="minutes") if t else None


def _yaml(name):
    with open(os.path.join(ROOT, "resources", name), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ---------- 今晚會做什麼 ----------
def tonight(templates=None):
    """今晚 00:00 會排的片（和引擎用同一個函式算，不另外猜）。回傳 (每頻道, 下次時間)。"""
    from ..engine import channels, jobs
    from ..pipeline import scene
    tpl = templates or scene.templates()
    busy = {(j.get("args") or {}).get("scene") for j in jobs.work()
            if j["state"] in ("queued", "running") or channels.waiting_upload(j)}
    picks, _ = channels.plan_tonight(tpl, busy=busy)
    out = {}
    for code, sids in picks.items():
        out[code] = [{"scene": s, "title": tpl[s]["youtube"]["title"], "voice": bool(tpl[s].get("narration"))} for s in sids]
    at = str(channels.config().get("nightly_at", "00:00"))
    return out, automap._next_daily(dt.datetime.now(), at)


# ---------- 今天的節目表 ----------
def day_tracks(now=None, all_jobs=None):
    """今天 00:00–24:00 每件自動化的實際時間：做完的用紀錄，還沒到的用排程。"""
    from ..engine import channels
    now = now or dt.datetime.now()
    today = now.date()
    day0 = dt.datetime.combine(today, dt.time())
    runs = [r for r in _task_log() if r["at"].date() == today]
    all_jobs = automap._jobs() if all_jobs is None else all_jobs

    def clip(start, end, title, state, note="", go=None):
        end = max(end, start + dt.timedelta(minutes=10))
        return {"from": max(0, (start - day0).total_seconds() / 864), "to": min(100, (end - day0).total_seconds() / 864),
                "at": start.strftime("%H:%M"), "title": title, "state": state, "note": note, "go": go}

    def task(name, title, go):
        t = automap.TASKS[name]
        if t["days"] == "每週一" and today.weekday() != 0:
            return []
        out, mine = [], sorted((r for r in runs if r["task"] == name), key=lambda r: r["at"])
        starts = sorted(dt.datetime.combine(today, dt.time(*map(int, h.split(":")))) for h in [t["at"], *t.get("more", [])])
        for i, s in enumerate(starts):
            until = starts[i + 1] if i + 1 < len(starts) else day0 + dt.timedelta(days=1)
            hit = next((r for r in mine if s <= r["at"] < until), None)
            if hit:
                out.append(clip(s, hit["at"], title, "done" if hit.get("ok") else "bad", hit.get("note") or "", go))
            else:
                late = (now - s).total_seconds() / 3600
                state = "next" if s > now else "run" if late < 4 else "miss"
                out.append(clip(s, s + dt.timedelta(minutes=TASK_MIN), title, state,
                                {"next": "還沒到時間", "run": "時間到了，還沒有完成紀錄", "miss": "沒有完成紀錄"}[state], go))
        return out

    def auto(hhmm, title, done, note, go):
        s = dt.datetime.combine(today, dt.time(*map(int, hhmm.split(":"))))
        return clip(s, s + dt.timedelta(minutes=30), title, "next" if s > now else "done" if done else "miss", note, go)

    make = []
    for j in all_jobs:
        if j.get("kind") != "make" or not j.get("started"):
            continue
        s = dt.datetime.fromisoformat(j["started"])
        e = dt.datetime.fromisoformat(j["finished"]) if j.get("finished") else now
        if e < day0 or s.date() > today:
            continue
        st = {"running": "run", "done": "done", "failed": "bad"}.get(j["state"], "off")
        r, pb = j.get("result") or {}, j.get("published") or {}
        if st == "done" and r and r.get("ok") != r.get("all"):
            st = "bad"
        note = (f"品管 {r['ok']}/{r['all']}" if r else "") + ("，已上傳" if pb.get("ok") else "") + (j.get("error") or "")
        make.append(clip(max(s, day0), e, (j.get("args") or {}).get("topic") or "做片", st, note, "logs"))
    pubs = []
    for p in channels.published():
        if p.get("publish_at") and _local(p["publish_at"]).date() == today:
            t = _local(p["publish_at"])
            pubs.append(clip(t, t + dt.timedelta(minutes=60), channels.channel(p["channel"]).get("name", p["channel"]),
                             "done" if t <= now else "next", p["scene"], "chan"))
    ins, st = automap._mtime(os.path.join(DATA, "inspire.json")), automap._load(os.path.join(DATA, "channels-state.json"), {})
    hist = automap._load(os.path.join(DATA, "trends", "history.json"), [])
    idea = [auto("06:00", "爆紅排行與靈感", bool(ins and ins.date() == today), "每個頻道找爆紅片、想題目", "insp"),
            auto("16:30", "爆款趨勢", any(str(h.get("date", "")).startswith(today.isoformat()) for h in hist), "掃同類爆紅 Shorts", "chan")]
    data = [auto("09:00", "Telegram 日報", st.get("report") == today.isoformat(), "昨晚結果、數據、片庫", "stats")]
    if today.weekday() == 0:
        cl = automap._mtime(os.path.join(DATA, "copy-hints.json"))
        data.append(auto("17:30", "文案與內容分析", bool(cl and cl.date() == today), "用真實數據看哪種寫法有效", "learn"))
        data += task("shorts-weekly-trend-review", "每週檢討", "learn")
    return {"now": min(100, (now - day0).total_seconds() / 864), "tracks": [
        {"id": "idea", "tone": "idea", "title": "找題材", "clips": idea},
        {"id": "scene", "tone": "idea", "title": "做新場景", "clips": task("shorts-daily-new-scene", "新場景", "bank")},
        {"id": "long", "tone": "make", "title": "做長片", "clips": task("shorts-daily-long-compare", "長片", "long")},
        {"id": "story", "tone": "make", "title": "做英文故事", "clips": task("english-daily-story", "故事", "map")},
        {"id": "make", "tone": "make", "title": "做短片", "clips": sorted(make, key=lambda c: c["from"])},
        {"id": "pub", "tone": "pub", "title": "公開", "clips": sorted(pubs, key=lambda c: c["from"])},
        {"id": "data", "tone": "data", "title": "看數據", "clips": data}]}


def _task_log():
    out = []
    try:
        with open(automap.TASK_LOG, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                    out.append({**r, "at": dt.datetime.fromisoformat(r["at"])})
                except (ValueError, KeyError, TypeError):
                    pass
    except OSError:
        pass
    return out


# ---------- 三個頻道各走到哪 ----------
def channel_lanes(plan, now=None):
    from ..analytics import chanstats
    from ..engine import channels
    from ..pipeline import longform, teaser
    now = now or dt.datetime.now()
    stats, pubs = chanstats.load()["channels"], channels.published()
    films = {**{f["id"]: f["title"] for f in longform.history(None)}, **teaser.titles()}
    out = []
    for code in channels.managed():
        c, info = channels.channel(code), stats.get(code) or {}
        titles = {r["id"]: r for r in info.get("recent") or []}
        mine = sorted((p for p in pubs if p.get("channel") == code and p.get("publish_at")), key=lambda p: p["publish_at"])

        def row(p):
            r = titles.get(p.get("video_id")) or {}
            return {"title": r.get("title") or films.get(p["scene"]) or p["scene"], "at": _iso(_local(p["publish_at"])), "views": r.get("views")}
        ahead = [row(p) for p in mine if _local(p["publish_at"]) > now]
        past = [row(p) for p in mine if _local(p["publish_at"]) <= now]
        long = bool((c.get("longform") or {}).get("enabled"))
        out.append({"code": code, "name": c.get("name", code), "longform": long, "paused": bool(c.get("paused")),
                    "per_day": c.get("per_day", 0), "subs": info.get("subs"), "views": info.get("views"),
                    "bank": 0 if long else len({s.split(":")[0] for s in channels.bank(code)}), "tonight": plan.get(code, []),
                    "ahead": ahead[:4], "n_ahead": len(ahead), "last": past[-1] if past else None})
    return out


# ---------- 要注意的事 ----------
def attention(lanes, now=None, all_jobs=None):
    """真的需要知道的才列：每一條都說明影響和下一步，go＝按了去哪一頁。"""
    from ..engine import channels
    from ..pipeline import repair
    now, out = now or dt.datetime.now(), []
    all_jobs = automap._jobs() if all_jobs is None else all_jobs

    def add(level, text, why, go):
        out.append({"level": level, "text": text, "why": why, "go": go})
    if not settings.public_allowed():
        add("warn", "公開發文關著", "做好的片只會是私人，觀眾看不到。", "sys")
    for c in lanes:
        if c["paused"]:
            add("info", f"{c['name']} 暫停中", "每晚不會排它的片，已經排好公開的照常公開。", "chan")
        elif c["longform"] and channels.on_hold(c["code"]):
            add("info", f"{c['name']} 還沒正式開始", "排程會先把片做好，等你確認後才上傳公開。", "chan")
        elif c["longform"]:
            at, _ = channels.next_slot(c["code"])
            if at and (h := (_local(at) - now).total_seconds() / 3600) < 24:
                add("warn", f"{c['name']} 下一個公開時段還沒有片", f"剩 {h:.0f} 小時，長片可能趕不上這一次。", "long")
        elif not c["tonight"]:
            add("bad", f"{c['name']} 今晚沒有片可以做", "片庫空了，要等 Claude 排程做出新場景。", "bank")
        elif c["bank"] <= int(channels.config().get("reserve", 0)):
            add("info", f"{c['name']} 片庫剩 {c['bank']} 個場景", f"為了留存糧，今晚只做 {len(c['tonight'])} 支。每天 3 場的新場景排程會補。", "bank")
    wait = [j for j in all_jobs if channels.waiting_upload(j)]
    if wait:
        add("info", f"{len(wait)} 支片等補傳", "配額或網路的問題，引擎每 30 分鐘自己再試。", "logs")
    since = (now - dt.timedelta(hours=24)).isoformat()
    for r in [r for r in repair.recent(24) if not r.get("fixed")]:
        redone = any(p.get("scene") == r.get("scene") and (p.get("uploaded") or "") > r["at"] for p in channels.published())
        if not redone:
            add("warn", f"「{r.get('topic') or r.get('scene')}」還沒修好", "隔天會換做法接著修。", "learn")
    for task, zh in automap.TASK_ZH.items():
        if task not in automap.TASKS:
            continue
        st, _, note = automap._task_status(task, now)
        if st == "warn":
            add("warn", f"「{zh}」排程有問題", note, "map")
    bad = [j for j in all_jobs if j.get("kind") == "make" and j.get("state") == "failed" and (j.get("finished") or "") > since
           and not any(k.get("state") in ("done", "running", "queued") and k["created"] > j["created"]
                       and (k.get("args") or {}).get("topic") == (j.get("args") or {}).get("topic") for k in all_jobs)]
    for j in bad:
        add("bad", f"「{(j.get('args') or {}).get('topic') or j['id']}」沒做成", (j.get("error") or "看工作紀錄")[:120], "logs")
    order = {"bad": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda a: order[a["level"]])


def build(now=None):
    now, errors = now or dt.datetime.now(), []
    all_jobs = _safe(automap._jobs, [], errors, "工作清單")
    plan, at = _safe(tonight, ({}, None), errors, "今晚的排片")
    lanes = _safe(lambda: channel_lanes(plan, now), [], errors, "頻道")
    return {"now": now.isoformat(timespec="seconds"), "tonight_at": _iso(at), "channels": lanes,
            "long": _safe(lambda: _long(), {}, errors, "長片"),
            "day": _safe(lambda: day_tracks(now, all_jobs), {"now": 0, "tracks": []}, errors, "節目表"),
            "attention": _safe(lambda: attention(lanes, now, all_jobs), [], errors, "要注意的事"), "errors": errors}


# ---------- 長片 ----------
def _long():
    from ..pipeline import longform
    cur = longform._load(longform.CURRENT) or None
    if cur:
        cur = {k: cur.get(k) for k in ("id", "title", "stage", "next", "started", "updated", "done", "scores")}
        ids = [s for s, _ in STAGES]
        cur["step"] = ids.index(cur["stage"]) if cur["stage"] in ids else 0
    return {"current": cur, "history": longform.history(), "stages": [{"id": a, "zh": b} for a, b in STAGES]}


def long_view():
    from ..engine import channels
    from ..pipeline import longform
    d, errors = _long(), []
    codes = channels.longform("compare")
    slots = []
    for code in codes:
        busy = channels.taken(code)
        for t, _ in channels.slot_times(code, days=15)[:4]:
            iso = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            slots.append({"at": _iso(_local(iso)), "filled": iso in busy})
    topics = _safe(lambda: _yaml("long_topics.yaml").get("topics") or [], [], errors, "長片題庫")
    return {**d, "slots": slots, "score_zh": longform.SCORES, "best": longform.best_scores(d["history"])["scores"],
            "better": list(longform.BETTER), "min_avg": longform.MIN_AVG,
            "topics": [{**{k: t.get(k) for k in ("id", "idea", "ruler", "priority", "status", "twist")},
                        "status_zh": STATUS_ZH.get(t.get("status"), t.get("status"))} for t in topics], "errors": errors}


# ---------- 題庫 ----------
def bank_view():
    """每個短片頻道：做好等上架的場景、題庫、觀眾在留言裡問的。"""
    from ..engine import channels
    from ..pipeline import quality, scene
    errors = []
    tpl = _safe(scene.templates, {}, errors, "場景")
    raw = _safe(scene.load_yaml, {}, errors, "場景設定")
    topics = _safe(lambda: _yaml("topic_bank.yaml"), {}, errors, "題庫")
    aud = automap._load(os.path.join(DATA, "audience.json"), {})
    pubs = channels.published()
    out = []
    for code in channels.managed():
        if code in channels.longform():
            continue
        done = {p["scene"]: p for p in pubs if p.get("channel") == code}
        ready = channels.bank(code, tpl) if tpl else []
        scenes = []
        for sid, t in raw.items():
            if t.get("channel") != code:
                continue
            up = done.get(sid)
            scenes.append({"id": sid, "title": (t.get("youtube") or {}).get("title") or sid, "score": quality._judge(t)[0],
                           "date": quality._judge(t)[1], "voice": bool(t.get("narration")),
                           "state": "上架過" if up else "等上架" if sid in ready else "不能用",
                           "why": "" if up or sid in ready else (tpl.get(sid) or {}).get("check") or "AI 工作室沒有這個場景的渲染設定",
                           "url": f"https://youtube.com/shorts/{up['video_id']}" if up else None})
        scenes.sort(key=lambda s: s["date"], reverse=True)
        items = [{**{k: x.get(k) for k in ("id", "idea", "hook", "how", "source", "priority", "status", "note", "scene", "series")},
                  "status_zh": STATUS_ZH.get(x.get("status"), x.get("status"))} for x in topics.get(code) or []]
        rank = {"doing": 0, "fixing": 1, "todo": 2, "tried": 3, "done": 4, "dropped": 5}
        items.sort(key=lambda x: (rank.get(x["status"], 5), x["priority"] or 9))
        need, who = quality.bar(code, raw) if raw else (quality.MIN, None)
        out.append({"code": code, "name": channels.channel(code).get("name", code), "ready": ready, "scenes": scenes,
                    "bar": need, "bar_by": who, "topics": items, "audience": aud.get(code)})
    return {"channels": out, "errors": errors}


# ---------- 學到的事 ----------
def learn_view(days=30):
    """數據實驗的結論、自動修過什麼、每個頻道的評審分數走勢。做片規則（評分整理）走 /api/lessons。"""
    from ..analytics import contentlab, copylab
    from ..engine import channels
    from ..pipeline import quality, repair, scene
    errors = []
    hints = automap._load(copylab.HINTS, {})
    zh = {"yes": "有效，照這樣做", "no": "反效果，不要做", "same": "沒有差別", "open": "還沒有結論"}

    def feats(got, table):
        return [{"zh": table[k][0], "with": f.get("with"), "without": f.get("without"), "ratio": f.get("ratio"),
                 "verdict": f.get("verdict"), "verdict_zh": zh.get(f.get("verdict"), "")} for k, f in (got or {}).items() if k in table]
    tests = []
    for code, c in (hints.get("channels") or {}).items():
        body = c.get("content") or {}
        a, b = c.get("experiment"), body.get("experiment")
        tests.append({"code": code, "name": channels.channel(code).get("name", code), "n": c.get("n") or 0,
                      "title_test": copylab.FEATURES[a][0] if a in copylab.FEATURES else None,
                      "film_test": contentlab.FEATURES[b][0] if b in contentlab.FEATURES else None,
                      "title": feats(c.get("features"), copylab.FEATURES), "film": feats(body.get("features"), contentlab.FEATURES),
                      "stay": body.get("stay"), "watched": body.get("watched"), "terms": (c.get("terms") or [])[:10]})
    raw = _safe(scene.load_yaml, {}, errors, "場景設定")
    scores = []
    for code in channels.managed():
        rows = sorted(({"id": k, "date": quality._judge(t)[1], "score": quality._judge(t)[0]} for k, t in raw.items()
                       if t.get("channel") == code and quality._judge(t)[0] is not None), key=lambda r: r["date"])
        if rows:
            scores.append({"code": code, "name": channels.channel(code).get("name", code), "bar": quality.bar(code, raw)[0], "rows": rows})
    fixes = _safe(lambda: repair.recent(days * 24), [], errors, "自動修紀錄")
    return {"updated": hints.get("updated"), "tests": tests, "scores": scores, "days": days, "errors": errors,
            "repairs": [{**{k: r.get(k) for k in ("scene", "topic", "at", "fixed", "summary", "failed")},
                         "commit": (r.get("commit") or "")[:7]} for r in reversed(fixes)]}


# ---------- 旁白聲音 ----------
def voice():
    from ..pipeline import studio
    p = studio.NARRATOR
    return {"available": os.path.exists(p), "model": "VoxCPM2", "file": os.path.basename(p)}
