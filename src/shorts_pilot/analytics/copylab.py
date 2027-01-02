"""文案實驗室：每週用自己頻道的數據，決定標題、說明、標籤下一步怎麼改（2026-12-24 使用者：三個頻道都要根據每週分析優化文案和標籤）。

- 比什麼：每支公開片「頭 3 天的觀看」（不拿放了很久的片和新片比），除以頻道中位數＝倍數。Shorts 和長片分開比。
- 怎麼下結論：同一個寫法「有」和「沒有」各至少 6 支、差 25% 以上、隨機打散檢定 p ≤ 0.05 才算有數據；
  各 12 支還分不出來就當沒差別，換下一個。樣本不夠只寫「還差幾支」，不猜。
- 每週只試一個寫法：DATA/copy-hints.json 記著每個頻道現在的實驗，寫文案的地方（做新場景、長片）都讀它，輪流寫「有」和「沒有」。
  挑「再做最少支就能有結論」的那一項，而且各頻道試不同的；輪到哪一邊看已經做好的全部片（不等 6 天後的數據，不然會一直寫同一邊）。
- 標籤：YouTube 說標籤作用很小，所以只做乾淨、貼題：去重複、去蹭流量的字，補上觀眾真的搜過而且和這支片有關的字詞。
只讀 YouTube 資料，不改任何已上架的影片。
"""
import datetime as dt
import json
import os
import random
import re
import statistics

from ..paths import DATA, SOCIAL_HOME

HINTS = os.path.join(DATA, "copy-hints.json")
MIN_N, MAX_N, RATIO, P = 6, 12, 1.25, 0.05
FIRST_DAYS, LAG = 3, 3          # 頭 3 天；Analytics 的數據晚 2–3 天才齊
FEATURES = {                    # 代號：（中文、寫文案時的英文指示：有／沒有）；順序＝先試哪個
    "question": ("標題是問句", "make the title a question", "make the title a statement, not a question"),
    "short": ("標題 45 字以內", "keep the title at 45 characters or fewer", "let the title run 46-60 characters"),
    "digit": ("標題有數字", "put one real number from the video in the title", "no digits in the title"),
    "emoji": ("標題有 emoji", "end the title with one fitting emoji", "no emoji in the title"),
    "versus": ("標題有 vs", "frame the title as X vs Y", "do not use 'vs' in the title"),
    "you": ("標題對觀眾說話", "say you/your in the title", "do not say you/your in the title"),
}
SPAM_TAGS = {"viral", "fyp", "foryou", "for you", "foryoupage", "trending", "shorts", "short", "youtube shorts", "viral shorts",
             "subscribe", "explore", "viral video", "shorts feed"}
STOP = set("a an and are as at be by can do does for from how if in into is it its of on or s so that the this to vs was what when "
           "where which who why will with you your real 3d".split())


