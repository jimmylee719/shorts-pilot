"""內容實驗室：用自己頻道的真實數據，決定題材、畫面、節奏、聲音下一支怎麼做（使用者 2026-12-24：圖文影音都要照數據和趨勢優化）。

文案（標題、標籤）看頭 3 天觀看，在 copylab；這裡看「內容本身」，指標是 YouTube 給的：
- stay：engagedViews ÷ views＝滑到後真的停下來看的比例（第一個畫面、題材）
- watched：平均看了幾 %（節奏、聲音、故事）
- 留存曲線：哪 2 秒走掉最多人，那時畫面和旁白是什麼
結論規則和文案一樣（copylab.verdicts）：兩邊各至少 6 支、差得夠多、不像運氣才算有數據；一次只試一項。
由 copylab.run 每週一起跑，寫進同一份報告和同一個 hints 檔，不另開排程。只讀資料。
"""
import datetime as dt
import glob
import json
import os
import statistics

from ..paths import SOCIAL_HOME

MIN_VIEWS, MIN_AGE = 100, 3     # 觀看太少或太新的不算；Analytics 的數據晚 2–3 天才齊
RATIO = 1.10                    # 平均看完比例差 10% 以上才算（觀看數才用 25%）
FEATURES = {                    # 代號：（中文、做片指示：有／沒有）；順序＝先試哪個（會動到開場的放最後）
    "fewlabels": ("畫面標籤 6 個以內", "use 6 on-screen labels or fewer", "use 7 or more short on-screen labels"),
    "fastmusic": ("配樂 100 BPM 以上", "pick music at 100 BPM or faster", "pick music slower than 100 BPM"),
    "densesfx": ("音效 10 個以上", "place 10 or more synced sound effects", "place fewer than 10 sound effects"),
    "tight": ("片長 20 秒以內", "keep the whole video at 20 s or less", "let the video run longer than 20 s"),
    "voice": ("有旁白", "use a voice-over", "no voice-over: labels, music and sound effects only"),
    "early": ("0.5 秒內就有大字標籤", "show the first big label within 0.5 s", "let the first 1 s play without a label"),
}


def features(t):
    """片型設定 → 有沒有用這個做法。"""
    labels, music = t.get("labels") or [], t.get("music") or {}
    first = min((float(x.get("at") or 0) for x in labels), default=99)
    hits = sum(len(s["at"]) if isinstance(s.get("at"), list) else 1 for s in t.get("sfx") or [])
    return {"early": first <= 0.5, "voice": bool(t.get("narration")), "fewlabels": len(labels) <= 6,
            "fastmusic": float(music.get("bpm") or 0) >= 100, "densesfx": hits >= 10, "tight": float(t.get("seconds") or 0) <= 20}


def biggest_drop(curve, seconds, win=2.0):
    """留存曲線 [(時間比例, 留存)] → 走掉最多人的那一段 {at, until, lost}。跳過第 1 秒和最後 1.5 秒；lost 是占開頭人數的比例。"""
    pts = [(r * seconds, w) for r, w in curve]
    if not pts or not seconds or pts[0][1] <= 0:
        return None
    base, best = max(w for _, w in pts[:5]), None
    for t0, w0 in pts:
        t1, w1 = min(pts, key=lambda p: abs(p[0] - t0 - win))
        if t0 < 1 or t1 > seconds - 1.5 or t1 <= t0:
            continue
        lost = (w0 - w1) / base
        if best is None or lost > best["lost"]:
            best = {"at": round(t0, 1), "until": round(t1, 1), "lost": round(lost, 3)}
    return best if best and best["lost"] > 0 else None


def on_screen(t, at, until):
    """那幾秒畫面上的標籤和旁白。"""
    lab = [x.get("big") for x in t.get("labels") or [] if float(x.get("at") or 0) < until and float(x.get("until") or 0) > at]
    nar = [x for x in t.get("narration") or [] if float(x.get("at") or 0) < until]
    return {"label": lab[-1] if lab else None, "line": nar[-1].get("text") if nar else None}


