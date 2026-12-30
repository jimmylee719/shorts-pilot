"""題材方向：看自己頻道哪種片最多人看，以及路線圖接下來先做什麼。

2026-12-30 使用者：「不要重複題材」。賣座的片不再排續作，只學它「為什麼好看」（一眼看懂的比賽、沒看過的形狀…），
主角、場地、現象都要換成沒做過的（pipeline/fresh.py 會擋同一個主角）。
- 賣座（hot）：觀看是頻道中位數的 HOT 倍以上。中位數只算公開滿 48 小時的片、至少 MIN_N 支；
  賣座的那支不用等滿 48 小時（觀看只會往上加）。每週系列有自己的節奏，不算在這裡。
- 路線圖：docs/百萬訂閱路線圖.md 各頻道「接下來先做：」那一行，每週檢討更新，選題時先看。
"""
import datetime as dt
import os
import statistics

HOT, MIN_N = 2.0, 6
AGE = dt.timedelta(hours=48)
ROADMAP = os.path.join("docs", "百萬訂閱路線圖.md")
NEXT = "- 接下來先做："


def _base(sid, templates):
    return (templates.get(sid) or {}).get("base") or sid.split(":")[0]


def results(code, templates, now=None):
    """已公開的片 → [{scene, base, views, old}]；old＝公開滿 48 小時。"""
    from ..analytics import chanstats
    from . import channels
    now = now or dt.datetime.now(dt.timezone.utc)
    views = {v["id"]: v["views"] for v in (chanstats.load()["channels"].get(code) or {}).get("recent") or []}
    out = []
    for p in channels.published():
        if p.get("channel") != code or not p.get("publish_at") or p.get("video_id") not in views:
            continue
        t = dt.datetime.strptime(p["publish_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        if t <= now:
            out.append({"scene": p["scene"], "base": _base(p["scene"], templates), "views": views[p["video_id"]], "old": now - t >= AGE})
    return out


def hot(code, templates, now=None):
    """賣座的片，倍數高的在前：[{base, title, views, times}]。"""
    rows = results(code, templates, now)
    old = [r["views"] for r in rows if r["old"]]
    med = statistics.median(old) if len(old) >= MIN_N else 0
    if med <= 0:
        return []
    best = {}
    for r in rows:
        if r["views"] > best.get(r["base"], {}).get("views", -1):
            best[r["base"]] = r
    out = [{"base": b, "title": ((templates.get(b) or {}).get("youtube") or {}).get("title") or b, "views": r["views"],
            "times": round(r["views"] / med, 1)}
           for b, r in best.items() if r["views"] >= HOT * med and not (templates.get(b) or {}).get("series")]
    return sorted(out, key=lambda h: -h["times"])


def roadmap(name, text=None):
    """路線圖裡這個頻道的「接下來先做」；沒有就空字串。"""
    if text is None:
        from . import channels
        try:
            with open(os.path.join(channels.ROOT, ROADMAP), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            return ""
    mine = False
    for line in text.splitlines():
        if line.startswith("#"):
            mine = line.startswith(f"### {name}")
        elif mine and line.startswith(NEXT):
            return line[len(NEXT):].strip()
    return ""


def text(code, templates=None):
    """給做新場景的排程看。"""
    from . import channels
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    name = channels.channel(code).get("name", code)
    h = hot(code, templates)
    L = [f"[{code}] {name}：做沒做過的新題材（先跑 `shorts-pilot fresh` 看做過什麼）"]
    L += [f"- 最多人看：{x['base']}「{x['title']}」{x['views']:,} 次、{x['times']:g} 倍；只學它為什麼好看，主角、場地、現象都要換" for x in h]
    L.append(f"- 路線圖接下來先做：{roadmap(name) or '（沒寫，每週檢討要補）'}")
    return "\n".join(L)


def report_line(code):
    """日報一行；沒有賣座的片就 None。"""
    from ..pipeline import scene
    h = hot(code, scene.templates())
    return f"🔥 最多人看：「{h[0]['title'][:40]}」{h[0]['views']:,} 次（頻道中位數的 {h[0]['times']:g} 倍）" if h else None
