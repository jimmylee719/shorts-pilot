"""英文故事長片（第四個頻道 english，2027-01-01 使用者選定 3D 動畫電影風）：品管。上傳、時段、通知和比較長片同一套（longform.upload）。

片子由 Claude App 的排程照 .claude/skills/english-story/SKILL.md 做，資料夾和比較長片一樣：
final_16x9.mp4、cover.jpg、工作檔/longform.json、review.json、subs.zh-Hant.srt、cover.json。
使用者 2027-01-02：教學要精準、程度要對得上 PTE 這類國際考試；一集不超過 5 分鐘；大人小孩都能看、有教育意義；主題要廣（觀光、餐飲、商業、娛樂…）。
longform.json 多這幾欄：format="story"、level（B1…）、theme（THEMES 其中一個）、focus {form, reveal}（這一集的文法線索、第幾秒揭曉）、
  cards [{head, start, end, focus, kind, gse}]（學習小卡；focus=true＝會洩漏線索；gse＝Pearson GSE Teacher Toolkit 查到的分數，和 PTE 同一把尺）；narration 同比較長片（heard＝成片聽寫）。
review.json 的 language＝{"errors": [還沒改的英文或教學錯誤], "sources": {小卡 head: 查證網址}}；scores 是下面 SCORES 六項；每一項都不能比以前最高分低（到 85 分以後維持 85 以上就好）。
"""
import os
import re

from .longform import _filters, _load, _probe, _save, best_scores, history, narration_problems, review_problems

SCORES = {"story": "故事抓人", "acting": "角色自然", "picture": "畫面", "learning": "學得到", "clarity": "聽得懂", "family": "大人小孩都適合、有教育意義"}
MIN_AVG = 75
CARD_SEC, CARD_PER_MIN = 4.6, 3          # 使用者 2027-01-01：小卡多停 15%；太密會看不完
SECONDS = (180, 300)                     # 使用者 2027-01-02：盡可能不超過 5 分鐘
THEMES = {"travel": "觀光旅行", "food": "餐飲", "business": "商業職場", "entertainment": "娛樂表演", "campus": "校園學習", "health": "健康醫療",
          "sport": "運動", "tech": "科技", "money": "金錢與安全", "nature": "自然環境", "art": "藝術歷史", "home": "家庭與社區"}
# PTE 和 GSE 同一把尺（官方對照：A2 30–42、B1 43–58、B2 59–75）。線索可以簡單，小朋友才跟得上；其他文法卡要拉到 B1 以上
GRAMMAR, B1, UPPER = ("grammar", "tense", "fix"), 43, 50
MIN_B1, MIN_UPPER = 4, 2
PROMISE = re.compile(r"guarantee|pass (?:the |your )?(?:pte|ielts|toefl)|official (?:pte|pearson)|for kids|for children", re.I)   # 不保證考過、不冒充官方；也不把片子標成兒童節目


def level_problems(cards, level):
    """教學程度：文法卡都要有查到的 GSE 分數，而且夠多張在 B1 以上。"""
    g = [c for c in cards if c.get("kind") in GRAMMAR]
    out = [f"「{c['head']}」沒有 GSE 分數" for c in g if not isinstance(c.get("gse"), (int, float))]
    v = [c["gse"] for c in g if isinstance(c.get("gse"), (int, float))]
    if sum(x >= B1 for x in v) < MIN_B1:
        out.append(f"GSE {B1} 以上的文法卡只有 {sum(x >= B1 for x in v)} 張，要 {MIN_B1} 張")
    if sum(x >= UPPER for x in v) < MIN_UPPER:
        out.append(f"GSE {UPPER} 以上的文法卡只有 {sum(x >= UPPER for x in v)} 張，要 {MIN_UPPER} 張")
    if level not in ("B1", "B1+", "B2"):
        out.append(f"程度寫 {level or '？'}，要 B1 以上")
    return out


def language_problems(cards, review):
    """教學內容查證：文法卡每張要有查證網址，挑出來的錯都改完了。"""
    lang = review.get("language") or {}
    if not isinstance(lang.get("errors"), list):
        return ["review.json 沒有 language（請一位子代理逐句挑英文和教學的錯）"]
    src = lang.get("sources") or {}
    return [f"還沒改：{e}" for e in lang["errors"]] + [f"「{c['head']}」沒有查證網址" for c in cards
                                                    if c.get("kind") in GRAMMAR and not str(src.get(c["head"]) or "").startswith("https://")]


