"""長片的直式預告（2026-12-29 使用者：「做預告短片」）：每支長片配一支，長片公開的隔天（美東週三、日 14:00）發在同一個頻道，
把觀眾帶去看完整版（同日使用者：「長片固定每週也出兩部shorts，就在長片上架的後一天」）。

素材全部來自那支長片，不另外生成：直式重算的畫面（teaser/frames，1080×1920，由 長片製作/<id>/teaser/render.py 算）、旁白 wav、配樂、音效。
shorts-pilot longform teaser <長片成品資料夾>：讀 長片製作/<id>/teaser/spec.json，每支做成 社群經營/<今天>/<slug>/（final_9x16.mp4、cover.jpg、工作檔/）並品管。
上傳不在這裡：品管全過的，引擎每 30 分鐘呼叫 upload_ready()，排在長片公開的隔天（不佔長片的時段）。一支長片只傳第一支；多做的要 "extra": true 才傳。

spec.json：{"teasers": [{"slug", "hook": ["第一行", "第二行"], "title", "description", "tags", "comment", "score",
  "segments": [{"id": 站名, "from": 秒, "to": 秒, "delay": 旁白往後挪幾秒, "vo_from": 旁白從這一秒開始唸（前面那句不要）, "value_at": 旁白唸到數字的那一秒, "count": 揭曉前往上數 {"text": "DAY #", "from": 1, "to": 7}, "value"／"name"：要換字才寫}], "measure": 這把尺在量什麼（例如 "TIME TO THE MOON"）, "verdict": 結尾的答案（標題有問就要答）, "cover_text": 封面大字, "cta": 最後大字，例如 "12 WAYS TO THE MOON"}]}
description、comment 裡的 {handle} 上傳時換成頻道帳號：Shorts 的網址點不了，@帳號 可以點（YouTube 說明 13748639）。
秒數都是長片的時間。score＝評審（看 工作檔/檢查圖.jpg）給的分數，沒到 MIN_SCORE 不上傳。
"""
import datetime as dt
import glob
import json
import os
import re
import subprocess

from .. import paths
from .longform import _load, _probe, _save, _words

W, H, FPS = 1080, 1920, 60
SECONDS = (15, 40)
MIN_SCORE = 75
FADE = 0                      # 兩段之間疊化幾格；0＝直接切（評審 2026-12-29：疊化會看到兩個主體的鬼影）
CTA = 3.2                     # 最後幾秒換成「完整版在這個頻道」
TELL_AFTER = 4                                   # 斷線連續幾次（每 30 分鐘一次）才通知
HOUR = 16                     # 美東幾點公開（和長片同一個小時、別的頻道沒有用）；日子避開長片的 slot_days
IMPACT, DIN = "/System/Library/Fonts/Supplemental/Impact.ttf", "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf"
KIND_COLOR = {"FICTION": (255, 190, 70), "REAL MISSION": (140, 240, 170), "REAL, LOST": (140, 240, 170)}
NUMPY_PY = os.path.expanduser("~/.local/share/video-skills/venv/bin/python")      # 長片的 comp.py 用這一套
LEAD = .55                    # 長片每一站的旁白在進站後幾秒開始（各支 final.sh 都一樣）


# ---------- 時間 ----------
def layout(segs):
    """每段在預告裡的 (開始, 結束)。"""
    out, t = [], 0.0
    for s in segs:
        out.append((t, t + s["to"] - s["from"]))
        t = out[-1][1]
    return out


