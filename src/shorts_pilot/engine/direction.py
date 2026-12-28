"""題材方向：自己頻道賣座的題材自動出續作、選題讀路線圖（2026-12-28 使用者：「接上這三個」）。

- 賣座（hot）：一個場景最好的一支，觀看是頻道中位數的 HOT 倍以上。中位數只算公開滿 48 小時的片、至少 MIN_N 支；
  賣座的那支不用等滿 48 小時（觀看只會往上加）。
- 續作：scenes.yaml 寫 follows: <原本的場景代號>。要換玩法、物件或現象，不是換數字。
  同一個題材一次只押一支：上一支續作公開滿 48 小時、觀看不低於頻道中位數才做下一支，最多 MAX_FOLLOW 支。
- 留空間試新題材：最近 EXPLORE 個新場景裡已經有續作，這一場就做新題材（系列片和變化版不算）。
- 排片（boost）：片庫裡有賣座題材的續作，當晚排前面。
- 路線圖：docs/百萬訂閱路線圖.md 各頻道「接下來先做：」那一行，每週檢討更新，選題時先看。
"""
import datetime as dt
import os
import statistics

HOT, MIN_N, MAX_FOLLOW, EXPLORE = 2.0, 6, 3, 2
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
    """賣座題材，倍數高的在前：[{base, views, times, follows, open, why}]。open＝現在可以再做一支續作。"""
    rows = results(code, templates, now)
    old = [r["views"] for r in rows if r["old"]]
    if len(old) < MIN_N:
        return []
    med = statistics.median(old)
    best = {}
    for r in rows:
        if r["views"] > best.get(r["base"], {}).get("views", -1):
            best[r["base"]] = r
    out = []
    for base, r in best.items():
        t = templates.get(base) or {}
        if med <= 0 or r["views"] < HOT * med or t.get("series") or t.get("follows"):   # 系列有自己的節奏；續作算在原題材底下
            continue
        kids = [s for s, x in templates.items() if x.get("follows") == base and _base(s, templates) == s]
        done = {k: [x for x in rows if x["base"] == k] for k in kids}
        if any(x["old"] and x["views"] < med for v in done.values() for x in v):
            ok, why = False, "續作的觀看低於頻道中位數，這個題材先停"
        elif len(kids) >= MAX_FOLLOW:
            ok, why = False, f"已經做了 {len(kids)} 支續作"
        elif any(not any(x["old"] for x in v) for v in done.values()):
            ok, why = False, "上一支續作還沒有成績"
        else:
            ok, why = True, "可以做續作"
        out.append({"base": base, "title": (t.get("youtube") or {}).get("title") or base, "views": r["views"],
                    "times": round(r["views"] / med, 1), "follows": kids, "open": ok, "why": why})
    return sorted(out, key=lambda h: -h["times"])


def _latest(code, templates):
    """最近進片庫的新場景（新的在前），不含系列和變化版。"""
    items = [(str((t.get("judge") or {}).get("date") or ""), i, s) for i, (s, t) in enumerate(templates.items())
             if t.get("channel") == code and _base(s, templates) == s and not t.get("series")]
    return [s for _, _, s in sorted(items, reverse=True)]


def boost(code, sids, templates, now=None):
    """片庫順序：賣座題材的續作排前面，其他照舊。題材已經退燒（上一支續作低於中位數）就不往前排。"""
    try:
        live = {h["base"] for h in hot(code, templates, now) if "低於" not in h["why"]}
    except Exception:       # 數據讀不到不能擋住每晚做片
        return list(sids)
    first = [s for s in sids if (templates.get(s) or {}).get("follows") in live]
    return first + [s for s in sids if s not in first]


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


def status(code, templates=None, now=None):
    """這一場該做續作還是新題材：{hot, follow, why, roadmap}；follow 是要延續的場景代號或 None。"""
    from . import channels
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    h = hot(code, templates, now)
    recent = _latest(code, templates)[:EXPLORE]
    pick = next((x for x in h if x["open"]), None)
    if not h:
        why = f"還沒有賣座題材（要公開滿 48 小時的片至少 {MIN_N} 支，而且有一支是中位數 {HOT:g} 倍以上）"
    elif not pick:
        why = "；".join(f"{x['base']}：{x['why']}" for x in h)
    elif any((templates.get(s) or {}).get("follows") for s in recent):
        pick, why = None, f"最近 {EXPLORE} 個新場景已經有續作，這次試新題材"
    else:
        why = f"{pick['base']} 有 {pick['views']:,} 次觀看，是頻道中位數的 {pick['times']:g} 倍"
    return {"hot": h, "follow": pick["base"] if pick else None, "why": why,
            "roadmap": roadmap(channels.channel(code).get("name", code))}


def text(code, templates=None):
    """給做新場景的排程看。"""
    from . import channels
    s = status(code, templates)
    L = [f"[{code}] {channels.channel(code).get('name', code)}："
         + (f"這一場做續作，延續 {s['follow']}" if s["follow"] else "這一場做新題材") + f"（{s['why']}）"]
    L += [f"- 賣座：{h['base']}「{h['title']}」{h['views']:,} 次、{h['times']:g} 倍，續作 {len(h['follows'])} 支；{h['why']}" for h in s["hot"]]
    L.append(f"- 路線圖接下來先做：{s['roadmap'] or '（沒寫，每週檢討要補）'}")
    return "\n".join(L)


def report_line(code):
    """日報一行；沒有賣座題材就 None。"""
    s = status(code)
    if not s["hot"]:
        return None
    h = s["hot"][0]
    return (f"🔥 賣座題材：「{h['title'][:40]}」{h['views']:,} 次（頻道中位數的 {h['times']:g} 倍）；"
            + ("下一個新場景做續作" if s["follow"] else s["why"]))
