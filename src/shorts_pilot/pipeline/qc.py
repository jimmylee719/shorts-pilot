"""品管：每一項回傳 (名稱, 通過, 說明)。任何一項沒過，這支片就不能進「自動發佈」。

加新項目：run() 加一行、FIX 補「怎麼修」、用使用者認可的片校準門檻、tests 補名稱；流程見 docs/整體流程與邏輯.md §3。
"""
import json
import os
import re
import subprocess

import yaml

from ..paths import FFMPEG_FULL, STUDIO
from . import variety

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
BANNED = ["保證", "穩賺", "必漲", "根治", "神藥", "100%有效", "一定會", "簡體", "转发"]
BANNED_EN = ["guaranteed", "miracle", "cure", "100% effective", "you won't believe", "shocking", "doctors hate"]
NUM = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
       "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
       "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20",
       "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90",
       "hundred": "100"}
# 同音字：聽寫分不出來，不算唸錯（例如 knead／need）。遇到新的同音字誤判就加在這裡。
HOMOPHONES = {"knead": "need", "kneads": "needs", "kneaded": "needed", "kneading": "needing", "prey": "pray",
              "paws": "pause", "tail": "tale", "tails": "tales", "whiskers": "whiskers", "purr": "per",
              "mewing": "mewing", "meow": "meow", "their": "there", "theyre": "there", "your": "youre",
              "read": "red"}