def remap(cues, segs):
    """長片時間的字幕 [(起, 迄, 字)] → 預告時間；太早（vo_from 之前）和段外的不要。"""
    out = []
    for s, (a, b) in zip(segs, layout(segs)):
        d = float(s.get("delay") or 0)
        for x, y, t in cues:
            vo = s.get("vo_from", 0)
            if x < vo and y - vo > .6 * (y - x):         # 字幕會比聲音早一點出現：大部分在 vo_from 之後就算這一句
                x = vo
            x0 = x + d
            if x0 < s["from"] - .15 or x0 >= s["to"] - .2 or x < vo - .15:
                continue
            out.append((round(max(a, a + x0 - s["from"]), 3), round(min(b, a + y + d - s["from"]), 3), t))
    return [(x, min(y, out[i + 1][0]) if i + 1 < len(out) else y, t) for i, (x, y, t) in enumerate(out)]


def film_info(folder):
    """長片的字幕時間和每位選手的字（在長片資料夾跑它自己的 comp.py、script.py）。"""
    r = subprocess.run([NUMPY_PY, "-c", "import json, comp; from script import R; print('@@' + json.dumps([comp.CAP, R]))"],
                       cwd=folder, capture_output=True, text=True)
    line = next((x[2:] for x in r.stdout.splitlines() if x.startswith("@@")), None)
    if not line:
        raise RuntimeError(f"讀不到長片的字幕和選手（comp.py 的 CAP、script.py 的 R）：{r.stderr[-300:]}")
    caps, rows = json.loads(line)
    return caps, {x[0]: {"name": x[1], "value": x[3], "note": x[4], "kind": x[5]} for x in rows}


# ---------- 畫面 ----------
def _font(path, size):
    from PIL import ImageFont
    return ImageFont.truetype(path, size)


def _fit(path, text, size, room):
    while size > 30 and _font(path, size).getlength(text) > room:
        size -= 2
    return _font(path, size)


def _wrap(text, font, room):
    out = [""]
    for w in text.split():
        t = (out[-1] + " " + w).strip()
        if font.getlength(t) > room and out[-1]:
            out.append(w)
        else:
            out[-1] = t
    if len(out) == 2:                                    # 兩行差不多長，不要第二行只剩一個字
        ws = text.split()
        out = min(([" ".join(ws[:k]), " ".join(ws[k:])] for k in range(1, len(ws))),
                  key=lambda p: abs(font.getlength(p[0]) - font.getlength(p[1])) - 400 * (p[0][-1] in ".?!,:") + 1e4 * (max(map(font.getlength, p)) > room))
    return out


def _text(d, xy, t, font, fill, anchor="la", stroke=5):
    d.text(xy, t, font=font, fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0, 215))


