"""定期做片：排程規則（DATA/schedule.json）＋ 主題清單（DATA/topics.json）。

規則例：每天 01:00 從主題清單拿 1 支來做（推鏡），品管全過就私人上傳到測試頻道、排程 18:00 公開。
- 預設沒有任何規則，也就是什麼都不會自動做；要你自己開（shorts-pilot schedule set ...）。
- 引擎每隔幾秒問一次 due()：到時間、今天還沒做過的規則就排進工作清單。Mac 那時沒開的話，
  開機後 3 小時內還會補做；超過就跳過，隔天再來。
- 主題清單由你加（Telegram /topic、shorts-pilot topics add），之後的控制台和每週選題也會往這裡加。
"""
import contextlib
import datetime as dt
import fcntl
import json
import os

from ..paths import DATA

RULES = os.path.join(DATA, "schedule.json")
STATE = os.path.join(DATA, "schedule-state.json")
TOPICS = os.path.join(DATA, "topics.json")
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAYS_ZH = dict(zip(DAYS, "一二三四五六日"))
GRACE = dt.timedelta(hours=3)
PUBLISH_MODES = {"off": "只做片、不上傳", "private": "品管全過就私人上傳", "scheduled": "品管全過就上傳並排程公開"}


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


@contextlib.contextmanager
def _locked():
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "schedule.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


# ---------- 規則 ----------
def rules():
    return _load(RULES, {"rules": []})["rules"]


# ---------- 每週選題 ----------
def planner():
    """每週選題的設定；預設關閉。"""
    return {"enabled": False, "day": "sun", "time": "10:00", "count": 7, **_load(RULES, {}).get("planner", {})}


def set_planner(**kw):
    p = {**planner(), **{k: v for k, v in kw.items() if v is not None}}
    if p["day"] not in DAYS:
        raise ValueError(f"星期要從 {', '.join(DAYS)} 裡選")
    try:
        dt.datetime.strptime(p["time"], "%H:%M")
    except ValueError:
        raise ValueError("時間要寫成 HH:MM")
    if not 1 <= int(p["count"]) <= 14:
        raise ValueError("一次想 1–14 個主題")
    with _locked():
        data = _load(RULES, {"rules": []})
        data["planner"] = p
        _save(RULES, data)
    return p


def describe_planner(p=None):
    p = p or planner()
    return (f"{'✅' if p['enabled'] else '⏸'} 每週{DAYS_ZH[p['day']]} {p['time']} 請 Claude 想 {p['count']} 個新主題"
            f"（另外主題清單空了、排程又到時間時，也會先想再做）")


def planner_due(now=None):
    now = now or dt.datetime.now()
    p = planner()
    if not p["enabled"] or DAYS[now.weekday()] != p["day"]:
        return None
    h, m = map(int, p["time"].split(":"))
    t = dt.datetime.combine(now.date(), dt.time(h, m))
    with _locked():
        state = _load(STATE, {})
        if t <= now < t + GRACE and state.get("_planner") != now.date().isoformat():
            state["_planner"] = now.date().isoformat()
            _save(STATE, state)
            return p
    return None


def check_rule(r):
    """回傳錯誤訊息；沒問題回傳 None。"""
    try:
        dt.datetime.strptime(r["time"], "%H:%M")
    except (KeyError, ValueError):
        return "時間要寫成 HH:MM，例如 01:00"
    if not r.get("days") or any(d not in DAYS for d in r["days"]):
        return f"星期要從 {', '.join(DAYS)} 裡選"
    if not 1 <= int(r.get("count", 1)) <= 4:
        return "一次做 1–4 支（一支推鏡版約 15 分鐘，AI 動態版約 1.5–2 小時）"
    if r.get("motion") not in (None, "i2v", "kenburns", "blender"):
        return "畫面動態只有 i2v、kenburns、blender"
    p = r.get("publish") or {"mode": "off"}
    if p.get("mode") not in PUBLISH_MODES:
        return f"發佈方式只有 {', '.join(PUBLISH_MODES)}"
    if p.get("mode") == "scheduled":
        from .. import settings
        if not settings.public_allowed():
            return settings.HOLD_MSG
        try:
            dt.datetime.strptime(p.get("at", ""), "%H:%M")
        except ValueError:
            return "排程公開要給時間 HH:MM，例如 18:00"
    return None


def set_rule(rule):
    """新增或取代同 id 的規則。"""
    err = check_rule(rule)
    if err:
        raise ValueError(err)
    with _locked():
        data = _load(RULES, {"rules": []})
        data["rules"] = [r for r in data["rules"] if r["id"] != rule["id"]] + [rule]
        _save(RULES, data)
    return rule


def rule_from_intent(it, rule_id="nightly"):
    """Telegram／控制台打字轉成的欄位，套到目前的規則上（沒講的沿用）。回傳 (新規則, 目前規則, 錯誤)。"""
    cur = next((r for r in rules() if r["id"] == rule_id), None)
    rule = json.loads(json.dumps(cur)) if cur else {
        "id": rule_id, "days": DAYS, "time": "01:00", "count": 1, "motion": "kenburns", "seconds": 40,
        "publish": {"mode": "off"}}
    rule["enabled"] = True
    for k_in, k_rule in (("time", "time"), ("weekdays", "days"), ("count", "count"), ("motion", "motion"),
                         ("seconds", "seconds")):
        if it.get(k_in) is not None:
            rule[k_rule] = it[k_in]
    pub = dict(rule.get("publish") or {"mode": "off"})
    for k_in, k_pub in (("publish", "mode"), ("at", "at"), ("channel", "channel")):
        if it.get(k_in):
            pub[k_pub] = it[k_in]
    if not pub.get("channel"):
        from .. import settings as _s
        pub["channel"] = _s.default_channel()
    rule["publish"] = pub
    err = check_rule(rule)
    if not err and pub["mode"] != "off":
        from .. import settings as _settings
        chans = _settings.load().get("youtube", {}).get("channels", {})
        if pub["channel"] not in chans:
            err = f"頻道代號「{pub['channel']}」還沒綁定（已綁定：{', '.join(chans) or '沒有'}）"
    return rule, cur, err


