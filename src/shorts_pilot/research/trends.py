"""爆款趨勢：每週掃一次各頻道同類型的美國 Shorts，看「現在」什麼在紅、「接下來」什麼在起來，再幫我們的標題打分。

- 現在：近 30 天、依觀看排序的 Shorts，用「倍數」（這支觀看 ÷ 它頻道平常的中位數）排出前 1/4。
- 接下來：近 14 天發的片裡，每天觀看增加最快的（還在往上衝的寫法和題材）。
- 標題特徵：數字、vs 比較、問句、you/your、表情符號、全大寫字、hashtag、#shorts…
  比「前 1/4」和「全部」出現的比例（lift），只說明「跟高觀看一起出現」，不證明是它造成的。
- 文案熱門度（0–100）：我們的標題有多像這週前 1/4 的寫法。這不是觀看預測；
  片子公開後，真正的熱門度看自己的數據（chanstats 的觀看、倍數、留存）。
- Claude 看完數據給建議（標題、畫面方向、3 個題目）；建議只是建議，要寫成守則得等自己頻道的數據證明。
- 配額：用各頻道自己的 Cloud 專案，每個關鍵字約 150 單位；不夠留 2 次上傳就不掃。
- 產出：DATA/trends/<頻道>/<日期>.json（原始）、社群經營/趨勢/<日期>-<頻道>.md（報告）、
  DATA/trends/history.json（每次的摘要，看長期變化）。
"""
import datetime as dt
import json
import os
import re
import statistics
import unicodedata
import urllib.error
import urllib.request

from ..paths import DATA, SOCIAL_HOME

DIR = os.path.join(DATA, "trends")
HISTORY = os.path.join(DIR, "history.json")
REPORTS = os.path.join(SOCIAL_HOME, "趨勢")
PER_QUERY = 25
DAYS = 30
RISING_DAYS = 14
MAX_QUERIES = 4

_HASH = re.compile(r"#\w+")
_EMOJI = lambda s: any(unicodedata.category(c) == "So" for c in s)  # noqa: E731
FEATURES = {
    "數字": lambda t, d: bool(re.search(r"\d", t)),
    "vs 比較": lambda t, d: bool(re.search(r"\b(vs\.?|versus)\b", t, re.I)),
    "問句": lambda t, d: "?" in t,
    "you/your": lambda t, d: bool(re.search(r"\b(you|your)\b", t, re.I)),
    "表情符號": lambda t, d: _EMOJI(t),
    "全大寫字": lambda t, d: bool(re.search(r"\b[A-Z]{3,}\b", _HASH.sub("", t))),
    "標題有 hashtag": lambda t, d: bool(_HASH.search(t)),
    "標題或說明有 #shorts": lambda t, d: bool(re.search(r"#shorts?\b", t + " " + d, re.I)),
}
_STOP = set("""a an the of to in on for and or is are was be it this that with my i you your we our how what why
when does do did can vs at by from as just me so not no new its it's one two first all after before into out up
your his her their they them than then more most very really get got make made""".split())


def _cfg():
    from ..engine import channels
    return channels.config()


def queries(code):
    from ..engine import channels
    return [q for q in (channels.channel(code).get("trends") or []) if isinstance(q, str) and q.strip()][:MAX_QUERIES]


def codes():
    """要掃趨勢的頻道：在經營的（短片和長片都算）而且有寫 trends 關鍵字。"""
    from ..engine import channels
    return [c for c in channels.managed() if queries(c)]


def is_long(code):
    from ..engine import channels
    return code in channels.longform()


def keywords(code, limit=20):
    """最近一次掃描裡，至少兩個不同頻道的爆款都在用的字詞（標籤和標題的兩字以上片語）。
    寫文案時參考；上傳時只有「每個字本來就在這支片的標題或標籤裡」的才會補進標籤（copylab.tune_tags），不蹭無關的字。"""
    from ..analytics.copylab import SPAM_TAGS
    last = latest(code) or {}
    an = (last.get("analysis") or {}) if last.get("queries") in (None, queries(code)) else {}      # 換過關鍵字：舊結果是別的題材，不用
    who = {}
    for v in (an.get("top") or []) + (an.get("rising") or []):
        t = re.findall(r"[a-z0-9']+", _bare(v["title"]).lower())
        phrases = {" ".join(t[i:i + n]) for n in (2, 3) for i in range(len(t) - n + 1)
                   if t[i] not in _STOP and t[i + n - 1] not in _STOP}
        phrases |= {" ".join(str(x).lower().split()) for x in v.get("tags") or []}
        for p in phrases:
            if p.isascii() and 2 <= len(p.split()) <= 4 and len(p) <= 40 and p not in SPAM_TAGS:
                who.setdefault(p, set()).add(v.get("channel") or v["url"])
    got = sorted((p for p in who if len(who[p]) >= 2), key=lambda p: (-len(who[p]), p))
    return got[:limit]


