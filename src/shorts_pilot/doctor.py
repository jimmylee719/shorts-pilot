"""環境檢查：每一項印 ✅ 或 ❌ 與修法。只讀，不改任何東西。"""
import os
import shutil
import subprocess

from .paths import STUDIO, OUTPUT, FFMPEG_FULL, SOCIAL_HOME


def _check(label, ok, fix=""):
    print(("✅ " if ok else "❌ ") + label + ("" if ok or not fix else f"\n   → {fix}"))
    return ok


def run():
    results = []
    results.append(_check("AI 工作室 " + STUDIO, os.path.isdir(STUDIO),
                          "安裝 https://github.com/jimmylee719/local-aI-generated"))
    for label, rel in [
        ("生圖腳本 gen-batch.py", "scripts/gen-batch.py"),
        ("中文配音腳本 gen-voice-zh.py", "scripts/gen-voice-zh.py"),
        ("配樂腳本 gen-music-best.py", "scripts/gen-music-best.py"),
        ("ComfyUI Python", "comfyui/.venv/bin/python"),
        ("中文配音環境 tts-zh-env", "tts-zh-env/bin/python"),
        ("中文配音模型 Qwen3-TTS", "models-tts-zh/Qwen3-TTS-12Hz-1.7B-CustomVoice/model.safetensors"),
    ]:
        results.append(_check(label, os.path.exists(os.path.join(STUDIO, rel))))
    results.append(_check("ffmpeg-full（燒字幕用 libass）", os.access(os.path.join(FFMPEG_FULL, "ffmpeg"), os.X_OK),
                          "brew install ffmpeg-full"))
    results.append(_check("ffprobe", shutil.which("ffprobe") is not None, "brew install ffmpeg"))
    results.append(_check("輸出資料夾 " + OUTPUT, os.path.isdir(OUTPUT), f"mkdir -p '{OUTPUT}'"))
    results.append(_check("OpenCC（配音前繁轉簡，避免唸錯字）", shutil.which("opencc") is not None, "brew install opencc"))
    from . import fonts
    results.append(_check("字幕字型 Noto Sans TC", fonts.ready(), "shorts-pilot fonts"))
    results.append(_check("社群經營資料夾 " + SOCIAL_HOME, os.path.isdir(SOCIAL_HOME), f"mkdir -p '{SOCIAL_HOME}'"))
    claude = shutil.which("claude")
    results.append(_check("Claude Code（大腦）", claude is not None, "沒有的話會改用免費雲端模型"))
    try:
        ps = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=5).stdout
        loaded = [l.split()[0] for l in ps.splitlines()[1:] if l.strip()]
        _check("Ollama 目前沒有載入模型（本機生成前要卸載）" if not loaded else
               f"Ollama 載入中：{', '.join(loaded)}（生成時會自動卸載）", True)
    except (OSError, subprocess.TimeoutExpired):
        _check("Ollama（選用）", True)
    bad = results.count(False)
    print(f"\n{len(results) - bad}/{len(results)} 項通過")
    return 0 if bad == 0 else 1