def _load():
    try:
        with open(HINTS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(HINTS), exist_ok=True)
    with open(HINTS + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(HINTS + ".tmp", HINTS)


def features(title):
    t = re.sub(r"\(?\b[ABC][12]\b\+?\)?", "", re.sub(r"#\S+", "", title)).strip()     # 英文程度（B1）是固定要寫的，不算數字
    return {"question": "?" in t, "short": len(t) <= 45, "digit": bool(re.search(r"\d", re.sub(r"\b3D\b", "", t, flags=re.I))),
            "emoji": bool(re.search(r"[\U0001F000-\U0001FAFF\u2600-\u27BF]", t)), "versus": bool(re.search(r"\bvs\b", t, re.I)),
            "you": bool(re.search(r"\byou(r|'re)?\b", t, re.I))}


def _p(a, b, n=2000):
    """隨機打散檢定：兩組中位數（對數）的差有多少機會只是運氣。"""
    import math
    a, b = [math.log(x + .05) for x in a], [math.log(x + .05) for x in b]
    gap = abs(statistics.median(a) - statistics.median(b))
    rng, pool, hit = random.Random(7), a + b, 0
    for _ in range(n):
        rng.shuffle(pool)
        hit += abs(statistics.median(pool[:len(a)]) - statistics.median(pool[len(a):])) >= gap - 1e-9
    return (hit + 1) / (n + 1)


def compare(rows):
    """rows：[{title, multiple}] → 每個標題寫法的結論。"""
    return verdicts([(features(r["title"]), r["multiple"]) for r in rows], FEATURES, RATIO)


def verdicts(rows, keys, need):
    """rows：[(有沒有這樣做 {代號: 真假}, 成績)] → 每一項的結論（文案和內容 contentlab 共用）。
    verdict：yes／no（有數據）、same（分不出差別）、open（樣本不夠）。need＝中位數要差幾倍。"""
    out = {}
    for k in keys:
        a = [x for f, x in rows if f[k]]
        b = [x for f, x in rows if not f[k]]
        d = {"with": len(a), "without": len(b), "verdict": "open"}
        if a and b:
            d["ratio"] = round((statistics.median(a) + .05) / (statistics.median(b) + .05), 2)
        if min(len(a), len(b)) >= MIN_N:
            d["p"] = round(_p(a, b), 3)
            if d["p"] <= P and (d["ratio"] >= need or d["ratio"] <= 1 / need):
                d["verdict"] = "yes" if d["ratio"] > 1 else "no"
            elif min(len(a), len(b)) >= MAX_N:
                d["verdict"] = "same"
        out[k] = d
    return out


def pick_experiment(result, old=None, made=None, taken=()):
    """這週試哪一個：上週的還沒有結論就繼續，不要每週換；別的頻道正在試的（taken）先不挑，才不會三個頻道都試同一項。
    其他的挑「再做最少支，兩邊就都夠 MIN_N 支」的；一樣就照清單順序。"""
    left = [k for k in result if result[k]["verdict"] == "open"]
    if old in left and old not in taken:
        return old
    need = lambda k: sum(max(0, MIN_N - n) for n in (made or {}).get(k, (0, 0)))
    return min([k for k in left if k not in taken] or left, key=need, default=None)


def tally(rows, keys):
    """rows：[{代號: 真假}] → {代號: (有幾支, 沒有幾支)}"""
    return {k: (sum(bool(f.get(k)) for f in rows), sum(not f.get(k) for f in rows)) for k in keys}


def made(code):
    """這個頻道已經做好的全部片（含還沒公開、還沒有數據的）各寫法有幾支 → (標題, 內容)。只讀本機檔案。"""
    from ..engine import channels
    from ..pipeline import scene
    from . import contentlab
    long = code in channels.longform()
    ts = list(contentlab.films(channels.film_format(code)).values()) if long else [t for t in scene.templates().values() if t.get("channel") == code]
    return (tally([features(t["youtube"]["title"]) for t in ts], FEATURES),
            {} if long else tally([contentlab.features(t) for t in ts], contentlab.FEATURES))


def wants(k, counts):
    """下一支輪到哪一邊：做得比較少的那一邊（True＝要這樣做）。"""
    yes, no = counts.get(k, (0, 0))
    return yes <= no


# ---------- 標籤 ----------
def _words(t):
    return {w[:-1] if w.endswith("s") and len(w) > 3 else w for w in re.findall(r"[a-z0-9]+", t.lower())} - STOP


def tune_tags(tags, title, terms=(), limit=15):
    """上傳前整理標籤：去重複、去蹭流量的字；觀眾搜過的字詞，每個內容字都在這支片的標題或標籤裡才補（不蹭無關的）。"""
    out, seen = [], set()
    about = _words(title + " " + " ".join(tags))
    fit = [t for t in terms if len(t.split()) >= 2 and _words(t) and _words(t) <= about]
    for t in [*tags, *fit]:
        t = re.sub(r"\s+", " ", str(t).replace("#", "").replace("<", "").replace(">", "")).strip()
        k = t.lower()
        if t and k not in seen and k not in SPAM_TAGS and len(t) <= 60:
            seen.add(k)
            out.append(t)
    return out[:limit]


def tags_for(code, tags, title):
    from ..research import trends
    mine = (_load().get("channels") or {}).get(code, {}).get("terms") or []          # 先補觀眾真的搜過的，再補這週爆款在用的
    return tune_tags(tags, title, [*mine, *trends.keywords(code)])


# ---------- 每週收集 ----------
def _first_days(ya, vid, day):
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=FIRST_DAYS - 1)).isoformat()
    r = ya.reports().query(ids="channel==MINE", startDate=day, endDate=end, metrics="views,engagedViews,averageViewPercentage",
                           filters=f"video=={vid}").execute().get("rows") or []
    return r[0] if r else None


def collect(code, today=None):
    from ..publish import youtube as yt
    from .review import _uploads, ytmod_duration
    today = today or dt.date.today()
    from . import reach
    ya, rows, covers, seen = yt.analytics_client(code), [], [], reach.by_video(code)
    for v in _uploads(yt._client(code), code):
        if seen.get(v["id"], {}).get("impressions", 0) >= reach.MIN_IMPRESSIONS:
            covers.append({"title": v["snippet"]["title"], **seen[v["id"]],
                           "long": (ytmod_duration(v["contentDetails"]["duration"]) or 0) > 180})
        day = v["snippet"]["publishedAt"][:10]
        if v["status"]["privacyStatus"] != "public" or (today - dt.date.fromisoformat(day)).days < FIRST_DAYS + LAG:
            continue
        m = _first_days(ya, v["id"], day)
        if m:
            rows.append({"title": v["snippet"]["title"], "tags": v["snippet"].get("tags") or [], "day": day, "views": m[0],
                         "engaged": round(m[1] / m[0], 2) if m[0] else None, "watched": m[2],
                         "long": (ytmod_duration(v["contentDetails"]["duration"]) or 0) > 180})
    q = dict(ids="channel==MINE", startDate=(today - dt.timedelta(days=28)).isoformat(), endDate=today.isoformat(), metrics="views", sort="-views")
    traffic = ya.reports().query(dimensions="insightTrafficSourceType", **q).execute().get("rows") or []
    search = ya.reports().query(dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH",
                                maxResults=25, **q).execute().get("rows") or []
    return {"rows": rows, "traffic": dict(traffic), "search": [s[0] for s in search], "covers": covers}