def panel(state):
    """一個狀態的透明圖層。上：標題或「完整版」；下：分類、名字、數字；再下面：字幕。避開 Shorts 右邊按鈕和最下面的標題列。"""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(620):                                 # 上下壓暗，字才讀得到
        d.line((0, y, W, y), fill=(0, 0, 0, int(120 * (1 - y / 620))))
    for y in range(1000, H):
        d.line((0, y, W, y), fill=(0, 0, 0, int(95 * min(1, (y - 1000) / 300))))
    if state["cta"]:
        d.rounded_rectangle((70, 215, W - 70, 505), 26, fill=(255, 210, 60, 255))
        for y, t, s in ((238, state["cta"][0], 108), (380, state["cta"][1], 72)):
            d.text((W / 2, y), t, font=_fit(IMPACT, t, s, W - 220), fill=(12, 14, 20, 255), anchor="ma")
    else:
        y = 200
        for t, c in zip(state["hook"], ((255, 255, 255, 255), (255, 210, 60, 255))):
            f = _fit(IMPACT, t, 128, W - 130)
            _text(d, (W / 2, y), t, f, c, "ma", 7)
            y += f.size + 26
    v = state["who"]
    tone = lambda x: (*KIND_COLOR.get(x["kind"], (120, 225, 255)), 255)
    short = lambda x: x["name"].split(",")[0]
    if state["cta"] and state["board"]:                  # 結尾：每一位的結果一樣大，並排看差多少
        n = len(state["board"])
        if state["verdict"]:                             # 標題問的問題，結尾要回答
            _text(d, (66, 1400 - n * 172 - 104), state["verdict"], _fit(IMPACT, state["verdict"], 84, W - 200), (255, 210, 60, 255), stroke=7)
        for i, x in enumerate(state["board"]):
            y = 1400 - (n - i) * 172
            _text(d, (70, y), short(x), _fit(DIN, short(x), 44, W - 260), (255, 255, 255, 255))
            _text(d, (66, y + 42), x["value"], _fit(IMPACT, x["value"], 118, W - 200), tone(x), stroke=7)
    else:
        if state["prev"]:
            t = f"{short(state['prev'])}: {state['prev']['value']}"
            f = _fit(DIN, t, 50, W - 260)
            d.rounded_rectangle((58, 1046, 82 + f.getlength(t), 1112), 12, fill=(0, 0, 0, 170))
            d.text((70, 1079), t, font=f, fill=tone(state["prev"]), anchor="lm")
        f = _font(DIN, 34)
        w = f.getlength(v["kind"])
        d.rounded_rectangle((70, 1130, 70 + w + 32, 1178), 8, fill=tone(v))
        d.text((86, 1154), v["kind"], font=f, fill=(10, 12, 18, 255), anchor="lm")
        if state["measure"]:                             # 這個數字是在量什麼：沒看過長片的人也要看得懂
            _text(d, (70 + w + 52, 1154), state["measure"], _font(DIN, 42), (255, 255, 255, 255), "lm")
        _text(d, (70, 1188), v["name"], _fit(IMPACT, v["name"], 62, W - 200), (255, 255, 255, 255))
        _text(d, (66, 1256), state["big"], _fit(IMPACT, state["big"], 138, W - 200), tone(v) if state["done"] else (255, 255, 255, 255), stroke=7)
    if state["cap"]:
        f = _font(DIN, 58)
        for i, t in enumerate(_wrap(state["cap"], f, 860)[:2]):
            _text(d, (W / 2 - 30, 1424 + i * 68), t, f, (255, 255, 255, 255), "ma", 6)
    return im


def states(spec, segs, caps, who):
    """時間 → 狀態。數字等旁白唸到才出現（value_at，長片的秒數），之前是問號：答案先給就沒有理由看下去。"""
    lay, end = layout(segs), layout(segs)[-1][1]
    show = [a + s["value_at"] + float(s.get("delay") or 0) - s["from"] if s.get("value_at") else a + 1.1 for s, (a, _) in zip(segs, lay)]
    who = {**who, **{s["id"]: {**who[s["id"]], **{k: s[k] for k in ("name", "value", "kind") if s.get(k)}} for s in segs}}
    top = spec.get("cta") or "THE FULL COMPARISON"

    def at(t):
        k = max(i for i, (a, _) in enumerate(lay) if t >= a)
        cap, v, c = next((x for a, b, x in caps if a <= t < b), ""), who[segs[k]["id"]], segs[k].get("count")
        big = v["value"] if t >= show[k] else "?"
        if c and t < show[k]:                            # 數字揭曉前先數上去，例如 DAY 1 … DAY 7
            u = (t - lay[k][0]) / (show[k] - lay[k][0])
            big = c["text"].replace("#", str(min(c["to"], c["from"] + int(u * (c["to"] - c["from"] + 1)))))
        return {"hook": tuple(spec["hook"]), "cta": (top, "FULL FILM ON THIS CHANNEL") if t >= end - CTA else None, "who": v,
                "board": [who[x["id"]] for x in segs[:k + 1]], "prev": who[segs[k - 1]["id"]] if k and t - lay[k][0] > .4 else None,
                "big": big, "done": t >= show[k], "measure": spec.get("measure", ""), "verdict": spec.get("verdict", ""), "cap": cap}
    return at, end


