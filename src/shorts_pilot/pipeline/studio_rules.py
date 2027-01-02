"""AI 工作室訓練出來的提示詞規則（local-media-studio skill 的 references/shorts-prompt-rules.md）。

每次寫腳本時讀最新版，不手動複製：工作室每訓練一次、更新這份精簡版，下一支片就自動照新規則寫。
找不到檔案時回傳空字串（腳本照舊寫，但 doctor 會提醒）。
"""
import json
import os

from ..paths import STUDIO

NAME = "shorts-prompt-rules.md"
CANDIDATES = [
    os.path.expanduser("~/.claude/skills/local-media-studio/references/" + NAME),   # 全域 skill（指向工作室 repo 的捷徑，永遠最新）
    os.path.join(STUDIO, "skill/local-media-studio/references/" + NAME),          # 直接 clone 的工作室
]


LOG = "../training-log.jsonl"          # 和規則同一個 skill 資料夾；AI 工作室每練一次記一筆
SHOTS = ("image", "video")


def learned(kinds, limit=8):
    """AI 工作室訓練紀錄裡最近幾筆「做成的」教訓（使用者認可的排前面）。工作室一記下來，下一支片就讀得到。"""
    p = path()
    try:
        with open(os.path.join(os.path.dirname(p), LOG), encoding="utf-8") as f:
            rows = [json.loads(x) for x in f if x.strip()]
    except (OSError, TypeError, ValueError):
        return ""
    good = [r for r in rows if r.get("kind") in kinds and r.get("result") in ("approved", "passed") and r.get("lesson")]
    good = sorted(good[-limit * 2:], key=lambda r: (r["result"] == "approved", r.get("date", "")))[-limit:]
    if not good:
        return ""
    return ("\n\nLatest lessons from the AI studio's training log (newest last, apply only the ones that fit this video):\n"
            + "\n".join(f"- {r['lesson'][:300]}" for r in good))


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
            "(they override any older wording above when they conflict):\n\n" + text + learned(SHOTS))
