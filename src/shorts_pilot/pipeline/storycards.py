"""英文故事的文法小卡（IG 多圖貼文，2027-01-02 使用者：「做小卡」）：每集一組，不生成新素材，用這集的畫面和查證過的小卡排版。

長片製作/<id>/cards/spec.json：
  {slug, hook, sub, cover: {shot, x}, items: [{head, shot, x, note?, ex?, mean?, real}], end: {line, sub, pair: [{shot, x}, {shot, x}]}, caption, hashtags, score, language: {errors: []}}
  hook、end.line 用 *星號* 標要變色的字；x＝裁切中心（0 左–1 右，預設 .5）；shot＝shots/ 裡的圖名（_00002_ 優先）。
- 小卡的標題、故事例句從這集的 story.py 照抄（上片前查證過的那一份）。real＝生活中的例句（一定要有），note、ex、mean（總整理那張的短意思）＝離開影片看不懂時才改寫；
  這些是新寫的英文，要請一位子代理當英文老師挑錯，改完 language.errors 才能是空的。
- 不洩漏答案：focus 那張不能用；揭曉以後才第一次出現的畫面也不能用（直式短片用過的例外，它本來就不說答案）。
- 成品：社群經營/<今天>/<slug>/card_1.jpg…（1080×1350）＋工作檔；品管全過後由 engine/reels.py 照 channels.yaml 的 instagram.cards 排。
"""
import datetime as dt
import glob
import os
import re
import runpy

from .. import paths
from .longform import _load, _save
from .story import B1, PROMISE

W, H, PIC, PIC_MIN = 1080, 1350, 790, 680
NAVY, AMBER, PAPER, SOFT = (13, 19, 38), (255, 196, 92), (250, 247, 240), (178, 188, 210)
PAD, ITEMS, MIN_SCORE = 76, (4, 7), 75
KIND = {"grammar": "Grammar", "tense": "Tense", "fix": "Common mistake", "phrase": "Useful phrase", "word": "Word", "sound": "Pronunciation"}


def plain(s):
    return s.replace("*", "")


def deck(folder):
    """這集的小卡 {標題: {...}}、每張圖第一次出現在第幾句、第幾句揭曉。"""
    s = runpy.run_path(os.path.join(folder, "story.py"))
    cards, first, reveal = {}, {}, None
    for i, row in enumerate(s["L"]):
        over = (s["SCREENS"].get(row[0]) or {}).get("over", row[0])
        first.setdefault(over, i)
        c = row[5] if len(row) > 5 else None
        if isinstance(c, dict) and c.get("head"):
            cards[plain(c["head"])] = c
            if c.get("focus"):
                reveal = i
    short = os.path.join(folder, "short", "story.py")
    if os.path.exists(short):                 # 直式短片不說答案，它用過的畫面都能用
        t = runpy.run_path(short)
        for row in t["L"]:
            q = (t.get("SCREENS") or {}).get(row[0]) or {}
            first.update({n: -1 for n in (q.get("stack") or (q.get("over", row[0]),))})
    return cards, first, reveal


def problems(spec, cards, first, reveal):
    """選卡與文案的問題（空的＝可以做）。"""
    out, items = [], spec.get("items") or []
    if not ITEMS[0] <= len(items) <= ITEMS[1]:
        out.append(f"選了 {len(items)} 張，要 {ITEMS[0]}–{ITEMS[1]} 張")
    if len({i.get("head") for i in items}) < len(items):
        out.append("同一張小卡用了兩次")
    for i in items:
        c = cards.get(i.get("head"))
        if not c:
            out.append(f"「{i.get('head')}」不在這集的小卡裡")
        elif not (i.get("real") or "").strip():
            out.append(f"「{i['head']}」沒有生活例句")
        elif c.get("focus"):
            out.append(f"「{i['head']}」是破案線索，會洩漏答案")
    for p in [spec.get("cover") or {}, *items, *((spec.get("end") or {}).get("pair") or [{}])]:
        s = p.get("shot")
        if s not in first:
            out.append(f"畫面「{s}」不在這集裡")
        elif reveal is not None and first[s] >= reveal:
            out.append(f"畫面「{s}」揭曉以後才出現，會洩漏答案")
    cap = spec.get("caption") or ""
    words = " ".join([cap, spec.get("hook") or "", spec.get("sub") or "", (spec.get("end") or {}).get("line") or ""])
    clue = next((h for h, c in cards.items() if c.get("focus")), None)
    if clue and clue.lower() in plain(words).lower():
        out.append("文案寫出了破案線索")
    if not cap.strip() or "@" in cap or "#" in cap:
        out.append("IG 文案是空的，或有 @帳號、#標籤（標籤寫在 hashtags）")
    if not 1 <= len(spec.get("hashtags") or []) <= 5:
        out.append("標籤要 1–5 個")
    if PROMISE.search(words):
        out.append("文案像在保證考過或冒充官方")
    errs = (spec.get("language") or {}).get("errors")
    if errs != []:
        out.append("評審：英文還沒請人挑錯" if not isinstance(errs, list) else f"評審：英文還沒改：{'；'.join(map(str, errs))[:200]}")
    if not (spec.get("score") or 0) >= MIN_SCORE:
        out.append(f"評審 {spec.get('score')}，要 {MIN_SCORE} 以上")
    return out


