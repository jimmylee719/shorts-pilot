"""呼叫 AI 工作室（~/ai-studio）的既有腳本。負責：工作室鎖、暫停 Argus（設定有開時）、卸載 Ollama 模型、開關 ComfyUI。"""
import contextlib
import json
import os
import subprocess
import time
import urllib.request

from ..paths import STUDIO, OUTPUT, DATA, FFMPEG_FULL

COMFY = "http://127.0.0.1:8188"


def _comfy_up():
    try:
        urllib.request.urlopen(COMFY + "/system_stats", timeout=2)
        return True
    except OSError:
        return False


def wait_comfy_idle(log, max_wait=3600):
    """ComfyUI 是共用的：別的工作（例如另一個 session 在做影片）還在跑時，先等它做完再送我們的工作。
    不能直接送：生圖腳本等太久會呼叫 /interrupt，會把別人正在跑的工作中斷掉。"""
    t, told, down_since = time.time(), False, None
    while True:
        try:
            q = json.load(urllib.request.urlopen(COMFY + "/queue", timeout=5))
            busy = len(q.get("queue_running", [])) + len(q.get("queue_pending", []))
        except OSError:
            busy = -1  # 別人把 ComfyUI 關掉或重開中：等它回來
        down_since = (down_since or time.time()) if busy == -1 else None
        if down_since and time.time() - down_since > 300:
            raise RuntimeError("ComfyUI 停掉超過 5 分鐘沒回來（可能被別的工作關掉了），請重跑 make")
        if not busy:
            if told:
                log(f"ComfyUI 空出來了（等了 {time.time() - t:.0f} 秒），開始我們的工作")
            return
        if not told:
            log(f"ComfyUI 正在跑別的工作（{'重開中' if busy < 0 else f'{busy} 個'}），先等它做完，最多等 {max_wait // 60} 分鐘")
            told = True
        if time.time() - t > max_wait:
            raise RuntimeError("ComfyUI 一直被別的工作佔用，已放棄（沒有中斷別人的工作）")
        time.sleep(10)


def _free_comfy(log):
    """ComfyUI 官方的 /free：卸載已載入的模型、釋放記憶體，不關掉程式、不動使用者的畫布。"""
    try:
        req = urllib.request.Request(COMFY + "/free", data=json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10)
        log("ComfyUI 保留不關；已請它卸載模型、釋放記憶體")
    except Exception as e:  # 釋放失敗不影響成品
        log(f"請 ComfyUI 釋放記憶體失敗（不影響成品）：{e}")


def unload_ollama(log):
    """16GB 不能同時放 ComfyUI 和 9b：卸載 Ollama 目前載入的所有模型。"""
    try:
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return
    for line in ps.splitlines()[1:]:
        if line.strip():
            name = line.split()[0]
            subprocess.run(["ollama", "stop", name], capture_output=True, timeout=30)
            log(f"已卸載 Ollama 模型 {name}（Argus 下次回話會自動重新載入）")


@contextlib.contextmanager
def studio_session(log, need_comfy=True):
    """拿生成鎖（拿不到就排隊等，見 gate.py）→ 暫停 Argus（設定有開時，見 argus.py）→ 卸載 Ollama → 開 ComfyUI；
    結束時若是我們開的就關掉，Argus 開回來。"""
    from . import gate
    os.makedirs(DATA, exist_ok=True)
    with gate.hold(log):
        yield from _session(log, need_comfy)


