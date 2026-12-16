"""Blender 動畫模式（--motion blender）：每段畫面用 AI 工作室的 blender_shot.py 渲染 3D 模型，不經 ComfyUI。

- 主體只能從 resources/blender_models.yaml 挑（授權要在 registry.yaml 白名單內，CC BY 的署名會寫進影片說明）。
- Claude 依每段旁白挑模型、動作、鏡頭運動、燈光（格式 schemas/blender_shots.v1.json），程式再檢查一次。
- 渲染照 AI 工作室的 Blender 配方：Eevee、直式 9:16、模型動作原地循環；PNG 序列確認影片沒問題後刪掉。
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import time

import yaml

from ..paths import FFMPEG_FULL, STUDIO
from .. import settings
from ..providers.brain import ask_json, load_schema

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
TOOL = os.path.join(STUDIO, "tools", "3d", "blender_shot.py")
BLENDER = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
FPS = 30
MODEL_NAME = "Blender (blender_shot.py, Eevee)"


def size():
    """渲染解析度，settings.yaml 的 content.blender_size（預設 1080x1920）。"""
    s = str(settings.load().get("content", {}).get("blender_size", "1080x1920"))
    w, h = (int(x) for x in s.lower().split("x"))
    return w, h


def models(only_ready=True):
    """模型清單；only_ready＝只回傳檔案存在的（內建主體一律可用）。"""
    with open(os.path.join(ROOT, "resources", "blender_models.yaml"), encoding="utf-8") as f:
        items = yaml.safe_load(f)["models"]
    out = []
    for m in items:
        m = dict(m, actions=m.get("actions") or {})
        if m.get("path"):
            m["path"] = os.path.expanduser(m["path"])
            if only_ready and not os.path.exists(m["path"]):
                continue
        out.append(m)
    return out


def ready():
    """能不能用 Blender 模式：(可以, 原因)。"""
    if not os.path.exists(BLENDER):
        return False, f"找不到 Blender（{BLENDER}），請從 blender.org 安裝或設環境變數 BLENDER"
    if not os.path.exists(TOOL):
        return False, "AI 工作室沒有 tools/3d/blender_shot.py，請更新 ~/ai-studio"
    if not models():
        return False, "resources/blender_models.yaml 裡沒有可用的模型檔"
    return True, f"{len(models())} 個模型可用"


def plan(script, log, request=""):
    """請 Claude 排每段的鏡頭，回傳跟 beats 一樣長的 shots。"""
    ms = models()
    by_id = {m["id"]: m for m in ms}
    schema = load_schema("blender_shots.v1.json")
    schema["properties"]["shots"]["items"]["properties"]["model"]["enum"] = list(by_id)
    n = len(script["beats"])
    schema["properties"]["shots"]["minItems"] = schema["properties"]["shots"]["maxItems"] = n
    beats = "\n".join(f"{i}. narration: {b['narration']}\n   image idea: {b.get('visual', '')}"
                      for i, b in enumerate(script["beats"]))
    mtxt = "\n".join(f"- {m['id']}: {m['looks']} ({'realistic' if m.get('realistic') else 'cartoon'}). actions: "
                     + ("; ".join(f"{k} = {v}" for k, v in m["actions"].items()) or "none (static prop)")
                     for m in ms)
    with open(os.path.join(ROOT, "prompts", "blender_shots.md"), encoding="utf-8") as f:
        tpl = f.read()
    prompt = tpl.format(topic=script["topic"], beats=beats, models=mtxt, request=request or "none", last=n - 1,
                        schema=json.dumps(schema, ensure_ascii=False))
    out = ask_json(prompt, schema, log=log, purpose="blender-shots")["shots"]
    shots = sorted(out, key=lambda s: s["beat"])
    if [s["beat"] for s in shots] != list(range(n)):
        raise RuntimeError(f"鏡頭規劃的段落編號不對：{[s['beat'] for s in shots]}")
    for s in shots:  # 動作名稱要真的在那個模型裡；不在就換成第一個動作並記下來
        acts = by_id[s["model"]]["actions"]
        if acts and s.get("action") not in acts:
            log(f"第 {s['beat'] + 1} 段的動作「{s.get('action')}」不在 {s['model']} 裡，改用 {next(iter(acts))}")
            s["action"] = next(iter(acts))
        if not acts:
            s.pop("action", None)
    return shots


def spec(shot, seconds, out):
    """一段鏡頭 → blender_shot.py 的 JSON。"""
    m = next(x for x in models() if x["id"] == shot["model"])
    w, h = size()
    sub = {"builtin": m["builtin"]} if m.get("builtin") else {"model": m["path"], "height": 1.0}
    if shot.get("action"):
        sub["action"] = shot["action"]
    return {"out": out, "seconds": round(seconds, 3), "fps": FPS, "w": w, "h": h, "engine": "eevee", "samples": 32,
            "subject": sub, "move": shot["move"], "degrees": shot.get("degrees", 60), "light": shot["light"],
            "backdrop": shot.get("backdrop", [0.86, 0.82, 0.76]), "lens": 50, "elev": shot.get("elev", 10),
            "fit": shot.get("fit", m.get("fit", 1.0))}


def _duration(path):
    r = subprocess.run([os.path.join(FFMPEG_FULL, "ffprobe"), "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def render(jobs, work, stage, log, timeout_min=90):
    """jobs：[(名字, shot, 秒數, 成品路徑)]。一段一段渲染，做完搬到成品路徑、刪掉 PNG 序列。"""
    d = os.path.join(stage, "blender")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(work, "blender"), exist_ok=True)
    for name, shot, seconds, dst in jobs:
        tmp = os.path.join(d, f"{name}.mp4")
        sp = os.path.join(work, "blender", f"{name}.json")
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(spec(shot, seconds, tmp), f, ensure_ascii=False, indent=1)
        t = time.time()
        label = f"{shot['model']}" + (f"／{shot['action']}" if shot.get("action") else "") + f"／{shot['move']}"
        log(f"{name}：Blender 渲染 {seconds:.1f} 秒（{label}）")
        r = subprocess.run([sys.executable, "-I", TOOL, sp], capture_output=True, text=True, timeout=timeout_min * 60)
        with open(os.path.join(work, "blender", f"{name}.log"), "w", encoding="utf-8") as f:
            f.write(r.stdout[-20000:] + "\n--- stderr ---\n" + r.stderr[-20000:])
        got = _duration(tmp) if os.path.exists(tmp) else 0.0
        if r.returncode != 0 or got < seconds - 0.2:
            raise RuntimeError(f"{name} Blender 渲染失敗（結束代碼 {r.returncode}，影片 {got:.1f}/{seconds:.1f} 秒），"
                               f"紀錄在 工作檔/blender/{name}.log")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(tmp, dst)
        shutil.rmtree(os.path.splitext(tmp)[0] + "_frames", ignore_errors=True)  # 自己產生的 PNG 序列，影片確認後刪掉
        log(f"{name}：完成，{time.time() - t:.0f} 秒")


def still(clip, img):
    """從 Blender 片段取一格當這段的圖（封面、推鏡備援都用它）。"""
    os.makedirs(os.path.dirname(img), exist_ok=True)
    t = max(0.0, _duration(clip) * 0.4)
    subprocess.run([os.path.join(FFMPEG_FULL, "ffmpeg"), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", clip,
                    "-frames:v", "1", img], check=True)


def provenance(shot, clip_rel):
    m = next(x for x in models(only_ready=False) if x["id"] == shot["model"])
    return {"file": clip_rel, "kind": "video-clip", "model": MODEL_NAME, "asset": m["id"],
            "license": m["license"], "source": m.get("source"), "attribution": m.get("attribution"),
            "action": shot.get("action"), "move": shot["move"], "light": shot["light"]}


def attributions(shots):
    ids = []
    for s in shots:
        if s["model"] not in ids:
            ids.append(s["model"])
    ms = {m["id"]: m for m in models(only_ready=False)}
    return [ms[i]["attribution"] for i in ids if ms[i].get("attribution")]


def realistic(shots):
    ms = {m["id"]: m for m in models(only_ready=False)}
    return any(ms[s["model"]].get("realistic") for s in shots)


def with_credits(pub, credits):
    """CC BY 署名附在 YouTube 說明與 IG 文案最後（已經有就不重複加）。"""
    pub = copy.deepcopy(pub)
    for c in credits:
        if c not in pub["youtube"]["description"]:
            pub["youtube"]["description"] = pub["youtube"]["description"].rstrip() + "\n\n" + c
        if c not in pub["instagram"]["caption"]:
            pub["instagram"]["caption"] = pub["instagram"]["caption"].rstrip() + "\n\n" + c
    return pub
