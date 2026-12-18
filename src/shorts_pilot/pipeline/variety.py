"""避免「每支都長一樣」：頻道設定檔（config/niche.yaml）、格式與畫風輪替、跟最近作品比相似度、開頭與標題檢查。

YouTube 的「不真實內容」政策（2026-07-16 起分三類）處罰的是整個頻道，最大的風險是大量雷同。
所以：建腳本時輪替格式與畫風；品管時跟最近已上傳的片比，太像就擋下。
"""
import difflib
import glob
import json
import os
import re
from collections import Counter

import yaml

from ..paths import SOCIAL_HOME

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
PROFILE = os.path.join(ROOT, "config", "niche.yaml")
STOP_EN = set("""a an the and or but so of to in on at for with from by is are was were be been it its this that these
those you your yours they them their we our i me my he she his her not no do does did just as if then than
when what why how who which can will would could should into out up about over there here have has had""".split())


def profile():
    with open(PROFILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


# ---------- 歷史 ----------

def history(exclude=None, uploaded_only=True, limit=None):
    """最近的作品（新到舊）：[{ep, script, uploaded}]。uploaded_only：只算傳過 YouTube 的（有 youtube*.json）。"""
    out = []
    for sp in glob.glob(os.path.join(SOCIAL_HOME, "*", "*", "工作檔", "script.json")):
        ep = os.path.dirname(os.path.dirname(sp))
        if exclude and os.path.realpath(ep) == os.path.realpath(exclude):
            continue
        up = glob.glob(os.path.join(ep, "工作檔", "youtube*.json"))
        if uploaded_only and not up:
            continue
        try:
            with open(sp, encoding="utf-8") as f:
                script = json.load(f)
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"ep": ep, "script": script, "uploaded": bool(up), "mtime": os.path.getmtime(sp)})
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out[:limit] if limit else out


# ---------- 輪替 ----------

def _least_used(options, used):
    """挑最近最少用、而且最久沒用的那個（used：新到舊的 id 清單）。"""
    count = Counter(used)

    def key(o):
        last = used.index(o["id"]) if o["id"] in used else len(used) + 1  # 越久沒用越大
        return (count[o["id"]], -last)
    return min(options, key=key)


def pick_rotation(exclude=None):
    prof = profile()
    past = [h["script"].get("rotation", {}) for h in history(exclude, uploaded_only=False,
                                                              limit=prof.get("history_window", 30))]
    styles = [s for s in prof["styles"] if s.get("enabled")]
    fmt = _least_used(prof["formats"], [r.get("format") for r in past])
    sty = _least_used(styles, [r.get("style") for r in past])
    return {"format": fmt["id"], "format_prompt": fmt["prompt"], "style": sty["id"], "style_prompt": sty["prompt"],
            "style_realistic": bool(sty.get("realistic"))}


def rotation_prompt(rot):
    pillars = ", ".join(p["id"] for p in profile()["pillars"])
    return (f"\n\nFORMAT FOR THIS VIDEO ({rot['format']}): {rot['format_prompt']}\n"
            f"Set the optional field \"pillar\" to one of: {pillars}.\n"
            "Do not reuse the opening line structure of a typical 'Did you know' video.")


def style_prompt(script, default):
    """畫風：腳本記了 rotation 就用那個畫風（重跑結果一致）；舊腳本沒有就用原本的預設。"""
    return (script.get("rotation") or {}).get("style_prompt") or default


# ---------- 相似度 ----------

def _tokens(text, lang):
    if lang == "en":
        return {w for w in re.findall(r"[a-z']+", text.lower()) if w not in STOP_EN and len(w) > 2}
    t = re.sub(r"[^\w]", "", text)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _body(script):
    return " ".join([script.get("hook", ""), *[b["narration"] for b in script["beats"]]])


def _title(script):
    t = script["youtube"]["title"]
    return re.sub(r"#\S+|[^\w\s]", "", t).strip().lower()


def similarity(script, exclude=None):
    """跟最近已上傳的片比：回傳最像的那支 {ep, text, title}。只跟同語言的比。"""
    prof = profile()
    lang = script.get("lang", "zh")
    mine = _tokens(_body(script), lang)
    best = {"ep": None, "text": 0.0, "title": 0.0}
    for h in history(exclude, limit=prof.get("history_window", 30)):
        s = h["script"]
        if s.get("lang", "zh") != lang:
            continue
        other = _tokens(_body(s), lang)
        text = len(mine & other) / max(1, len(mine | other))
        title = difflib.SequenceMatcher(None, _title(script), _title(s)).ratio()
        if max(text, title) > max(best["text"], best["title"]):
            best = {"ep": os.path.relpath(h["ep"], SOCIAL_HOME), "text": round(text, 2), "title": round(title, 2)}
    return best