def _session(log, need_comfy):
    from . import argus
    started, paused = False, False
    try:
        paused = argus.pause(log)
        unload_ollama(log)
        if need_comfy and not _comfy_up():
            logf = open(os.path.join(STUDIO, "logs", "comfyui.log"), "a")
            subprocess.Popen([os.path.join(STUDIO, "scripts", "start-comfyui.sh"), "--disable-auto-launch"],
                             stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
            started = True
            for _ in range(120):
                if _comfy_up():
                    break
                time.sleep(1)
            else:
                raise RuntimeError("ComfyUI 兩分鐘內沒有啟動，看 ~/ai-studio/logs/comfyui.log")
            log("ComfyUI 已啟動")
        yield
    finally:
        if started:
            subprocess.run([os.path.join(STUDIO, "scripts", "comfyui-close.sh")], capture_output=True, timeout=60)
            log("ComfyUI 已關閉，記憶體已釋放")
        elif need_comfy and _comfy_up():
            _free_comfy(log)  # 使用者自己開著的 ComfyUI 不關，只請它卸載模型、釋放記憶體
        if paused:
            argus.resume(log)


def _run(py, script, jobs, workdir, log, label, env_output=None):
    jobfile = os.path.join(workdir, f"_{label}_jobs.json")
    with open(jobfile, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=1)
    env = dict(os.environ)
    if env_output:
        env["AI_OUTPUT"] = env_output
    if script.startswith("gen-") and "voice" not in script:  # 生圖、配樂走 ComfyUI
        wait_comfy_idle(log, max_wait=3 * 3600)
    t = time.time()
    r = subprocess.run([py, "-I", os.path.join(STUDIO, "scripts", script), jobfile],
                       capture_output=True, text=True, env=env, cwd=workdir)
    with open(os.path.join(workdir, f"_{label}.log"), "w", encoding="utf-8") as f:
        f.write(r.stdout + "\n--- stderr ---\n" + r.stderr)
    if r.returncode != 0:
        raise RuntimeError(f"{label} 失敗（{script} 結束代碼 {r.returncode}），紀錄在 _{label}.log")
    log(f"{label} 完成，{time.time() - t:.0f} 秒")


def _idx(name, i):
    """種子跟著段落編號（b03 → 3），只重做其中一段時畫面種子不會跑掉。"""
    return int(name[1:]) if name[1:].isdigit() else i


def images(prompts, ep_rel, workdir, log, w=864, h=1536, style=""):
    """prompts: [(name, text)]。輸出在 AI素材/<ep_rel>/img/<name>_00001_.png"""
    jobs = {"root": ep_rel, "style": style, "cfg": 1,
            "jobs": [{"name": n, "folder": "img", "w": w, "h": h, "text": t, "seed": 1000 + _idx(n, i)}
                     for i, (n, t) in enumerate(prompts)]}
    _run(os.path.join(STUDIO, "comfyui/.venv/bin/python"), "gen-batch.py", jobs, workdir, log, "生圖")


# 三個頻道的英文旁白聲音（使用者 2026-12-26 三版試聽後選的「新的男聲」）：VoxCPM2 用這段參考聲音，每支片都是同一個人。
# 參考聲音是 AI 生成的，不模仿真人；描述："American man in his forties, deep warm baritone voice, documentary narrator,
# calm and curious, steady pace"，種子 1。
NARRATOR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
                        "resources", "voices", "documentary_male.wav")
VOICE_LUFS = -23      # 和試聽版一樣的音量；混音時配樂的比例是照這個音量調的
# 去掉每句前後的空白（VoxCPM2 會留 0.1–0.6 秒），才不會佔掉畫面的時段
TRIM = ("silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.03,areverse,"
        "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse")


STEADY_MAX, STEADY_TAKES = 2.0, 4     # 音高離頻道聲音幾個半音以上要重錄、一次錄幾版挑最接近的


def pitch_off(paths):
    """每句的音高離頻道固定聲音差幾個半音：{路徑: 半音數或 None（太短、氣音量不到）}。量不成回 {}，不擋出片。"""
    try:
        cmd = [os.path.join(STUDIO, "sfx-env/bin/python"), "-I", os.path.join(STUDIO, "tools/audio/voice_steady.py"), "--json"]
        ref = json.loads(subprocess.run(cmd + [NARRATOR], capture_output=True, text=True, timeout=300).stdout)["hz"]
        got = json.loads(subprocess.run(cmd + ["--ref", str(ref)] + list(paths), capture_output=True, text=True, timeout=600).stdout)["off"]
        return {p: got.get(os.path.basename(p)) for p in paths}
    except Exception:
        return {}