def enable(rule_id, on):
    with _locked():
        data = _load(RULES, {"rules": []})
        hit = [r for r in data["rules"] if r["id"] == rule_id]
        for r in hit:
            r["enabled"] = on
        _save(RULES, data)
    return bool(hit)


def upcoming(days=14, now=None):
    """接下來幾天會發生的自動化：哪天幾點做片（預計用哪些主題）、哪天想主題。給控制台週曆用。"""
    now = now or dt.datetime.now()
    queue = [t["topic"] for t in topics()]
    out, p = [], planner()
    for add in range(days):
        day = now.date() + dt.timedelta(days=add)
        wd = DAYS[day.weekday()]
        evs = []
        for r in rules():
            if r.get("enabled") and wd in r["days"]:
                evs.append((r["time"], r))
        if p["enabled"] and wd == p["day"]:
            evs.append((p["time"], None))
        for tm, r in sorted(evs, key=lambda x: x[0]):
            h, m = map(int, tm.split(":"))
            at = dt.datetime.combine(day, dt.time(h, m))
            if at < now:
                continue
            if r is None:
                out.append({"at": at.isoformat(timespec="minutes"), "kind": "plan", "text": f"Claude 想 {p['count']} 個新主題"})
                continue
            n = int(r.get("count", 1))
            picked, queue = queue[:n], queue[n:]
            out.append({"at": at.isoformat(timespec="minutes"), "kind": "make", "rule": r["id"],
                        "text": f"自動做 {n} 支（{_motion_zh(r)}）",
                        "topics": picked, "missing": n - len(picked),
                        "publish": (r.get("publish") or {}).get("mode", "off")})
    return out


def _motion_zh(r):
    return {"kenburns": "推鏡", "blender": "Blender 動畫"}.get(r.get("motion"), "AI 動態")


def describe(r):
    days = "每天" if len(r["days"]) == 7 else "每週" + "、".join(DAYS_ZH[d] for d in r["days"])
    p = r.get("publish") or {"mode": "off"}
    pub = PUBLISH_MODES[p["mode"]] + (f"（{p['at']} 公開）" if p["mode"] == "scheduled" else "")
    if p["mode"] != "off":
        pub += f"，頻道 {p.get('channel') or '預設'}"
    motion = _motion_zh(r)
    return (f"{'✅' if r.get('enabled') else '⏸'} {r['id']}：{days} {r['time']} 做 {r.get('count', 1)} 支"
            f"（{motion}，{r.get('seconds', 40)} 秒）；{pub}")


def next_run(now=None):
    """下一次會自動做片的時間（沒有啟用的規則回傳 None）。"""
    now = now or dt.datetime.now()
    best = None
    for r in rules():
        if not r.get("enabled"):
            continue
        h, m = map(int, r["time"].split(":"))
        for add in range(8):
            day = now.date() + dt.timedelta(days=add)
            t = dt.datetime.combine(day, dt.time(h, m))
            if t > now and DAYS[day.weekday()] in r["days"]:
                best = min(best or t, t)
                break
    return best


def due(now=None):
    """到時間、今天還沒做過的規則；回傳後就記成今天做過（同一天不會重複）。"""
    now = now or dt.datetime.now()
    out = []
    with _locked():
        state = _load(STATE, {})
        for r in rules():
            if not r.get("enabled") or DAYS[now.weekday()] not in r["days"]:
                continue
            h, m = map(int, r["time"].split(":"))
            t = dt.datetime.combine(now.date(), dt.time(h, m))
            today = now.date().isoformat()
            if t <= now < t + GRACE and state.get(r["id"]) != today:
                state[r["id"]] = today
                out.append(r)
        if out:
            _save(STATE, state)
    return out


def publish_time(at, now=None, lead=dt.timedelta(minutes=30)):
    """排程公開時間：今天的 at（如果已經過了或太近，就隔天），回傳 YouTube 要的 UTC ISO 8601。"""
    now = now or dt.datetime.now().astimezone()
    h, m = map(int, at.split(":"))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t < now + lead:
        t += dt.timedelta(days=1)
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------- 主題清單 ----------
def topics():
    return _load(TOPICS, [])


def add_topic(topic, source="manual"):
    topic = (topic or "").strip()
    if len(topic) < 3:
        raise ValueError("主題太短")
    with _locked():
        items = _load(TOPICS, [])
        if any(t["topic"].lower() == topic.lower() for t in items):
            raise ValueError("清單裡已經有這個主題")
        items.append({"topic": topic, "added": dt.date.today().isoformat(), "source": source})
        _save(TOPICS, items)
    return len(items)


def remove_topic(index):
    """index 從 1 開始。"""
    with _locked():
        items = _load(TOPICS, [])
        if not 1 <= index <= len(items):
            raise ValueError(f"清單只有 {len(items)} 個主題")
        gone = items.pop(index - 1)
        _save(TOPICS, items)
    return gone["topic"]


def pop_topic():
    with _locked():
        items = _load(TOPICS, [])
        if not items:
            return None
        first = items.pop(0)
        _save(TOPICS, items)
    return first["topic"]