def similarity_check(script, ep):
    lim = profile()["similarity"]
    b = similarity(script, exclude=ep)
    if not b["ep"]:
        return True, "沒有可比的已上傳作品"
    ok = b["text"] < lim["text_block"] and b["title"] < lim["title_block"]
    msg = f"最像的是 {b['ep']}：內容 {b['text']:.2f}、標題 {b['title']:.2f}"
    if ok and b["text"] >= lim["text_warn"]:
        msg += "（偏像，建議換格式或角度）"
    return ok, msg + ("" if ok else f"（擋下門檻：內容 {lim['text_block']}、標題 {lim['title_block']}）")


# ---------- 開頭與標題檢查（只提醒，不擋） ----------

def lint(script):
    lang = script.get("lang", "zh")
    prof = profile()
    hook = script["hook"].strip()
    title = script["youtube"]["title"].strip()
    warn = []
    first = re.split(r"(?<=[.?!。？！])\s*", hook)[0]
    if lang == "en":
        n = len(first.split())
        if n > 12:
            warn.append(f"開頭第一句 {n} 個字，前 3 秒講不完（建議 ≤12）")
        if not re.search(r"\byou(r|'re)?\b", hook.lower()):
            warn.append("開頭沒有對觀眾說話（沒有 you／your）")
    else:
        if len(first) > 18:
            warn.append(f"開頭第一句 {len(first)} 字（建議 ≤18）")
        if "你" not in hook:
            warn.append("開頭沒有對觀眾說話（沒有「你」）")
    low = hook.lower()
    hit = [o for o in prof.get("hook_banned_openers", []) if low.startswith(o)]
    if hit:
        warn.append(f"開頭用了老套句「{hit[0]}」")
    bare = re.sub(r"#\S+", "", title).strip()
    lim = 50 if lang == "en" else 30
    if len(bare) > lim:
        warn.append(f"標題（不含 hashtag）{len(bare)} 字，手機上會被截斷（建議 ≤{lim}）")
    tags = re.findall(r"#\S+", title)
    if len(tags) > 3:
        warn.append(f"標題放了 {len(tags)} 個 hashtag（建議 ≤3）")
    if _title(script) and _title(script) in re.sub(r"[^\w\s]", "", hook).lower():
        warn.append("標題跟開頭一字不差，浪費一次吸引注意的機會")
    # 以下三條整理自 yt-script／yt-shorts 技能（寫在 prompts/script*.md 的留住觀眾規則）
    if re.search(r"\b(because|so that|which means)\b", first.lower()) or re.search(r"因為|所以", first):
        warn.append("開頭第一句自己先給了答案（因為／所以），好奇心缺口被關掉")
    last = script["beats"][-1]["narration"].strip() if script.get("beats") else ""
    if len(re.findall(r"[?？]", last)) > 1:
        warn.append("結尾問了不只一個問題（只留一個請求）")
    if re.search(r"(\.\.\.|…)\s*$", last):
        warn.append("結尾用刪節號收尾，像沒講完（要停在一句完整的話）")
    warn += _package_lint(script, lang, bare)
    return warn


def _stem(w):
    return w[:-1] if w.endswith("s") and len(w) > 3 else w


def _cover(query, text, lang):
    """搜尋字有幾成出現在標題＋說明前兩行（英文看內容字，中文看兩字詞）。"""
    if lang == "en":
        q = {_stem(w) for w in _tokens(query, "en")}
        t = {_stem(w) for w in _tokens(text, "en")}
    else:
        q, t = _tokens(query, "zh"), _tokens(text, "zh")
    return len(q & t) / len(q) if q else 1.0


def _package_lint(script, lang, bare_title):
    """整理自 yt-package、yt-seo 技能：搜尋字覆蓋、手機截斷前看得到主角、全大寫字數。"""
    warn = []
    yt = script["youtube"]
    head = "\n".join(yt["description"].strip().splitlines()[:2])
    for q in yt.get("search_queries", []):
        c = _cover(q, bare_title + " " + head, lang)
        if c < 0.5:
            warn.append(f"搜尋「{q}」的關鍵字只有 {c:.0%} 出現在標題和說明前兩行")
    cut = 40 if lang == "en" else 15
    norm = (lambda ws: {_stem(w) for w in ws}) if lang == "en" else (lambda ws: ws)
    topic_words = norm(_tokens(script.get("topic", ""), lang))
    if topic_words and not (topic_words & norm(_tokens(bare_title[:cut], lang))):
        warn.append(f"標題前 {cut} 個字看不到主題的關鍵字（手機首頁會截在那裡）")
    if lang == "en":
        caps = [w for w in re.findall(r"\b[A-Z]{2,}\b", bare_title) if w not in {"AI", "TV", "OK", "USA", "UK"}]
        if len(caps) > 2:
            warn.append(f"標題有 {len(caps)} 個全大寫的字，看起來像垃圾訊息（最多 2 個）")
    return warn