def steady_voice(lines, ep_dir, workdir, log):
    """同一支片有的句子突然變高變低（使用者 2026-12-29：「整體配音有高有低」）：偏掉的多錄幾版，挑音高最接近頻道聲音的。"""
    vo = lambda n: os.path.join(ep_dir, "voice", "vo", f"{n}.wav")
    off = pitch_off([vo(n) for n, _ in lines])
    bad = [(n, t) for n, t in lines if vo(n) in off and (off[vo(n)] is None or abs(off[vo(n)]) > STEADY_MAX)]
    if not bad:
        return
    log("配音音高不穩，多錄幾版挑最接近的：" + "、".join(n for n, _ in bad))
    try:
        _record_en([(f"{n}_s{k}", t) for n, t in bad for k in range(STEADY_TAKES)], ep_dir, workdir, log)
    except Exception as e:      # 原本那版已經有了，重錄失敗不能擋出片
        log(f"重錄沒成功，用原本那版：{e}")
        return
    new = pitch_off([vo(f"{n}_s{k}") for n, _ in bad for k in range(STEADY_TAKES)])
    far = lambda d: 99 if d is None else abs(d)
    for n, _ in bad:
        takes = [vo(f"{n}_s{k}") for k in range(STEADY_TAKES)]
        best = min(takes, key=lambda p: far(new.get(p)))
        if far(new.get(best)) < far(off[vo(n)]):
            os.replace(best, vo(n))
        for p in takes:
            if os.path.exists(p):
                os.remove(p)


def voice(lines, ep_dir, workdir, log, speaker="Serena",
          instruct="用台灣口音、自然有精神的短影音旁白語氣說，語速稍快", language="Chinese", steady=True):
    """lines: [(name, text)]。輸出在 <ep_dir>/voice/vo/<name>.wav。
    英文：VoxCPM2＋NARRATOR（speaker、instruct 不用），錄完自動檢查音高、偏掉的重錄（steady=False 不檢查）；中文：Qwen3-TTS 的 speaker（會先繁轉簡）。"""
    if language == "English":
        _record_en(lines, ep_dir, workdir, log)
        return steady_voice(lines, ep_dir, workdir, log) if steady else None
    jobs = {"folder": "vo", "simplify": language == "Chinese",
            "jobs": [{"name": n, "text": t, "speaker": speaker, "instruct": instruct,
                      "language": language} for n, t in lines]}
    _run(os.path.join(STUDIO, "tts-zh-env/bin/python"), "gen-voice-zh.py", jobs, workdir, log, "配音",
         env_output=ep_dir)


def _record_en(lines, ep_dir, workdir, log):
    if _comfy_up():      # VoxCPM2 約吃 6GB：等 ComfyUI 做完、請它放掉模型再載入
        wait_comfy_idle(log, max_wait=3 * 3600)
        _free_comfy(log)
    jobs = {"folder": "vo", "lufs": VOICE_LUFS, "jobs": [{"name": n, "text": t, "ref": NARRATOR} for n, t in lines]}
    _run(os.path.join(STUDIO, "voxcpm-env/bin/python"), "gen-voice-vox.py", jobs, workdir, log, "配音", env_output=ep_dir)
    for n, _ in lines:
        p = os.path.join(ep_dir, "voice", "vo", f"{n}.wav")
        tmp = p[:-4] + ".trim.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-af", TRIM, "-c:a", "pcm_s16le", tmp], check=True)
        os.replace(tmp, p)


def music(tags, bpm, seconds, ep_rel, workdir, log):
    """輸出在 AI素材/<ep_rel>/music/bgm.mp3（gen-music-best 會挑最平穩的一版）"""
    jobs = {"root": ep_rel, "jobs": [{"folder": "music", "name": "bgm", "tags": tags, "lyrics": "[Instrumental]",
                                       "seconds": seconds + 15, "keep": seconds, "bpm": bpm, "language": "en",
                                       "seed": 7, "takes": 1, "max_takes": 4}]}   # 不合格（太安靜、突然變大）就重生，最多 4 版
    _run(os.path.join(STUDIO, "comfyui/.venv/bin/python"), "gen-music-best.py", jobs, workdir, log, "配樂")


CLIP_SIZE = (704, 1280)  # 2026-12-16 實測：直式 704×1280 細節明顯比 544×960 好（約 2.2 倍時間），使用者要品質


