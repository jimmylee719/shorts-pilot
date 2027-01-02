"""IG 每週分析：用自己帳號的 Reels 數據，決定貼文下一步怎麼寫（2027-01-01 使用者：每週優化也要加入 IG）。

- 數據：Buffer 每支 Reel 的觸及、觀看、分享、收藏、留言、平均看幾秒。公開滿 72 小時存一次（齡期一樣才能比）。
  Buffer 沒有「這支帶來幾個追蹤」和帳號追蹤人數，追蹤人數由每週檢討看個人頁後用 `instagram followers` 記。
- 怎麼下結論：和 YouTube 文案同一套（copylab.verdicts）：兩邊各至少 6 支、差 25% 以上、不像運氣；一個帳號一次只試一項，輪流「有／沒有」。
- 改的是發文當下的文案：compose() 依結論和這週的測試，加上或拿掉固定的幾行；影片內容和事實一個字都不改。
- 不叫人「標記朋友」「按讚分享」：這類句子可能被當成騙互動。
"""
import datetime as dt
import os
import re

from ..paths import DATA, SOCIAL_HOME
from . import copylab

HINTS = os.path.join(DATA, "ig-hints.json")
FOLLOWERS = os.path.join(DATA, "ig-followers.json")
AGE = dt.timedelta(hours=72)
# 代號：（中文、還沒有結論時平常要不要這樣寫）；順序＝先試哪個
FEATURES = {"follow": ("寫追蹤的理由", True), "about": ("寫一行說明這是什麼（可被搜尋的字）", True),
            "question": ("最後問一個問題", True), "fewtags": ("標籤只留 3 個", False)}


def _conf(code):
    from ..engine import channels
    return channels.channel(code).get("instagram") or {}


def _json(path, default):
    from ..engine import channels
    return channels._load(path, default)


def _lines(text):
    return [x for x in text.splitlines() if x.strip() and not x.lstrip().startswith("#")]


def features(code, text):
    c, body = _conf(code), _lines(text)
    own = {c.get("follow_line"), c.get("about_line")}
    words = [x for x in body if x not in own]
    return {"follow": bool(c.get("follow_line")) and c["follow_line"] in body, "about": bool(c.get("about_line")) and c["about_line"] in body,
            "question": len(words) > 1 and "?" in words[-1], "fewtags": text.count("#") <= 3}


def rows(code):
    """已經有 72 小時數據的 Reels。"""
    from ..engine import reels
    return [{"name": os.path.basename(ep), "features": features(code, r["text"]), **r["m72"]} for ep, r in reels.records(code)
            if r.get("m72") and r.get("kind") != "cards"]           # 小卡是另一種貼文，不和 Reels 混著比


def cards(code):
    """文法小卡的成績：[(標題, 72 小時數據)]，只列出來看，不和 Reels 比。"""
    from ..engine import reels
    return [(os.path.basename(ep), r["m72"]) for ep, r in reels.records(code) if r.get("m72") and r.get("kind") == "cards"]


def _counts(code):
    from ..engine import reels
    return copylab.tally([features(code, r["text"]) for _, r in reels.records(code) if r.get("kind") != "cards"], FEATURES)


def choose(code):
    """這支要用哪些寫法：有結論照結論，這週在試的輪到哪邊就哪邊，其他用平常的。"""
    h = (_json(HINTS, {}).get("channels") or {}).get(code) or {}
    out = {}
    for k, (_, usual) in FEATURES.items():
        v = ((h.get("features") or {}).get(k) or {}).get("verdict")
        out[k] = v == "yes" if v in ("yes", "no") else usual
    k = h.get("experiment") or next(iter(FEATURES))
    if ((h.get("features") or {}).get(k) or {}).get("verdict", "open") == "open":
        out[k] = copylab.wants(k, _counts(code))
    return out


def compose(code, caption, tags):
    """發文當下整理文案：第一行（hook）永遠不動。"""
    c, want = _conf(code), choose(code)
    body = [x for x in caption.strip().splitlines() if x.strip()]
    tail = re.fullmatch(r"(.*[.!?]\W*)\s+([A-Z][^.!?]*\?)", body[0]) if len(body) == 1 else None
    if tail:                                    # 整段寫成一行、最後一句是問題：拆成兩行，才不會再補一個同樣的問題
        body = [tail[1].strip(), tail[2]]
    asks = len(body) > 1 and "?" in body[-1]
    if want["question"] and not asks and c.get("question_line"):
        body.append(c["question_line"])
    elif not want["question"] and asks:
        body.pop()
    if want["about"] and c.get("about_line"):
        body.insert(1, c["about_line"])
    if want["follow"] and c.get("follow_line"):
        body.append(c["follow_line"])
    return "\n".join(body), list(tags)[:3] if want["fewtags"] else list(tags)


