"""P0：給一個主題，離線做出一支 9:16 成品（不發佈）。每一步做完會寫檔，重跑時跳過已完成的步驟。"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import time

from ..paths import OUTPUT, SOCIAL_HOME, STAGING
from ..providers.brain import ask_json, load_schema
from . import assemble, qc, studio

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
STYLE = "vertical 9:16 composition, cinematic soft lighting, rich color, clean subject, no text, no letters, no watermark"


def _slug(topic):
    s = re.sub(r"[\\/:*?\"<>|\s]+", "", topic)
    return s[:20] or "untitled"


def _episode_dir(topic, day=None):
    """社群經營/YYYY-MM-DD/主題/：最上層放成品與文案，素材/ 放圖音，工作檔/ 放流水線的紀錄。
    同一天同主題沿用同一個資料夾（可以接著做）；day 給了就接著做那天的（例如重做配音）。"""
    day = day or f"{dt.date.today():%Y-%m-%d}"
    ep = os.path.join(SOCIAL_HOME, day, _slug(topic))
    assets, work = os.path.join(ep, "素材"), os.path.join(ep, "工作檔")
    stage = os.path.join(STAGING, f"{day}_{_slug(topic)}")
    for d in (assets, work, stage):
        os.makedirs(d, exist_ok=True)
    return ep, assets, work, stage, os.path.relpath(stage, OUTPUT)


def _collect(stage, assets, sub):
    """把 ComfyUI 暫存區的產出搬進這支片的 素材/。"""
    src = os.path.join(stage, sub)
    if not os.path.isdir(src):
        return
    dst = os.path.join(assets, sub)
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        if not os.path.exists(os.path.join(dst, name)):
            shutil.move(os.path.join(src, name), os.path.join(dst, name))


def _write_copy(ep, script, pub):
    """給人看的文案檔：標題、說明、標籤、IG 文案、資料來源。"""
    y, ig = pub["youtube"], pub["instagram"]
    lines = [f"# {script['topic']}", "", "## YouTube Shorts", f"標題：{y['title']}", "", "說明：", y["description"],
             "", "標籤：" + "、".join(y["tags"]), "", "## Instagram Reels", ig["caption"], "",
             " ".join(ig["hashtags"]), "", "## 資料來源"]
    lines += [f"- {s['claim']}：{s['url']}" for s in pub["sources"]]
    lines += ["", f"AI 生成內容標示：{'已標示（變造或合成內容：是）' if y['containsSyntheticMedia'] else '未標示'}"]
    with open(os.path.join(ep, "文案.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def make(topic, seconds=40, day=None):
    ep, assets, work, stage, stage_rel = _episode_dir(topic, day)
    logf = open(os.path.join(work, "run.log"), "a", encoding="utf-8")

    def log(msg):
        line = f"{dt.datetime.now():%H:%M:%S} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    t0 = time.time()
    log(f"開始：{topic}（目標 {seconds} 秒）→ {ep}")

    # 1. 腳本（大腦）
    sp = os.path.join(work, "script.json")
    if not os.path.exists(sp):
        schema = load_schema("script.v1.json")
        with open(os.path.join(ROOT, "prompts", "script.md"), encoding="utf-8") as f:
            tpl = f.read()
        with open(os.path.join(ROOT, "prompts", "copy-playbook.md"), encoding="utf-8") as f:
            playbook = f.read()
        n = max(4, min(8, round(seconds / 6)))
        prompt = tpl.format(playbook=playbook, topic=topic, seconds=seconds, chars=seconds * 4, beats_min=n - 1, beats_max=n + 1,
                            schema=json.dumps(schema, ensure_ascii=False))
        script = ask_json(prompt, schema, log=log, purpose="script")
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(script, f, ensure_ascii=False, indent=2)
    with open(sp, encoding="utf-8") as f:
        script = json.load(f)
    beats = script["beats"]
    log(f"腳本：{len(beats)} 段，旁白 {sum(len(b['narration']) for b in beats)} 字；標題「{script['youtube']['title']}」")

    # 2–4. 本機生成（拿工作室鎖、卸載 9b、開 ComfyUI）
    names = [f"b{i:02d}" for i in range(len(beats))]
    img_paths = [os.path.join(assets, "img", f"{n}_00001_.png") for n in names]
    vo_paths = [os.path.join(assets, "voice", "vo", f"{n}.wav") for n in names]
    music_path = os.path.join(assets, "music", "bgm.mp3")
    need_img = [(n, b["visual"]) for n, b, p in zip(names, beats, img_paths) if not os.path.exists(p)]
    need_vo = [(n, b["narration"]) for n, b, p in zip(names, beats, vo_paths) if not os.path.exists(p)]
    need_music = not os.path.exists(music_path)
    if need_img or need_vo or need_music:
        with studio.studio_session(log, need_comfy=bool(need_img or need_music)):
            if need_img:
                studio.images(need_img, stage_rel, work, log, style=STYLE)
            if need_music:
                studio.music(script["music"]["tags"], script["music"]["bpm"], seconds + 5, stage_rel, work, log)
            if need_vo:
                studio.voice(need_vo, assets, work, log)
    _collect(stage, assets, "img")
    _collect(stage, assets, "music")
    missing = [p for p in img_paths + vo_paths if not os.path.exists(p)]
    if missing:
        raise RuntimeError(f"生成後還缺檔案：{missing[:3]}")

    # 5. 合成
    final, timing = assemble.assemble(ep, work, beats, img_paths, vo_paths, music_path, log)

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
    prov.append({"file": "工作檔/subs.ass", "kind": "subtitle-font", "model": "Noto Sans TC Bold（燒字幕）",
                 "license": "OFL-1.1", "source": "https://github.com/google/fonts/tree/main/ofl/notosanstc"})
    with open(os.path.join(work, "provenance.json"), "w", encoding="utf-8") as f:
        json.dump({"topic": topic, "created": dt.datetime.now().isoformat(timespec="seconds"),
                   "assets": prov, "brain": "claude-code"}, f, ensure_ascii=False, indent=2)

    # 7. 發佈資料
    # AI 標示政策（2026-12-15 使用者決定）：這條流水線做的片全部是 AI 生成，一律標示「變造或合成內容」，
    # 不管畫面寫實或卡通。只有使用者自己拍的素材（未來的 own-footage 流程）才另外判斷。
    pub = {"youtube": {**script["youtube"], "categoryId": "27", "privacyStatus": "private",
                       "containsSyntheticMedia": True, "aiStyleRealistic": script["synthetic_realistic"],
                       "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False},
           "instagram": script["instagram"], "sources": script["sources"]}
    pp = os.path.join(work, "publish.json")
    if os.path.exists(pp):  # 已經人工或大腦改過的文案要保留，不覆蓋
        with open(pp, encoding="utf-8") as f:
            pub = json.load(f)
        log("發佈文字：沿用既有的 publish.json")
    else:
        with open(pp, "w", encoding="utf-8") as f:
            json.dump(pub, f, ensure_ascii=False, indent=2)
    _write_copy(ep, script, pub)

    # 8. 品管
    results = qc.run(ep, work, script, prov)
    with open(os.path.join(work, "qc.json"), "w", encoding="utf-8") as f:
        json.dump([{"check": c, "ok": ok, "detail": d} for c, ok, d in results], f, ensure_ascii=False, indent=2)
    for c, ok, d in results:
        log(("✅ " if ok else "❌ ") + f"{c}：{d}")
    bad = sum(1 for _, ok, _ in results if not ok)
    log(f"完成，{time.time() - t0:.0f} 秒。成品：{final}（品管 {len(results) - bad}/{len(results)} 通過）")
    return 0 if bad == 0 else 1
