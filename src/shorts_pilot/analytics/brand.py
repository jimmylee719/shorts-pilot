"""頻道形象：每週讀一次各頻道的公開介紹和頻道關鍵字，和「觀眾真的搜過的、這週爆款在用的」字詞比對（2027-01-02 使用者：
每週分析也要回頭修改頻道的形象、引用爆款相關的關鍵字）。

- 看：`shorts-pilot brand`，只讀。每次讀到的存在 DATA/brand.json，和上次不同就多記一筆，才知道改了以後有沒有變好。
- 改：`shorts-pilot brand <代號> --set <檔案.json>`，檔案寫 {"description", "keywords": [..], "reason"}。每個頻道 EVERY 天最多改一次
  （一直改就比不出效果），改之前的版本留著，`--undo` 可以還原。改完讀回來確認，並發 Telegram。
- 只改介紹文字和頻道關鍵字。頻道名稱、大頭貼、橫幅是門面，只寫建議，由使用者決定。還沒正式開始（hold）的頻道不改。
"""
import datetime as dt
import json
import os
import re

from ..paths import DATA

PATH = os.path.join(DATA, "brand.json")
EVERY = 28
MAX_DESC, MAX_KEYS = 1000, 500          # YouTube 的上限（字元）
PROMISE = re.compile(r"\b(guarantee\w*|official|for kids|100%|#1|best channel)\b", re.I)


def _load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(PATH + ".tmp", PATH)


def split_keys(s):
    """YouTube 存的是一整串，兩個字以上的用雙引號包起來。"""
    return [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', s or "")]


def join_keys(keys):
    return " ".join(f'"{k}"' if " " in k else k for k in keys)


def _read(client):
    from .quota import spend
    it = (client.channels().list(part="brandingSettings,statistics", mine=True).execute().get("items") or [None])[0]
    if not it:
        raise RuntimeError("讀不到頻道資料")
    return it, spend


def snapshot(code, client=None, today=None):
    """讀現在的介紹和關鍵字；和上次不同就記一筆。"""
    from ..publish import youtube as yt
    it, _ = _read(client or yt._client(code))
    c = it["brandingSettings"]["channel"]
    row = {"date": (today or dt.date.today()).isoformat(), "description": c.get("description", ""), "keywords": split_keys(c.get("keywords")),
           "subs": int(it.get("statistics", {}).get("subscriberCount", 0) or 0)}
    d = _load()
    h = d.setdefault(code, {}).setdefault("history", [])
    if not h or (h[-1]["description"], h[-1]["keywords"]) != (row["description"], row["keywords"]):
        h.append(row)
        _save(d)
    return row


def wanted(code):
    """值得出現在介紹或頻道關鍵字裡的字詞：觀眾搜過的在前，這週爆款在用的在後。"""
    from ..research import trends
    from . import copylab
    mine = (copylab._load().get("channels") or {}).get(code, {}).get("terms") or []
    return list(dict.fromkeys([*mine, *trends.keywords(code)]))


def due(code, today=None):
    last = _load().get(code, {}).get("changed")
    return not last or ((today or dt.date.today()) - dt.date.fromisoformat(last)).days >= EVERY


def report(code, row, today=None):
    from ..engine import channels
    have = (row["description"] + " " + " ".join(row["keywords"])).lower()
    miss = [w for w in wanted(code) if w.lower() not in have]
    state = "還沒正式開始，只看不改" if channels.on_hold(code) else "這次可以改" if due(code, today) else f"{EVERY} 天內改過，先看效果"
    return "\n".join([f"[{code}] {channels.channel(code).get('name', code)}（訂閱 {row['subs']}；{state}）",
                      "介紹第一行：" + (row["description"].splitlines() or ["（空的）"])[0],
                      "頻道關鍵字：" + ("、".join(row["keywords"]) or "（空的）"),
                      "觀眾搜過或爆款在用、但形象裡還沒有的：" + ("、".join(miss[:15]) or "沒有")])


def problems(code, new, old, today=None):
    """不能改的原因；空的才可以送出。"""
    from ..engine import channels
    from .copylab import SPAM_TAGS
    desc, keys, out = (new.get("description") or "").strip(), new.get("keywords") or [], []
    if channels.on_hold(code):
        out.append("頻道還沒正式開始（hold），不能改")
    if not due(code, today):
        out.append(f"{EVERY} 天內改過一次了")
    if not 80 <= len(desc) <= MAX_DESC:
        out.append(f"介紹要 80～{MAX_DESC} 字元，現在 {len(desc)}")
    if not 3 <= len(keys) <= 20 or len(join_keys(keys)) > MAX_KEYS:
        out.append(f"頻道關鍵字要 3～20 個、合計 {MAX_KEYS} 字元以內")
    if [k for k in keys if k.lower() in SPAM_TAGS or '"' in k]:
        out.append("頻道關鍵字有蹭流量的字或引號")
    if PROMISE.search(desc + " " + " ".join(keys)):
        out.append("有不能保證或會誤導的字（guarantee、official、for kids…）")
    lost = [u for u in re.findall(r"https?://\S+", old["description"]) if u not in desc]
    if lost:
        out.append("原本的連結不見了：" + "、".join(lost))
    if not (new.get("reason") or "").strip():
        out.append("沒寫為什麼改（reason）")
    return out


def _write(client, it, desc, keys):
    """整包設定原封不動送回去，只換介紹和關鍵字（少送的欄位會被 YouTube 清掉）。"""
    bs = it["brandingSettings"]
    bs["channel"] = {**bs["channel"], "description": desc, "keywords": join_keys(keys)}
    client.channels().update(part="brandingSettings", body={"id": it["id"], "brandingSettings": bs}).execute()


def apply(code, new, client=None, today=None, undo=False):
    from ..engine import jobs
    from ..publish import youtube as yt
    client, today = client or yt._client(code), today or dt.date.today()
    old = snapshot(code, client, today)
    d = _load()
    if undo:
        new = d[code].get("before")
        if not new:
            raise RuntimeError("沒有可以還原的版本")
    else:
        bad = problems(code, new, old, today)
        if bad:
            raise RuntimeError("沒有改：" + "；".join(bad))
    it, spend = _read(client)
    desc, keys = new["description"].strip(), list(new["keywords"])
    _write(client, it, desc, keys)
    spend("channels.update", channel=code)
    now = snapshot(code, client, today)
    if (now["description"].strip(), now["keywords"]) != (desc, keys):
        raise RuntimeError("送出了，但讀回來和要改的不一樣，請到 YouTube 工作室看一下")
    d = _load()
    d[code].update(changed=today.isoformat(), before={"description": old["description"], "keywords": old["keywords"]},
                   reason="還原成上一版" if undo else new["reason"])
    _save(d)
    from ..engine import channels
    jobs.add("notice", source="brand", notify=["telegram"],
             text=f"🪪 {channels.channel(code).get('name', code)} 的頻道介紹和關鍵字更新了：{d[code]['reason']}\n要還原：shorts-pilot brand {code} --undo")
    return now
