"""英文故事長片（第四個頻道 english，2027-01-01 使用者選定 3D 動畫電影風）：品管。上傳、時段、通知和比較長片同一套（longform.upload）。

片子由 Claude App 的排程照 .claude/skills/english-story/SKILL.md 做，資料夾和比較長片一樣：
final_16x9.mp4、cover.jpg、工作檔/longform.json、review.json、subs.zh-Hant.srt、cover.json。
longform.json 多這幾欄：format="story"、level（A2…）、focus {form, reveal}（這一集的文法線索、第幾秒揭曉）、
  cards [{head, start, end, focus}]（學習小卡；focus=true＝會洩漏線索）；narration 同比較長片（heard＝成片聽寫）。
review.json 的 scores 是下面 SCORES 五項；每一項都不能比以前最高分低（到 85 分以後維持 85 以上就好）。
"""
import os
import re

from .longform import _filters, _load, _probe, _save, best_scores, history, narration_problems, review_problems

SCORES = {"story": "故事抓人", "acting": "角色自然", "picture": "畫面", "learning": "學得到", "clarity": "聽得懂"}
MIN_AVG = 75
CARD_SEC, CARD_PER_MIN = 4.6, 3          # 使用者 2027-01-01：小卡多停 15%；太密會看不完
SECONDS = (240, 1200)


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
    form = (focus.get("form") or "").strip().lower()
    used = [x["title"] for x in past if (x.get("focus") or {}).get("form", "").strip().lower() == form]
    add("文法重點沒重複", form and not used, form if form and not used else "沒寫 focus.form" if not form else f"和「{used[0]}」重複")
    t, d, lv = (meta.get("title") or "").strip(), meta.get("description") or "", meta.get("level") or ""
    add("標題", 0 < len(t) <= 100 and lv and lv in t, f"{len(t)} 字（要有程度 {lv or '？'}）")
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