def theme_problems(theme, past):
    """主題輪流：不能和前兩支一樣。"""
    if theme not in THEMES:
        return [f"theme 要是 {'、'.join(THEMES)} 其中一個"]
    return [f"和最近的「{x['title']}」同一種主題（{THEMES[theme]}）" for x in past[-2:] if x.get("theme") == theme]


def card_problems(cards, focus, seconds):
    out = []
    if len(cards) < 6:
        out.append(f"只有 {len(cards)} 張小卡，要 6 張以上")
    if seconds and len(cards) / (seconds / 60) > CARD_PER_MIN + 0.05:
        out.append(f"每分鐘 {len(cards) / (seconds / 60):.1f} 張，最多 {CARD_PER_MIN} 張")
    for a, b in zip(cards, cards[1:]):
        if b["start"] < a["end"] - 0.05:
            out.append(f"「{b['head']}」和前一張重疊")
    for c in cards:
        if c["end"] - c["start"] < CARD_SEC - 0.05:
            out.append(f"「{c['head']}」只停 {c['end'] - c['start']:.1f} 秒")
        if c.get("focus") and c["start"] < (focus or {}).get("reveal", 0) - 0.05:
            out.append(f"「{c['head']}」在揭曉前就洩漏線索")
    if not any(c.get("focus") for c in cards):
        out.append("沒有這一集文法重點的小卡")
    return out


def qc(ep):
    """回傳 [{check, ok, detail}] 並寫進 工作檔/qc.json。"""
    from .cover import gate
    from .qc import _srt_end
    work = os.path.join(ep, "工作檔")
    video, cover = os.path.join(ep, "final_16x9.mp4"), os.path.join(ep, "cover.jpg")
    meta, review = _load(os.path.join(work, "longform.json"), {}), _load(os.path.join(work, "review.json"), {})
    rows = []

    def add(check, ok, detail=""):
        rows.append({"check": check, "ok": bool(ok), "detail": str(detail)})
    p = _probe(video) if os.path.exists(video) else {}
    st = {s.get("codec_type"): s for s in p.get("streams") or []}
    sec, vs = float((p.get("format") or {}).get("duration") or 0), st.get("video") or {}
    w, h = vs.get("width") or 0, vs.get("height") or 0
    num, den = (int(x) for x in (vs.get("r_frame_rate") or "0/1").split("/"))
    add("畫面規格", w >= 1920 and w * 9 == h * 16 and num / (den or 1) >= 29.9, f"{w}×{h} {num / (den or 1):.0f} fps（要 16:9、1080p、30 fps 以上）")
    add("片長", SECONDS[0] <= sec <= SECONDS[1], f"{sec:.0f} 秒（要 {SECONDS[0]}–{SECONDS[1]}）")
    if p and st.get("audio"):
        ve, ae = _filters(video)
        add("沒有停格", "freeze_start" not in ve, " ".join(re.findall(r"freeze_start: ([\d.]+)", ve)[:5]))
        black = [float(x) for x in re.findall(r"black_start:([\d.]+)", ve) if 1 < float(x) < sec - 2]   # 片頭片尾淡入淡出不算
        add("沒有黑畫面", not black, black[:5])
        i, tp = re.findall(r"I:\s+(-?[\d.]+) LUFS", ae), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", ae)
        i, tp = float(i[-1]) if i else -99, float(tp[-1]) if tp else 9
        add("音量", -16 <= i <= -13 and tp <= -1, f"{i} LUFS、真峰值 {tp} dBTP")
        add("沒有斷音", "silence_start" not in ae, " ".join(re.findall(r"silence_start: ([\d.]+)", ae)[:5]))
    else:
        add("畫面與聲音", False, "影片不在，或沒有聲音軌")
    bad = narration_problems(meta.get("narration") or [], sec)
    add("台詞對得上", not bad, "；".join(bad[:3]))
    focus = meta.get("focus") or {}
    bad = card_problems(meta.get("cards") or [], focus, sec)
    add("學習小卡", not bad, "；".join(bad[:3]) or f"{len(meta.get('cards') or [])} 張")
    past = [x for x in history("story") if x.get("id") != meta.get("id")]
    for check, bad in (("教學程度（PTE／GSE）", level_problems(meta.get("cards") or [], meta.get("level"))),
                       ("教學內容查證過", language_problems(meta.get("cards") or [], review)), ("主題輪流", theme_problems(meta.get("theme"), past))):
        add(check, not bad, "；".join(bad[:3]))
    form = (focus.get("form") or "").strip().lower()
    used = [x["title"] for x in past if (x.get("focus") or {}).get("form", "").strip().lower() == form]
    add("文法重點沒重複", form and not used, form if form and not used else "沒寫 focus.form" if not form else f"和「{used[0]}」重複")
    t, d, lv = (meta.get("title") or "").strip(), meta.get("description") or "", meta.get("level") or ""
    add("標題", 0 < len(t) <= 100 and lv and lv in t, f"{len(t)} 字（要有程度 {lv or '？'}）")
    hit = PROMISE.search(t + "\n" + d)
    add("沒有保證考過或冒充官方", not hit, hit.group(0) if hit else "")
    add("說明", 0 < len(d) <= 5000 and re.search(r"\bAI\b", d) and "<" not in d + t and ">" not in d + t, f"{len(d)} 字（要寫明用 AI 製作）")
    c = (_probe(cover).get("streams") or [{}])[0] if os.path.exists(cover) else {}
    add("封面", (c.get("width"), c.get("height")) == (1280, 720) and os.path.getsize(cover) < 2_000_000 if c else False, f"{c.get('width')}×{c.get('height')}")
    bad = gate(work, review)
    add("封面在手機上看得清楚", not bad, "；".join(bad) or f"評審 {review.get('cover')}")
    srt = os.path.join(work, "subs.zh-Hant.srt")
    end = _srt_end(srt) if os.path.exists(srt) else None
    add("繁中字幕", end is not None and sec - 60 <= end <= sec + 0.1, f"最後一句到 {end}")       # 片尾原速重播不上字幕
    bad = review_problems(review, best_scores(past, SCORES), SCORES, (), MIN_AVG)
    add("評審（不能比以前低）", not bad, "；".join(bad) or ("使用者看過認可" if review.get("user_approved") is True else str(review.get("scores"))))
    os.makedirs(work, exist_ok=True)
    _save(os.path.join(work, "qc.json"), rows)
    return rows