# ---------- 排版 ----------
def _font(size, style="Bold"):
    from PIL import ImageFont
    for i in range(12):
        f = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", size, index=i)
        if f.getname()[1] == style:
            return f
    raise RuntimeError(f"找不到字型 Avenir Next {style}")


def _tokens(text, base, hi):
    """'a *b* c' → [(字, 顏色)]；星號裡的變色。"""
    out, on = [], False
    for part in re.split(r"(\*)", text):
        if part == "*":
            on = not on
        else:
            out += [(w, hi if on else base) for w in re.findall(r"\S+|\s+", part)]
    return out


def _wrap(tokens, font, width):
    lines, cur, x = [], [], 0
    words, buf = [], []
    for t, c in tokens:                    # 黏在一起的（例如星號後面的標點）當同一個字，不拆行
        if t.isspace():
            if buf:
                words.append(buf)
                buf = []
        else:
            buf.append((t, c))
    words += [buf] if buf else []
    sp = font.getlength(" ")
    for w in words:
        n = sum(font.getlength(t) for t, _ in w)
        if cur and x + sp + n > width:
            lines.append(cur)
            cur, x = [], 0
        x += (sp if cur else 0) + n
        cur.append(w)
    return lines + ([cur] if cur else [])


def _text(d, text, x, y, size, style="Bold", base=PAPER, hi=AMBER, width=W - 2 * PAD, lines=2, least=None, lead=1.18):
    """畫一段字，太長先縮到 least，還是放不下就報錯（不讓字出界）。回傳下一行的 y。"""
    least = least or int(size * .7)
    for s in range(size, least - 1, -2):
        f = _font(s, style)
        ls = _wrap(_tokens(text, base, hi), f, width)
        if len(ls) <= lines and all(sum(f.getlength(t) for t, _ in w) <= width for l in ls for w in l):
            break
    else:
        raise RuntimeError(f"放不下：{text}")
    for l in ls:
        cx = x
        for w in l:
            for t, c in w:
                d.text((cx, y), t, font=f, fill=c)
                cx += f.getlength(t)
            cx += f.getlength(" ")
        y += s * lead
    return y


def _shot(folder, name):
    got = sorted(glob.glob(os.path.join(folder, "shots", f"{name}_0000?_.png")))
    if not got:
        raise RuntimeError(f"找不到畫面 {name}")
    return got[-1]


def _crop(folder, p, w, h):
    from PIL import Image
    im = Image.open(_shot(folder, p["shot"])).convert("RGB")
    k = max(w / im.width, h / im.height) * float(p.get("zoom", 1))
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    left = int(min(max(im.width * float(p.get("x", .5)) - w / 2, 0), im.width - w))
    top = int(min(max((im.height - h) * float(p.get("y", .5)), 0), im.height - h))
    return im.crop((left, top, left + w, top + h))


def _photo(folder, shots, h, fade):
    """一張畫面（或兩張並排）裁成 1080×h，下緣淡進深藍。"""
    from PIL import Image
    page, pic, mask = Image.new("RGB", (W, H), NAVY), Image.new("RGB", (W, h), NAVY), Image.new("L", (1, h), 255)
    gap = 8 * (len(shots) - 1)
    w = (W - gap) // len(shots)
    for n, p in enumerate(shots):
        pic.paste(_crop(folder, p, w, h), (n * (w + gap), 0))
    for y in range(h - fade, h):
        t = (h - y) / fade
        mask.putpixel((0, y), int(255 * t * t * (3 - 2 * t)))
    page.paste(pic, (0, 0), mask.resize((W, h)))
    return page


def level(gse):
    """和 PTE 同一把尺（GSE）：A2 30–42、B1 43–58、B2 59 以上。沒有分數的字詞不標。"""
    return "" if not gse else "A2" if gse < B1 else "B1" if gse < 59 else "B2"


def _page(folder, shots, body, h=PIC, fade=190, bottom=76):
    """先量字有多高，圖片跟著變高或變矮，底下不留一大塊空白。"""
    from PIL import Image, ImageDraw
    end = body(ImageDraw.Draw(Image.new("RGB", (W, H * 2))), h)
    h += int(H - bottom - end)
    if h < PIC_MIN:
        raise RuntimeError("字太多，圖片會太小：刪短解釋或例句")
    page = _photo(folder, shots, h, fade)
    body(ImageDraw.Draw(page), h)
    return page