def films(fmt="compare"):
    """長片 → 和片型同樣的格式（旁白、片長）；長片不比做法，只看哪裡走掉人。"""
    out = {}
    for p in glob.glob(os.path.join(SOCIAL_HOME, "20*", "*", "工作檔", "longform.json")):
        try:
            with open(p, encoding="utf-8") as f:
                m = json.load(f)
            if m.get("format", "compare") != fmt:
                continue
            out[m["id"]] = {"youtube": {"title": m["title"]}, "seconds": max(x["end"] for x in m["narration"]),
                            "narration": [{"at": x["start"], "text": x["text"]} for x in m["narration"]]}
        except (OSError, KeyError, ValueError):
            continue
    return out


def collect(code, today=None):
    """每支公開、觀看夠的片一列。"""
    from ..engine import channels
    from ..pipeline import scene
    from ..publish import youtube as yt
    from .review import _at, _retention
    long = code in channels.longform()
    today, tpl = today or dt.date.today(), films(channels.film_format(code)) if long else scene.templates()
    mine = {}
    for p in channels.published():
        day = (p.get("publish_at") or p.get("uploaded") or "")[:10]
        if p.get("channel") == code and p["scene"] in tpl and day and (today - dt.date.fromisoformat(day)).days >= MIN_AGE:
            mine[p["video_id"]] = (p["scene"], day)
    if not mine:
        return []
    ya, start = yt.analytics_client(code), min(d for _, d in mine.values())
    got = ya.reports().query(ids="channel==MINE", startDate=start, endDate=today.isoformat(), dimensions="video", maxResults=200,
                             metrics="views,engagedViews,averageViewPercentage,shares,subscribersGained",
                             filters="video==" + ",".join(list(mine)[-200:])).execute().get("rows") or []
    rows = []
    for vid, views, engaged, watched, shares, subs in got:
        if views < MIN_VIEWS:
            continue
        sid, day = mine[vid]
        t = tpl[sid]
        curve = _retention(ya, vid, day, today.isoformat())
        top = max((w for _, w in curve[:5]), default=0)
        keep = lambda x: round(_at(curve, x) / top, 2) if top else None
        drop = biggest_drop(curve, t["seconds"], max(2.0, t["seconds"] / 30))
        rows.append({"scene": sid, "series": t.get("series"), "title": t["youtube"]["title"], "day": day, "views": views, "stay": round(engaged / views, 3),
                     "watched": round(watched, 1), "shares": shares, "subs": subs, "keep_3s": keep(3 / t["seconds"]), "keep_end": keep(.95),
                     "drop": dict(drop, **on_screen(t, drop["at"], drop["until"])) if drop else None, "features": {} if long else features(t)})
    return rows


def analyse(rows, old=None, keys=FEATURES, made=None, taken=()):
    from .copylab import pick_experiment, verdicts
    med = lambda k: statistics.median(r[k] for r in rows) if rows else None
    res = verdicts([(r["features"], r["watched"]) for r in rows], keys, RATIO)
    return {"n": len(rows), "stay": med("stay"), "watched": med("watched"), "features": res,
            "experiment": pick_experiment(res, (old or {}).get("experiment"), made, taken), "videos": sorted(rows, key=lambda r: -r["views"])}


