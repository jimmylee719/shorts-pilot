"""短片場景的評審關卡：分數只能更高或相等（使用者 2026-12-24）。長片的同一條規則在 longform.review_problems。

scenes.yaml 每個進片庫的場景要寫 judge: {score: 最後一輪評審分, date: 進片庫日期}。
- 門檻＝同頻道在它之前最高的分數，最低 70；到 85 以後維持 85 就好（評審本身有幾分誤差，不然會永遠卡住）。
- 沒寫分數、或低於門檻的，ready 是 False：做不了片，也不會被每晚排片挑到。
- RULE_FROM 以前進片庫的是舊規則（≥70）過的，不回頭擋，但它們的分數算進門檻。
"""
import glob
import json
import os

RULE_FROM, MIN, CAP = "2026-12-25", 70, 85


def _judge(t):
    j = t.get("judge") or {}
    s = j.get("score")
    ok = isinstance(s, (int, float)) and not isinstance(s, bool) and 0 <= s <= 100
    return (s if ok else None), str(j.get("date") or "")


def bar(code, scenes, before=None):
    """(門檻, 紀錄保持者代號)。before＝場景代號：只看在它之前進片庫的（日期較早；同一天看檔案順序）。"""
    ids = [k for k, t in scenes.items() if t.get("channel") == code]
    if before is not None:
        day, at = _judge(scenes[before])[1], ids.index(before)
        ids = [k for i, k in enumerate(ids) if (_judge(scenes[k])[1], i) < (day, at)]
    scored = [(_judge(scenes[k])[0], k) for k in ids if _judge(scenes[k])[0] is not None]
    top, who = max(scored, default=(0, None), key=lambda x: x[0])
    return max(MIN, min(CAP, top)), who


def problem(sid, scenes):
    """沒過的原因；空字串＝過。只管有頻道的場景。"""
    t = scenes[sid]
    if not t.get("channel"):
        return ""
    score, day = _judge(t)
    if day and day < RULE_FROM:
        return ""
    if score is None or not day:
        return "還沒寫評審分數（scenes.yaml 的 judge: {score, date}）"
    need, who = bar(t["channel"], scenes, before=sid)
    return "" if score >= need else f"評審 {score:g} 分，低於這個頻道的門檻 {need:g} 分（{who}）"


def reference(sid):
    """紀錄保持者的成片路徑，給評審當同一把尺；找不到回 None。"""
    from ..paths import SOCIAL_HOME
    for p in sorted(glob.glob(os.path.join(SOCIAL_HOME, "20*", "*", "工作檔", "script.json")), reverse=True):
        try:
            with open(p, encoding="utf-8") as f:
                hit = json.load(f).get("scene") == sid
        except (OSError, ValueError, AttributeError):
            continue
        video = os.path.join(os.path.dirname(os.path.dirname(p)), "final_9x16.mp4")
        if hit and os.path.exists(video):
            return video
    return None
