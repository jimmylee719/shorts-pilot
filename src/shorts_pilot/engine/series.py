"""固定系列（2026-12-28 使用者：「做成每週系列」）：例如 Wrecktonic 的「AI 學會一件事」，每週 1～2 集。

- 設定在 resources/channels.yaml 的 series；哪一支屬於系列寫在 scenes.yaml 的 series 欄位，題目在 topic_bank.yaml（series 同名）。
- 排片（pace）：7 天內最多 max_per_week 集、兩集至少隔 gap_days 天；超過 due_days 天沒上就排第一個。
  片庫只剩系列片時照樣上：每天至少 1 支比節奏重要。
- 做片（status）：手上沒有還沒上架的一集，新場景排程這一場就做下一集；別的頻道片庫快空了先補別的，但不會拖過 due_days 天。
"""
import datetime as dt


def config():
    from . import channels
    return channels.config().get("series") or {}


def _uploads(sid, code, templates):
    """這個系列上傳過的時間，新的在前。"""
    from . import channels
    return sorted((dt.datetime.fromisoformat(p["uploaded"]) for p in channels.published()
                   if p.get("channel") == code and p.get("uploaded")
                   and (templates.get(p["scene"]) or {}).get("series") == sid), reverse=True)


def pace(code, sids, templates, now=None):
    """片庫順序 → 照系列節奏調整過的順序。"""
    now, out = now or dt.datetime.now(), list(sids)
    for sid, c in config().items():
        if c.get("channel") != code:
            continue
        mine = [s for s in out if (templates.get(s) or {}).get("series") == sid]
        if not mine:
            continue
        ups = _uploads(sid, code, templates)
        days = (now - ups[0]).total_seconds() / 86400 if ups else 999
        week = sum(1 for u in ups if now - u < dt.timedelta(days=7))
        out = [s for s in out if s not in mine]
        if week >= int(c.get("max_per_week", 2)) or days < float(c.get("gap_days", 3)) - .5:   # 半天的寬限：每晚上傳的時間會前後差幾小時
            continue
        at = 0 if days >= float(c.get("due_days", 6)) - .5 else list(sids).index(mine[0])
        out.insert(at, mine[0])
    return out or list(sids)


def status(templates=None, topics=None, now=None):
    """每個系列一列：手上幾集、上次哪天、這一場該不該做、下一集是什麼。"""
    from . import channels
    if templates is None:
        from ..pipeline import scene
        templates = scene.templates()
    if topics is None:
        import os
        import yaml
        with open(os.path.join(channels.ROOT, "resources", "topic_bank.yaml"), encoding="utf-8") as f:
            topics = yaml.safe_load(f) or {}
    now, out, act = now or dt.datetime.now(), [], channels.active()
    fams = {c: len({s.split(":")[0] for s in channels.bank(c, templates)}) for c in act}
    for sid, c in config().items():
        code = c["channel"]
        ready = [s for s in channels.bank(code, templates) if (templates.get(s) or {}).get("series") == sid]
        ups = _uploads(sid, code, templates)
        days = (now - ups[0]).days if ups else None
        items = [t for t in topics.get(code) or [] if t.get("series") == sid]
        rank = {"fixing": 0, "doing": 1, "todo": 2}
        todo = sorted((t for t in items if t.get("status") in rank), key=lambda t: (rank[t["status"]], t.get("priority") or 9))
        low = [k for k, n in fams.items() if n < 2]
        if code not in act:
            make, why = False, "頻道暫停中"
        elif ready:
            make, why = False, "手上還有沒上架的一集"
        elif not todo:
            make, why = False, "題庫沒有下一集，先補題目"
        elif low and days is not None and days < int(c.get("due_days", 6)) - 1:
            make, why = False, f"{'、'.join(low)} 的片庫不到 2 個場景，先補那邊"
        else:
            make, why = True, "手上沒有下一集"
        out.append({"id": sid, "name": c.get("name", sid), "channel": code, "ready": ready, "done": len(ups), "days_since": days,
                    "make": make, "why": why, "left": len(todo), "next": todo[0] if todo else None})
    return out
