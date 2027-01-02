"""三頻道經營：每晚排片、片庫、公開時段、上架紀錄（2026-12-20 使用者：每頻道每天 2 支、直接公開）。

- 設定在 resources/channels.yaml（不含頻道 ID）；片型歸屬寫在 scenes.yaml 的 channel 欄位。
- 片庫＝這個頻道的片型裡，還沒上傳過、也沒在工作清單裡的。片庫不夠就只做有的，並通知缺幾支。
- 公開時段用美東時間寫，換算成 UTC 給 YouTube（publishAt）；同一頻道同一時段只排一支，排滿就往後一天。
- 上架紀錄存在 DATA/published.json：哪個頻道、哪個片型、影片 ID、公開時間、時段（給時段分析用）。
"""
import datetime as dt
import json
import os
from zoneinfo import ZoneInfo

import yaml

from ..paths import DATA

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
CFG = os.path.join(ROOT, "resources", "channels.yaml")
PUBLISHED = os.path.join(DATA, "published.json")
STATE = os.path.join(DATA, "channels-state.json")
CONTROL = os.path.join(DATA, "channel-control.json")     # 控制台或 Telegram 改的：暫停、每晚幾支（蓋過 channels.yaml，不進 git）
ET = ZoneInfo("America/New_York")
LEAD = dt.timedelta(minutes=30)
PER_DAY = (1, 2)       # 2026-12-24 使用者：短片每天 1～2 支
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def config():
    """channels.yaml ＋ 控制台或 Telegram 改的暫停與每晚支數。只有短片頻道（yaml 的 per_day > 0）能改。"""
    with open(CFG, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    for code, o in _load(CONTROL, {}).items():
        c = (cfg.get("channels") or {}).get(code)
        if not c or not int(c.get("per_day") or 0):
            continue
        c["paused"] = bool(o.get("paused"))
        if o.get("per_day") in PER_DAY:
            c["per_day"] = o["per_day"]
        s = o.get("slots") or {}
        if s.get("use") and s.get("from") == c.get("slots"):   # 依成效自動換的時段（analytics/slots.py）；yaml 之後改過就以 yaml 為準
            c["slots"] = s["use"]
    return cfg


def set_slots(code, slots):
    """依成效換公開時段（只有 analytics/slots.py 用）。記下換的時候 yaml 寫什麼，yaml 改了這筆就失效。"""
    with open(CFG, encoding="utf-8") as f:
        base = yaml.safe_load(f)["channels"][code]["slots"]
    d = _load(CONTROL, {})
    d.setdefault(code, {})["slots"] = {"from": base, "use": sorted(slots), "at": dt.datetime.now().isoformat(timespec="seconds")}
    _save(CONTROL, d)


def set_control(code, paused=None, per_day=None):
    """頻道開關（控制台、Telegram 共用）。從下一次每晚排片開始生效；正在做和已經排好公開的片不動。"""
    if code not in shorts():
        raise ValueError("只有每晚做短片的頻道可以改；長片固定每週 2 支，在 Claude App 的排程任務裡停")
    if paused is None and per_day is None:
        raise ValueError("沒有要改的內容")
    if per_day is not None and (isinstance(per_day, bool) or per_day not in PER_DAY):
        raise ValueError(f"每晚支數只能是 {'、'.join(map(str, PER_DAY))}")
    if paused is not None and not isinstance(paused, bool):
        raise ValueError("暫停只能是開或關")
    d = _load(CONTROL, {})
    o = d.setdefault(code, {})
    if paused is not None:
        o["paused"] = paused
    if per_day is not None:
        o["per_day"] = per_day
    _save(CONTROL, d)
    c = channel(code)
    return {"paused": bool(c.get("paused")), "per_day": c["per_day"]}


def control_text(code):
    """改完以後給人看的一句話（控制台、Telegram 共用）。"""
    c, at = channel(code), config().get("nightly_at", "00:00")
    if c.get("paused"):
        return f"{c.get('name', code)} 已暫停：從下一次 {at} 排片開始不做新片；正在做的會做完，已經排好公開的照常公開。"
    return f"{c.get('name', code)} 每晚最多做 {c['per_day']} 支，從下一次 {at} 排片開始。"


def control_from_intent(it):
    """打字說的話（bot_intent 的 channel_set）→ 要改的內容；不行就丟 ValueError。channel 可以是 all（全部短片頻道）。"""
    code = it.get("channel")
    if not code:
        raise ValueError("沒說是哪個頻道")
    codes = shorts() if code == "all" else [code]
    if not codes or any(c not in shorts() for c in codes):
        raise ValueError("只有每晚做短片的頻道可以改；長片固定每週 2 支，在 Claude App 的排程任務裡停")
    change = {k: it[k] for k in ("paused", "per_day") if it.get(k) is not None}
    if not change:
        raise ValueError("沒說要暫停、恢復，還是改成幾支")
    what = [("暫停" if change["paused"] else "恢復每晚做片")] if "paused" in change else []
    what += [f"每晚最多 {change['per_day']} 支"] if "per_day" in change else []
    return {"codes": codes, "change": change,
            "text": "、".join(channel(c).get("name", c) for c in codes) + "：" + "，".join(what)}


def apply_control(plan):
    for c in plan["codes"]:
        set_control(c, **plan["change"])
    return "\n".join(control_text(c) for c in plan["codes"])


def channel(code):
    return (config().get("channels") or {}).get(code) or {}


def category(code, default="27"):
    return str(channel(code).get("category") or default)


def shorts():
    """每晚做短片的頻道（per_day > 0 而且已綁定），包含暫停中的。"""
    from .. import settings
    bound = (settings.load().get("youtube") or {}).get("channels") or {}
    return [c for c, v in (config().get("channels") or {}).items() if int(v.get("per_day") or 0) > 0 and c in bound]


def active():
    """現在要自動經營的短片頻道：shorts() 扣掉暫停中的。"""
    return [c for c in shorts() if not channel(c).get("paused")]


def longform(fmt=None):
    """做長片的頻道（longform.enabled、已綁定）。每晚排片和保底不管它們：長片由 Claude App 排程做（pipeline/longform.py）。
    fmt：只要某一種，compare＝3D 比較（預設）、story＝英文故事（pipeline/story.py）。"""
    from .. import settings
    bound = (settings.load().get("youtube") or {}).get("channels") or {}
    return [c for c, v in (config().get("channels") or {}).items() if (v.get("longform") or {}).get("enabled") and c in bound
            and fmt in (None, (v["longform"]).get("format", "compare"))]


def film_format(code):
    """這個頻道做哪一種長片：compare 或 story。"""
    return (channel(code).get("longform") or {}).get("format", "compare")


def on_hold(code):
    """長片頻道還沒正式開始（longform.hold）：可以做片、跑品管，但不上傳，也不提醒公開時段空著。"""
    return bool((channel(code).get("longform") or {}).get("hold"))


def managed():
    """要看數據、要顯示的頻道：每晚做 Shorts 的＋做長片的。"""
    act = shorts()
    return act + [c for c in longform() if c not in act]


# ---------- 上架紀錄 ----------
def published():
    return _load(PUBLISHED, [])


def record(code, scene, video_id, publish_at, slot=None, comment=None):
    """comment：這支專用的第一則留言（長片預告要寫完整版的片名）；沒給就用頻道的 first_comment。"""
    items = published()
    items.append({"channel": code, "scene": scene, "video_id": video_id, "publish_at": publish_at, "slot": slot,
                  "uploaded": dt.datetime.now().isoformat(timespec="seconds"), **({"comment": comment} if comment else {})})
    _save(PUBLISHED, items)


# ---------- 片庫 ----------
def bank(code, templates=None, busy=()):
    """這個頻道可以做的片型 ID：從沒上傳過、不在工作清單（busy）裡、ready。
    一個場景一輩子只上架一次，換重量、塔高的變化版也算同一個（2026-12-30 使用者：不要重複題材）。"""
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    fam = lambda sid: (templates.get(sid) or {}).get("base") or sid.split(":")[0]
    used = {fam(p["scene"]) for p in published() if p.get("channel") == code} | {fam(s) for s in busy if s}
    out = []
    for sid, t in templates.items():
        if t.get("channel") == code and t.get("ready", True) and fam(sid) not in used:
            used.add(fam(sid))
            out.append(sid)
    return out


def stock(templates=None):
    """每個短片頻道的庫存：手上幾個不同場景、每天要幾支、還缺幾支才夠每天照量上又有存糧（每天 per_day 支＋reserve 支）。
    urgent＝不到 2 個場景：今晚做完就可能斷片，13:00 的長片場也先讓給新場景。"""
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    keep, out = int(config().get("reserve", 0)), []
    for code in active():
        n, day = len(bank(code, templates)), int(channel(code)["per_day"])
        out.append({"channel": code, "name": channel(code).get("name", code), "have": n, "per_day": day,
                    "need": max(0, day + keep - n), "urgent": n < 2})
    return sorted(out, key=lambda r: (r["have"] / r["per_day"], r["channel"] != "howitworks"))


# ---------- 公開時段 ----------
def slot_times(code, now=None, days=8):
    """接下來幾天這個頻道的每個時段（帶時區的 datetime，美東）。有設 slot_days 的頻道只算那幾天（星期看美東）。"""
    now = (now or dt.datetime.now().astimezone()).astimezone(ET)
    out, only = [], channel(code).get("slot_days")
    for add in range(days):
        day = now.date() + dt.timedelta(days=add)
        if only and WEEK[day.weekday()] not in only:
            continue
        for s in channel(code).get("slots") or []:
            h, m = map(int, s.split(":"))
            out.append((dt.datetime.combine(day, dt.time(h, m), tzinfo=ET), s))
    return sorted(out)


def hours():
    """每個頻道、每個 IG 帳號固定用的公開時段 [(誰, 時:分)]，全部不能重疊（tests/test_schedule.py）。
    長片的直式短片和長片同一個小時、不同天，不另外列。還沒綁定的 IG 帳號也先把位置留好。"""
    out = []
    for code in managed():
        c = channel(code)
        out += [(code, s) for s in c.get("slots") or []]
        out += [(f"ig:{code}", s) for s in (c.get("instagram") or {}).get("slots") or []]
    return out


def taken(code):
    """已經排了公開的時間（UTC ISO）：上架紀錄＋工作清單裡已指定時段的。"""
    from . import jobs
    t = {p["publish_at"] for p in published() if p.get("channel") == code and p.get("publish_at")}
    for j in jobs.all_jobs():
        pub = j.get("publish") or {}
        if pub.get("channel") == code and pub.get("at_iso") and j.get("state") in ("queued", "running"):
            t.add(pub["at_iso"])
    return t


def next_slot(code, now=None, exclude=()):
    """下一個空的公開時段（至少 30 分鐘後）。回傳 (UTC ISO, 時段字串)；沒設時段回傳 (None, None)。"""
    now = now or dt.datetime.now().astimezone()
    busy = taken(code) | set(exclude)
    fixed = channel(code).get("slot_days")        # 每週固定幾天的長片：同一天只公開一支（改時段時，已經排好的那天也算）
    days = {dt.datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(ET).date() for x in busy} if fixed else set()
    for t, s in slot_times(code, now, days=22 if channel(code).get("slot_days") else 8):
        iso = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if t >= now + LEAD and iso not in busy and t.astimezone(ET).date() not in days:
            return iso, s
    return None, None


def waiting_upload(j):
    """做好、品管過，只是配額不夠或斷線還沒傳的片（引擎每 30 分鐘補傳）：今晚不要再排同一個片型。"""
    pb = j.get("published") or {}
    return (j.get("state") == "done" and bool(j.get("publish")) and pb.get("ok") is False
            and ("配額" in (pb.get("error") or "") or bool(pb.get("retry"))))


# ---------- 每晚排片 ----------
def nightly_due(now=None):
    """到了 nightly_at（台灣時間）而且今天還沒排過：回傳 True 並記下來。開機晚了 10 小時內還會補。"""
    now = now or dt.datetime.now()
    h, m = map(int, str(config().get("nightly_at", "00:00")).split(":"))
    t = dt.datetime.combine(now.date(), dt.time(h, m))
    st = _load(STATE, {})
    if t <= now < t + dt.timedelta(hours=10) and st.get("nightly") != now.date().isoformat():
        st["nightly"] = now.date().isoformat()
        _save(STATE, st)
        return True
    return False


def plan_tonight(templates=None, busy=()):
    """每個頻道今晚要做哪些片型：{頻道: [片型…]}，以及缺幾支 {頻道: n}。片庫裡每支都是不同場景（見 bank）。
    存糧：做完今晚的，片庫要還有 reserve 支；不夠就少上，但至少上 min_per_day 支（2026-12-23：每天都要上傳，
    Slicepedia 前一晚一次用光，隔天片庫就是 0）。"""
    from . import series
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    cfg = config()
    least, reserve = int(cfg.get("min_per_day", 1)), int(cfg.get("reserve", 0))
    picks, short = {}, {}
    for code in active():
        want = int(channel(code).get("per_day") or 0)
        stock = bank(code, templates, busy)
        limit = min(want, max(least, len(stock) - reserve))
        got = series.pace(code, stock, templates)[:limit]     # 照每週系列的節奏
        picks[code] = got
        if len(got) < want:
            short[code] = want - len(got)
    return picks, short


def queue_tonight(log=print):
    """把今晚的片排進工作清單（每支都指定頻道；公開時段等做完上傳時才挑，避免做太久錯過）。"""
    from . import jobs
    from ..pipeline import scene
    tpl = scene.templates()
    busy = {(j.get("args") or {}).get("scene") for j in jobs.work() if j["state"] in ("queued", "running") or waiting_upload(j)}
    picks, short = plan_tonight(tpl, busy=busy)
    added = []
    for code, sids in picks.items():
        for sid in sids:
            j = jobs.add("make", {"topic": tpl[sid]["topic"], "scene": sid, "motion": "scene"}, source=f"nightly:{code}", notify=["telegram"],
                         publish={"channel": code, "slot": "auto"})
            added.append((code, sid, j["id"]))
            log(f"每晚排片：{code} ← {sid}")
    lines = [f"🌙 今晚排了 {len(added)} 支："] + [f"• {channel(c).get('name', c)}：{s}" for c, s, _ in added]
    if short:
        lines.append("⚠️ 片庫不夠：" + "、".join(f"{channel(c).get('name', c)} 缺 {n} 支" for c, n in short.items())
                     + "（片庫薄時每晚先只上 1 支，留存糧給後面幾天；見 docs/三頻道經營手冊.md）")
    return added, short, "\n".join(lines)


# ---------- 保底：每個頻道每天至少上傳 1 支 ----------
def guard(now=None, log=print):
    """今晚排過片以後，哪個頻道今天還沒傳成功、也沒有片在做或在修，就換片庫下一支補上（使用者 2026-12-22：
    每天三個頻道都要至少各 1 支上傳）。等配額或斷線補傳的不算失敗，不重複做。補到上限或沒片可補才通知，一天一次。
    回傳補排的 [(頻道, 片型, 工作編號)]。"""
    from . import jobs, series
    from ..pipeline import scene
    now = now or dt.datetime.now()
    today = now.date().isoformat()
    if _load(STATE, {}).get("nightly") != today:   # 今晚的片都還沒排，先不急
        return []
    cfg = config()
    need, limit = int(cfg.get("min_per_day", 1)), int(cfg.get("guard_max_tries", 3))
    added, tpl = [], None
    for code in active():
        up = sum(1 for p in published() if p.get("channel") == code and (p.get("uploaded") or "").startswith(today))
        if up >= need:
            continue
        mine = [j for j in jobs.work() if (j.get("publish") or {}).get("channel") == code or j.get("source") == f"nightly:{code}"]
        if any(j["state"] in ("queued", "running") or waiting_upload(j) for j in mine):
            continue
        tpl = tpl or scene.templates()
        todays = [j for j in mine if (j.get("created") or "").startswith(today)]
        tried = {(j.get("args") or {}).get("scene") for j in todays} - {None}
        tries = sum(1 for j in todays if (j.get("args") or {}).get("guard") and not (j.get("args") or {}).get("repair_of")
                    and not (j.get("args") or {}).get("revoiced") and not (j.get("args") or {}).get("resumed"))
        left = series.pace(code, [s for s in bank(code, tpl) if s not in tried], tpl, now)
        name = channel(code).get("name", code)
        if left and tries < limit:
            sid = left[0]
            j = jobs.add("make", {"topic": tpl[sid]["topic"], "scene": sid, "motion": "scene", "guard": True},
                         source=f"nightly:{code}", notify=["telegram"], publish={"channel": code, "slot": "auto"})
            added.append((code, sid, j["id"]))
            log(f"保底：{name} 今天還沒有片上傳，補排 {sid}")
            continue
        st = _load(STATE, {})
        if (st.get("guard_note") or {}).get(code) != today:
            st.setdefault("guard_note", {})[code] = today
            _save(STATE, st)
            why = f"已經換了 {tries} 支都沒成功" if left else "片庫沒有別支可以換"
            jobs.add("notice", source="guard", notify=["telegram"],
                     text=f"⚠️ 保底：{name} 今天還沒有片上傳，{why}。今天有新片型進片庫的話會自動再排。")
    return added