def render(folder, spec, cards):
    """回傳 [(圖, 替代文字)]。"""
    from PIL import Image, ImageDraw
    items = []
    for i in spec["items"]:
        c = cards[i["head"]]
        items.append({"shot": i, "kind": KIND.get(c["k"], ""), "level": level(c.get("gse")), "head": c["head"], "note": i.get("note") or plain(c["note"]),
                      "mean": i.get("mean") or plain(c["note"]), "ex": [x for x in (i.get("ex", c.get("ex")), i["real"]) if x]})

    def big(line, sub, size):
        def body(d, h):
            y = _text(d, line, PAD, h - 40, size, lines=3, least=int(size * .7), lead=1.06)
            return _text(d, sub, PAD, y + 20, 44, "Medium", SOFT, lines=2)
        return body
    out = [(_page(folder, [spec["cover"]], big(spec["hook"], spec["sub"], 116), fade=330), f"{plain(spec['hook'])}. {spec['sub']}")]
    for it in items:
        def body(d, h, it=it):
            _text(d, it["kind"] + (f", level {it['level']}" if it["level"] else ""), PAD, h + 6, 36, "Demi Bold", AMBER, lines=1)
            y = _text(d, it["head"], PAD, h + 60, 104, lines=2, least=72, lead=1.08)
            y = _text(d, it["note"], PAD, y + 14, 44, "Medium", lines=2, least=38)
            top, y = y + 30, y + 26
            for x in it["ex"]:
                y = _text(d, x, PAD + 34, y, 46, "Demi Bold", lines=2, width=W - 2 * PAD - 34, least=40) + 10
            d.rounded_rectangle([PAD, top, PAD + 8, y - 10], 4, fill=AMBER)
            return y
        out.append((_page(folder, [it["shot"]], body), " ".join(plain(x) for x in [it["head"], it["note"], *it["ex"]])))
    page = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(page)
    y = _text(d, "Save this for later", PAD, 76, 76, lines=1) + 34
    step = (H - y - 50) / len(items)
    for it in items:
        t = _text(d, it["head"], PAD, y, 58, lines=1, least=40)
        t = _text(d, it["mean"], PAD, t, 38, "Medium", lines=1, least=32)
        _text(d, it["ex"][-1], PAD, t + 2, 38, "Medium", SOFT, lines=1, least=30)
        y += step
    out.append((page, "Summary: " + "; ".join(f"{plain(it['head'])}: {plain(it['mean'])}" for it in items)))
    end = spec["end"]
    out.append((_page(folder, end["pair"], big(end["line"], end["sub"], 96)), f"{plain(end['line'])} {end['sub']}"))
    return out


def _find(slug):
    got = glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", slug, "工作檔", "cards.json"))
    return os.path.dirname(os.path.dirname(got[0])) if got else None


def build(film_ep, channel="english", log=print):
    """長片成品夾 → 小卡成品夾。回傳 (資料夾, 品管)；已經排過 IG 的不重做。"""
    meta = _load(os.path.join(film_ep, "工作檔", "longform.json"), {})
    folder = os.path.join(paths.SOCIAL_HOME, "長片製作", meta.get("id") or "?")
    spec = _load(os.path.join(folder, "cards", "spec.json"))
    if not spec or not re.fullmatch(r"[A-Za-z0-9-]+", spec.get("slug") or ""):
        raise RuntimeError(f"{folder}/cards/spec.json 沒有，或 slug 不是英文、數字、減號")
    ep = _find(spec["slug"]) or os.path.join(paths.SOCIAL_HOME, dt.date.today().isoformat(), spec["slug"])
    work = os.path.join(ep, "工作檔")
    if os.path.exists(os.path.join(work, "instagram.json")):
        log(f"{spec['slug']}：已經排過 IG，跳過")
        return ep, _load(os.path.join(work, "qc.json"), [])
    os.makedirs(work, exist_ok=True)
    for p in [os.path.join(work, "qc.json"), *glob.glob(os.path.join(ep, "card_*.jpg"))]:    # 重做到一半不能拿舊的去發
        if os.path.exists(p):
            os.remove(p)
    cards, first, reveal = deck(folder)
    bad, alts = problems(spec, cards, first, reveal), []
    hard = [b for b in bad if not b.startswith("評審")]          # 沒有評審分數也先出圖，才有東西可以評
    if not hard:
        for n, (im, alt) in enumerate(render(folder, spec, cards), 1):
            im.save(os.path.join(ep, f"card_{n}.jpg"), quality=93, subsampling=0)
            alts.append(alt)
    _save(os.path.join(work, "cards.json"), {"channel": channel, "film": meta.get("id"), "film_title": meta.get("title"), "alt": alts, **spec})
    _save(os.path.join(work, "publish.json"), {"instagram": {"caption": spec.get("caption") or "", "hashtags": spec.get("hashtags") or []}})
    rows = [{"check": "選卡、畫面、文案", "ok": not hard, "detail": "；".join(hard)},
            {"check": "評審", "ok": len(hard) == len(bad), "detail": str(spec.get("score"))},
            {"check": "圖片", "ok": len(alts) == len(spec.get("items") or []) + 3, "detail": f"{len(alts)} 張 {W}×{H}"}]
    _save(os.path.join(work, "qc.json"), rows)
    return ep, rows