def analyse(code, got, old=None, longform=False, made=None, taken=()):
    rows = [r for r in got["rows"] if r["long"] == longform]
    med = statistics.median([r["views"] for r in rows]) if rows else 0
    for r in rows:
        r["multiple"] = round(r["views"] / med, 2) if med else 0
    res = compare(rows if med else [])
    ours = _words(" ".join(r["title"] + " " + " ".join(r["tags"]) for r in got["rows"]))
    terms = [t for t in got["search"] if t.isascii() and len(t.split()) >= 2 and _words(t) and _words(t) <= ours]
    total = sum(got["traffic"].values())
    return {"n": len(rows), "median_3d": med, "features": res, "experiment": pick_experiment(res, (old or {}).get("experiment"), made, taken),
            "covers": sorted((c for c in got.get("covers", []) if c["long"] == longform), key=lambda c: -c["ctr"])[:10],
            "terms": terms, "search_share": round(got["traffic"].get("YT_SEARCH", 0) / total, 3) if total else None,
            "best": [{k: r[k] for k in ("title", "views", "multiple", "engaged", "watched")} for r in sorted(rows, key=lambda r: -r["views"])[:3]]}


def run(codes=None, log=print, collect=collect, content=None):
    from ..engine import channels
    from . import contentlab
    content = content or contentlab.collect
    d = _load()
    d.setdefault("channels", {})
    bad, ok, todo = [], [], list(codes or channels.managed())
    for code in todo:
        try:
            from . import reach
            log(f"封面點閱資料 {code}：新收 {reach.update(code)} 天")
        except Exception as e:                       # 沒開 Reporting API 也照樣分析文案
            log(f"封面點閱資料 {code} 沒收到：{type(e).__name__}: {str(e)[:150]}")
        try:
            old = d["channels"].get(code) or {}
            titles, films = made(code)
            # 這次已經分析過的、這次不分析的頻道正在試的，都先讓開
            rest = [c for k, c in d["channels"].items() if k != code and (k in ok or k not in todo)]
            got, long = collect(code), code in channels.longform()
            new = analyse(code, got, old, long, titles, {c.get("experiment") for c in rest})
            if long:                                 # 長片頻道的直式短片另外看，不和長片混著比
                s = analyse(code, got)
                new["shorts"] = {k: s[k] for k in ("n", "median_3d", "covers", "best")}
            new["content"] = contentlab.analyse(content(code), old.get("content"),
                                                {} if code in channels.longform() else contentlab.FEATURES,
                                                films, {(c.get("content") or {}).get("experiment") for c in rest})
            d["channels"][code] = new
            ok.append(code)
        except Exception as e:                       # 一個頻道抓不到，其他照做；舊的建議留著
            bad.append(code)
            log(f"文案分析 {code} 沒做成：{type(e).__name__}: {str(e)[:150]}")
    d["updated" if not bad else "tried"] = dt.datetime.now().isoformat(timespec="seconds")
    _save(d)
    path = os.path.join(SOCIAL_HOME, "週檢討", f"{dt.date.today()}-文案.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(report(d))
    log(f"文案分析 → {path}")
    return d


def due(now=None):
    """每週一 17:30 後做一次（18:00 的週檢討會用）；從來沒做過、或超過 8 天也做。失敗的隔 6 小時再試。"""
    now, d = now or dt.datetime.now(), _load()
    age = lambda k: now - dt.datetime.fromisoformat(d[k]) if d.get(k) else dt.timedelta(days=999)
    if age("tried") < dt.timedelta(hours=6):
        return False
    monday = now.weekday() == 0 and (now.hour, now.minute) >= (17, 30)
    return age("updated") > dt.timedelta(days=8) or (monday and age("updated") > dt.timedelta(hours=20))


# ---------- 給寫文案的人看 ----------
def hint(code):
    """英文的一段指示，直接放進寫文案的提示詞。沒有資料就回空字串。"""
    c = (_load().get("channels") or {}).get(code) or {}        # 新頻道還沒有自己的數據，也要看得到爆款字詞
    out = []
    for k, (_, yes, no) in FEATURES.items():
        v = (c.get("features") or {}).get(k, {}).get("verdict")
        if v in ("yes", "no"):
            out.append(f"- Proven on this channel: {yes if v == 'yes' else no}.")
    k = c.get("experiment")
    if k:
        arm = FEATURES[k][1 if wants(k, made(code)[0]) else 2]
        out.append(f"- This week's single title test: {arm}. Change nothing else on purpose; skip it if it would make the title untrue or awkward.")
    if c.get("terms"):
        out.append("- Real search phrases viewers used (use one in line 1 or the tags only if it truly fits this video): " + "; ".join(c["terms"][:8]) + ".")
    from ..research import trends
    hot = trends.keywords(code, 10)
    if hot:
        out.append("- Phrases several viral videos in our niche share right now (unverified for us; use at most one, only if this video really shows it): " + "; ".join(hot) + ".")
    return "\n".join(out)


def content_hint(code):
    """做新場景用：題材、畫面、節奏、聲音照數據怎麼做（英文）。"""
    from . import contentlab
    c = ((_load().get("channels") or {}).get(code) or {}).get("content")
    return contentlab.hint(c, made(code)[1] if c else None)


def report(d):
    from ..engine import channels
    from . import contentlab
    zh = {"yes": "✅ 有數據：要這樣寫", "no": "✅ 有數據：不要這樣寫", "same": "沒有差別，不用管", "open": "還沒有結論"}
    L = [f"# 每週文案與內容分析 {dt.date.today()}", "", "比的是每支片頭 3 天的觀看；兩邊各至少 6 支、差 25% 以上而且不像運氣，才算有數據。"]
    for code, c in d["channels"].items():
        L += ["", f"## {channels.channel(code).get('name', code)}", "",
              f"- 可以比的片 {c['n']} 支，頭 3 天觀看中位數 {c['median_3d']:.0f}；最近 28 天來自搜尋的觀看 {c['search_share'] or 0:.0%}",
              f"- 這週試：{FEATURES[c['experiment']][0] if c['experiment'] else '都有結論了，照結論寫'}",
              f"- 觀眾搜過、和我們有關的字詞：{'、'.join(c['terms'][:10]) or '還沒有'}", "", "| 寫法 | 有 | 沒有 | 倍數比 | 結論 |", "|---|---|---|---|---|"]
        L += [f"| {FEATURES[k][0]} | {f['with']} 支 | {f['without']} 支 | {f.get('ratio', '—')} | {zh[f['verdict']]} |" for k, f in c["features"].items()]
        L += [""] + [f"- 前段班：{b['title']}（頭 3 天 {b['views']} 次、{b['multiple']}×）" for b in c["best"]]
        L += [f"- 封面點閱率 {v['ctr']}%（曝光 {v['impressions']} 次）：{v['title']}" for v in c.get("covers", [])]
        s = c.get("shorts")
        if s:
            L += ["", f"直式短片 {s['n']} 支，頭 3 天觀看中位數 {s['median_3d']:.0f}"]
            L += [f"- {b['title']}：{b['views']} 次、平均看完 {b['watched']:.0f}%" for b in s["best"]]
        L += contentlab.report(c.get("content"))
    return "\n".join(L) + "\n"


def summary():
    """日報：每個頻道這週各在試哪一項、下一支輪到哪一邊。"""
    from ..engine import channels
    from . import contentlab
    L = []
    for code, c in (_load().get("channels") or {}).items():
        a, b = c.get("experiment"), (c.get("content") or {}).get("experiment")
        if not (a or b):
            continue
        titles, films = made(code)
        side = lambda k, n: f"下一支{'要' if wants(k, n) else '不要'}"
        L.append(f"• {channels.channel(code).get('name', code)}："
                 + "；".join(([f"試「{FEATURES[a][0]}」（{side(a, titles)}）"] if a else [])
                            + ([f"影片內容試「{contentlab.FEATURES[b][0]}」（{side(b, films)}）"] if b else [])))
    return "\n".join(["🧪 這週測試（每頻道一次只改一項，新片輪流「要／不要」，看哪邊觀眾比較愛看）"] + L) if L else ""


def telegram():
    """每週分析做完傳一則：每個頻道最多人看的片、哪裡走掉最多人、這週試什麼。"""
    from ..engine import channels
    L = ["📈 每週數據分析好了"]
    for code, c in (_load().get("channels") or {}).items():
        for v in ((c.get("content") or {}).get("videos") or [])[:1]:
            d = v.get("drop")
            L.append(f"• {channels.channel(code).get('name', code)}：最多人看「{v['title']}」{v['views']} 次，{v['stay']:.0%} 停下來看"
                     + (f"；{d['at']}–{d['until']} 秒走掉最多人" if d else ""))
    return "\n".join(L + [summary()])
