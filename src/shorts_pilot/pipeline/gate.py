"""生成閘門：16GB 一次只能跑一個生成工作。

- 生成鎖 studio.lock（flock）放在 AI 工作室的 logs/ 裡，shorts-pilot 所有入口共用。
  拿不到就排隊等，不再直接失敗：夜間排程碰到你白天留下的工作，會等它做完再開始。
- AI 工作室控制台（127.0.0.1:8790）目前還不拿這把鎖，所以另外讀它的工作紀錄 history.json（只讀，
  不呼叫它的網址，免得讓它以為瀏覽器還開著而不自動關閉）：有「排隊中／執行中／取消中」的工作就先等它。
"""
import contextlib
import fcntl
import json
import os
import subprocess
import time

from ..paths import STUDIO_CONSOLE_HISTORY, STUDIO_LOCK

BUSY = ("排隊中", "執行中", "取消中")


def console_busy(history=STUDIO_CONSOLE_HISTORY):
    """AI 工作室控制台有沒有工作還沒做完。控制台沒在跑就一律算空閒（它重開時會把舊的排隊標成已中斷）。"""
    try:
        alive = subprocess.run(["pgrep", "-f", "studio_console.py"], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        alive = False
    if not alive:
        return False
    try:
        with open(history, encoding="utf-8") as f:
            return any(j.get("status") in BUSY for j in json.load(f))
    except (OSError, ValueError):
        return False


@contextlib.contextmanager
def hold(log, max_wait=6 * 3600, poll=15, lock_path=STUDIO_LOCK, busy=console_busy):
    """拿到生成鎖、而且 AI 工作室控制台沒在忙，才進入；離開時放掉鎖。最多等 max_wait 秒。"""
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    f = open(lock_path, "w")
    t0, told = time.time(), None
    try:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                why = "AI 工作室控制台還有工作在做" if busy() else None
                if why:
                    fcntl.flock(f, fcntl.LOCK_UN)
            except BlockingIOError:
                why = "另一個 shorts-pilot 工作正在生成"
            if not why:
                if told:
                    log(f"輪到我們了（等了 {(time.time() - t0) / 60:.0f} 分鐘）")
                break
            if why != told:
                log(f"{why}，先排隊等它做完（最多等 {max_wait // 3600} 小時）")
                told = why
            if time.time() - t0 > max_wait:
                raise RuntimeError(f"等了 {max_wait // 3600} 小時還輪不到（{why}），已放棄，沒有中斷別人的工作")
            time.sleep(poll)
        yield
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(f, fcntl.LOCK_UN)
        f.close()
