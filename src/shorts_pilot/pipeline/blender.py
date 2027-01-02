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

from ..paths import DATA, FFMPEG_FULL, STUDIO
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


def _latest(pattern):
    """path 有 * 時：挑版本號最大的檔（v10 > v9，數字照大小比，不是照字母）。"""
    import glob
    import re
    files = glob.glob(os.path.expanduser(pattern))
    if not files:
        return os.path.expanduser(pattern)
    return max(files, key=lambda f: ([int(x) for x in re.findall(r"\d+", os.path.basename(f))], os.path.getmtime(f)))


def actions_in(path):
    """模型檔裡實際有的動作（用 AI 工作室 blender_shot.py --actions 讀）；依檔案修改時間快取在 DATA。"""
    cache_p = os.path.join(DATA, "blender_actions.json")
    try:
        with open(cache_p, encoding="utf-8") as f:
            cache = json.load(f)
    except (OSError, ValueError):
        cache = {}
    key = f"{path}|{os.path.getmtime(path):.0f}"
    if key not in cache:
        r = subprocess.run([sys.executable, "-I", TOOL, path, "--actions"], capture_output=True, text=True, timeout=300)
        try:
            cache[key] = list(json.loads(r.stdout.strip().splitlines()[-1]))
        except (ValueError, IndexError):
            return None  # 讀不到就照清單上寫的
        os.makedirs(DATA, exist_ok=True)
        with open(cache_p, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=1)
    return cache[key]


def models(only_ready=True):
    """模型清單；only_ready＝只回傳檔案存在的（內建主體一律可用）。
    path 有 * 的自動用最新版本；動作從最新版模型檔讀出來（新練好的動作自動出現），清單上的 actions 只當說明。"""
    with open(os.path.join(ROOT, "resources", "blender_models.yaml"), encoding="utf-8") as f:
        items = yaml.safe_load(f)["models"]
    out = []
    for m in items:
        m = dict(m, actions=dict(m.get("actions") or {}))
        if m.get("path"):
            m["path"] = _latest(m["path"]) if "*" in m["path"] else os.path.expanduser(m["path"])
            if not os.path.exists(m["path"]):
                if only_ready:
                    continue
            elif only_ready and os.path.exists(TOOL) and os.path.exists(BLENDER):
                real = actions_in(m["path"])
                if real is not None:
                    desc = m["actions"]
                    m["actions"] = {a: desc.get(a, f"{a} (no description yet; use only if the name clearly fits)")
                                    for a in real if a not in (m.get("skip_actions") or [])}
            m["version"] = os.path.basename(m["path"])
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
    ms = sorted(ms, key=lambda m: not m.get("trained"))  # 訓練中的模型排前面
    mtxt = "\n".join(f"- {m['id']}{' [TRAINED]' if m.get('trained') else ''}: {m['looks']} "
                     f"({'realistic' if m.get('realistic') else 'cartoon'}"
                     + (f", file {m['version']}" if m.get("version") else "") + ")."
                     + (f" Training so far: {m['training']}." if m.get("training") else "")
                     + " actions: " + ("; ".join(f"{k} = {v}" for k, v in m["actions"].items()) or "none (static prop)")
                     for m in ms)
    with open(os.path.join(ROOT, "prompts", "blender_shots.md"), encoding="utf-8") as f:
        tpl = f.read()
    prompt = tpl.format(topic=script["topic"], beats=beats, models=mtxt, request=request or "none", last=n - 1,
                        schema=json.dumps(schema, ensure_ascii=False))
    from . import lessons, studio_rules
    out = ask_json(prompt + studio_rules.learned(("blender-scene", "3d-model")) + lessons.block(["blender"]), schema, log=log, purpose="blender-shots")["shots"]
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


def model_version(shot):
    """這段實際會用的模型檔與修改時間（換了新訓練版本，指紋就變、會重新渲染）。"""
    m = next(x for x in models(only_ready=False) if x["id"] == shot["model"])
    p = m.get("path")
    return f"{os.path.basename(p)}@{os.path.getmtime(p):.0f}" if p and os.path.exists(p) else m.get("builtin")


def _live_prompt(shot, seconds, spec_):
    """控制台「即時監看」錄影旁邊顯示的提示詞：這段要做什麼、用了哪些參數、為什麼這樣選。"""
    sub = spec_["subject"]
    return (f"模型 {shot['model']}（{os.path.basename(sub.get('model', '')) or sub.get('builtin')}）"
            + (f"，動作 {shot['action']}" if shot.get("action") else "")
            + f"，{shot['move']} {spec_['degrees']}°，燈光 {shot['light']}，背景 {spec_['backdrop']}，"
              f"仰角 {spec_['elev']}°，取景 {spec_['fit']}，{seconds:.1f} 秒 {spec_['w']}x{spec_['h']} {FPS}fps"
            + (f"。理由：{shot['why']}" if shot.get("why") else ""))


def render(jobs, work, stage, log, timeout_min=90, title="shorts-pilot"):
    """jobs：[(名字, shot, 秒數, 成品路徑)]。一段一段渲染，做完搬到成品路徑、刪掉 PNG 序列。
    每段都送到 AI 工作室控制台的「即時監看」（控制台會自動錄影並記下提示詞），照 local-media-studio 的 Blender 規則。"""
    d = os.path.join(stage, "blender")
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(work, "blender"), exist_ok=True)
    for name, shot, seconds, dst in jobs:
        tmp = os.path.join(d, f"{name}.mp4")
        sp = os.path.join(work, "blender", f"{name}.json")
        sj = spec(shot, seconds, tmp)
        sj["live"] = {"title": f"{title} {name}"[:60], "prompt": _live_prompt(shot, seconds, sj)}
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(sj, f, ensure_ascii=False, indent=1)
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
    return {"file": clip_rel, "kind": "video-clip", "model": MODEL_NAME, "asset": m["id"], "asset_file": m.get("version"),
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