def clip_size():
    """圖生影片尺寸：config/settings.yaml 的 content.clip_size（例如 "544x960" 趕時間用），預設 704×1280。"""
    from .. import settings
    v = str(settings.load().get("content", {}).get("clip_size", "") or "")
    try:
        w, h = (int(x) for x in v.lower().split("x"))
        return w, h
    except ValueError:
        return CLIP_SIZE


def clips(jobs, ep_rel, workdir, log, timeout_min=25, seeds=None):
    """jobs: [(name, image, motion_text, frames)]。用 FastWan2.2 5B 圖生影片，直式，尺寸見 clip_size()。
    輸出在 AI素材/videos/<ep_rel>/clips/<name>_00001_.mp4。某段失敗或超時不會中斷整批，由呼叫端改用推鏡。"""
    cfg = {"timeout_min": timeout_min,
           "jobs": [{"name": n, "image": img, "text": t, "folder": f"{ep_rel}/clips", "w": clip_size()[0], "h": clip_size()[1],
                     "frames": fr, "seed": (seeds or {}).get(n, 1 + _idx(n, i))} for i, (n, img, t, fr) in enumerate(jobs)]}
    try:
        _run(os.path.join(STUDIO, "comfyui/.venv/bin/python"), "gen-wan-i2v.py", cfg, workdir, log, "動態")
    except RuntimeError as e:  # 有段落失敗：已完成的照用，其餘退回推鏡
        log(f"動態片段有部分沒做成（{e}），那幾段改用推鏡")



DRIFT_MIN = 85.0  # 最後一格對起始圖的相似度下限（%）


def drift_min():
    """AI 動態片段可接受的最低相似度：settings.yaml 的 content.i2v_min_similarity，預設 85。
    校準（2026-12-17）：上一支貓片 6 段鎖色後 89.8–95.0%；AI 工作室黏土小丑魚失敗版 82%、成功版 91%。"""
    from .. import settings
    try:
        return float(settings.load().get("content", {}).get("i2v_min_similarity", DRIFT_MIN))
    except (TypeError, ValueError):
        return DRIFT_MIN


def drift(clip, ref_image):
    """用 AI 工作室 tools/video/i2v_drift.py 量片段從起始圖飄走多少（要在 color_lock 之後量）。
    回傳 {"d08": 開頭重畫, "d8e": 後段漂移, "sim": 最後一格對起始圖相似度%}；量不到回傳 None。"""
    import re
    tool = os.path.join(STUDIO, "tools/video/i2v_drift.py")
    if not os.path.exists(tool):
        return None
    env = dict(os.environ, PATH=f"{FFMPEG_FULL}:/opt/homebrew/bin:" + os.environ.get("PATH", ""))
    r = subprocess.run([os.path.join(STUDIO, "comfyui/.venv/bin/python"), "-I", tool, clip, "--vs", ref_image],
                       capture_output=True, text=True, env=env, timeout=300)
    m = re.search(r"0→8 差\s*([\d.]+)\s+8→尾 差\s*([\d.]+).*相似度\s*([\d.]+)%", r.stdout)
    return {"d08": float(m.group(1)), "d8e": float(m.group(2)), "sim": float(m.group(3))} if m else None


def color_lock(clip, ref_image, log):
    """去掉 FastWan 開頭跳色並把顏色鎖回起始圖（AI 工作室 tools/video/color_lock.py）。原片留成 *_raw.mp4。
    2026-12-16 走路貓實測：用 --ref 起始圖鎖色，使用者評「顏色很準、每一幀沒失真」。失敗就沿用原片。"""
    raw = clip[:-4] + "_raw.mp4"
    tool = os.path.join(STUDIO, "tools/video/color_lock.py")
    if not os.path.exists(tool):
        log("顏色鎖定：AI 工作室沒有 tools/video/color_lock.py（請更新 ~/ai-studio），這段沿用原片")
        return False
    os.replace(clip, raw)
    r = subprocess.run([os.path.join(STUDIO, "comfyui/.venv/bin/python"), "-I", tool, raw, clip, "--ref", ref_image],
                       capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(clip):
        os.replace(raw, clip)
        log(f"顏色鎖定失敗，沿用原片：{(r.stderr or r.stdout).strip()[-200:]}")
        return False
    return True
