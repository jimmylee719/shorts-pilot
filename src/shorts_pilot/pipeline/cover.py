"""長片封面：用同一個工具排字，保證手機上看得清楚，檢查結果寫進 工作檔/cover.json 給品管看（2026-12-24 使用者：封面也要優化）。

shorts-pilot longform cover <資料夾>：讀 工作檔/cover-spec.json 的候選（建議 3 個不同的想法），各做一張到 工作檔/封面/，
再拼一張手機大小的比較圖 phone.jpg（168×94，深色和淺色底）給評審挑；--pick N 把第 N 個定為 cover.jpg。

cover-spec.json：{"candidates": [{"idea": "一句話", "panels": ["左圖.png", "右圖.png"], "focus": [[0.5,0.5],[0.5,0.5]], "zoom": [1,1.2], "pop": [1.3,1.3],
                  "texts": [{"text": "95 YEARS", "at": "tl", "color": "#FFD23C"}, …]}]}
panels 1 或 2 張（路徑相對於 工作檔；2 張會斜切對比）；at：tl、tr、bl、br（br 會自動避開右下角的片長標記）。
每段字可加 "size"（上限級數，預設 170）和 "shift": [右移, 下移]（像素），避開主角的腿或臉；太小、太靠邊、壓到片長一樣會被擋。
"""
import json
import os

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageStat

W, H = 1280, 720
BADGE = (1080, 625, W, H)          # YouTube 在右下角疊片長，字不能放這裡
EDGE = 36
FONT = "/System/Library/Fonts/Supplemental/Impact.ttf"
MIN_CAP = 96                       # 字高至少佔畫面 13%，縮到 168 寬時還有約 13 像素
MAX_WORDS, MAX_TEXTS = 3, 2


def _fit(img, focus, zoom=1):
    s = max(W / img.width, H / img.height) * max(1, zoom)
    img = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x, y = round((img.width - W) * focus[0]), round((img.height - H) * focus[1])
    return img.crop((x, y, x + W, y + H))


def _pop(img, k):
    """提亮、加飽和、加對比：影片畫面直接拿來當封面會偏暗（2026-12-24 評審扣分）。k=1 不動。"""
    for e, a in ((ImageEnhance.Brightness, .9), (ImageEnhance.Color, .8), (ImageEnhance.Contrast, .25)):
        img = e(img).enhance(1 + (k - 1) * a)
    return img


def _layout(text, at, split, top=170, shift=(0, 0)):
    """字放大到這一半放得下（最多 top 級），回傳 (字型, 左上角, 實際範圍)。"""
    room = round(W * (.41 if split else .6)) - (0 if split else EDGE * 2)      # 對切時不壓到中間的斜線
    for size in range(top, 40, -4):
        f = ImageFont.truetype(FONT, size)
        b = f.getbbox(text, stroke_width=9)
        if b[2] - b[0] <= room:
            break
    w, h = b[2] - b[0], b[3] - b[1]
    x = EDGE if at[1] == "l" else W - EDGE - w
    y = EDGE if at[0] == "t" else H - EDGE - h
    if at == "br":
        y = BADGE[1] - 14 - h
    x, y = x + shift[0], y + shift[1]
    return f, (x - b[0], y - b[1]), (x, y, x + w, y + h)


def compose(spec, base="."):
    """回傳 (圖, 每段字的範圍)。"""
    p = [Image.open(os.path.join(base, os.path.expanduser(x))).convert("RGB") for x in spec["panels"]]
    fo = spec.get("focus") or [[.5, .5]] * len(p)
    zo = spec.get("zoom") or [1] * len(p)
    po = spec.get("pop") or [1.3] * len(p)
    im = _pop(_fit(p[0], fo[0], zo[0]), po[0])
    split = len(p) == 2
    if split:
        a, b = round(W * .625), round(W * .515)        # 斜切線：上面偏右、下面偏左
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).polygon([(a, 0), (W, 0), (W, H), (b, H)], fill=255)
        im.paste(_pop(_fit(p[1], fo[1], zo[1]), po[1]), (0, 0), m)
        ImageDraw.Draw(im).line([(a, -5), (b, H + 5)], fill="white", width=10)
    boxes = []
    for t in spec.get("texts") or []:
        f, xy, box = _layout(t["text"].upper(), t.get("at", "tl"), split, t.get("size", 170), t.get("shift", (0, 0)))
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).text((xy[0] + 5, xy[1] + 7), t["text"].upper(), font=f, fill=210, stroke_width=11, stroke_fill=210)
        im.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(7)))
        ImageDraw.Draw(im).text(xy, t["text"].upper(), font=f, fill=t.get("color", "#FFFFFF"), stroke_width=9, stroke_fill="black")
        cap = f.getbbox("H")
        boxes.append({"text": t["text"].upper(), "box": list(box), "cap": cap[3] - cap[1]})
    return im, boxes