def _frame(folder, n):
    from PIL import Image
    im = Image.open(os.path.join(folder, "teaser", "frames", f"f{n:05d}.jpg")).convert("RGB")
    if im.size != (W, H):
        raise RuntimeError(f"第 {n} 格是 {im.size}，預告要直式重算的 1080×1920")
    return im


def _source(folder, segs, lay, i):
    """預告第 i 格的底圖（段落交界疊化）。"""
    from PIL import Image
    t = i / FPS
    k = max(j for j, (a, _) in enumerate(lay) if t >= a - 1e-6)
    j = i - round(lay[k][0] * FPS)
    im = _frame(folder, int(round(segs[k]["from"] * FPS)) + j)
    if k and j < FADE:
        last = int(round(segs[k - 1]["to"] * FPS)) - 1
        im = Image.blend(_frame(folder, last), im, (j + 1) / (FADE + 1))
    return im


def _same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def draw(folder, spec, caps, who, out, work):
    segs = spec["segments"]
    lay = layout(segs)
    at, end = states(spec, segs, caps, who)
    total = round(end * FPS)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-c:v", "h264_videotoolbox", "-b:v", "12M", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
                          "-colorspace", "bt709", out], stdin=subprocess.PIPE)
    old, layer, shots = None, None, []
    pick = {round(end * FPS * q) for q in (.01, .15, .3, .43, .5, .65, .8, .97)}
    for i in range(total):
        s = at(i / FPS)
        if not _same(s, old):
            old, layer = s, panel(s)
        im = _source(folder, segs, lay, i)
        im.paste(layer, (0, 0), layer)
        p.stdin.write(im.tobytes())
        if i in pick:
            shots.append(im.resize((270, 480)))
    p.stdin.close()
    if p.wait():
        raise RuntimeError("預告畫面編碼失敗")
    from PIL import Image
    X = Image.new("RGB", (270 * 4, 480 * 2))
    for i, im in enumerate(shots[:8]):
        X.paste(im, (i % 4 * 270, i // 4 * 480))
    X.save(os.path.join(work, "檢查圖.jpg"), quality=90)
    n = round((lay[0][0] + spec.get("cover_at", 1.6)) * FPS)
    im = _source(folder, segs, lay, n)
    layer = panel({**at(n / FPS), "cap": "", "big": spec.get("cover_text", "?")})
    im.paste(layer, (0, 0), layer)
    im.save(os.path.join(os.path.dirname(work), "cover.jpg"), quality=92)


# ---------- 聲音 ----------
def audio(folder, spec, timeline, out):
    """旁白逐段裁、配樂從第一段的位置連續放、音效跟著畫面；混法和長片 final.sh 一樣。"""
    segs = spec["segments"]
    lay = layout(segs)
    end, st = lay[-1][1], {x["id"]: x["start"] for x in timeline}
    a, f, vo, fx = [], "", "", ""
    for i, (s, (t0, t1)) in enumerate(zip(segs, lay)):
        a += ["-i", os.path.join(folder, "voice", "vo", s["id"] + ".wav")]
        cut = max(0, s.get("vo_from", 0) - st[s["id"]] - LEAD)
        begin = max(0, t0 + st[s["id"]] + LEAD + cut + float(s.get("delay") or 0) - s["from"])
        f += f"[{i}]aresample=48000,atrim={cut:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,adelay={int(begin * 1000)}:all=1[v{i}];"
        vo += f"[v{i}]"
    n = len(segs)
    a += ["-i", os.path.join(folder, spec.get("music", "bgm_cut.wav")), "-i", os.path.join(folder, "sfx.wav")]
    f += f"[{n + 1}]aresample=48000,aformat=channel_layouts=stereo,asplit={n}" + "".join(f"[s{i}]" for i in range(n)) + ";"
    for i, (s, (t0, t1)) in enumerate(zip(segs, lay)):
        f += (f"[s{i}]atrim={s['from']}:{s['to']},asetpts=PTS-STARTPTS,afade=t=in:d=0.08,afade=t=out:st={t1 - t0 - .12:.3f}:d=0.12,"
              f"adelay={int(t0 * 1000)}:all=1[x{i}];")
        fx += f"[x{i}]"
    f += (f"{vo}amix=inputs={n}:normalize=0,loudnorm=I=-15:TP=-2:LRA=9,aresample=48000,pan=stereo|c0=c0|c1=c0,apad,atrim=0:{end},asplit[vo][sc];"
          f"[{n}]atrim=start={segs[0]['from']},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-24:TP=-3,"
          f"aresample=48000,apad,atrim=0:{end},afade=t=in:d=0.15,afade=t=out:st={end - .7:.3f}:d=0.7[m];"
          f"[m][sc]sidechaincompress=threshold=0.03:ratio=3:attack=40:release=450[md];{fx}amix=inputs={n}:normalize=0,volume=-9dB,apad,atrim=0:{end}[fx];"
          f"[vo][md][fx]amix=inputs=3:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[o]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a, "-filter_complex", f, "-map", "[o]", "-t", str(end), out], check=True)


# ---------- 做 ----------
def _srt(cues):
    ts = lambda t: f"{int(t // 3600):02d}:{int(t // 60) % 60:02d}:{int(t) % 60:02d},{int(round(t % 1 * 1000)) % 1000:03d}"
    return "\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))


def _cues(path):
    with open(path, encoding="utf-8") as f:
        blocks = re.split(r"\n\s*\n", f.read().strip())
    sec = lambda x: sum(float(v) * k for v, k in zip(re.split("[:]", x.replace(",", ".")), (3600, 60, 1)))
    out = []
    for b in blocks:
        ls = b.splitlines()
        if len(ls) >= 3:
            a, z = ls[1].split(" --> ")
            out.append((sec(a), sec(z), " ".join(ls[2:])))
    return out


def _find(slug):
    return next(iter(sorted(glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", slug)))), None)


def build(film_ep, log=print):
    """照 spec.json 做每一支。上傳過的跳過；重跑會用同一個資料夾。回傳 [(資料夾, 品管)]。"""
    meta = _load(os.path.join(film_ep, "工作檔", "longform.json")) or {}
    if meta.get("format") == "story":
        from . import story
        return story.build_short(film_ep, log)
    folder = os.path.join(paths.SOCIAL_HOME, "長片製作", meta.get("id") or "?")
    specs = (_load(os.path.join(folder, "teaser", "spec.json")) or {}).get("teasers") or []
    if not specs:
        raise RuntimeError(f"沒有 {folder}/teaser/spec.json（格式見 pipeline/teaser.py）")
    caps, who = film_info(folder)
    timeline, done = _load(os.path.join(folder, "timeline.json")), []
    for n, spec in enumerate(specs, 1):
        if not re.fullmatch(r"[A-Za-z0-9-]+", spec["slug"]):
            raise RuntimeError(f"slug 只能用英文、數字、減號：{spec['slug']}")
        ep = _find(spec["slug"]) or os.path.join(paths.SOCIAL_HOME, dt.date.today().isoformat(), spec["slug"])
        work = os.path.join(ep, "工作檔")
        if os.path.exists(os.path.join(work, "youtube.json")):
            log(f"{spec['slug']}：已經上傳過，跳過")
            continue
        os.makedirs(work, exist_ok=True)
        if os.path.exists(os.path.join(work, "qc.json")):
            os.remove(os.path.join(work, "qc.json"))        # 重做到一半時，引擎不能拿舊的品管結果去上傳
        en = remap(caps, spec["segments"])
        with open(os.path.join(work, "subs.srt"), "w", encoding="utf-8") as f:
            f.write(_srt(en))
        zh = os.path.join(film_ep, "工作檔", "subs.zh-Hant.srt")
        with open(os.path.join(work, "subs.zh-Hant.srt"), "w", encoding="utf-8") as f:
            f.write(_srt(remap(_cues(zh), spec["segments"])))
        v, a = os.path.join(work, "v.mp4"), os.path.join(work, "mix.wav")
        draw(folder, spec, en, who, v, work)
        audio(folder, spec, timeline, a)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", v, "-i", a, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
                        "-movflags", "+faststart", os.path.join(ep, "final_9x16.mp4")], check=True)
        os.remove(v)
        _save(os.path.join(work, "teaser.json"), {**spec, "film": meta["id"], "film_title": meta["title"], "n": n})
        _save(os.path.join(work, "publish.json"), {"youtube": {
            "title": spec["title"], "description": spec["description"], "tags": spec.get("tags") or [], "categoryId": "28",
            "privacyStatus": "private", "containsSyntheticMedia": True, "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False,
            "defaultLanguage": "en", "defaultAudioLanguage": "en"}, "sources": [s["source"] for s in meta.get("subjects") or []]})
        done.append((ep, qc(ep)))
    return done


def listen(path, out):
    """把成片聽寫成字（AI 工作室的 listen.py，排隊用號碼牌）。"""
    py, tool = os.path.join(paths.STUDIO, "sfx-env", "bin", "python"), os.path.join(paths.STUDIO, "tools", "ears", "listen.py")
    heavy = os.path.join(paths.STUDIO, "tools", "heavy.py")
    cmd = [py, "-I", tool, "transcribe", path, "--lang", "en", "--out", out]
    if os.path.exists(heavy) and not os.environ.get("STUDIO_LOCK_HELD"):
        cmd = ["python3", "-I", heavy, *cmd]
    subprocess.run(cmd, capture_output=True, text=True)
    try:
        with open(out + ".txt", encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def qc(ep, hear=listen):
    import difflib
    from .longform import _filters
    from .qc import BANNED_EN
    work, video = os.path.join(ep, "工作檔"), os.path.join(ep, "final_9x16.mp4")
    spec, rows = _load(os.path.join(work, "teaser.json")) or {}, []

    def add(check, ok, detail=""):
        rows.append({"check": check, "ok": bool(ok), "detail": str(detail)})
    p = _probe(video)
    vs = next((s for s in p.get("streams") or [] if s.get("codec_type") == "video"), {})
    sec = float((p.get("format") or {}).get("duration") or 0)
    tale = spec.get("format") == "story"                      # 英文故事：對話片 30 fps、可以長一點
    add("直式 1080×1920", (vs.get("width"), vs.get("height"), vs.get("r_frame_rate")) == (W, H, "30/1" if tale else "60/1"), f"{vs.get('width')}×{vs.get('height')} {vs.get('r_frame_rate')}")
    top = 55 if tale else SECONDS[1]
    add("片長", SECONDS[0] <= sec <= top, f"{sec:.1f} 秒（要 {SECONDS[0]}–{top}）")
    ve, ae = _filters(video)
    add("沒有停格", "freeze_start" not in ve, " ".join(re.findall(r"freeze_start: ([\d.]+)", ve)[:5]))
    add("沒有黑畫面", "black_start" not in ve, " ".join(re.findall(r"black_start:([\d.]+)", ve)[:5]))
    i, tp = re.findall(r"I:\s+(-?[\d.]+) LUFS", ae), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", ae)
    i, tp = float(i[-1]) if i else -99, float(tp[-1]) if tp else 9
    add("音量", -16 <= i <= -13 and tp <= -1, f"{i} LUFS、真峰值 {tp} dBTP")
    add("沒有斷音", "silence_start" not in ae, " ".join(re.findall(r"silence_start: ([\d.]+)", ae)[:5]))
    want = _cues(os.path.join(work, "subs.srt"))
    add("最後一句沒被切掉", want and want[-1][1] <= sec + .05 and want[0][0] <= 1.5, f"第一句 {want[0][0]:.1f} 秒、最後一句到 {want[-1][1]:.1f}／{sec:.1f} 秒" if want else "沒有字幕")
    text = " ".join(x[2] for x in want)
    heard = hear(video, os.path.join(work, "聽寫"))
    r = difflib.SequenceMatcher(None, _words(text), _words(heard)).ratio()
    add("聽到的和字幕一樣", r >= .93, f"{r:.0%}（要 93%；少一句字幕約 91%）")
    t, d = spec.get("title") or "", spec.get("description") or ""
    add("標題和說明", 0 < len(t) <= 100 and 0 < len(d) <= 5000 and not re.search("[<>]", t + d), f"標題 {len(t)} 字")
    add("說明和留言都寫了完整版的片名", all((spec.get("film_title") or "?") in (spec.get(k) or "") for k in ("description", "comment")))
    hit = [w for w in BANNED_EN if w in (t + " " + d + " " + " ".join(spec.get("hook") or [])).lower()]
    add("沒有誇大的字", not hit, "、".join(hit))
    add("評審", (spec.get("score") or 0) >= MIN_SCORE, f"{spec.get('score')}（要 {MIN_SCORE} 以上；看 工作檔/檢查圖.jpg，分數寫進 spec.json）")
    _save(os.path.join(work, "qc.json"), rows)
    return rows


# ---------- 上傳（引擎呼叫） ----------
def pick_time(film_at, used, long_days, now, hour=HOUR):
    """長片公開後第一個空的日子，美東 hour 點；避開長片的公開日，至少 2 小時後。回傳 UTC ISO。"""
    from ..engine.channels import ET, WEEK
    film = dt.datetime.fromisoformat(film_at.replace("Z", "+00:00"))
    day = max(film, now).astimezone(ET).date()
    for add in range(30):
        x = day + dt.timedelta(days=add)
        t = dt.datetime.combine(x, dt.time(hour), tzinfo=ET)
        iso = t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if WEEK[x.weekday()] not in long_days and t >= film + dt.timedelta(hours=12) and t >= now + dt.timedelta(hours=2) and iso not in used:
            return iso
    return None


def ready():
    """做好、品管全過、還沒上傳的預告 [(資料夾, teaser.json)]，先做的先傳。"""
    out = []
    for p in sorted(glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "teaser.json"))):
        work = os.path.dirname(p)
        rows, spec = _load(os.path.join(work, "qc.json")) or [], _load(p) or {}
        if rows and all(r["ok"] for r in rows) and not spec.get("stopped") and not os.path.exists(os.path.join(work, "youtube.json")):
            out.append((os.path.dirname(work), spec))
    return sorted(out, key=lambda x: (x[0].split(os.sep)[-2], x[1].get("n", 0)))


def upload_ready(log=print, now=None, up=None, who=None):
    """上傳每一支準備好的預告。配額不夠、斷線：留著，下次再傳；其他錯誤：停下來並通知，避免重複上傳。回傳通知文字。"""
    from ..analytics import quota
    from ..engine import channels
    from ..publish import youtube as yt
    now, texts = now or dt.datetime.now(dt.timezone.utc), []
    for ep, spec in ready():
        film = next((p for p in channels.published() if p.get("scene") == spec["film"] and p.get("publish_at")), None)
        if not film:
            continue                                     # 長片還沒上傳，沒有完整版可以看
        code, sid = film["channel"], f"{spec['film']}:teaser{spec['n']}"
        sent = [p["scene"] for p in channels.published() if p.get("channel") == code and p["scene"].startswith(spec["film"] + ":teaser")]
        if sid in sent or (sent and not spec.get("extra")) or channels.channel(code).get("paused"):
            continue                                     # 一支長片固定配一支
        if quota.remaining(code) < quota.upload_cost() * 2:      # 長片優先：永遠留一支長片的份
            continue
        conf = channels.channel(code)
        hour = int(conf["slots"][0].split(":")[0]) if spec.get("format") == "story" else HOUR      # 英文故事的觀眾在亞洲、歐洲，跟長片同一個時間
        at = pick_time(film["publish_at"], channels.taken(code), conf.get("slot_days") or [], now, hour)
        try:
            handle = (who or yt.whoami)(code).get("handle") or channels.channel(code).get("name", "")
            fill = lambda t: t.replace("{handle}", handle)
            path = os.path.join(ep, "工作檔", "publish.json")
            pub = _load(path)
            pub["youtube"]["description"] = fill(pub["youtube"]["description"])
            _save(path, pub)
            rec = (up or yt.upload)(ep, at, code, log)
        except Exception as e:
            if yt.is_transient(e):
                log(f"預告 {sid} 這次沒傳成（{type(e).__name__}），下次再傳")
                n = spec.get("fails", 0) + 1
                _save(os.path.join(ep, "工作檔", "teaser.json"), {**spec, "fails": n})
                if n == TELL_AFTER:
                    texts.append(f"⚠️ 直式短片連續 {n} 次沒傳成（約 2 小時）：{spec['title']}\n{type(e).__name__}: {str(e)[:200]}\n會繼續自動重試，傳好了再通知你。")
                continue
            _save(os.path.join(ep, "工作檔", "teaser.json"), {**spec, "stopped": f"{type(e).__name__}: {e}"[:300]})
            texts.append(f"⚠️ 長片預告沒有上傳：{spec['title']}\n{type(e).__name__}: {str(e)[:200]}")
            continue
        channels.record(code, sid, rec["id"], at, "teaser", comment=fill(spec["comment"]))
        when = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")
        texts.append(f"🎞️ 長片預告上傳好了：{spec['title']}\n{channels.channel(code).get('name', code)}，台灣 {when} 公開\n{rec['url']}")
    return texts


def titles():
    """上架紀錄的代號 → 控制台顯示的名字。"""
    out = {}
    for p in glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "teaser.json")):
        d = _load(p) or {}
        out[f"{d.get('film')}:teaser{d.get('n')}"] = "預告：" + (d.get("title") or "?")
    return out


def missing(since="2026-12-27"):
    """上架了、但一支預告都還沒做的長片片名（日報用）。since：這個功能開始以後的長片才算。"""
    from . import longform
    have = {(_load(p) or {}).get("film") for p in glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "teaser.json"))}
    return [f["title"] for f in longform.history(None) if (f.get("uploaded") or "") >= since and f["id"] not in have]


