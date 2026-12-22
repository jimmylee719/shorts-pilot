"""背景服務自己換新版：src/ 有新的 commit、現在閒著、而且新程式載入得了，就結束自己，讓 launchd（KeepAlive）帶起新版。

以前自動修（pipeline/repair.py）或 Claude 改了程式，要使用者手動重啟控制台和 Telegram 窗口才會生效（2026-12-22）。
只在 launchd 的 com.shorts-pilot.* 服務裡作用；在終端機手動開的不會自己關。沒 commit 的半成品不會被載入。
"""
import os
import subprocess
import sys
import time

from ..paths import DATA

FLAG = os.path.join(DATA, "reloaded-{}")   # 自己換版的記號：窗口重開時不用再說一次「上線了」
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
EVERY = 300
CHECK = "import shorts_pilot.panel.server, shorts_pilot.bot.server, shorts_pilot.cli"


def _git(*a):
    r = subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True, timeout=20)
    return r.stdout.strip() if r.returncode == 0 else None


def version():
    return _git("log", "-1", "--format=%H", "--", "src")


class Reloader:
    def __init__(self, log=print, exit_=os._exit):
        self.log, self.exit = log, exit_
        self.on = os.environ.get("XPC_SERVICE_NAME", "").startswith("com.shorts-pilot.")
        self.ver = version() if self.on else None
        self.bad, self.next = None, time.time() + EVERY

    def check(self, idle):
        """idle：回傳現在是不是閒著的函式。該換版就結束程式（不會返回）。"""
        if not self.on or time.time() < self.next:
            return
        self.next = time.time() + EVERY
        new = version()
        if not new or new in (self.ver, self.bad) or _git("status", "--porcelain", "--", "src") != "" or not idle():
            return
        r = subprocess.run([sys.executable, "-c", CHECK], capture_output=True, text=True, timeout=60, cwd=REPO)
        if r.returncode:
            self.bad = new   # 載入不了：繼續用現在的版本，等下一個 commit
            self.log(f"新版 {new[:7]} 載入失敗，先不換：{(r.stderr.strip().splitlines() or ['?'])[-1][:200]}")
            return
        if idle():
            self.log(f"程式有新版 {new[:7]}，現在閒著，重新啟動")
            open(FLAG.format(os.environ["XPC_SERVICE_NAME"]), "w").close()
            self.exit(0)


def just_reloaded():
    """這次啟動是不是自己換版（看完就清掉記號）。"""
    p = FLAG.format(os.environ.get("XPC_SERVICE_NAME", "none"))
    try:
        fresh = time.time() - os.path.getmtime(p) < 600
        os.remove(p)
        return fresh
    except OSError:
        return False
