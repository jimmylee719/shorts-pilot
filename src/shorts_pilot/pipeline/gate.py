"""生成閘門：16GB 一次只能跑一個生成工作。

- 生成鎖 studio.lock（flock）放在 AI 工作室的 logs/ 裡，shorts-pilot 所有入口、
  和其他專案的背景 Blender（AI 工作室 tools/heavy.py）共用同一把。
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


def _mark(path, waiting):
    """studio.lock.next 的修改時間＝「做片正在排隊」；不排了就把時間歸零。"""
    if waiting:
        with open(path, "a"):
            os.utime(path)
    elif os.path.exists(path):
        os.utime(path, (0, 0))


@contextlib.contextmanager
def hold(log, max_wait=6 * 3600, poll=15, lock_path=STUDIO_LOCK, busy=console_busy):
    """拿到生成鎖、而且 AI 工作室控制台沒在忙，才進入；離開時放掉鎖。最多等 max_wait 秒。
    等鎖時一直更新 studio.lock.next，讓其他專案的 Blender（heavy.py）先讓我們；等控制台時不更新，免得互相等。"""
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    f, ahead, before = open(lock_path, "a+"), lock_path + ".next", os.environ.get("STUDIO_LOCK_HELD")
    t0, told = time.time(), None
    try:
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                why = "AI 工作室控制台還有工作在做" if busy() else None
                if why:
                    fcntl.flock(f, fcntl.LOCK_UN)
                _mark(ahead, False)
            except BlockingIOError:
                why = "另一個工作正在算圖或生成"
                _mark(ahead, True)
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
        os.environ["STUDIO_LOCK_HELD"] = "1"      # 底下叫的 Blender 不用再排隊（不然會自己等自己）
        f.truncate(0)
        f.write(f"shorts-pilot 做片（{time.strftime('%H:%M')} 開始，pid {os.getpid()}）")
        f.flush()
        yield
    finally:
        if before is None:
            os.environ.pop("STUDIO_LOCK_HELD", None)
        _mark(ahead, False)
        with contextlib.suppress(OSError):
            fcntl.flock(f, fcntl.LOCK_UN)
        f.close()