def hint(c, made=None):
    """英文指示，接在文案指示後面，給做新場景的人看。made＝已經做好的全部片各做法有幾支（copylab.made）。"""
    from .copylab import wants
    if not c:
        return ""
    out = []
    for k, (_, yes, no) in FEATURES.items():
        v = c["features"].get(k, {}).get("verdict")
        if v in ("yes", "no"):
            out.append(f"- Proven on this channel (watch time): {yes if v == 'yes' else no}.")
    k = c.get("experiment")
    if k:
        f = c["features"][k]
        out.append(f"- This week's single content test: {FEATURES[k][1 if wants(k, made or {k: (f['with'], f['without'])}) else 2]}. "
                   "Skip it if it would hurt this video.")
    vids = c.get("videos") or []
    if vids:
        b = vids[0]
        out.append(f"- Most watched so far ({c['n']} videos, not proof): \"{b['title']}\" ({b['views']} views, {b['stay']:.0%} chose to watch, "
                   f"{b['watched']:.0f}% watched). Channel median: {c['stay']:.0%} chose to watch, {c['watched']:.0f}% watched.")
    for v in vids[:3]:
        d = v.get("drop")
        if d:
            what = d.get("label") or d.get("line") or "no label"
            out.append(f"- Viewers left fastest in \"{v['title']}\" at {d['at']}-{d['until']} s ({d['lost']:.0%} of the start) while showing "
                       f"\"{what}\": make that kind of beat shorter or give it a new visible change.")
    return "\n".join(out)


def series_lines(videos):
    """固定系列和同頻道其他片比「每 1,000 次觀看帶來幾個訂閱」（2026-12-28 開「AI 學會一件事」時說好要比的）。"""
    from ..engine import series
    out, cfg = [], series.config()
    for sid in sorted({v.get("series") for v in videos} - {None}):
        def rate(vs):
            n = sum(v["views"] for v in vs)
            return (1000 * sum(v.get("subs") or 0 for v in vs) / n) if n else None
        mine, rest = [v for v in videos if v.get("series") == sid], [v for v in videos if v.get("series") != sid]
        a, b = rate(mine), rate(rest)
        out.append(f"- 系列「{(cfg.get(sid) or {}).get('name', sid)}」{len(mine)} 集：每千次觀看帶來 {a:.2f} 個訂閱；其他 {len(rest)} 支："
                   + (f"{b:.2f} 個" if b is not None else "還沒有數據") + ("。" if min(len(mine), len(rest)) >= 6 else "（兩邊都滿 6 支才下結論）。"))
    return out


def report(c):
    if not c:
        return []
    zh = {"yes": "✅ 有數據：要這樣做", "no": "✅ 有數據：不要這樣做", "same": "沒有差別，不用管", "open": "還沒有結論"}
    p = lambda x: "—" if x is None else f"{x:.0%}"
    L = ["", f"**內容（題材、畫面、聲音）**：可以看的片 {c['n']} 支"
         + (f"，中位數：停下來看 {p(c['stay'])}、平均看了 {c['watched']:.0f}%" if c["n"] else "（要公開滿 3 天、觀看 100 次以上）"),
         *([f"- 這週試：{FEATURES[c['experiment']][0] if c['experiment'] else '都有結論了，照結論做'}"] if c["features"] else [])]
    L += series_lines(c["videos"])
    if c["videos"]:
        L += ["", "| 影片 | 觀看 | 停下來看 | 平均看了 | 3 秒還在 | 最後還在 | 走最多人的地方 |", "|---|---|---|---|---|---|---|"]
        for v in c["videos"]:
            d = v.get("drop")
            where = f"{d['at']}–{d['until']} 秒少 {p(d['lost'])}（{d.get('label') or d.get('line') or '沒有標籤'}）" if d else "—"
            title = v["title"].replace("|", "/")
            L.append(f"| {title} | {v['views']} | {p(v['stay'])} | {v['watched']:.0f}% | {p(v['keep_3s'])} | {p(v['keep_end'])} | {where} |")
    if not c["features"]:
        return L
    L += ["", "| 做法 | 有 | 沒有 | 看完比例比 | 結論 |", "|---|---|---|---|---|"]
    return L + [f"| {FEATURES[k][0]} | {f['with']} 支 | {f['without']} 支 | {f.get('ratio', '—')} | {zh[f['verdict']]} |"
                for k, f in c["features"].items()]
