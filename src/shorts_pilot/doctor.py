"""環境檢查：每一項印 ✅ 或 ❌ 與修法。只讀，不改任何東西。"""
import os
import shutil
import subprocess

from .paths import STUDIO, OUTPUT, FFMPEG_FULL, SOCIAL_HOME


def _digest(path):
    import hashlib
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _check(label, ok, fix=""):
    print(("✅ " if ok else "❌ ") + label + ("" if ok or not fix else f"\n   → {fix}"))
    return ok


def run():
    results = []
    results.append(_check("AI 工作室 " + STUDIO, os.path.isdir(STUDIO),
                          "安裝 https://github.com/jimmylee719/local-aI-generated"))
    try:
        from .pipeline import variety
        prof = variety.profile()
        on = [x for x in prof["styles"] if x.get("enabled")]
        results.append(_check(f"頻道設定 config/niche.yaml（格式 {len(prof['formats'])} 種、啟用畫風 {len(on)} 種）",
                              len(prof["formats"]) >= 2 and bool(on), "至少要 2 種格式、1 種 enabled: true 的畫風"))
    except Exception as e:  # 設定檔壞掉要看得出來
        results.append(_check("頻道設定 config/niche.yaml", False, f"讀不到或格式錯：{e}"))
    for label, rel in [
        ("生圖腳本 gen-batch.py", "scripts/gen-batch.py"),
        ("英文配音腳本 gen-voice-vox.py", "scripts/gen-voice-vox.py"),
        ("英文配音環境 voxcpm-env", "voxcpm-env/bin/python"),
        ("英文配音模型 VoxCPM2", "models-voxcpm2/model.safetensors"),
        ("中文配音腳本 gen-voice-zh.py", "scripts/gen-voice-zh.py"),
        ("配樂腳本 gen-music-best.py", "scripts/gen-music-best.py"),
        ("ComfyUI Python", "comfyui/.venv/bin/python"),
        ("中文配音環境 tts-zh-env", "tts-zh-env/bin/python"),
        ("中文配音模型 Qwen3-TTS", "models-tts-zh/Qwen3-TTS-12Hz-1.7B-CustomVoice/model.safetensors"),
        ("圖生影片腳本 gen-wan-i2v.py", "scripts/gen-wan-i2v.py"),
        ("影片顏色鎖定 color_lock.py（去開頭跳色）", "tools/video/color_lock.py"),
        ("生圖模型 Z-Image-Turbo", "comfyui/models/diffusion_models/z-image-turbo-Q5_K_M.gguf"),
        ("圖生影片模型 FastWan2.2 5B", "comfyui/models/diffusion_models/FastWan2.2-TI2V-5B-Q6_K-comfy.gguf"),
        ("圖生影片文字編碼器 umt5-xxl", "comfyui/models/text_encoders/umt5-xxl-encoder-Q4_K_M.gguf"),
        ("圖生影片 VAE wan2.2", "comfyui/models/vae/wan2.2_vae.safetensors"),
        ("ComfyUI-GGUF 節點（讀 GGUF 模型）", "comfyui/custom_nodes/ComfyUI-GGUF"),
        ("配樂模型 ACE-Step 1.5", "comfyui/models/diffusion_models/acestep_v1.5_turbo.safetensors"),
        ("聽寫工具 listen.py（配音品管）", "tools/ears/listen.py"),
        ("聽寫模型 whisper large-v3-turbo", "models-ears/ggml-large-v3-turbo-q8_0.bin"),
    ]:
        results.append(_check(label, os.path.exists(os.path.join(STUDIO, rel))))
    results.append(_check("ffmpeg-full（燒字幕用 libass）", os.access(os.path.join(FFMPEG_FULL, "ffmpeg"), os.X_OK),
                          "brew install ffmpeg-full"))
    results.append(_check("ffprobe", shutil.which("ffprobe") is not None, "brew install ffmpeg"))
    results.append(_check("輸出資料夾 " + OUTPUT, os.path.isdir(OUTPUT), f"mkdir -p '{OUTPUT}'"))
    results.append(_check("OpenCC（配音前繁轉簡，避免唸錯字）", shutil.which("opencc") is not None, "brew install opencc"))
    results.append(_check("whisper.cpp（聽寫用）", bool(shutil.which("whisper-cli") or shutil.which("whisper-cpp")),
                          "brew install whisper-cpp"))
    try:
        import googleapiclient  # noqa: F401
        import keyring  # noqa: F401
        yt_ok = True
    except ImportError:
        yt_ok = False
    results.append(_check("YouTube API 套件（google-api-python-client、keyring）", yt_ok,
                          ".venv/bin/pip install -e ."))
    from . import fonts
    results.append(_check("字幕字型 Noto Sans TC", fonts.ready(), "shorts-pilot fonts"))
    results.append(_check("社群經營資料夾 " + SOCIAL_HOME, os.path.isdir(SOCIAL_HOME), f"mkdir -p '{SOCIAL_HOME}'"))
    claude = shutil.which("claude")
    results.append(_check("Claude Code（大腦）", claude is not None, "安裝 Claude Code 並執行 claude 登入（寫腳本、想主題都靠它）"))
    try:
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=5).stdout
        loaded = [l.split()[0] for l in ps.splitlines()[1:] if l.strip()]
        _check("Ollama 目前沒有載入模型（本機生成前要卸載）" if not loaded else
               f"Ollama 載入中：{', '.join(loaded)}（生成時會自動卸載）", True)
    except (OSError, subprocess.TimeoutExpired):
        _check("Ollama（選用）", True)
    try:  # 選用：Blender 3D 動畫模式（--motion blender），不算進通過項數
        from .pipeline import blender
        ok, why = blender.ready()
        _check(f"Blender 3D 動畫可用（{why}）" if ok else f"Blender 3D 動畫還不能用（選用）→ {why}", True)
    except Exception as e:
        _check(f"Blender 3D 動畫狀態讀不到（選用）：{e}", True)
    # 不算進通過項數，但缺了會顯示 ❌：少了它們片子照樣做得出來，只是品質變差
    from .pipeline import studio_rules
    rp = studio_rules.path()
    _check(f"AI 工作室提示詞規則 {os.path.basename(rp)}（寫畫面、動作提示詞時照用）" if rp else
           "AI 工作室提示詞規則 shorts-prompt-rules.md 找不到：畫面與動作提示詞會少掉工作室訓練出來的規則",
           bool(rp), "在 AI 工作室 repo 資料夾執行 ln -s \"$PWD/skill/local-media-studio\" ~/.claude/skills/（AI 工作室 docs/INSTALL.md 3-5）")
    from .pipeline import studio as _st
    mine, theirs = (_digest(p) for p in (_st.NARRATOR, os.path.join(STUDIO, "voices/documentary_male.wav")))
    _check("頻道旁白聲音和 AI 工作室的一樣" if mine == theirs or not theirs else
           "頻道旁白聲音和 AI 工作室的不一樣：工作室換過版本，試聽比較後再決定要不要換", mine == theirs or not theirs,
           "先用同一支片比較兩個版本；決定換就把 ~/ai-studio/voices/documentary_male.wav 複製到 resources/voices/")
    drift_tool = os.path.join(STUDIO, "tools/video/i2v_drift.py")
    _check("AI 動態漂移檢查 i2v_drift.py（重畫太多的段落改推鏡）" if os.path.exists(drift_tool) else
           "AI 動態漂移檢查 i2v_drift.py 找不到：AI 動態段落不會檢查有沒有重畫走樣",
           os.path.exists(drift_tool), "更新 AI 工作室（git pull 後重跑 setup/install.sh）")
    try:  # 選用：預設頻道有沒有授權過 YouTube（只看鑰匙圈有沒有這一項，不讀內容）
        from . import settings
        ch, n = settings.default_channel(), len(settings.channels())
        r = subprocess.run(["security", "find-generic-password", "-s", "shorts-pilot", "-a", f"youtube-token:{ch}"],
                           capture_output=True, timeout=5)
        _check(f"YouTube 預設頻道「{ch}」已授權（共綁定 {n} 個頻道）" if r.returncode == 0 else
               f"YouTube 頻道「{ch}」還沒授權（選用）→ shorts-pilot auth youtube --channel {ch}", True)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:  # 選用：做片時暫停 Argus（OpenClaw）
        from .pipeline import argus
        if argus.available():
            _check("做片時會暫停 Argus，做完開回來" if argus.enabled() else
                   "做片時不會暫停 Argus（選用，夜間批次前建議打開）→ 控制台「系統」分頁", True)
            if os.path.exists(argus.FLAG):
                _check("Argus 目前被做片暫停中（做完或引擎一分鐘內會開回來）", True)
    except Exception:
        pass
    try:  # 選用：Telegram 窗口（只看鑰匙圈有沒有這兩項，不讀內容）
        have = [subprocess.run(["security", "find-generic-password", "-s", "shorts-pilot", "-a", k],
                               capture_output=True, timeout=5).returncode == 0
                for k in ("telegram_bot_token", "telegram_chat_id")]
        _check("Telegram 窗口已設定" if all(have) else
               "Telegram 窗口還沒設定（選用）→ shorts-pilot auth telegram", True)
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:  # 選用：做片引擎與排程（只看狀態，不改任何東西）
        import fcntl
        from .engine import schedule as sch
        from .engine.worker import LOCK
        running = False
        if os.path.exists(LOCK):
            with open(LOCK) as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fcntl.flock(f, fcntl.LOCK_UN)
                except BlockingIOError:
                    running = True
        import urllib.request
        try:
            urllib.request.urlopen("http://127.0.0.1:8791/api/status", timeout=2)
            panel = True
        except OSError:
            panel = False
        _check("控制台開著 http://127.0.0.1:8791" if panel else
               "控制台沒開（選用）→ shorts-pilot panel --open，或 scripts/install-panel-service.sh", True)
        nxt = sch.next_run()
        _check("做片引擎執行中（Telegram 窗口或 shorts-pilot engine）" if running else
               "做片引擎沒在跑（選用）→ 開 Telegram 窗口，或執行 shorts-pilot engine", True)
        _check(f"主題清單排程：下次 {nxt:%m/%d %H:%M}，主題清單 {len(sch.topics())} 個" if nxt else
               "主題清單排程沒有啟用（單一頻道才需要；三頻道每晚 00:00 自動排片不走這裡）", True)
        from .analytics import stats as ystats
        a = ystats.age()
        _check(f"觀看數據{'一小時內' if a < 3600 else f' {int(a // 3600)} 小時前'}更新過（引擎每 6 小時自動更新）" if a is not None else
               "觀看數據還沒抓過（選用）→ 控制台「數據」分頁按「更新數據」，或 Telegram 傳 /stats", True)
        from .analytics import comments as ycm
        cm = ycm.view()
        _check(f"觀眾留言 {len(cm['comments'])} 則（{cm['videos']} 支片，引擎每 6 小時跟觀看數一起更新）" if cm["fetched_at"] else
               "觀眾留言還沒抓過（選用）→ 控制台「數據」分頁按「更新留言」", True)
        from .engine import channels as chs
        act = chs.active()
        if act:
            parts = [f"{chs.channel(c).get('name', c)} 片庫 {len(chs.bank(c))}／每天 {chs.channel(c).get('per_day')}" for c in act]
            _check("三頻道每晚排片：" + "、".join(parts) + "（片庫不夠的頻道當晚只做有的）", True)
            from .research import trends as _tr
            last = {c: (_tr.latest(c) or {}).get("date") for c in act}
            _check("每週爆款趨勢最後一次：" + "、".join(f"{chs.channel(c).get('name', c)} {d or '還沒掃'}" for c, d in last.items())
                   + "（每天 16:30 自動掃，或 `shorts-pilot trends`）", True)
        else:
            _check("三頻道每晚排片沒有啟用（選用）→ resources/channels.yaml 的 per_day 設 1 以上、頻道要綁定", True)
    except Exception as e:  # 選用項目出錯不影響其他檢查
        _check(f"排程狀態讀不到：{e}", True)
    try:  # 選用：可用空間（每支片的素材、AI 動態片段、舊版都很佔空間）
        free = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
        _check(f"可用空間 {free:.0f} GB" if free >= 15 else
               f"可用空間只剩 {free:.0f} GB（少於 15 GB 可能做不完片）→ 控制台「系統」分頁按「清理中間檔」，或清掉 AI素材 裡不要的檔案", True)
    except OSError:
        pass
    bad = results.count(False)
    print(f"\n{len(results) - bad}/{len(results)} 項通過")
    return 0 if bad == 0 else 1