def problems(boxes, im=None):
    """封面規則：沒過的原因（空＝過）。"""
    out, hit = [], lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    if not 1 <= len(boxes) <= MAX_TEXTS:
        out.append(f"字 {len(boxes)} 段，要 1–{MAX_TEXTS} 段")
    for n, b in enumerate(boxes):
        if len(b["text"].split()) > MAX_WORDS:
            out.append(f"「{b['text']}」超過 {MAX_WORDS} 個字")
        if b["cap"] < MIN_CAP:
            out.append(f"「{b['text']}」字太小（{b['cap']}，要 {MIN_CAP} 以上），縮短它")
        if hit(b["box"], BADGE):
            out.append(f"「{b['text']}」會被右下角的片長蓋住")
        if b["box"][0] < 12 or b["box"][1] < 12 or b["box"][2] > W - 12 or b["box"][3] > H - 12:
            out.append(f"「{b['text']}」太靠邊")
        if any(hit(b["box"], c["box"]) for c in boxes[n + 1:]):
            out.append("兩段字疊在一起")
    if im is not None:
        s = ImageStat.Stat(im.convert("L").resize((168, 94)))
        if s.mean[0] < 45 or s.stddev[0] < 35:
            out.append(f"縮小後太暗或對比太低（亮度 {s.mean[0]:.0f}、對比 {s.stddev[0]:.0f}）")
    return out


def build(ep, pick=None):
    """做出全部候選和手機大小比較圖；pick（從 1 開始）有給就定為 cover.jpg。回傳每個候選的檢查結果。"""
    work = os.path.join(ep, "工作檔")
    out_dir = os.path.join(work, "封面")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(work, "cover-spec.json"), encoding="utf-8") as f:
        cands = json.load(f)["candidates"]
    if pick is not None and not 1 <= pick <= len(cands):
        raise ValueError(f"沒有第 {pick} 個候選（共 {len(cands)} 個）")
    sheet, res = Image.new("RGB", (len(cands) * 200 + 20, 240), (15, 15, 15)), []
    ImageDraw.Draw(sheet).rectangle((0, 120, sheet.width, 240), fill=(249, 249, 249))
    for n, c in enumerate(cands, 1):
        im, boxes = compose(c, work)
        im.save(os.path.join(out_dir, f"{n}.jpg"), quality=92)
        small = im.resize((168, 94), Image.LANCZOS)
        ImageDraw.Draw(small).rectangle((136, 78, 164, 90), fill=(0, 0, 0))      # 片長標記的位置
        for y in (13, 133):
            sheet.paste(small, (20 + (n - 1) * 200, y))
        res.append({"n": n, "idea": c.get("idea", ""), "problems": problems(boxes, im), "boxes": boxes})
        if n == pick:
            im.save(os.path.join(ep, "cover.jpg"), quality=90)
            with open(os.path.join(work, "cover.json"), "w", encoding="utf-8") as f:
                json.dump({**res[-1], "candidates": len(cands)}, f, ensure_ascii=False, indent=1)
    sheet.save(os.path.join(out_dir, "phone.jpg"), quality=92)
    return res


def gate(work, review):
    """品管用：封面要用這個工具做、至少比過 3 個候選、評審在手機大小看過給 70 分以上。"""
    try:
        with open(os.path.join(work, "cover.json"), encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return ["沒有 cover.json（用 shorts-pilot longform cover 做封面）"]
    out = list(c.get("problems") or [])
    if c.get("candidates", 0) < 3:
        out.append(f"只比過 {c.get('candidates', 0)} 個候選，要 3 個")
    s = review.get("cover")
    if not isinstance(s, (int, float)) or s < 70:
        out.append(f"封面評審 {s if s is not None else '沒打分'}，要 70 以上")
    return out