def rate(r, k):
    return r.get(k, 0) / r["reach"] * 1000 if r.get("reach") else 0


def analyse(code, old=None, taken=()):
    import statistics
    got = rows(code)
    med = statistics.median([r["reach"] for r in got]) if got else 0
    res = copylab.verdicts([(r["features"], r["reach"] / med) for r in got] if med else [], FEATURES, copylab.RATIO)
    mid = lambda f: round(statistics.median([f(r) for r in got]), 1) if got else None
    return {"n": len(got), "median_reach": med, "features": res,
            "experiment": copylab.pick_experiment(res, (old or {}).get("experiment"), _counts(code), taken),
            "shares_per_1000": mid(lambda r: rate(r, "shares")), "saves_per_1000": mid(lambda r: rate(r, "saves")),
            "watch_s": mid(lambda r: r.get("averageTimeWatched", 0)),
            "top": [{k: r.get(k, 0) for k in ("name", "reach", "views", "shares", "saves", "comments", "averageTimeWatched")}
                    for r in sorted(got, key=lambda r: -r["reach"])[:5]]}


def note_followers(code, n, day=None):
    from ..engine import channels
    d = _json(FOLLOWERS, {})
    d.setdefault(code, {})[(day or dt.date.today()).isoformat()] = int(n)
    channels._save(FOLLOWERS, d)


def followers_text(code):
    h = sorted((_json(FOLLOWERS, {}).get(code) or {}).items())
    if not h:
        return "追蹤人數還沒記"
    return f"追蹤 {h[-1][1]} 人" + (f"（{h[-2][0][5:]} 起 {h[-1][1] - h[-2][1]:+d}）" if len(h) > 1 else "")


def run(log=print):
    from ..engine import channels
    from ..publish import instagram as ig
    d = _json(HINTS, {})
    old, new = d.get("channels") or {}, {}
    for code in ig.accounts():
        new[code] = analyse(code, old.get(code), {c.get("experiment") for c in new.values()})
    d = {"updated": dt.datetime.now().isoformat(timespec="seconds"), "channels": new}
    channels._save(HINTS, d)
    path = os.path.join(SOCIAL_HOME, "週檢討", f"{dt.date.today()}-IG.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(report(d))
    log(f"IG 分析 → {path}")
    return d


def report(d):
    from ..engine import channels
    zh = {"yes": "✅ 有數據：要這樣寫", "no": "✅ 有數據：不要這樣寫", "same": "沒有差別", "open": "還沒有結論"}
    L = [f"# 每週 IG 分析 {dt.date.today()}", "", "比的是每支 Reel 公開滿 72 小時的觸及人數；兩邊各至少 6 支、差 25% 以上而且不像運氣，才算有數據。"]
    for code, c in d["channels"].items():
        L += ["", f"## {channels.channel(code).get('name', code)}", "", f"- {followers_text(code)}",
              f"- 有數據的 Reels {c['n']} 支" + (f"，觸及中位數 {c['median_reach']:.0f}；每 1,000 人觸及：分享 {c['shares_per_1000']}、"
                                             f"收藏 {c['saves_per_1000']}；平均看 {c['watch_s']} 秒" if c["n"] else ""),
              f"- 這週試：{FEATURES[c['experiment']][0] if c['experiment'] else '都有結論了，照結論寫'}",
              "", "| 寫法 | 有 | 沒有 | 倍數比 | 結論 |", "|---|---|---|---|---|"]
        L += [f"| {FEATURES[k][0]} | {f['with']} 支 | {f['without']} 支 | {f.get('ratio', '—')} | {zh[f['verdict']]} |" for k, f in c["features"].items()]
        L += [""] + [f"- 觸及 {t['reach']:.0f}｜分享 {t['shares']:.0f}｜收藏 {t['saves']:.0f}｜留言 {t['comments']:.0f}｜平均看 {t['averageTimeWatched']} 秒：{t['name']}"
                     for t in c["top"]]
        L += [f"- 小卡｜觸及 {m.get('reach', 0):.0f}｜收藏 {m.get('saves', 0):.0f}｜分享 {m.get('shares', 0):.0f}：{n}" for n, m in cards(code)[-5:]]
    return "\n".join(L) + "\n"


def telegram(d):
    from ..engine import channels
    L = ["📸 IG 每週分析好了"]
    for code, c in d["channels"].items():
        L.append(f"• {channels.channel(code).get('name', code)}：{followers_text(code)}；"
                 + (f"{c['n']} 支有數據，觸及中位數 {c['median_reach']:.0f}，最多人看到「{c['top'][0]['name']}」{c['top'][0]['reach']:.0f} 人"
                    if c["n"] else "還沒有滿 72 小時的 Reels")
                 + (f"；這週試「{FEATURES[c['experiment']][0]}」" if c["experiment"] else ""))
    return "\n".join(L)
