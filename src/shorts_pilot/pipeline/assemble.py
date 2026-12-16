"""合成：每段用 AI 動態片段（圖生影片），沒有就用圖片做推鏡／平移 → 1080×1920 30fps；
旁白＋配樂（自動壓低）→ 響度 -14 LUFS；字幕燒入。"""
import json
import math
import os
import re
import subprocess

from ..paths import FFMPEG_FULL
from .. import fonts

W, H, FPS = 1080, 1920, 30
GAP = 0.25          # 每段旁白後的停頓（秒）
TAIL = 0.8          # 最後一段多留的時間
SUB_MAX = 12        # 中文：每句字幕最多幾個字（直式一行放得下）
SUB_MAX_EN = 26     # 英文：每句字幕最多幾個字元（約 3–5 個字，短影音常見的跳字幕節奏）
FF = os.path.join(FFMPEG_FULL, "ffmpeg")
FP = os.path.join(FFMPEG_FULL, "ffprobe")


def duration(path):
    out = subprocess.run([FP, "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
                         capture_output=True, text=True, check=True).stdout
    return float(json.loads(out)["format"]["duration"])


def _ff(args, log_path):
    r = subprocess.run([FF, "-hide_banner", "-y", *args], capture_output=True, text=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(" ".join(args)[:2000] + "\n" + r.stderr[-4000:] + "\n\n")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 失敗，看 {log_path}")


MOTIONS = {
    # zoompan 表達式：on＝目前格數，N＝總格數（由程式代入）。幅度 18%，推鏡同時帶一點平移，比較像在拍
    "zoom_in":  ("1+0.18*on/{N}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "zoom_out": ("1.18-0.18*on/{N}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
    "pan_left": ("1.18", "(iw-iw/zoom)*(1-on/{N})", "ih/2-(ih/zoom/2)"),
    "pan_right": ("1.18", "(iw-iw/zoom)*on/{N}", "ih/2-(ih/zoom/2)"),
    "pan_up":   ("1.18", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*(1-on/{N})"),
    "pan_down": ("1.18", "iw/2-(iw/zoom/2)", "(ih-ih/zoom)*on/{N}"),
    "zoom_in_left": ("1+0.18*on/{N}", "(iw-iw/zoom)*(0.7-0.4*on/{N})", "ih/2-(ih/zoom/2)"),
    "zoom_in_right": ("1+0.18*on/{N}", "(iw-iw/zoom)*(0.3+0.4*on/{N})", "ih/2-(ih/zoom/2)"),
}
KB_CYCLE = ["zoom_in", "pan_right", "zoom_out", "zoom_in_left", "pan_up", "zoom_in_right", "pan_left", "zoom_out"]
CLIP_FPS = 24           # FastWan 輸出 24fps
CLIP_MAX_STRETCH = 1.5  # 片段比該段短時，最多放慢 1.5 倍，再不夠就停在最後一格
LOCK_DROP = 6           # color_lock 會丟掉開頭跳色的 6 格，生成時先多做這幾格


def segment(img, seconds, motion, out, log_path):
    n = max(1, round(seconds * FPS))
    z, x, y = (s.format(N=n) for s in MOTIONS.get(motion, MOTIONS["zoom_in"]))
    # 先放大到 2 倍再 zoompan，推鏡才不會抖
    vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS},format=yuv420p")
    _ff(["-loop", "1", "-i", img, "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-preset", "medium",
         "-crf", "18", "-r", str(FPS), out], log_path)


def clip_frames(seconds, slow=1.0):
    """該段要幾格 AI 片段：24fps、4 的倍數＋1、33～121 格（最多 5 秒；更長的段落靠放慢補）。
    slow>1 的段落少做一些格數，合成時再補格放慢；另外多做 LOCK_DROP 格給顏色鎖定丟掉。"""
    n = max(33, min(121, math.ceil(seconds / max(1.0, slow) * CLIP_FPS) + LOCK_DROP))
    return n + (1 - n) % 4


def clip_segment(clip, seconds, out, log_path, slow=1.0):
    """AI 動態片段 → 放大到 1080×1920、30fps、剛好該段長度（短了先放慢，再不夠就停在最後一格）。
    slow：腳本指定這段要放慢幾倍（例如摸貓 1.5）。"""
    src = duration(clip)
    stretch = min(CLIP_MAX_STRETCH, max(1.0, slow, seconds / src))
    hold = max(0.0, seconds - src * stretch)
    # 放慢時用動態補格（minterpolate），不是重複格子：2026-12-16 摸貓實測放慢 1.5 倍乾淨、不變形
    slow = (f"minterpolate=fps={CLIP_FPS * stretch:.3f}:mi_mode=mci:mc_mode=aobmc:vsbmc=1,"
            if stretch > 1.01 else "")
    vf = (f"{slow}setpts={stretch:.4f}*PTS,scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},"
          f"unsharp=5:5:0.6,fps={FPS},tpad=stop_mode=clone:stop_duration={hold + 0.1:.3f},format=yuv420p")
    _ff(["-i", clip, "-an", "-vf", vf, "-frames:v", str(round(seconds * FPS)), "-c:v", "libx264",
         "-preset", "medium", "-crf", "18", "-r", str(FPS), out], log_path)


def beat_seconds(voice_path, i, n):
    """第 i 段畫面要多長：旁白長度＋停頓（最後一段多留一點）。"""
    return duration(voice_path) + (TAIL if i == n - 1 else GAP)


def split_subs_en(text):
    """英文：先依句讀切，再按字組成 ≤SUB_MAX_EN 字元的短句；保留撇號（don't）。"""
    out = []
    text = re.sub(r"\s*[—–]\s*", ", ", text.strip())
    for p in re.split(r"(?<=[.!?;:,])\s+", text):
        cur = ""
        for w in p.split():
            w2 = w.strip(".,!?;:—\"“”")
            if not w2:
                continue
            if cur and len(cur) + 1 + len(w2) > SUB_MAX_EN:
                out.append(cur)
                cur = w2
            else:
                cur = f"{cur} {w2}".strip()
        if cur:
            if out and len(cur) <= 6 and len(out[-1]) + 1 + len(cur) <= SUB_MAX_EN + 4:
                out[-1] += " " + cur  # 只剩一個短字就併回上一句，避免單字閃一下
            else:
                out.append(cur)
    return out


def split_subs(text, lang="zh"):
    """依標點切句、去掉句尾標點；超過 SUB_MAX 字平均切開。英文改用 split_subs_en。"""
    if lang == "en":
        return split_subs_en(text)
    parts = [p.strip() for p in re.split(r"[，。！？、；：,.!?;:…—「」『』（）()\"]+", text) if p.strip()]
    out = []
    for p in parts:
        k = math.ceil(len(p) / SUB_MAX)
        step = math.ceil(len(p) / k)
        out += [p[i:i + step] for i in range(0, len(p), step)]
    return out


def _ts(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def build_srt(beats_timing, path, lang="zh"):
    """beats_timing: [(start, voice_seconds, narration)]。字幕時間依字數比例分配在該段旁白內。"""
    lines, idx = [], 1
    for start, vsec, text in beats_timing:
        chunks = split_subs(text, lang)
        total = sum(len(c) for c in chunks) or 1
        t = start
        for c in chunks:
            d = vsec * len(c) / total
            lines.append(f"{idx}\n{_ts(t)} --> {_ts(t + d)}\n{c}\n")
            idx += 1
            t += d
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return idx - 1


def _ass_ts(t):
    cs = round(t * 100)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _srt_events(path):
    def sec(x):
        h, m, rest = x.split(":")
        s, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000
    with open(path, encoding="utf-8") as f:
        blocks = f.read().strip().split("\n\n")
    for b in blocks:
        lines = b.splitlines()
        t0, t1 = [x.strip() for x in lines[1].split("-->")]
        yield sec(t0), sec(t1), "\\N".join(lines[2:])


def burn_subs(src, srt, dst, work, flog):
    """用 Noto Sans TC 粗體燒字幕（樣式比照 AI 工作室 burn_subs.py：淡黃字、半透明底框）。"""
    if not fonts.ready():
        raise RuntimeError("字幕字型還沒裝：執行 shorts-pilot fonts")
    k = H / 1080
    size, pad, side, bottom = round(int(46 * k) * 1.25), int(12 * k), int(60 * k), int(230 * k)
    ass = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2",
        "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding",
        f"Style: ZH,{fonts.FAMILY},{size},&H00A0ECFF,&H00FFFFFF,&H6A000000,&H6A000000,-1,0,0,0,100,100,0,0,3,"
        f"{pad},0,2,{side},{side},{bottom},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ] + [f"Dialogue: 0,{_ass_ts(a)},{_ass_ts(b)},ZH,,0,0,0,,{t}" for a, b, t in _srt_events(srt)]) + "\n"
    ass_path = os.path.join(work, "subs.ass")
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(ass)
    if "'" in ass_path + fonts.BURN_DIR:
        raise RuntimeError("路徑裡不能有單引號（ffmpeg 濾鏡會讀錯）")
    _ff(["-v", "verbose", "-i", src, "-vf", f"ass='{ass_path}':fontsdir='{fonts.BURN_DIR}'",
         "-map", "0:v", "-map", "0:a?", "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
         "-c:a", "copy", "-movflags", "+faststart", dst], flog)


def assemble(ep, workdir, beats, images, voices, music_path, log, lang="zh", clips=None, clip_kind="AI 動態"):
    """beats：script 的 beats；images、voices：每段對應的檔案路徑；clips：每段的 AI 動態片段（沒有就用推鏡）。
    成品與封面放 ep，中間檔放 workdir。"""
    work = os.path.join(workdir, "build")
    os.makedirs(work, exist_ok=True)
    flog = os.path.join(work, "ffmpeg.log")
    timing, segs, t, n_clip = [], [], 0.0, 0
    clips = clips or [None] * len(beats)
    for i, (b, img, vo, clip) in enumerate(zip(beats, images, voices, clips)):
        vsec = duration(vo)
        seg_sec = beat_seconds(vo, i, len(beats))
        use_clip = bool(clip and os.path.exists(clip))
        seg = os.path.join(work, f"seg{i:02d}_{'clip' if use_clip else 'kb'}.mp4")
        # 快取的畫面片段長度要跟這次的旁白對得上（重做配音後長度會變），對不上就重做
        src = clip if use_clip else img
        stale = os.path.exists(seg) and os.path.getmtime(src) > os.path.getmtime(seg)  # 素材重做過就重剪
        if stale or not os.path.exists(seg) or abs(duration(seg) - round(seg_sec * FPS) / FPS) > 0.05:
            if use_clip:
                clip_segment(clip, seg_sec, seg, flog, slow=float(b.get("slow") or 1.0))
            else:
                segment(img, seg_sec, b.get("motion", KB_CYCLE[i % len(KB_CYCLE)]), seg, flog)
        n_clip += use_clip
        timing.append((t, vsec, b["narration"]))
        segs.append((seg, vo, seg_sec))
        t += seg_sec
    total = t
    log(f"畫面完成：{len(segs)} 段（{clip_kind} {n_clip} 段、推鏡 {len(segs) - n_clip} 段），共 {total:.1f} 秒")

    # 畫面串接
    lst = os.path.join(work, "segs.txt")
    with open(lst, "w") as f:
        f.writelines(f"file '{s}'\n" for s, _, _ in segs)
    video = os.path.join(work, "video.mp4")
    _ff(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", video], flog)

    # 旁白：每段補靜音到該段長度再串接
    ins, flt = [], []
    for i, (_, vo, sec) in enumerate(segs):
        ins += ["-i", vo]
        flt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{sec:.3f}[v{i}]")
    flt.append("".join(f"[v{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=0:a=1[vo]")
    vo_all = os.path.join(work, "voice.wav")
    _ff([*ins, "-filter_complex", ";".join(flt), "-map", "[vo]", vo_all], flog)

    # 配樂：循環補滿、旁白出現時自動壓低、整體響度 -14 LUFS
    mix = os.path.join(work, "mix.wav")
    if music_path and os.path.exists(music_path):
        fc = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,aloop=loop=-1:size=2e9,atrim=0:{total:.3f},"
              f"volume=-14dB,afade=t=in:d=0.5,afade=t=out:st={max(0, total - 1.2):.3f}:d=1.2[m];"
              f"[0:a]asplit=2[vo1][vo2];"
              f"[m][vo1]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=350[md];"
              f"[vo2][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[out]")
        _ff(["-i", vo_all, "-i", music_path, "-filter_complex", fc, "-map", "[out]", "-ar", "48000", mix], flog)
    else:
        _ff(["-i", vo_all, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", mix], flog)

    nosub = os.path.join(work, "nosub.mp4")
    _ff(["-i", video, "-i", mix, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
         "-shortest", "-movflags", "+faststart", nosub], flog)

    srt = os.path.join(workdir, "subs.srt")
    n = build_srt(timing, srt, lang)
    log(f"字幕 {n} 句")
    final = os.path.join(ep, "final_9x16.mp4")
    burn_subs(nosub, srt, final, work, flog)

    cover = os.path.join(ep, "cover.jpg")
    _ff(["-ss", "0.5", "-i", final, "-frames:v", "1", "-q:v", "2", cover], flog)
    return final, timing
