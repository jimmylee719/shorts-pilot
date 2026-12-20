"""公開時段成效：每個頻道各時段的觀看中位數（只算公開滿 48 小時的片），樣本夠了就建議換掉表現最差的時段。

- 不自動改設定：建議寫進日報，由你（或 Claude）改 resources/channels.yaml 的 slots。一次只換一個時段（一次一個變數）。
- 每個時段至少 MIN_N 支才比；最差時段的中位數低於最好時段的 RATIO 倍才建議換。
- 建議的新時段：2026 研究的強時段（美東 12–13、14–16、16–19、20–21），挑這個頻道還沒用過的。
"""
import datetime as dt
import statistics

MIN_N = 6
RATIO = 0.6
CANDIDATES = ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00", "20:00", "21:00"]


def by_slot(code, now=None):
    from ..engine import channels
    from . import chanstats
    now = now or dt.datetime.now(dt.timezone.utc)
    views = {v["id"]: v["views"] for v in (chanstats.load()["channels"].get(code) or {}).get("recent") or []}
    out = {}
    for p in channels.published():
        if p.get("channel") != code or not p.get("slot") or not p.get("publish_at") or p["video_id"] not in views:
            continue
        t = dt.datetime.strptime(p["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        if now - t >= dt.timedelta(hours=48):
            out.setdefault(p["slot"], []).append(views[p["video_id"]])
    return out


def suggest(code, now=None):
    """回傳建議文字，沒建議回傳 None。"""
    from ..engine import channels
    data = {s: v for s, v in by_slot(code, now).items() if len(v) >= MIN_N}
    if len(data) < 2:
        return None
    med = {s: statistics.median(v) for s, v in data.items()}
    best, worst = max(med, key=med.get), min(med, key=med.get)
    if med[worst] >= med[best] * RATIO:
        return None
    used = set(channels.channel(code).get("slots") or [])
    new = next((c for c in CANDIDATES if c not in used), None)
    return (f"{channels.channel(code).get('name', code)}：美東 {worst} 的觀看中位數 {med[worst]:.0f}，"
            f"只有 {best} 的 {med[worst] / max(med[best], 1):.0%}；建議把 {worst} 換成 {new}（改 resources/channels.yaml）")
