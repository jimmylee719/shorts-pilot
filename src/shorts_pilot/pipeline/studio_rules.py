"""AI 工作室訓練出來的提示詞規則（local-media-studio skill 的 references/shorts-prompt-rules.md）。

每次寫腳本時讀最新版，不手動複製：工作室每訓練一次、更新這份精簡版，下一支片就自動照新規則寫。
找不到檔案時回傳空字串（腳本照舊寫，但 doctor 會提醒）。
"""
import os

from ..paths import STUDIO

NAME = "shorts-prompt-rules.md"
CANDIDATES = [
    os.path.expanduser("~/.claude/skills/local-media-studio/references/" + NAME),   # 全域 skill（指向工作室 repo 的捷徑，永遠最新）
    os.path.join(STUDIO, "skill/local-media-studio/references/" + NAME),          # 直接 clone 的工作室
]


def path():
    for p in CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def block():
    p = path()
    if not p:
        return ""
    with open(p, encoding="utf-8") as f:
        text = f.read()
    return ("\n\nThe AI studio's tested prompt rules for the `visual` and `motion_prompt` fields "
            "(they override any older wording above when they conflict):\n\n" + text)