def estimate(n):
    return n * 150


def _bare(title):
    return _HASH.sub("", title).strip()


def _metric(v):
    return v.get("multiple") if v.get("multiple") is not None else (v["views"] / 1e6)


def _pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def analyze(rows, today=None):
    """一組片 → 前 1/4、各特徵的比例與 lift、常見字、正在起來的片。純計算，好測。"""
    today = today or dt.datetime.now(dt.timezone.utc)
    seen, vids = set(), []
    for v in rows:
        if v["url"] not in seen:
            seen.add(v["url"])
            vids.append(v)
    vids.sort(key=_metric, reverse=True)
    n = len(vids)
    top = vids[:max(1, n // 4)] if n else []
    feats = {}
    for name, fn in FEATURES.items():
        a = sum(fn(v["title"], v.get("description", "")) for v in vids) / n if n else 0
        b = sum(fn(v["title"], v.get("description", "")) for v in top) / len(top) if top else 0
        feats[name] = {"all": round(a, 2), "top": round(b, 2), "lift": round(b / a, 2) if a else None}
    lens_top = [len(_bare(v["title"])) for v in top]
    words = {}
    for v in top:
        for w in set(re.findall(r"[a-z][a-z']+", _bare(v["title"]).lower())):
            if w not in _STOP and len(w) > 2:
                words[w] = words.get(w, 0) + 1
    rising = []
    for v in vids:
        pub = dt.datetime.fromisoformat(v["published_at"].replace("Z", "+00:00"))
        age = max(1.0, (today - pub).total_seconds() / 86400)
        if age <= RISING_DAYS:
            rising.append(dict(v, per_day=round(v["views"] / age)))
    rising.sort(key=lambda v: v["per_day"], reverse=True)
    secs = [v["seconds"] for v in top if v.get("seconds")]
    return {"n": n, "top": top[:15], "rising": rising[:10], "features": feats,
            "len_top": {"p25": _pct(lens_top, .25), "median": _pct(lens_top, .5), "p75": _pct(lens_top, .75)},
            "seconds_top_median": statistics.median(secs) if secs else None,
            "words": sorted(((w, c) for w, c in words.items() if c >= 2), key=lambda x: -x[1])[:12]}


def score_title(title, an):
    """我們的標題有多像這週前 1/4 的寫法（0–100），附原因。不是觀看預測。"""
    if not an or not an.get("n"):
        return {"score": None, "why": ["還沒有趨勢資料"]}
    s, why = 50, []
    lt = an["len_top"]
    L = len(_bare(title))
    if lt["p25"] is not None:
        if lt["p25"] <= L <= lt["p75"]:
            s += 15
            why.append(f"長度 {L} 字，在前 1/4 的範圍（{lt['p25']}–{lt['p75']}）")
        else:
            s -= 10
            why.append(f"長度 {L} 字，前 1/4 多在 {lt['p25']}–{lt['p75']} 字")
    for name, f in an["features"].items():
        if name == "標題或說明有 #shorts":
            continue
        has = FEATURES[name](title, "")
        if f["lift"] and f["lift"] >= 1.3 and f["top"] >= 0.3:
            s += 10 if has else -5
            why.append(f"{'✓' if has else '✗'} {name}（前 1/4 有 {f['top']:.0%}，全部 {f['all']:.0%}）")
        elif f["lift"] is not None and f["lift"] <= 0.7 and f["all"] >= 0.2 and has:
            s -= 10
            why.append(f"✗ {name}：前 1/4 反而少用（{f['top']:.0%} vs 全部 {f['all']:.0%}）")
    low = _bare(title).lower()
    hits = [w for w, _ in an["words"] if re.search(rf"\b{re.escape(w)}\b", low)]
    if hits:
        s += min(15, 5 * len(hits))
        why.append("用到這週爆款常見字：" + "、".join(hits[:3]))
    return {"score": max(0, min(100, s)), "why": why}


def _entry(t, state):
    y = t.get("youtube") or {}
    return {"title": y.get("title") or t["title"], "state": state,
            "facts": " ".join((y.get("description") or "").split("\n\n")[0].split())}


def our_titles(code):
    """這個頻道已上架和片庫裡的標題（片型 → 標題）。長片頻道看做好的長片。"""
    from ..engine import channels
    if is_long(code):
        from ..analytics import contentlab
        up = {p["scene"] for p in channels.published() if p.get("channel") == code}
        return {k: _entry({**t, "title": t["youtube"]["title"]}, "已上架" if k in up else "做好了")
                for k, t in contentlab.films(channels.film_format(code)).items()}
    from ..pipeline import scene
    tpl = scene.templates()
    out = {}
    for p in channels.published():
        if p.get("channel") == code and p.get("scene") in tpl:
            out[p["scene"]] = _entry(tpl[p["scene"]], "已上架")
    for sid in channels.bank(code, tpl):
        out.setdefault(sid, _entry(tpl[sid], "片庫"))
    return out


def _advice(code, an, ours, ask=None):
    from ..providers.brain import ask_json, load_schema
    ask = ask or ask_json
    name = (_cfg().get("channels") or {}).get(code, {}).get("name", code)
    top = "\n".join(f"- [{v.get('multiple') or '?'}x, {v['views']:,} views, {v['seconds']}s] {v['title']}" for v in an["top"])
    rising = "\n".join(f"- [{v['per_day']:,} views/day, {v['seconds']}s] {v['title']}" for v in an["rising"])
    feats = "\n".join(f"- {k}: top quartile {f['top']:.0%}, all {f['all']:.0%}" for k, f in an["features"].items())
    facts = "\n".join(f"- {o['title']} → {o.get('facts', '')[:300]}" for o in ours.values()) or "- (none)"
    mine = "\n".join(f"- ({o['state']}, score {o.get('score')}) {o['title']}" for o in ours.values()) or "- (none)"
    from ..engine import channels
    kind, size, how = "YouTube Shorts", "15–25 seconds", "procedural 3D (Blender physics / cutaways) or real gameplay, 15–25 seconds, English"
    if is_long(code):
        story = channels.film_format(code) == "story"
        kind, size = "long-form YouTube", "3–5 minutes"
        how = ("3–5 minute animated mystery stories that teach English at B1 level (learners and families watch together; never promise an exam result, never say official or for kids)"
               if story else "3–5 minute 3D comparison films built in Blender, one ruler, every number sourced, English")
    prompt = f"""You coach a {kind} channel named "{name}". Our videos are {how}.

What is winning right now in our niche (US, last {DAYS} days; multiple = views / that channel's median):
{top}

Rising fast (published in the last {RISING_DAYS} days):
{rising or '- (none)'}

Title features:
{feats}
Top-quartile title length: {an['len_top']}; common words: {', '.join(w for w, _ in an['words'])}

Our titles (with a 0–100 score of how much they look like this week's top quartile):
{mine}

Our hard rules (never break them in a suggestion):
- No ALL CAPS words, no "shocking"/"you won't believe", no clickbait the video doesn't deliver.
- Only use numbers that are already in our title or listed below as facts of our videos; never invent a number.
- "#shorts" does NOT decide whether YouTube treats a video as a Short (vertical + under 3 minutes does). Don't sell it as a fix.
- Our videos are {size} by design; suggest longer only if the data clearly shows it.
Facts of our videos (title → description):
{facts}

Write advice in Traditional Chinese (zh-Hant), concrete and short. Learn patterns, never copy a title, never name a creator or brand.
- summary: 2 sentences on what is winning now and what is rising.
- title_tips: 3 changes for our titles (quote our title and the improved English title).
- visual_tips: 3 directions for visuals/hook/length we could do in our own format.
- ideas: 3 new video ideas, each with an English title and a zh-Hant angle.
Output JSON only."""
    return ask(prompt, load_schema("trend_advice.v1.json"), retries=1, timeout=300, model="sonnet", purpose="trends")


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def latest(code):
    d = os.path.join(DIR, code)
    files = sorted(f for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
    if not files:
        return None
    with open(os.path.join(d, files[-1]), encoding="utf-8") as f:
        return json.load(f)


def history():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def scan(code, log=print, search=None, ask=None, today=None, advice=False):
    """掃一個頻道：抓 → 分析 → 打分 → Claude 建議 → 存檔與報告。回傳結果 dict。配額不夠丟 RuntimeError。"""
    from ..analytics import quota
    qs = queries(code)
    if not qs:
        raise RuntimeError(f"{code} 沒有設定 trends 關鍵字（resources/channels.yaml）")
    if search is None:
        from .viral import cached
        long = is_long(code)
        todo = [q for q in qs if not cached(q, DAYS, "US", "en", long)]
        need = estimate(len(todo)) + quota.upload_cost() * 2
        if todo and quota.remaining(code) < need:
            raise RuntimeError(f"{code} 今天配額剩 {quota.remaining(code)}，要留給上傳，趨勢晚點再掃")
        from .viral import search as _search
        search = lambda q: _search(q, max_results=PER_QUERY, days=DAYS, region="US", lang="en", channel=code, log=log, fresh=False, long=long)  # noqa: E731
    from .inspire import _lang_ok
    rows = []
    for q in qs:
        path = search(q)
        with open(path, encoding="utf-8") as f:
            vids = json.load(f)["videos"]
        rows += [dict(v, query=q) for v in vids if _lang_ok(v["title"], "en")]
    an = analyze(rows)
    ours = our_titles(code)
    for o in ours.values():
        o.update(score_title(o["title"], an))
    try:  # 每天掃只算數字；Claude 的建議一週一次就夠（每天的新題目由「靈感」提供），省一半呼叫
        adv = _advice(code, an, ours, ask=ask) if (ask or advice or notify_today()) else None
        adv_err = None
    except Exception as e:
        adv, adv_err = None, f"{type(e).__name__}: {e}"
        log(f"Claude 建議失敗：{adv_err}")
    day = (today or dt.date.today()).isoformat()
    res = {"channel": code, "date": day, "queries": qs, "analysis": an, "ours": ours, "advice": adv, "advice_error": adv_err}
    _save(os.path.join(DIR, code, f"{day}.json"), res)
    h = [x for x in history() if not (x["channel"] == code and x["date"] == day)]
    scores = [o["score"] for o in ours.values() if o.get("score") is not None]
    h.append({"channel": code, "date": day, "n": an["n"], "len_top_median": an["len_top"]["median"],
              "seconds_top_median": an["seconds_top_median"],
              "features_top": {k: f["top"] for k, f in an["features"].items()},
              "our_score_avg": round(sum(scores) / len(scores)) if scores else None})
    _save(HISTORY, h)
    os.makedirs(REPORTS, exist_ok=True)
    with open(os.path.join(REPORTS, f"{day}-{code}.md"), "w", encoding="utf-8") as f:
        f.write(report_md(res))
    log(f"趨勢 {code}：{an['n']} 支、前 1/4 {len(an['top'])} 支、正在起來 {len(an['rising'])} 支")
    return res


def report_md(r):
    an, name = r["analysis"], (_cfg().get("channels") or {}).get(r["channel"], {}).get("name", r["channel"])
    L = [f"# {name} 爆款趨勢 {r['date']}", "",
         f"關鍵字：{'、'.join(r['queries'])}（美國、近 {DAYS} 天，共 {an['n']} 支{'長片' if is_long(r['channel']) else ' Shorts'}）", "",
         "## 現在最紅（倍數＝觀看 ÷ 該頻道平常中位數）", ""]
    L += [f"- {v.get('multiple') or '?'}x　{v['views']:,} 觀看　{v['seconds']} 秒　{v['title']}" for v in an["top"]]
    L += ["", f"## 正在起來（近 {RISING_DAYS} 天發的片，每天觀看）", ""]
    L += [f"- {v['per_day']:,}/天　{v['seconds']} 秒　{v['title']}" for v in an["rising"]] or ["- （沒有）"]
    L += ["", "## 標題特徵（前 1/4 vs 全部；只代表一起出現，不代表造成）", ""]
    L += [f"- {k}：{f['top']:.0%} vs {f['all']:.0%}" for k, f in an["features"].items()]
    L += [f"- 前 1/4 標題長度：{an['len_top']}；片長中位數 {an['seconds_top_median']} 秒",
          f"- 前 1/4 常見字：{'、'.join(f'{w}({c})' for w, c in an['words']) or '（沒有）'}", "",
          "## 我們的標題（文案熱門度：像不像這週前 1/4 的寫法，不是觀看預測）", ""]
    for sid, o in sorted(r["ours"].items(), key=lambda x: -(x[1].get("score") or 0)):
        L.append(f"- **{o.get('score')}**　{o['state']}　{o['title']}（{sid}）")
        L += [f"  - {w}" for w in o.get("why", [])]
    a = r.get("advice")
    if a:
        L += ["", "## Claude 建議", "", a["summary"], "", "**標題**"] + [f"- {x}" for x in a["title_tips"]]
        L += ["", "**畫面／節奏**"] + [f"- {x}" for x in a["visual_tips"]]
        L += ["", "**新題目**"] + [f"- {x['title']}：{x['angle']}" for x in a["ideas"]]
    elif r.get("advice_error"):
        L += ["", f"Claude 建議沒產生：{r['advice_error']}"]
    return "\n".join(L) + "\n"


def telegram_text(r):
    an, a = r["analysis"], r.get("advice") or {}
    name = (_cfg().get("channels") or {}).get(r["channel"], {}).get("name", r["channel"])
    scores = [o for o in r["ours"].values() if o.get("score") is not None]
    lift = sorted(((k, f) for k, f in an["features"].items() if f["lift"] and f["lift"] >= 1.3 and f["top"] >= 0.3),
                  key=lambda x: -x[1]["lift"])
    t = [f"📈 {name} 每週爆款趨勢（{an['n']} 支美國{'長片' if is_long(r['channel']) else ' Shorts'}）"]
    if a.get("summary"):
        t.append(a["summary"])
    if lift:
        t.append("前 1/4 比較常見：" + "、".join(f"{k} {f['top']:.0%}" for k, f in lift[:3]))
    t.append(f"前 1/4 標題 {an['len_top']['p25']}–{an['len_top']['p75']} 字、片長中位數 {an['seconds_top_median']} 秒")
    if scores:
        lo = min(scores, key=lambda o: o["score"])
        t.append(f"我們標題的熱門度平均 {round(sum(o['score'] for o in scores) / len(scores))}；最低：{lo['score']}「{lo['title']}」")
    if a.get("title_tips"):
        t.append("建議：" + a["title_tips"][0])
    t.append(f"完整報告：社群經營/趨勢/{r['date']}-{r['channel']}.md，控制台「頻道」分頁")
    return "\n".join(t)


def due(code, now=None):
    """該掃了沒：台灣時間 trends_at 之後，距離上次掃 ≥ trends_every_days 天。
    trends_every_days 沒寫或 ≥7 ＝每週一次，只在 trends_weekday 那天掃；一週只上 2 支的長片頻道也是每週一次。"""
    now = now or dt.datetime.now()
    cfg = _cfg()
    hh, mm = (int(x) for x in str(cfg.get("trends_at", "16:30")).split(":"))
    every = 7 if is_long(code) else int(cfg.get("trends_every_days", 7) or 7)
    if (now.hour, now.minute) < (hh, mm):
        return False
    if every >= 7 and now.weekday() != int(cfg.get("trends_weekday", 0)):
        return False
    last = latest(code)
    return not last or (now.date() - dt.date.fromisoformat(last["date"])).days >= min(every, 7) - (1 if every >= 7 else 0)


def notify_today(now=None):
    """每天掃的時候，只有每週那天（trends_weekday）把結果傳 Telegram，其他天只存報告。"""
    now = now or dt.datetime.now()
    return now.weekday() == int(_cfg().get("trends_weekday", 0))


def is_short(video_id, opener=None):
    """公開的片是不是被 YouTube 當成 Shorts：/shorts/<id> 回 200 是；被轉去 /watch 就不是。None＝看不出來。"""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    op = opener or urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}", method="HEAD",
                                 headers={"User-Agent": "Mozilla/5.0"})
    try:
        r = op.open(req, timeout=10)
        return r.status == 200
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            return "/shorts/" in (e.headers.get("Location") or "")
        return None
    except OSError:
        return None
