"""控制台「看片檢查」：一支片每段的畫面、做法、漂移分數、品管全部項目、評分；單段重做或改推鏡。"""
import json
import os
import re

from ..engine import jobs
from ..paths import SOCIAL_HOME
from ..pipeline import lessons
from ..pipeline.run import overrides
from . import library


def _json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _ep(eid):
    p = library.safe_path(eid or "")
    if not p or not any(os.path.isfile(os.path.join(p, f)) for f in ("final_9x16.mp4", "final_16x9.mp4")):
        return None
    return p


def _rel(p):
    return os.path.relpath(p, SOCIAL_HOME) if p and os.path.exists(p) else None


def _made_with(ep):
    """這支片當初怎麼做的：motion、目標秒數、語言（從 run.log 第一行和工作檔判斷）。"""
    work = os.path.join(ep, "工作檔")
    if (_json(os.path.join(work, "script.json"), {}) or {}).get("scene"):
        motion = "scene"
    elif not os.path.exists(os.path.join(ep, "final_9x16.mp4")):
        motion = "long"
    else:
        motion = "blender" if os.path.exists(os.path.join(work, "blender_shots.json")) else \
            "i2v" if os.path.isdir(os.path.join(ep, "素材", "clips")) and os.listdir(os.path.join(ep, "素材", "clips")) else "kenburns"
    seconds, lang, topic = None, None, None
    try:
        with open(os.path.join(work, "run.log"), encoding="utf-8") as f:
            m = re.search(r"開始：(.+)（目標 (\d+) 秒，語言 (\w+)）", f.read(4000))
        if m:
            topic, seconds, lang = m.group(1), int(m.group(2)), m.group(3)
    except OSError:
        pass
    return motion, seconds, lang, topic


def view(eid):
    ep = _ep(eid)
    if not ep:
        return None
    work = os.path.join(ep, "工作檔")
    script = _json(os.path.join(work, "script.json"), {}) or {}
    shots = _json(os.path.join(work, "blender_shots.json"))
    drift = _json(os.path.join(work, "drift.json"), {}) or {}
    ov = overrides(work)
    motion, seconds, lang, _ = _made_with(ep)
    beats = []
    for i, b in enumerate(script.get("beats", [])):
        n = f"b{i:02d}"
        clip = os.path.join(ep, "素材", "clips", f"{n}.mp4")
        d = drift.get(n) or {}
        shot = shots[i] if isinstance(shots, list) and i < len(shots) else None
        beats.append({
            "name": n, "narration": b.get("narration"), "zh": b.get("narration_zh"),
            "img": _rel(os.path.join(ep, "素材", "img", f"{n}_00001_.png")), "clip": _rel(clip),
            "kind": "Blender 場景" if motion == "scene" else "推鏡" if n in ov["still"] or not os.path.exists(clip) or d.get("ok") is False
                    else ("Blender 3D" if shot else "AI 動態"),
            "similarity": d.get("sim"), "drift_ok": d.get("ok"),
            "why": (shot or {}).get("why"), "shot": f"{shot['model']}／{shot['action']}／{shot['move']}" if shot else None,
            "motion_prompt": b.get("motion_prompt") if not shot else None,
            "still": n in ov["still"], "can_redo": motion == "i2v", "can_still": motion in ("i2v", "blender"),
        })
    qc = _json(os.path.join(work, "qc.json"), []) or []
    from ..pipeline.run import _slug
    busy = any(_slug(j.get("args", {}).get("topic") or "") == os.path.basename(ep) for j in jobs.work() if j["state"] in ("queued", "running"))
    return {"id": eid, "motion": motion, "beats": beats, "qc": qc, "feedback": _json(lessons.feedback_path(ep)),
            "tags": lessons.TAGS, "busy": busy, "seconds": seconds}


def action(body):
    eid = body.get("id", "")
    ep = _ep(eid)
    if not ep:
        return {"error": "找不到這支片"}
    act = body.get("action")
    if act == "feedback":
        try:
            fb = lessons.save_feedback(ep, body.get("stars"), body.get("tags"), body.get("comment"), body.get("beats"))
        except ValueError as e:
            return {"error": str(e)}
        started = lessons.distill_bg(log=lambda m: None)
        return {"ok": True, "feedback": fb, "msg": "評分存好了。" + ("AI 正在把所有評分整理成做片規則，約 1 分鐘。" if started else "")}
    if act in ("redo", "still", "unstill"):
        work = os.path.join(ep, "工作檔")
        script = _json(os.path.join(work, "script.json"), {}) or {}
        n = body.get("beat", "")
        names = [f"b{i:02d}" for i in range(len(script.get("beats", [])))]
        if n not in names:
            return {"error": "沒有這一段"}
        motion, seconds, lang, topic = _made_with(ep)
        topic = topic or script.get("topic")
        from ..pipeline.run import _slug
        if not topic or _slug(topic) != os.path.basename(ep):
            return {"error": "找不到這支片當初的主題，沒辦法只重做一段"}
        if act == "redo" and motion != "i2v":
            return {"error": "只有 AI 圖生影片的段落可以換種子重做"}
        v = view(eid)
        if v["busy"]:
            return {"error": "這支片已經在佇列裡了，等它做完再改"}
        ov = overrides(work)
        if act == "redo":
            ov["redo"] = sorted(set(ov["redo"]) | {n})
            ov["seed"][n] = int(ov["seed"].get(n, names.index(n) + 1)) + 100
            ov["still"] = [x for x in ov["still"] if x != n]
            note = f"重做第 {names.index(n) + 1} 段"
        elif act == "still":
            ov["still"] = sorted(set(ov["still"]) | {n})
            note = f"第 {names.index(n) + 1} 段改推鏡"
        else:
            ov["still"] = [x for x in ov["still"] if x != n]
            note = f"第 {names.index(n) + 1} 段改回動態"
        with open(os.path.join(work, "overrides.json"), "w", encoding="utf-8") as f:
            json.dump(ov, f, ensure_ascii=False, indent=2)
        args = {"topic": topic, "motion": motion, "day": os.path.basename(os.path.dirname(ep)), "note": note}
        if seconds:
            args["seconds"] = seconds
        if lang:
            args["lang"] = lang
        j = jobs.add("make", args, source="panel", notify=["telegram"])
        mins = "約 15–20 分鐘" if act == "redo" else "約 5 分鐘"
        return {"ok": True, "msg": f"排進佇列：{note}（只重做這段，其他沿用；合成和品管重跑，{mins}）", "job": j["id"]}
    return {"error": "不認得的動作"}
