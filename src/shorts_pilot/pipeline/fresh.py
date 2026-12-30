"""不重複題材（使用者 2026-12-30：「不要重複題材，世界這麼大，永遠都有做不完的題材」）。

- 一個場景一輩子只上架一次：換重量、塔高、顏色的變化版不再上（engine/channels.bank 擋）。
- 每個進片庫的場景在 scenes.yaml 寫 subject：畫面主角的英文通用名稱（1–3 個字，可以列幾個），例如 [hydraulic press]。
  任何短片頻道做過同一個主角，ready 就是 False：做不了片，也不會被排到。系列片寫這一集學的事，例如 [robot walking]。
- 挑題目時先跑 `shorts-pilot fresh "主角"`，不要做完才被擋。程式只比得出同一個主角；「換了主角但看起來一樣」由挑題目的人對照清單判斷。
"""
import re

RULE_FROM = "2026-12-30"


def words(s):
    one = lambda w: re.sub(r"(?<=ss|sh|ch)es$|(?<=x)es$|(?<=[^s]{3})s$", "", w)      # presses → press、balls → ball
    return frozenset(one(w) for w in re.findall(r"[a-z0-9]+", str(s).lower()))


def subjects(t):
    s = t.get("subject") or []
    return [s] if isinstance(s, str) else list(s)


def same(a, b):
    a, b = words(a), words(b)
    return bool(a and b) and (a <= b or b <= a)


def clash(subject, scenes, before=None):
    """做過同一個主角的場景：[(場景代號, 它的主角)]。before＝場景代號：只看檔案裡排在它前面、或進片庫日期比較早的。"""
    ids = list(scenes)
    key = lambda k: (str((scenes[k].get("judge") or {}).get("date") or ""), ids.index(k))
    return [(k, x) for k in ids if scenes[k].get("channel") and k != before and (before is None or key(k) < key(before))
            for x in subjects(scenes[k]) if same(subject, x)]


def problem(sid, scenes):
    """不能進片庫的原因；空字串＝沒問題。"""
    t = scenes[sid]
    if not t.get("channel") or str((t.get("judge") or {}).get("date") or "") < RULE_FROM:
        return ""
    if not subjects(t):
        return "還沒寫畫面主角（scenes.yaml 的 subject: [英文通用名稱]）"
    hit = [h for s in subjects(t) for h in clash(s, scenes, before=sid)]
    return f"題材重複：{hit[0][0]} 做過「{hit[0][1]}」" if hit else ""


def text(scenes, films, ask=None):
    """給挑題目的排程看：問一個主角做過沒有；沒問就列出全部做過的。"""
    if ask:
        hit = clash(ask, scenes)
        return "❌ 做過了，換別的：" + "、".join(f"{k}（{x}）" for k, x in hit) if hit else f"✅ 沒有場景的主角是「{ask}」；再對照 `shorts-pilot fresh` 的清單，看起來像的也不要做"
    L = ["做過的短片主角（不分頻道都不能再做）："]
    L += [f"- {t['channel']} {k}：{'、'.join(subjects(t)) or '（沒寫）'}" for k, t in scenes.items() if t.get("channel")]
    L.append("做過或在做的長片（同一把尺加同一種問法就是重複）：")
    L += [f"- {f['id']}：{f['idea']}（{f.get('ruler', '')}）" for f in films if f.get("status") in ("done", "doing")]
    return "\n".join(L)
