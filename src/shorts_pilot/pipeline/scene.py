"""「Blender 程式場景」片型（--motion scene）：用 AI 工作室 tools/3d/scenes/ 的程式建模場景做一整支 Shorts。

畫面：render_scene.py 渲好整段動畫（同一份腳本和參數只渲一次，存在 AI素材/3d/scenes/<場景>/<指紋>/render.mp4）。
後製（這裡）：開頭鉤子、標籤、旁白（AI 工作室配音）、配樂（AI 工作室 ACE-Step）、音效（earshot）、燒字幕、文案、品管。
內容設定在 resources/scenes.yaml；旁白可以在控制台改字，每句要在自己的時段內說完。
"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

import yaml

from ..paths import OUTPUT, STUDIO
from . import assemble, qc, studio
from .cache import BeatCache, fingerprint

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
TOOL = os.path.join(STUDIO, "tools", "3d", "scenes", "render_scene.py")
W, H = 1080, 1920
TAKES = 4              # 重配時一次唸幾個版本，塞得進時段的挑音高最穩的
RETAKES = 3            # 配音太長最多重配幾次
MAX_TEMPO = 1.15      # 旁白太長時最多加快到 1.15 倍（聽不太出來），再長就重配一次，還是太長才請使用者縮短
WPS = 3.3             # 英文旁白約每秒幾個字（2026-12-18 黑膠那支實測：最快一句 29 字放進 8.1 秒）；只當提示，真正看配音秒數


def load_yaml():
    with open(os.path.join(ROOT, "resources", "scenes.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def templates(with_bad=None):
    """scenes.yaml（文案、後製）＋ AI 工作室 scenes.json（渲染資訊），兩邊都有的才算能用的片型。
    有 variants 的片型另外展開成「片型:變化版」（見 variants.py）；參數不合規定的變化版不列（with_bad 是 list 就把原因放進去），
    物理片的變化版要模擬結果和文案一致才 ready（每晚排片只挑 ready 的）。"""
    from . import variants as V
    mine = load_yaml()
    try:
        with open(os.path.join(os.path.dirname(TOOL), "scenes.json"), encoding="utf-8") as f:
            theirs = {k: v for k, v in json.load(f).items() if not k.startswith("_")}
    except (OSError, ValueError):
        theirs = {}
    out = {}
    for k, v in mine.items():
        if v.get("footage"):
            got = _footage(v["footage"])
            if got:
                theirs[k] = got
        if k in theirs:
            r = theirs[k]
            secs = r["frames"] / r["fps"] + float((v.get("hook") or {}).get("seconds") or 0) \
                + float((v.get("outro") or {}).get("seconds") or 0)
            info = dict(title=r["title"], summary=r.get("summary", ""), kind=r["kind"],
                        est_min=r.get("est_min"), render_seconds=round(r["frames"] / r["fps"], 2), seconds=round(secs, 2))
            out[k] = dict({x: y for x, y in v.items() if x not in V.BASE_ONLY},
                          id=k, base=k, ready=True, **info)
            vs = V.all_for(k, v)
            for var in vs:
                bad = V.problems(v, var, vs)
                key = f"{k}{V.SEP}{var.get('id')}"
                if bad:
                    if with_bad is not None:
                        with_bad.append((key, bad))
                    continue
                t = dict(V.merge(v, var), id=key, base=k, **info)
                m = V.measured(t, TOOL)
                t["ready"], t["check"] = V.verify(t, m)
                out[key] = V.apply_measure(t, m)
    from . import fresh, quality                # 題材重複、評審分數低於以前的：不能做片、不進片庫
    bases = {k: v for k, v in mine.items() if k in out}
    why = {k: quality.problem(k, bases) or fresh.problem(k, bases) for k in bases}
    for t in out.values():
        if why[t["base"]]:
            t["ready"], t["check"] = False, why[t["base"]]
    return out


def _footage(f):
    """遊戲實機錄影當畫面（Godot 遊戲每次更新錄的 Shorts 版）：scenes.yaml 裡寫 footage: {path, title, summary}。
    檔案還沒錄好就當作這個片型不能用。"""
    path = os.path.expanduser(f["path"])
    if not os.path.exists(path):
        return None
    st = os.stat(path)
    secs = _probe_seconds(path, st.st_size, st.st_mtime)
    if not secs:
        return None
    return {"title": f.get("title") or os.path.basename(path), "summary": f.get("summary", ""), "kind": "footage",
            "fps": 60, "frames": round(secs * 60), "est_min": 0, "path": path,
            "fingerprint": fingerprint("footage", path, st.st_size, int(st.st_mtime))}


_PROBE = {}


def _probe_seconds(path, size, mtime):
    key = (path, size, mtime)
    if key not in _PROBE:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True)
        try:
            _PROBE[key] = float(r.stdout.strip())
        except ValueError:
            _PROBE[key] = 0
    return _PROBE[key]


def get(sid):
    t = templates().get(sid)
    if not t:
        raise ValueError(f"沒有這個場景：{sid}（可用：{', '.join(templates()) or '無，檢查 AI 工作室 tools/3d/scenes/'}）")
    return t


def windows(t):
    """每句旁白可用的秒數：到下一句開始前留 0.15 秒；最後一句到片尾前留 0.4 秒。"""
    n = t["narration"]
    ends = [x["at"] for x in n[1:]] + [t["seconds"] - float((t.get("outro") or {}).get("seconds") or 0) - 0.25]
    return [round(e - x["at"] - 0.15, 2) for x, e in zip(n, ends)]


def max_words(window):
    return int(window * WPS)


def check_lines(t, lines):
    """控制台送來的旁白：句數要一樣、不能空、不能明顯太長（超過估計的 1.25 倍）。回傳整理後的句子。
    放不放得下最後看實際配音秒數（_fit_voice）。"""
    if lines is None:
        return [x["text"] for x in t["narration"]]
    if len(lines) != len(t["narration"]):
        raise ValueError(f"這個片型有 {len(t['narration'])} 句旁白，收到 {len(lines)} 句")
    out = []
    for i, (s, w) in enumerate(zip(lines, windows(t)), 1):
        s = " ".join(str(s or "").split())
        if not s:
            raise ValueError(f"第 {i} 句旁白是空的")
        words = len(s.split())
        if words > max_words(w) * 1.25:
            raise ValueError(f"第 {i} 句太長：{words} 個字，這段只有 {w:.1f} 秒（約 {max_words(w)} 個字）")
        out.append(s)
    return out


def _render_resume(cmd, frames, log, run=subprocess.run, stuck_max=3, hard_max=60):
    """Blender 5.3.1（EEVEE）長時間渲染會隨機閃退（render_read_result 讀到壞位址，2026-12-20、12-22 同一個位址）。
    渲好的格會留著，重跑就接著渲：只要每次有多渲出格就一直接，連續 stuck_max 次沒有進度才放棄（以前固定 6 次，長片不夠用）。"""
    def count():
        return len([x for x in os.listdir(frames) if x.endswith(".png")]) if os.path.isdir(frames) else 0
    stuck, have = 0, count()
    for n in range(1, hard_max + 1):
        r = run(cmd, capture_output=True, text=True)
        if r.returncode == 0 or "結束代碼 -" not in (r.stderr or r.stdout):
            break
        now = count()
        stuck, have = (0 if now > have else stuck + 1), now
        log(f"畫面：Blender 閃退（第 {n} 次，已渲 {now} 格），從已渲好的格接著渲")
        if stuck >= stuck_max:
            break
    return r


def _render(sid, log, t=None):
    """請 AI 工作室渲染（或拿已經渲好的）。回傳 render.mp4 路徑。遊戲實機錄影直接用錄好的檔。"""
    if t and t.get("footage"):
        info = _footage(t["footage"])
        if not info:
            raise RuntimeError(f"找不到遊戲錄影：{t['footage']['path']}（先在遊戲專案錄好 Shorts 版）")
        log(f"畫面：用遊戲實機錄影 {info['path']}（{info['frames'] / 60:.1f} 秒）")
        return info["path"], info
    base = (t or {}).get("base") or sid
    pj = ["--params-json", json.dumps(t["params"])] if t and t.get("params") else []
    info = json.loads(subprocess.run([sys.executable, "-I", TOOL, "info", base, *pj], capture_output=True, text=True, check=True).stdout)
    out = os.path.join(OUTPUT, "3d", "scenes", base, info["fingerprint"])
    mp4 = os.path.join(out, "render.mp4")
    if os.path.exists(os.path.join(out, "done.json")) and os.path.exists(mp4):
        log(f"畫面：沿用已渲好的 {sid}（{os.path.relpath(out, OUTPUT)}），不用重渲")
        return mp4, info
    log(f"畫面：Blender 渲染 {info['title']}" + (f"（變化版參數 {pj[1]}）" if pj else "")
        + f"（{info['frames']} 格，約 {info.get('est_min', '?')} 分鐘；中途停掉下次會接著渲）")
    t = time.time()
    with studio.studio_session(log, need_comfy=False):
        if studio._comfy_up():
            studio._free_comfy(log)  # 16GB：Blender 和 ComfyUI 不同時跑
        r = _render_resume([sys.executable, "-I", TOOL, "render", base, out, *pj], os.path.join(out, "frames"), log)
    if r.returncode != 0 or not os.path.exists(mp4):
        raise RuntimeError(f"Blender 渲染失敗：{(r.stderr or r.stdout).strip()[-400:]}（紀錄在 {out}/blender.log）")
    log(f"畫面：渲染完成，{(time.time() - t) / 60:.0f} 分鐘")
    return mp4, info


def simulate(sid, params, log=print):
    """變化版先只跑模擬（不渲染），stats.json 寫到 AI素材/3d/scenes/<片型>/<指紋>/，給量測和寫文案用。"""
    from . import variants as V
    fp, path = V.stats_path(TOOL, sid, params)
    if path and os.path.exists(path):
        return path
    log(f"變化版：模擬 {sid} {json.dumps(params)}（只跑物理、不渲染，約 3–5 分鐘）")
    with studio.studio_session(log, need_comfy=False):
        if studio._comfy_up():
            studio._free_comfy(log)
        r = subprocess.run([sys.executable, "-I", TOOL, "render", sid, V.out_dir(sid, fp), "--params-json", json.dumps(params),
                            "--sim-only"], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(path):
        raise RuntimeError(f"模擬失敗：{(r.stderr or r.stdout).strip()[-300:]}")
    return path


def _font(size):
    from PIL import ImageFont
    from .. import fonts
    return ImageFont.truetype(fonts.BOLD, size)


def _label_png(lab, style, path):
    """一個標籤畫成整張透明 PNG（1080×1920），合成時用 overlay 疊上去。"""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if style == "layer":     # 逐層搭建：左下角「Layer N／名稱」，可再加一兩行說明（note）
        big, small, nf = _font(69), _font(45), _font(40)
        note = []
        for w in (lab.get("note") or "").split():   # 說明文字按寬度換行（最多 2 行）
            if note and d.textlength(note[-1] + " " + w, font=nf) <= 900:
                note[-1] += " " + w
            else:
                note.append(w)
        note = note[:2]
        nh = 52 * len(note) + (12 if note else 0)
        x, y = 54, H - 255 - nh
        bw = max([d.textlength(lab["big"], font=big), d.textlength(lab.get("small", ""), font=small)]
                 + [d.textlength(n, font=nf) for n in note])
        d.rounded_rectangle((x - 21, y - 15, x + max(495, bw + 42), y + 156 + nh), 27, fill=(10, 12, 20, 150))
        d.text((x, y), lab.get("small", ""), font=small, fill=(255, 200, 120, 255))
        d.text((x, y + 54), lab["big"], font=big, fill=(255, 255, 255, 255))
        for i, n in enumerate(note):
            d.text((x, y + 150 + i * 52), n, font=nf, fill=(225, 230, 240, 255))
    elif style == "hook":    # 開頭鉤子：上方置中大字＋陰影
        size = 81
        f = _font(size)
        while d.textlength(lab["big"], font=f) > W - 160 and size > 48:   # 太長就縮小，左右各留 80px
            size -= 3
            f = _font(size)
        tw = d.textlength(lab["big"], font=f)
        x, y = (W - tw) / 2, H * 0.14
        d.text((x + 3, y + 3), lab["big"], font=f, fill=(0, 0, 0, 255))
        d.text((x, y), lab["big"], font=f, fill=(255, 255, 255, 255))
    elif style == "callout":  # 名稱＋角色（2026-12-19 學無人機組裝片）：上方置中橘底大字，下面一行深色小框寫它的角色
        f, nf = _font(66), _font(44)
        big, note = lab["big"].upper(), (lab.get("note") or "").upper()
        tw = d.textlength(big, font=f)
        x, y = (W - tw) / 2, 190
        d.rounded_rectangle((x - 30, y - 18, x + tw + 30, y + 92), 18, fill=(255, 122, 26, 245))
        d.text((x, y), big, font=f, fill=(255, 255, 255, 255))
        if note:
            nw = d.textlength(note, font=nf)
            nx, ny = (W - nw) / 2, y + 112
            d.rounded_rectangle((nx - 22, ny - 10, nx + nw + 22, ny + 62), 14, fill=(12, 14, 20, 200))
            d.text((nx, ny), note, font=nf, fill=(255, 255, 255, 255))
    elif style == "outro":   # 片尾「灰模 vs 成品」：左右小標＋底部行動呼籲
        f, cf = _font(46), _font(48)
        d.line((W / 2, 0, W / 2, H), fill=(255, 255, 255, 230), width=5)
        for txt, cx in (("CLAY", W * 0.25), ("FINAL", W * 0.75)):
            tw = d.textlength(txt, font=f)
            d.rounded_rectangle((cx - tw / 2 - 24, H * 0.70 - 12, cx + tw / 2 + 24, H * 0.70 + 66), 16, fill=(12, 14, 20, 190))
            d.text((cx - tw / 2, H * 0.70), txt, font=f, fill=(255, 255, 255, 255))
        cta = lab.get("cta") or ""
        if cta:
            size = 48
            while d.textlength(cta, font=cf) > W - 140 and size > 32:
                size -= 2
                cf = _font(size)
            tw = d.textlength(cta, font=cf)
            y = H * 0.80
            d.rounded_rectangle(((W - tw) / 2 - 30, y - 16, (W + tw) / 2 + 30, y + size + 26), 22, fill=(46, 204, 113, 240))
            d.text(((W - tw) / 2, y), cta, font=cf, fill=(10, 20, 12, 255))
    else:                    # 零件名稱：左上角圓角框
        f = _font(50)
        tw = d.textlength(lab["big"], font=f)
        x, y = 54, 150
        d.rounded_rectangle((x - 22, y - 14, x + tw + 22, y + 72), 20, fill=(15, 17, 22, 178))
        d.text((x, y), lab["big"], font=f, fill=(255, 255, 255, 255))
    im.save(path)


PUNCH_ORANGE = "&H001A7AFF"   # ASS 顏色是 BGR：橘 (255,122,26)


def _punch_ass(voices, path):
    """逐段跳字字幕（2026-12-19 學無人機組裝片）：每次 1–3 個字、大寫粗體白字黑邊，每段挑一個字變橘色
    （有數字的字優先，否則最長、≥5 個字母的字）。時間照每句配音長度按字長分配。"""
    from .. import fonts
    ev = []
    for at, _, sec, text in voices:
        words = text.split()
        if not words:
            continue
        chunks, cur = [], []
        for w in words:
            cur.append(w)
            if len(cur) == 3 or w[-1] in ",.;:!?":
                chunks.append(cur)
                cur = []
        if cur:
            chunks.append(cur)
        weight = [sum(len(w) + 1 for w in c) for c in chunks]
        tot, t = sum(weight), float(at)
        for c, wt in zip(chunks, weight):
            d = sec * wt / tot
            hi = next((w for w in c if any(ch.isdigit() for ch in w)), None) or max(c, key=len)
            hi = hi if (any(ch.isdigit() for ch in hi) or len(hi.strip(",.;:!?")) >= 5) else None
            txt = " ".join((r"{\c" + PUNCH_ORANGE + "&}" + w.upper() + r"{\c&H00FFFFFF&}") if w is hi else w.upper() for w in c)
            ev.append((t, t + d, txt))
            t += d
    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
        "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: P,{fonts.FAMILY},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,7,3,2,70,70,330,1", "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ] + [f"Dialogue: 0,{assemble._ass_ts(a)},{assemble._ass_ts(b)},P,,0,0,0,,{x}" for a, b, x in ev]) + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(ass)


def _sfx(sound, d, log, seconds=None):
    """earshot 程式音效（同一句描述只做一次）。"""
    name = "".join(c if c.isalnum() else "_" for c in sound)[:40] + (f"_{seconds}s" if seconds else "") + ".wav"
    p = os.path.join(d, name)
    if not os.path.exists(p):
        cmd = ["earshot", "make", sound, "-o", p] + (["--dur", str(seconds)] if seconds else [])
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not os.path.exists(p):
            raise RuntimeError(f"音效「{sound}」做不出來：{(r.stderr or r.stdout)[-200:]}")
        log(f"音效：{sound}")
    return p


def _has_audio(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def _fps(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate",
                        "-of", "csv=p=0", path], capture_output=True, text=True).stdout.strip() or "24/1"
    n, d = (r.split("/") + ["1"])[:2]
    return round(float(n) / float(d or 1), 3)


def _loudnorm_af(wav, target=-14.0):
    """兩段式響度：先量 mix.wav，再用量到的數字做線性 loudnorm。
    單段 loudnorm 在 20 秒短片上常常不到目標（2026-12-21 四行程引擎重做只到 -16.0 LUFS，品管不過）。量不到就退回單段。"""
    base = f"loudnorm=I={target}:TP=-1.5:LRA=11"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", wav, "-af", base + ":print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr)
    if not m:
        return base
    j = json.loads(m.group(0))
    try:
        if float(j["input_i"]) < -60:  # 幾乎沒聲音：量的數字不可靠
            return base
    except ValueError:
        return base
    return (f"{base}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
            f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")


def _ff(args, flog):
    with open(flog, "a", encoding="utf-8") as f:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-y", *args], stdout=f, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 失敗，看 {flog}")


def _fit_voice(vo, window, work, log, i):
    """配音比時段長就稍微加快（最多 MAX_TEMPO），回傳實際用的檔案和秒數。"""
    sec = assemble.duration(vo)
    if sec <= window:
        return vo, sec
    k = sec / window
    if k > MAX_TEMPO:
        raise RuntimeError(f"第 {i + 1} 句配音 {sec:.1f} 秒，時段只有 {window:.1f} 秒（要加快 {k:.2f} 倍太多）：請縮短這句")
    out = os.path.join(work, f"vo{i:02d}_fit.wav")
    _ff(["-i", vo, "-filter:a", f"atempo={k:.4f}", out], os.path.join(work, "ffmpeg.log"))
    log(f"第 {i + 1} 句配音 {sec:.1f} 秒 > {window:.1f} 秒，加快 {k:.2f} 倍")
    return out, assemble.duration(out)


MUSIC_LEVEL = "acompressor=threshold=0.1:ratio=4:attack=20:release=400:makeup=2,dynaudnorm=f=400:g=9:m=8:p=0.9"   # 實測：水車 +11.7dB→平穩、彈珠起伏 11.7→3.9dB


def compose(t, render_mp4, voices, music, ep, work, log):
    """畫面＋鉤子＋標籤＋音軌 → final_9x16.mp4（＞48MB 會自動提高壓縮）。voices：[(at, 檔案, 秒數, 字)]。"""
    b = os.path.join(work, "build")
    os.makedirs(b, exist_ok=True)
    flog = os.path.join(b, "ffmpeg.log")
    hook = float((t.get("hook") or {}).get("seconds") or 0)
    rsec = assemble.duration(render_mp4)
    fps = _fps(render_mp4)        # 場景片渲 60 格（AI 工作室 _smooth.py），片尾跟著同格率才不會頓
    outro = t.get("outro") or {}
    osec = float(outro.get("seconds") or 0)
    total = round(rsec + hook + osec, 3)
    # 1. 畫面：放大到 1080×1920；有鉤子就先放最後 hook 秒
    inp = ["-i", render_mp4]
    if hook:
        flt = [f"[0:v]scale={W}:{H}:flags=lanczos:out_range=tv,setsar=1,format=yuv420p,split=2[va][vb]",
               f"[va]trim=start={rsec - hook}:end={rsec},setpts=PTS-STARTPTS[h]",
               "[vb]setpts=PTS-STARTPTS[m]", "[h][m]concat=n=2:v=1:a=0[v0]"]
    else:
        flt = [f"[0:v]scale={W}:{H}:flags=lanczos:out_range=tv,setsar=1,format=yuv420p[v0]"]   # 遊戲錄影是 full range（yuvj420p），轉成一般範圍
    labs = list(t.get("labels") or [])
    items = [(lab, t.get("label_style", "part")) for lab in labs]
    if hook and (t["hook"].get("text")):
        items.insert(0, ({"at": 0, "until": hook, "big": t["hook"]["text"]}, "hook"))
    cur = "v0"
    for i, (lab, style) in enumerate(items, 1):
        png = os.path.join(b, f"label{i:02d}.png")
        _label_png(lab, style, png)
        a, z = float(lab["at"]), float(lab["until"])
        fi = 0.0 if style == "hook" else 0.3
        inp += ["-loop", "1", "-t", str(total), "-i", png]
        fade = f"fade=t=in:st={a}:d={fi}:alpha=1," if fi else ""
        flt.append(f"[{i}:v]format=rgba,{fade}fade=t=out:st={max(a, z - 0.3)}:d=0.3:alpha=1[l{i}]")
        flt.append(f"[{cur}][l{i}]overlay=0:0:enable='between(t,{a},{z})'[v{i}]")
        cur = f"v{i}"
    n_in = len(items) + 1
    if osec:   # 片尾：最後一格的灰模版 → 分隔線從右滑到中間，左灰模、右成品，加行動呼籲
        clay = os.path.expanduser(outro["clay"])
        last = os.path.join(b, "last_frame.png")
        _ff(["-sseof", "-0.3", "-i", render_mp4, "-frames:v", "1", "-update", "1", last], flog)
        cta = os.path.join(b, "outro.png")
        _label_png({"cta": outro.get("cta", "")}, "outro", cta)
        inp += ["-loop", "1", "-t", str(osec), "-i", clay, "-loop", "1", "-t", str(osec), "-i", last,
                "-loop", "1", "-t", str(osec), "-i", cta]
        c, fi, ct = n_in, n_in + 1, n_in + 2
        n_in += 3
        flt += [f"[{c}:v]scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p,fps={fps}[oc]",
                f"[{fi}:v]scale={W}:{H}:flags=lanczos,setsar=1,format=yuv420p,fps={fps}[of]",
                f"[of][oc]blend=all_expr='if(lt(X,W-W/2*min(1,T/0.9)),B,A)'[ob]",
                f"[{ct}:v]format=rgba,fade=t=in:st=0.8:d=0.3:alpha=1[octa]",
                "[ob][octa]overlay=0:0:enable='gte(t,0.8)',format=yuv420p[oo]",
                f"[{cur}]trim=0:{rsec + hook},setpts=PTS-STARTPTS,format=yuv420p,fps={fps}[mm]", "[mm][oo]concat=n=2:v=1:a=0[vo]"]
        cur = "vo"
    # 2. 音軌：配樂＋旁白＋音效＋環境音
    # 配樂先壓縮＋慢速自動音量，鼓聲或段落突然變大會被抹平（2026-12-19 使用者：背景音樂要平穩、不要突然大聲）
    ainp, af, k = ["-i", music], [f"[0:a]atrim=0:{total},{MUSIC_LEVEL},afade=t=in:d=0.3,afade=t=out:st={total - 2.5}:d=2.5,"
                                  f"volume={t['music'].get('volume', 0.3)}[m]"], 0
    ev = [(at, p, 1.0) for at, p, _, _ in voices]
    # 遊戲實機錄影本身有遊戲音效：拿來當底（footage.native_audio 是音量，0＝不用），scenes.yaml 就不用再列 sfx
    fa = t.get("footage") or {}
    if fa and float(fa.get("native_audio", 1.0)) > 0 and _has_audio(render_mp4):
        ev.append((hook, render_mp4, float(fa.get("native_audio", 1.0))))
    sd = os.path.join(OUTPUT, "sfx", "shorts-pilot-scenes")
    os.makedirs(sd, exist_ok=True)
    for s in t.get("sfx") or []:
        p = _sfx(s["sound"], sd, log)
        ev += [(float(at), p, float(s.get("volume", 0.6))) for at in s["at"]]
    for j, (at, p, v) in enumerate(ev, 1):
        ms = int(at * 1000)
        ainp += ["-i", p]
        af.append(f"[{j}:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={v},adelay={ms}|{ms}[e{j}]")
    k = len(ev) + 1
    mix = "[m]" + "".join(f"[e{j}]" for j in range(1, k))
    amb = t.get("ambience")
    if amb:
        frm = float(amb["from"])
        p = _sfx(amb["sound"], sd, log, seconds=30)
        ln = total - frm
        ainp += ["-stream_loop", "-1", "-i", p]
        af.append(f"[{k}:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=0:{ln},afade=t=in:d=2,"
                  f"afade=t=out:st={max(0, ln - 2.5)}:d=2.5,volume={amb.get('volume', 0.5)},adelay={int(frm * 1000)}|{int(frm * 1000)}[amb]")
        mix += "[amb]"
        k += 1
    af.append(f"{mix}amix=inputs={k}:normalize=0,alimiter=limit=0.9,atrim=0:{total}[a]")
    wav = os.path.join(b, "mix.wav")
    _ff([*ainp, "-filter_complex", ";".join(af), "-map", "[a]", "-ar", "48000", wav], flog)
    raw = os.path.join(b, "raw.mp4")
    _ff([*inp, "-i", wav, "-filter_complex", ";".join(flt), "-map", f"[{cur}]", "-map", f"{n_in}:a",
         "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-af", _loudnorm_af(wav), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", str(total), raw], flog)
    # 3. 字幕：有旁白就照時段切句燒上去；沒有就只記開頭那句字（給品管和字幕軌）
    srt = os.path.join(work, "subs.srt")
    if voices:
        assemble.build_srt([(at, sec, text) for at, _, sec, text in voices], srt, lang="en")
    else:
        txt = (t.get("hook") or {}).get("text") or t["topic"]
        assemble.build_srt([(0.0, min(hook or 2.0, total), txt)], srt, lang="en")
    # 繁中可選字幕軌（上傳時另外加，不燒進畫面）：用範本寫好的翻譯；旁白被改過就沒有對應翻譯，跳過
    zh = os.path.join(work, "subs.zh-Hant.srt")
    if voices:
        tz = [n.get("zh") if n["text"] == text else None for n, (_, _, _, text) in zip(t["narration"], voices)]
        if all(tz):
            assemble.build_srt([(at, sec, z) for (at, _, sec, _), z in zip(voices, tz)], zh, lang="zh")
        else:
            log("旁白改過，沒有對應的中文翻譯：這支不加繁中字幕軌")
    elif (t.get("hook") or {}).get("zh"):
        assemble.build_srt([(0.0, min(hook or 2.0, total), t["hook"]["zh"])], zh, lang="zh")
    final = os.path.join(ep, "final_9x16.mp4")
    for crf in (20, 23, 26):
        src = raw
        if voices and t.get("captions") == "punch":
            ass = os.path.join(b, "punch.ass")
            _punch_ass(voices, ass)
            from .. import fonts
            _ff(["-i", raw, "-vf", f"ass='{ass}':fontsdir='{fonts.BURN_DIR}'", "-c:v", "libx264", "-crf", "17",
                 "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy", os.path.join(b, "subbed.mp4")], flog)
            src = os.path.join(b, "subbed.mp4")
        elif voices:
            assemble.burn_subs(raw, srt, os.path.join(b, "subbed.mp4"), b, flog)
            src = os.path.join(b, "subbed.mp4")
        _ff(["-i", src, "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
             "-c:a", "copy", "-movflags", "+faststart", final], flog)
        mb = os.path.getsize(final) / 1e6
        if mb < 48:
            break
        log(f"成品 {mb:.0f} MB 超過 48 MB，提高壓縮再做一次")
    _ff(["-ss", str(t.get("cover_at", 1.0)), "-i", final, "-frames:v", "1", "-q:v", "3", os.path.join(ep, "cover.jpg")], flog)
    return final, total


def make(sid, lines=None, day=None, log=print):
    """做一支場景片。回傳品管沒過的項目數（0＝全過）。"""
    from .run import LANGS, _collect, _episode_dir, _write_copy
    t = get(sid)
    lines = check_lines(t, lines)
    ep, assets, work, stage, stage_rel = _episode_dir(t["topic"], day)
    L = LANGS["en"]
    t0 = time.time()
    log(f"片型：Blender 程式場景「{t['menu']}」，{t['seconds']:.1f} 秒，旁白 {len(lines)} 句")

    # 1. 腳本（固定內容＋這次的旁白）
    script = {"topic": t["topic"], "lang": "en", "scene": sid, "hook": (t.get("hook") or {}).get("text") or (lines[0] if lines else t["topic"]),
              "beats": [{"narration": s} for s in lines], "youtube": dict(t["youtube"]), "instagram": dict(t["instagram"]),
              "sources": t.get("sources") or [], "music": {"tags": t["music"]["tags"], "bpm": t["music"]["bpm"]},
              "synthetic_realistic": bool(t.get("synthetic_realistic"))}
    with open(os.path.join(work, "script.json"), "w", encoding="utf-8") as f:
        json.dump(script, f, ensure_ascii=False, indent=2)

    # 2. 畫面
    if not t.get("ready", True):
        raise RuntimeError(f"變化版 {sid} 還不能做：{t.get('check')}")
    render_mp4, info = _render(sid, log, t)
    if t.get("variant") and t.get("variant_measure"):   # 正式渲染完再比一次：旁白不能講模擬沒發生的事
        from . import variants as V
        ok, why = V.verify(t, V.measured(t, TOOL))
        log(("✅ " if ok else "❌ ") + f"變化版量測：{why}")
        if not ok:
            raise RuntimeError(f"變化版 {sid} 渲染後的結果和文案對不上：{why}")

    # 3. 配音＋配樂（AI 工作室）
    names = [f"b{i:02d}" for i in range(len(lines))]
    vo_paths = [os.path.join(assets, "voice", "vo", f"{n}.wav") for n in names]
    music_path = os.path.join(assets, "music", "bgm.mp3")
    cache = BeatCache(ep, work, log)
    fp_vo = [fingerprint("vo", L["voice_model"], L["speaker"], L["instruct"], L["tts_lang"], s) for s in lines]
    fp_music = fingerprint("music", "ace-step", t["music"]["tags"], t["music"]["bpm"], round(t["seconds"]) + 3)
    need_vo = [(n, s) for n, s, p, f in zip(names, lines, vo_paths, fp_vo) if cache.need(p, f)]
    need_music = cache.need(music_path, fp_music)
    if need_vo or need_music:
        with studio.studio_session(log, need_comfy=need_music):
            if need_music:
                studio.music(t["music"]["tags"], t["music"]["bpm"], round(t["seconds"]) + 3, stage_rel, work, log)
            if need_vo:
                studio.voice(need_vo, assets, work, log, speaker=L["speaker"], instruct=L["instruct"], language=L["tts_lang"])
    _collect(stage, assets, "music")
    for p, f in zip(vo_paths + [music_path], fp_vo + [fp_music]):
        cache.done(p, f)
    cache.save()
    missing = [p for p in vo_paths + [music_path] if not os.path.exists(p)]
    if missing:
        raise RuntimeError(f"生成後還缺檔案：{missing[:3]}")
    win = windows(t)
    os.makedirs(os.path.join(work, "build"), exist_ok=True)
    # 每次唸的長度不一樣（VoxCPM2 實測同一句 3.1–3.9 秒）：太長的句子最多重配 RETAKES 次，
    # 舊檔留在 工作檔/build/；還是太長才停（引擎會請 Claude 縮短句子）
    for take in range(1, RETAKES + 1):
        long_ = [i for i, p in enumerate(vo_paths) if assemble.duration(p) > win[i] * MAX_TEMPO]
        if not long_:
            break
        log("第 " + "、".join(str(i + 1) for i in long_) + f" 句配音太長，重配（第 {take} 次）")
        for i in long_:
            shutil.move(vo_paths[i], os.path.join(work, "build", f"{names[i]}_long{take}.wav"))
        with studio.studio_session(log, need_comfy=False):
            # 一次唸 TAKES 個版本來挑：模型載入一次就好，短時段的句子一次重配常常還是太長
            studio.voice([(f"{names[i]}_t{k}", lines[i]) for i in long_ for k in range(TAKES)], assets, work, log,
                         speaker=L["speaker"], instruct=L["instruct"], language=L["tts_lang"], steady=False)
        off = studio.pitch_off([vo_paths[i][:-4] + f"_t{k}.wav" for i in long_ for k in range(TAKES)]) if L["tts_lang"] == "English" else {}
        for i in long_:
            # 塞得進時段的裡面挑音高最穩的；都塞不進就挑最短的
            def rank(p, i=i):
                d, o = assemble.duration(p), off.get(p)
                return (0, 99 if o is None else abs(o), d) if d <= win[i] * MAX_TEMPO else (1, d, 0)
            opts = sorted((vo_paths[i][:-4] + f"_t{k}.wav" for k in range(TAKES)), key=rank)
            shutil.move(opts[0], vo_paths[i])
            for p in opts[1:]:
                shutil.move(p, os.path.join(work, "build", f"{take}_{os.path.basename(p)}"))
    voices = []
    for i, (n, p) in enumerate(zip(t["narration"], vo_paths)):
        used, sec = _fit_voice(p, win[i], os.path.join(work, "build"), log, i)
        voices.append((float(n["at"]), used, sec, lines[i]))

    # 4. 合成
    final, total = compose(t, render_mp4, voices, music_path, ep, work, log)
    log(f"合成完成：{final}（{total:.1f} 秒，{os.path.getsize(final) / 1e6:.1f} MB）")

    # 5. 出處
    if t.get("footage"):
        prov = [{"file": render_mp4, "kind": "video-clip", "asset": f"game:{sid}",
                 "model": "Godot 遊戲實機錄影（自己開發的遊戲）", "license": "own-work", "fingerprint": info["fingerprint"]}]
    else:
        prov = [{"file": os.path.relpath(render_mp4, OUTPUT), "kind": "video-clip", "asset": f"scene:{t['base']}",
                 "model": f"Blender（AI 工作室 tools/3d/scenes/{t['base']}，程式建模）", "license": "MIT",
                 "fingerprint": info["fingerprint"], **({"variant": t["variant"], "params": t["params"],
                                                        "measured": t.get("measured")} if t.get("variant") else {})}]
    prov += [dict(a) for a in t.get("assets") or []]
    prov += [{"file": os.path.relpath(p, ep), "kind": "voice", "model": L["voice_model"], "license": "Apache-2.0",
              "speaker": L["speaker"]} for p in vo_paths]
    prov.append({"file": os.path.relpath(music_path, ep), "kind": "music", "model": "ace-step-1.5", "license": "MIT",
                 "tags": t["music"]["tags"]})
    if t.get("sfx") or t.get("ambience"):
        prov.append({"file": "sfx/shorts-pilot-scenes", "kind": "sfx", "model": "earshot（程式音效）", "license": "MIT"})
    prov.append({"file": "工作檔/subs.ass", "kind": "subtitle-font", "model": "Noto Sans TC Bold", "license": "OFL-1.1",
                 "source": "https://github.com/google/fonts/tree/main/ofl/notosanstc"})
    with open(os.path.join(work, "provenance.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": t["topic"], "scene": sid, "created": dt.datetime.now().isoformat(timespec="seconds"),
                   "assets": prov, "brain": "none（固定文案）"}, f, ensure_ascii=False, indent=2)

    # 6. 發佈資料（AI 標示一律「是」，見 run.py 的政策）
    from ..engine import channels as _ch
    pub = {"youtube": {**t["youtube"], "categoryId": _ch.category(t.get("channel")) if t.get("channel") else "27", "privacyStatus": "private", "containsSyntheticMedia": True,
                       "aiStyleRealistic": script["synthetic_realistic"], "selfDeclaredMadeForKids": False,
                       "hasPaidProductPlacement": False, "defaultLanguage": "en", "defaultAudioLanguage": "en"},
           "instagram": t["instagram"], "sources": t.get("sources") or []}
    with open(os.path.join(work, "publish.json"), "w", encoding="utf-8") as f:
        json.dump(pub, f, ensure_ascii=False, indent=2)
    _write_copy(ep, script, pub)

    # 7. 品管
    results = qc.run(ep, work, script, prov, lang="en", pub=pub)
    with open(os.path.join(work, "qc.json"), "w", encoding="utf-8") as f:
        json.dump([{"check": c, "ok": ok, "detail": d} for c, ok, d in results], f, ensure_ascii=False, indent=2)
    for c, ok, d in results:
        log(("✅ " if ok else "❌ ") + f"{c}：{d}")
    bad = sum(1 for _, ok, _ in results if not ok)
    log(f"完成，{time.time() - t0:.0f} 秒。成品：{final}（品管 {len(results) - bad}/{len(results)} 通過）")
    shutil.rmtree(stage, ignore_errors=True)
    return 0 if bad == 0 else 1
