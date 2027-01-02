"""機密一律放 macOS 鑰匙圈（服務名 shorts-pilot）。這裡的函式不印出內容。

keyring 在 macOS 存檔是「先刪掉再新增」。兩條背景工作同時存同一筆會撞在一起（-25299 已經有同一筆），
剛好在中間讀的會以為沒有授權。所以讀寫都排隊（flock，不同程式之間也有效），存失敗再試。
"""
import contextlib
import fcntl
import os
import time

import keyring
import keyring.errors

from . import paths

SERVICE = "shorts-pilot"
TRIES = 4


@contextlib.contextmanager
def lock(name="keychain"):
    """同一個名字一次只有一個人進得去；同一條執行緒不要重複進同一個名字。"""
    os.makedirs(paths.DATA, exist_ok=True)
    with open(os.path.join(paths.DATA, f"secrets-{name.replace(':', '-').replace('/', '-')}.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def get(name):
    with lock():
        return keyring.get_password(SERVICE, name)


def put(name, value):
    with lock():
        for n in range(TRIES):
            try:
                return keyring.set_password(SERVICE, name, value)
            except keyring.errors.PasswordSetError:
                if n == TRIES - 1:
                    raise
                time.sleep(.3 * (n + 1))


def has(name):
    return get(name) is not None