# ---------- 直式短片（每集一支，長片隔天公開；上傳、排程和 3D 長片的預告同一套：teaser.upload_ready） ----------
def build_short(film_ep, log=print):
    """長片製作/<id>/short/：short.mp4（film.py 直式模式）、subs.en.srt、subs.zh-Hant.srt、spec.json → 社群經營/<今天>/<slug>/，再品管。回傳 [(資料夾, 品管)]。

    spec.json：{slug, hook, title, description, tags, comment, score, sheet: 檢查圖檔名}；description、comment 要寫完整版片名，{handle} 上傳時換成帳號。
    """
    import datetime as dt
    import shutil
    from .. import paths
    from . import teaser
    meta = _load(os.path.join(film_ep, "工作檔", "longform.json"), {})
    src = os.path.join(paths.SOCIAL_HOME, "長片製作", meta.get("id") or "?", "short")
    spec = _load(os.path.join(src, "spec.json"))
    if not spec or not re.fullmatch(r"[A-Za-z0-9-]+", spec.get("slug") or ""):
        raise RuntimeError(f"{src}/spec.json 沒有，或 slug 不是英文、數字、減號")
    ep = teaser._find(spec["slug"]) or os.path.join(paths.SOCIAL_HOME, dt.date.today().isoformat(), spec["slug"])
    work = os.path.join(ep, "工作檔")
    if os.path.exists(os.path.join(work, "youtube.json")):
        log(f"{spec['slug']}：已經上傳過，跳過")
        return []
    os.makedirs(work, exist_ok=True)
    if os.path.exists(os.path.join(work, "qc.json")):
        os.remove(os.path.join(work, "qc.json"))            # 重做到一半時，引擎不能拿舊的品管結果去上傳
    for a, b in (("short.mp4", os.path.join(ep, "final_9x16.mp4")), ("cover.jpg", os.path.join(ep, "cover.jpg")), ("subs.en.srt", os.path.join(work, "subs.srt")),
                 ("subs.zh-Hant.srt", os.path.join(work, "subs.zh-Hant.srt"))):
        shutil.copy2(os.path.join(src, a), b)
    _save(os.path.join(work, "teaser.json"), {**spec, "format": "story", "film": meta["id"], "film_title": meta["title"], "n": 1})
    _save(os.path.join(work, "publish.json"), {"youtube": {
        "title": spec["title"], "description": spec["description"], "tags": spec.get("tags") or [], "categoryId": "27",
        "privacyStatus": "private", "containsSyntheticMedia": True, "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False,
        "defaultLanguage": "en", "defaultAudioLanguage": "en"}, "sources": []})
    return [(ep, teaser.qc(ep))]
