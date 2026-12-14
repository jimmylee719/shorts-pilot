"""P0：給一個主題，離線做出一支 9:16 成品（不發佈）。每一步做完會寫檔，重跑時跳過已完成的步驟。"""
import datetime as dt
import glob
import json
import os
import re
import time

from ..paths import OUTPUT, SHORTS_DIR
from ..providers.brain import ask_json, load_schema
from . import assemble, qc, studio

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
STYLE = "vertical 9:16 composition, cinematic soft lighting, rich color, clean subject, no text, no letters, no watermark"


def _slug(topic):
    s = re.sub(r"[\\/:*?\"<>|\s]+", "", topic)
    return s[:20] or "untitled"


def _episode_dir(topic):
    """同一天同主題沿用同一個資料夾（可以接著做）；不同主題開新的。"""
    os.makedirs(SHORTS_DIR, exist_ok=True)
    name = f"{dt.date.today():%Y-%m-%d}_{_slug(topic)}"
    ep = os.path.join(SHORTS_DIR, name)
    os.makedirs(ep, exist_ok=True)
    return ep, os.path.relpath(ep, OUTPUT)


def make(topic, seconds=40):
    ep, ep_rel = _episode_dir(topic)
    logf = open(os.path.join(ep, "run.log"), "a", encoding="utf-8")

    def log(msg):
        line = f"{dt.datetime.now():%H:%M:%S} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    t0 = time.time()
    log(f"開始：{topic}（目標 {seconds} 秒）→ {ep}")

    # 1. 腳本（大腦）
    sp = os.path.join(ep, "script.json")
    if not os.path.exists(sp):
        schema = load_schema("script.v1.json")
        with open(os.path.join(ROOT, "prompts", "script.md"), encoding="utf-8") as f:
            tpl = f.read()
        n = max(4, min(8, round(seconds / 6)))
        prompt = tpl.format(topic=topic, seconds=seconds, chars=seconds * 4, beats_min=n - 1, beats_max=n + 1,
                            schema=json.dumps(schema, ensure_ascii=False))
        script = ask_json(prompt, schema, log=log)
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(script, f, ensure_ascii=False, indent=2)
    with open(sp, encoding="utf-8") as f:
        script = json.load(f)
    beats = script["beats"]
    log(f"腳本：{len(beats)} 段，旁白 {sum(len(b['narration']) for b in beats)} 字；標題「{script['youtube']['title']}」")

    # 2–4. 本機生成（拿工作室鎖、卸載 9b、開 ComfyUI）
    names = [f"b{i:02d}" for i in range(len(beats))]
    img_paths = [os.path.join(ep, "img", f"{n}_00001_.png") for n in names]
    vo_paths = [os.path.join(ep, "voice", "vo", f"{n}.wav") for n in names]
    music_path = os.path.join(ep, "music", "bgm.mp3")
    need_img = [(n, b["visual"]) for n, b, p in zip(names, beats, img_paths) if not os.path.exists(p)]
    need_vo = [(n, b["narration"]) for n, b, p in zip(names, beats, vo_paths) if not os.path.exists(p)]
    need_music = not os.path.exists(music_path)
    if need_img or need_vo or need_music:
        with studio.studio_session(log, need_comfy=bool(need_img or need_music)):
            if need_img:
                studio.images(need_img, ep_rel, ep, log, style=STYLE)
            if need_music:
                studio.music(script["music"]["tags"], script["music"]["bpm"], seconds + 5, ep_rel, ep, log)
            if need_vo:
                studio.voice(need_vo, ep, ep, log)
    missing = [p for p in img_paths + vo_paths if not os.path.exists(p)]
    if missing:
        raise RuntimeError(f"生成後還缺檔案：{missing[:3]}")

    # 5. 合成
    final, timing = assemble.assemble(ep, beats, img_paths, vo_paths, music_path, log)

    # 6. 出處紀錄
    prov = []
    for i, (b, p) in enumerate(zip(beats, img_paths)):
        prov.append({"file": os.path.relpath(p, ep), "kind": "image", "model": "z-image-turbo",
                     "license": "Apache-2.0", "prompt": f"{STYLE}, {b['visual']}", "seed": 1000 + i})
    for p in vo_paths:
        prov.append({"file": os.path.relpath(p, ep), "kind": "voice", "model": "qwen3-tts-1.7b-customvoice",
                     "license": "Apache-2.0", "speaker": "Serena"})
    if os.path.exists(music_path):
        prov.append({"file": os.path.relpath(music_path, ep), "kind": "music", "model": "ace-step-1.5",
                     "license": "MIT", "tags": script["music"]["tags"]})
    prov.append({"file": "subs.srt", "kind": "subtitle-font", "model": "PingFang TC（macOS 內建，燒字幕）",
                 "license": "Apple-macOS-bundled-font",
                 "note": "macOS 內建字型，授權不在白名單 → 品管會標紅；待換成 Noto Sans TC（OFL-1.1）"})
    with open(os.path.join(ep, "provenance.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "created": dt.datetime.now().isoformat(timespec="seconds"),
                   "assets": prov, "brain": "claude-code"}, f, ensure_ascii=False, indent=2)

    # 7. 發佈資料（P1 才會真的用）
    pub = {"youtube": {**script["youtube"], "categoryId": "27", "privacyStatus": "private",
                       "containsSyntheticMedia": script["synthetic_realistic"],
                       "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False},
           "instagram": script["instagram"], "sources": script["sources"]}
    with open(os.path.join(ep, "publish.json"), "w", encoding="utf-8") as f:
        json.dump(pub, f, ensure_ascii=False, indent=2)

    # 8. 品管
    results = qc.run(ep, script, prov)
    with open(os.path.join(ep, "qc.json"), "w", encoding="utf-8") as f:
        json.dump([{"check": c, "ok": ok, "detail": d} for c, ok, d in results], f, ensure_ascii=False, indent=2)
    for c, ok, d in results:
        log(("✅ " if ok else "❌ ") + f"{c}：{d}")
    bad = sum(1 for _, ok, _ in results if not ok)
    log(f"完成，{time.time() - t0:.0f} 秒。成品：{final}（品管 {len(results) - bad}/{len(results)} 通過）")
    return 0 if bad == 0 else 1
