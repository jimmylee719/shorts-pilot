"""公開時段成效：每個短片頻道比各時段的觀看，樣本夠、差距夠大而且不像運氣，就自動換掉最差的時段。

- 2026-12-28 使用者：「接上這三個」→ 從只建議改成自動換。引擎每 6 小時更新數據後檢查，換了會發 Telegram；已經排好公開的片不動。
- 換過的存在 DATA/channel-control.json（slots），由 channels.config() 併入；channels.yaml 的 slots 之後有改，就以 yaml 為準。
- 只比現在在用的時段、而且只比「每個時段都開始用以後」公開滿 48 小時的片，才不會拿放很久的片和新時段的片比。
- 每個時段至少 MIN_N 支；最差的中位數低於最好的 RATIO 倍、隨機打散檢定 p ≤ P 才換。
  一次只換一個；新時段要重新累積到 MIN_N 支才可能再換。
- 新時段從 2026 研究的強時段挑：沒用過、和自己其他時段隔 GAP 小時以上、不撞別的頻道。
"""
import datetime as dt
import statistics

MIN_N = 6
RATIO = 0.6
P = 0.05
GAP = 3
CANDIDATES = ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00"]


def by_slot(code, now=None):
    """現在在用的每個時段 → 同一段期間內、公開滿 48 小時的片的觀看。"""
    from ..engine import channels
    from . import chanstats
    now = now or dt.datetime.now(dt.timezone.utc)
    views = {v["id"]: v["views"] for v in (chanstats.load()["channels"].get(code) or {}).get("recent") or []}
    out = {s: [] for s in channels.channel(code).get("slots") or []}
    for p in channels.published():
        if p.get("channel") != code or p.get("slot") not in out or not p.get("publish_at") or p["video_id"] not in views:
            continue
        t = dt.datetime.strptime(p["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        if now - t >= dt.timedelta(hours=48):
            out[p["slot"]].append((t, views[p["video_id"]]))
    if not out or not all(out.values()):
        return {s: [v for _, v in x] for s, x in out.items()}
    start = max(min(t for t, _ in x) for x in out.values()) - dt.timedelta(days=1)
    return {s: [v for t, v in x if t >= start] for s, x in out.items()}


def _hour(s):
    return int(s.split(":")[0])


def suggest(code, now=None):
    """該換就回傳 {old, new, text}，不用換回傳 None。"""
    from ..engine import channels
    from .copylab import _p
    data = by_slot(code, now)
    if len(data) < 2 or min(len(v) for v in data.values()) < MIN_N:
        return None
    med = {s: statistics.median(v) for s, v in data.items()}
    best, worst = max(med, key=med.get), min(med, key=med.get)
    if med[worst] >= med[best] * RATIO or _p(data[best], data[worst]) > P:
        return None
    tried = {p.get("slot") for p in channels.published() if p.get("channel") == code} | set(data)
    others = {s for c in channels.managed() if c != code for s in channels.channel(c).get("slots") or []}
    keep = [s for s in data if s != worst]
    new = next((c for c in CANDIDATES if c not in tried | others and all(abs(_hour(c) - _hour(k)) >= GAP for k in keep)), None)
    if not new:
        return None
    return {"old": worst, "new": new,
            "text": (f"{channels.channel(code).get('name', code)}：公開時段美東 {worst} 換成 {new}。{worst} 的觀看中位數 {med[worst]:,.0f}，"
                     f"只有 {best} 的 {med[worst] / max(med[best], 1):.0%}（各至少 {MIN_N} 支）。之後做好的片開始用新時段，已經排好公開的不動。")}


def apply(now=None, log=print):
    """每個在經營的短片頻道檢查一次，該換就換；回傳換了什麼（文字）。"""
    from ..engine import channels
    out = []
    for code in channels.active():
        s = suggest(code, now)
        if s:
            channels.set_slots(code, [s["new"] if x == s["old"] else x for x in channels.channel(code)["slots"]])
            log("時段：" + s["text"])
            out.append(s["text"])
    return out