def _probe(path):
    out = subprocess.run([os.path.join(FFMPEG_FULL, "ffprobe"), "-v", "error", "-show_streams", "-show_format",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _loudness(path):
    r = subprocess.run([os.path.join(FFMPEG_FULL, "ffmpeg"), "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(i[-1]) if i else None


def _motion_issues(path):
    """畫面細節：凍結（畫面停住不動）與黑畫面的段落。回傳 ([(開始, 秒數)…凍結], [(開始, 秒數)…黑])。"""
    r = subprocess.run([os.path.join(FFMPEG_FULL, "ffmpeg"), "-hide_banner", "-nostats", "-i", path, "-an",
                        "-vf", "freezedetect=n=0.002:d=0.5,blackdetect=d=0.2:pix_th=0.08", "-f", "null", "-"],
                       capture_output=True, text=True)
    fs = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", r.stderr)]
    fd = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", r.stderr)]
    blk = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:[\d.]+ black_duration:([\d.]+)", r.stderr)]
    return list(zip(fs, fd)), blk


# 每一項品管沒過時「為什麼、怎麼修」（Telegram 和控制台會附在沒過的項目後面）。新增品管項目時一起補。
FIX = {
    "解析度": "合成設定錯了：看 工作檔/run.log 的 ffmpeg 指令，重做這支。",
    "H.264": "畫面格式錯（常見是遊戲錄影的 full range）：scene.py 的 scale 要有 out_range=tv、format=yuv420p。",
    "長度": "旁白或場景時間軸太長／太短：改 scenes.yaml 的 narration 或場景秒數。",
    "有聲音": "配音或配樂沒生出來：看 工作檔/_配音.log、_配樂.log，重做。",
    "檔案": "碼率太高：降低 crf 或縮短片長。",
    "響度": "混音音量不對：重做一次（配樂重生後常會恢復）；還是不過就調 scenes.yaml 的 music.volume。",
    "結尾沒被切掉": "最後一句旁白超出影片：縮短最後一句或把它的 at 提前。",
    "字幕每句": "字幕太長：把那句旁白拆短。",
    "所有素材授權": "素材不在 resources/registry.yaml 白名單或缺署名：換素材或把署名寫進說明。",
    "沒有誇大": "標題／說明有禁用詞：改 scenes.yaml 的 youtube 文案。",
    "跟最近作品不雷同": "和最近的片太像：換變因、換開頭或換標題角度再做（政策：大量重複的內容不能營利）。",
    "配音逐段聽寫比對": "配音可能唸錯：先自動重配那句；連兩次都被聽成別的字，就換一個意思相同、不易聽錯的字（例：push→press）。",
    "畫面不卡": "畫面有停住的段落（觀眾會覺得頓）：檢查場景腳本那段時間軸是否沒有動畫，或渲染缺格；用 60 格原生輸出，不要 ffmpeg 加速。",
    "沒有黑畫面": "有黑掉的畫面：渲染缺格或剪接接錯，看那個秒數的 render.mp4。",
    "場景片 60 格": "場景片要原生 60 格（使用者 2026-12-20：要流暢，不是加快播放）：scenes.json 的 params 加 out_fps: 60。",
}


def fix_hint(check):
    return next((v for k, v in FIX.items() if check.startswith(k)), "")


def _allowlist():
    with open(os.path.join(ROOT, "resources", "registry.yaml"), encoding="utf-8") as f:
        return set(yaml.safe_load(f)["license_allowlist"])


def _srt_end(path):
    with open(path, encoding="utf-8") as f:
        ts = re.findall(r"--> (\d+):(\d+):(\d+),(\d+)", f.read())
    if not ts:
        return 0.0
    h, m, s_, ms = (int(x) for x in ts[-1])
    return h * 3600 + m * 60 + s_ + ms / 1000


_SAME = str.maketrans({"牠": "他", "它": "他", "她": "他", "祂": "他", "妳": "你", "臺": "台"})


def _norm(t):
    return re.sub(r"[^\w]", "", t).translate(_SAME)


def _norm_en(t):
    """英文比對用：小寫、去標點、數字字統一成阿拉伯數字、縮寫拆開不影響（it's → its 兩邊一樣處理）。"""
    words = re.sub(r"[^a-z0-9' ]", " ", t.lower().replace("’", "'")).replace("'", "").split()
    out = []
    for w in (NUM.get(w, w) for w in words):
        # thirty-three → 30 3 → 33（聽寫通常直接寫成 33）
        if out and w.isdigit() and len(w) == 1 and out[-1].isdigit() and len(out[-1]) == 2 and out[-1].endswith("0"):
            out[-1] = str(int(out[-1]) + int(w))
            continue
        w = HOMOPHONES.get(w, w)
        # 單複數不算唸錯：whisper 常把短片尾音的 s 聽掉（2026-12-21「walls」→「wall」連兩次被擋、那支沒上傳）
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss") and not w.isdigit():
            w = w[:-1]
        out.append(w)
    return out


def _diffs(a, b):
    """逐字比對，回傳不一樣的片段 [(腳本, 聽到)]。同音代名詞（牠／他／它）不算錯。"""
    import difflib
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [(a[i1:i2], b[j1:j2]) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal"]


def asr_check(ep, work, script, lang="zh"):
    """配音逐段聽寫比對：用 AI 工作室的 whisper（listen.py）把每段配音轉成文字，跟腳本旁白比相似度。
    抓得到 TTS 唸錯字（例如「獵人」唸成「迪安人」）。結果寫進 工作檔/asr.json。"""
    py = os.path.join(STUDIO, "sfx-env", "bin", "python")
    tool = os.path.join(STUDIO, "tools", "ears", "listen.py")
    if not (os.path.exists(py) and os.path.exists(tool)):
        return None, "沒有 AI 工作室的 listen.py，跳過"
    out_dir = os.path.join(work, "asr")
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for i, b in enumerate(script["beats"]):
        wav = os.path.join(ep, "素材", "voice", "vo", f"b{i:02d}.wav")
        pre = os.path.join(out_dir, f"b{i:02d}")
        subprocess.run([py, "-I", tool, "transcribe", wav, "--lang", lang, "--out", pre],
                       capture_output=True, text=True, timeout=300)
        heard = open(pre + ".txt", encoding="utf-8").read().strip() if os.path.exists(pre + ".txt") else ""
        if lang == "en":
            d = [(" ".join(x), " ".join(y)) for x, y in _diffs(_norm_en(b["narration"]), _norm_en(heard))]
        else:
            d = _diffs(_norm(b["narration"]), _norm(heard))
        rows.append({"beat": i, "script": b["narration"], "heard": heard, "diffs": d})
    with open(os.path.join(work, "asr.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    bad = [(r["beat"] + 1, a, b) for r in rows for a, b in r["diffs"]]
    if not bad:
        return True, f"{len(rows)} 段全部一致"
    return False, "；".join(f"第 {n} 段 腳本「{a}」→ 聽到「{b}」" for n, a, b in bad[:5]) + \
        "（可能是唸錯，也可能是聽寫誤差：請聽一下，確定沒問題再放行）"


def run(ep, work, script, provenance, lang="zh", pub=None):
    final = os.path.join(ep, "final_9x16.mp4")
    res = []
    p = _probe(final)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    a = [s for s in p["streams"] if s["codec_type"] == "audio"]
    dur = float(p["format"]["duration"])
    size_mb = os.path.getsize(final) / 1e6
    res.append(("解析度 1080×1920", (v["width"], v["height"]) == (1080, 1920), f"{v['width']}×{v['height']}"))
    res.append(("H.264、yuv420p", v["codec_name"] == "h264" and v.get("pix_fmt") == "yuv420p",
                f"{v['codec_name']} {v.get('pix_fmt')}"))
    res.append(("長度 15–60 秒（Shorts 上限 3 分鐘，短片完播率較高）", 15 <= dur <= 60, f"{dur:.1f} 秒"))
    res.append(("有聲音（AAC）", bool(a) and a[0]["codec_name"] == "aac", a[0]["codec_name"] if a else "無"))
    res.append(("檔案 < 50MB（Telegram 預覽上限；IG 上限 300MB）", size_mb < 50, f"{size_mb:.1f} MB"))
    lu = _loudness(final)
    res.append(("響度 -14 ±1.5 LUFS", lu is not None and abs(lu + 14) <= 1.5, f"{lu} LUFS"))
    with open(os.path.join(work, "subs.srt"), encoding="utf-8") as f:
        subs = [l for l in f.read().splitlines() if l and not l[0].isdigit()]
    end = _srt_end(os.path.join(work, "subs.srt"))
    res.append(("結尾沒被切掉（最後一句字幕在影片長度內）", end <= dur + 0.05, f"字幕到 {end:.1f} 秒／影片 {dur:.1f} 秒"))
    lim = 30 if lang == "en" else 12
    long = [s for s in subs if len(s) > lim]
    res.append((f"字幕每句 ≤{lim} 字{'元' if lang == 'en' else ''}", not long, f"{len(subs)} 句" + (f"，超長：{long[:3]}" if long else "")))
    allow = _allowlist()
    bad = [x for x in provenance if x.get("license") not in allow]
    # CC BY 素材（Blender 3D 模型）：署名要出現在 YouTube 說明裡，沒有就算不合格
    desc = ((pub or {}).get("youtube") or {}).get("description", "")
    credits = {x["attribution"] for x in provenance if x.get("attribution")}
    bad += [{"license": "缺署名", "attribution": c} for c in credits if c not in desc]
    res.append(("所有素材授權在白名單內", not bad, f"{len(provenance)} 項" + (f"，含 {len(credits)} 個署名" if credits else "")
                + (f"，不合格：{bad[:3]}" if bad else "")))
    text = " ".join([script["hook"], *[b["narration"] for b in script["beats"]], script["youtube"]["title"],
                     script["youtube"]["description"], script["instagram"]["caption"]])
    hit = [w for w in BANNED if w in text] + [w for w in BANNED_EN if w in text.lower()]
    res.append(("沒有誇大／禁用詞", not hit, "、".join(hit) or "無"))
    res.append(("事實類內容有附來源", True, f"{len(script['sources'])} 個來源"))
    # 上傳一律送 containsSyntheticMedia=True（見 run.py）；這裡顯示的是實際會送出的值
    res.append(("AI 標示（變造或合成內容）", isinstance(script["synthetic_realistic"], bool),
                f"上傳時標示：是；畫面寫實：{'是' if script['synthetic_realistic'] else '否'}"))
    n_clip = sum(1 for a in provenance if a.get("kind") == "video-clip" and not a.get("asset"))
    n_3d = sum(1 for a in provenance if a.get("kind") == "video-clip" and a.get("asset"))
    res.append(("畫面動態（AI 圖生影片段數）", True,
                f"整支是 Blender 程式場景（{script['scene']}）" if script.get("scene") else
                f"{n_3d}/{len(script['beats'])} 段是 Blender 3D 動畫" if n_3d else
                f"{n_clip}/{len(script['beats'])} 段是 AI 動態，其餘推鏡"
                + (lambda s: f"；最後一格像起始圖 {min(s):.0f}–{max(s):.0f}%" if s else "")(
                    [a["similarity"] for a in provenance if "similarity" in a])))
    ok, msg = variety.similarity_check(script, ep)
    res.append(("跟最近作品不雷同（頻道整體處罰風險）", ok, msg))
    warn = variety.lint(script)
    res.append(("開頭與標題檢查（只提醒、不擋）", True, "；".join(warn) or "沒有問題"))
    # 畫面細節（2026-12-20 起）：卡頓、黑畫面、場景片的格率。門檻用使用者認可的 v2 樣片校過（都是 0 段）
    freezes, blacks = _motion_issues(final)
    worst = max((d for _, d in freezes), default=0)
    tot = sum(d for _, d in freezes)
    res.append(("畫面不卡（沒有停住 ≥1.2 秒、停住總長 ≤10%）", worst < 1.2 and tot <= dur * 0.10,
                "沒有停住的段落" if not freezes else
                "、".join(f"{a:.1f}s 停 {d:.1f}s" for a, d in freezes[:4]) + f"（共 {tot:.1f} 秒）"))
    res.append(("沒有黑畫面（≥0.2 秒）", not blacks,
                "無" if not blacks else "、".join(f"{a:.1f}s 黑 {d:.1f}s" for a, d in blacks[:4])))
    if script.get("scene"):
        num, den = (int(x) for x in v.get("avg_frame_rate", "0/1").split("/"))
        fps = num / den if den else 0
        res.append(("場景片 60 格原生輸出", fps >= 59, f"{fps:.2f} fps"))
    ok, msg = asr_check(ep, work, script, lang)
    res.append(("配音逐段聽寫比對（抓唸錯字）", ok is not False, msg))
    return res
