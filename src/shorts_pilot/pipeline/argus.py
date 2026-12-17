"""做片時暫停 Argus（OpenClaw gateway），做完再開回來（設計方案 14-4）。

為什麼：只卸載 Ollama 不夠。做片途中有人傳訊息給 Argus，Ollama 會把 9b 載回來，
加上 ComfyUI，16GB 會不夠用。所以生成期間先把 gateway 停掉。

- 開關：config/settings.yaml 的 studio.pause_openclaw（預設關閉；控制台「系統」分頁可切換）。
  沒裝 openclaw 的人自動跳過。
- 停：`openclaw gateway stop --disable --force`（launchd 設了 KeepAlive，不加 --disable 會馬上被拉起來；
  背景服務是非互動環境，要 --force）。只停「原本在跑」的 gateway，原本就沒開的不動。
- 開回來：`openclaw gateway start`，再用 `openclaw gateway status --json` 讀回確認在跑。
- 保險：停的時候寫 DATA/openclaw_paused（記是哪個行程停的）。那個行程不在了（當掉、被取消）
  而 gateway 還停著，引擎每分鐘檢查一次會把它開回來。
- 暫停期間傳給 Argus 的訊息，Telegram 會保留，gateway 開回來後補處理。
"""
import json
import os
import shutil
import subprocess
import time

from .. import settings
from ..paths import DATA

FLAG = os.path.join(DATA, "openclaw_paused")


def enabled():
    return bool((settings.load().get("studio") or {}).get("pause_openclaw", False))


def available():
    return shutil.which("openclaw") is not None


def _oc(*args, timeout=60):
    return subprocess.run(["openclaw", "gateway", *args], capture_output=True, text=True, timeout=timeout)


def running():
    """gateway 現在有沒有在跑；查不到回傳 None。"""
    try:
        r = _oc("status", "--json", timeout=30)
        d = json.loads(r.stdout)
        return ((d.get("service") or {}).get("runtime") or {}).get("state") == "running"
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def pause(log):
    """開關有開、gateway 在跑才停。回傳 True＝是我們停的（之後要 resume）。"""
    if not enabled() or not available() or os.path.exists(FLAG):
        return False
    if running() is not True:
        return False
    try:
        r = _oc("stop", "--disable", "--force")
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"⚠ 暫停 Argus 失敗（{type(e).__name__}），照常做片")
        return False
    if r.returncode != 0 or running():
        log(f"⚠ 暫停 Argus 沒成功（結束代碼 {r.returncode}），照常做片")
        return False
    os.makedirs(DATA, exist_ok=True)
    with open(FLAG, "w") as f:
        json.dump({"pid": os.getpid(), "at": time.time()}, f)
    log("已暫停 Argus（OpenClaw gateway），做完會開回來；這段時間傳給它的訊息會晚點回")
    return True


def resume(log, wait=60):
    """開回 gateway，讀回確認在跑才清掉旗標。回傳是否成功。"""
    try:
        _oc("start")
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"⚠ 開回 Argus 失敗（{type(e).__name__}）；引擎會再試，或自己執行 openclaw gateway start")
        return False
    t = time.time()
    while time.time() - t < wait:
        if running():
            if os.path.exists(FLAG):
                os.remove(FLAG)
            log("Argus 已開回來")
            return True
        time.sleep(3)
    log("⚠ Argus 開了但一分鐘內沒看到在跑；引擎會再試，或自己執行 openclaw gateway start")
    return False


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def guard(log):
    """引擎定時呼叫：停 gateway 的行程已經不在了，就把 gateway 開回來。"""
    if not os.path.exists(FLAG):
        return False
    try:
        with open(FLAG) as f:
            pid = json.load(f).get("pid")
    except (OSError, ValueError):
        pid = None
    if _alive(pid):
        return False
    log("Argus 被做片暫停後沒有開回來（做片的程式已經結束），現在開回來")
    return resume(log)