# ---------- 相關影片（只能在 YouTube 工作室手動設，由 Claude 排程 shorts-teaser-related 用瀏覽器做） ----------
def related(now=None):
    """長片已經公開、預告還沒設「相關影片」的 [{id, title, film_id, film_title, film_at, path}]。YouTube 只能選已公開的影片。"""
    from ..engine import channels
    now, pubs, out = now or dt.datetime.now(dt.timezone.utc), channels.published(), []
    for p in sorted(glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "youtube.json"))):
        t, rec = _load(os.path.join(os.path.dirname(p), "teaser.json")), _load(p) or {}
        film = next((x for x in pubs if t and x.get("scene") == t.get("film") and x.get("publish_at")), None)
        if film and not rec.get("related") and dt.datetime.fromisoformat(film["publish_at"].replace("Z", "+00:00")) <= now:
            out.append({"id": rec["id"], "title": t["title"], "film_id": film["video_id"], "film_title": t["film_title"], "film_at": film["publish_at"], "path": p})
    return out


def related_done(vid):
    """在 YouTube 工作室重新載入看到長片片名後才呼叫。回傳有沒有找到這支。"""
    row = next((r for r in related() if r["id"] == vid), None)
    if row:
        _save(row["path"], {**_load(row["path"]), "related": row["film_id"], "related_at": dt.datetime.now().isoformat(timespec="seconds")})
    return bool(row)
