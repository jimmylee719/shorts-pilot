"""P0：給一個主題，離線做出一支 9:16 成品（不發佈）。每一步做完會寫檔，重跑時跳過已完成的步驟。"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import time

from ..paths import OUTPUT, SOCIAL_HOME, STAGING
from .. import settings
from ..providers.brain import ask_json, load_schema
from . import assemble, blender, lessons, qc, studio, studio_rules, variety
from .cache import BeatCache, file_hash, fingerprint

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
STYLE = "vertical 9:16 composition, cinematic soft lighting, rich color, clean subject"


def _slug(topic):
    if topic.isascii():  # 英文主題：空白換成 -，保留可讀性（Why-cats-knock-things-off-tables）
        s = re.sub(r"[^A-Za-z0-9]+", "-", topic).strip("-")
        return s[:48].rstrip("-") or "untitled"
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


LANGS = {
    # 語言設定（2026-12-15 決定：英文頻道為主，中文頻道之後再開）
    "en": {"script": "script.en.md", "playbook": "copy-playbook.en.md", "schema": "script.en.v1.json",
           "yt_lang": "en", "speaker": "Ryan", "tts_lang": "English",
           "instruct": "Warm, upbeat American English short-video narrator, natural and slightly fast"},
    "zh": {"script": "script.md", "playbook": "copy-playbook.md", "schema": "script.v1.json",
           "yt_lang": "zh-Hant", "speaker": "Serena", "tts_lang": "Chinese",
           "instruct": "用台灣口音、自然有精神的短影音旁白語氣說，語速稍快"},
}


def default_lang():
    return settings.load().get("content", {}).get("lang", "en")


def _size(text, lang):
    return len(text.split()) if lang == "en" else len(text)


IMAGE_MODEL, CLIP_MODEL = "z-image-turbo", "FastWan2.2-TI2V-5B (Q6_K)"
VOICE_MODEL, MUSIC_MODEL = "qwen3-tts-1.7b-customvoice", "ace-step-1.5"

MOTION_HINT = ("Subtle natural movement: the subject breathes, blinks and shifts slightly, "
               "soft ambient motion in the background, static camera, smooth and stable")


def default_motion():
    return settings.load().get("content", {}).get("motion", "i2v")


def _motion_text(b):
    """給圖生影片模型的動作描述：腳本有 motion_prompt 就用，沒有就用畫面描述加通用動作。"""
    return b.get("motion_prompt") or f"{b['visual']}. {MOTION_HINT}"


def overrides(work):
    """控制台「看片檢查」寫的單段調整：工作檔/overrides.json
    {"redo": [要換種子重做的段], "still": [改用推鏡的段], "seed": {段: 種子}}。"""
    try:
        with open(os.path.join(work, "overrides.json"), encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    return {"redo": list(d.get("redo") or []), "still": list(d.get("still") or []), "seed": dict(d.get("seed") or {})}


def _save_overrides(work, ov):
    with open(os.path.join(work, "overrides.json"), "w", encoding="utf-8") as f:
        json.dump(ov, f, ensure_ascii=False, indent=2)


def _make_scene(scene_id, lines, day):
    """Blender 程式場景片型（pipeline/scene.py）：主題、長度、文案都由範本決定。"""
    from . import scene
    t = scene.get(scene_id)
    ep, _, work, _, _ = _episode_dir(t["topic"], day)
    logf = open(os.path.join(work, "run.log"), "a", encoding="utf-8")

    def log(msg):
        line = f"{dt.datetime.now():%H:%M:%S} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    log(f"開始：{t['topic']}（目標 {round(t['seconds'])} 秒，語言 en）→ {ep}")
    return scene.make(scene_id, lines, day, log=log)


def make(topic, seconds=40, day=None, lang=None, motion=None, scene_id=None, lines=None):
    lang = lang or default_lang()
    motion = motion or default_motion()
    if motion == "scene":
        return _make_scene(scene_id, lines, day)
    if motion == "blender":
        ok, why = blender.ready()
        if not ok:
            raise RuntimeError("不能用 Blender 動畫：" + why)
    L = LANGS[lang]
    ep, assets, work, stage, stage_rel = _episode_dir(topic, day)
    logf = open(os.path.join(work, "run.log"), "a", encoding="utf-8")

    def log(msg):
        line = f"{dt.datetime.now():%H:%M:%S} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    t0 = time.time()
    log(f"開始：{topic}（目標 {seconds} 秒，語言 {lang}）→ {ep}")

    # 1. 腳本（大腦）
    sp = os.path.join(work, "script.json")
    if not os.path.exists(sp):
        schema = load_schema(L["schema"])
        with open(os.path.join(ROOT, "prompts", L["script"]), encoding="utf-8") as f:
            tpl = f.read()
        with open(os.path.join(ROOT, "prompts", L["playbook"]), encoding="utf-8") as f:
            playbook = f.read()
        n = max(4, min(8, round(seconds / 6)))
        prompt = tpl.format(playbook=playbook, topic=topic, seconds=seconds, chars=seconds * 4, words=round(seconds * 2.2),
                            beats_min=n - 1, beats_max=n + 1, schema=json.dumps(schema, ensure_ascii=False))
        rot = variety.pick_rotation(exclude=ep)  # 格式與畫風輪替（config/niche.yaml）
        log(f"輪替：格式 {rot['format']}、畫風 {rot['style']}")
        learned = lessons.block(["script", "visual", "motion"])
        if learned:
            log(f"照評分學到的規則寫腳本（{learned.count(chr(10) + '- ')} 條）")
        rules = studio_rules.block()
        log(f"照 AI 工作室提示詞規則寫畫面與動作（{studio_rules.path()}）" if rules else "⚠ 找不到 AI 工作室的提示詞規則檔，畫面與動作照舊寫")
        script = ask_json(prompt + variety.rotation_prompt(rot) + rules + learned, schema, log=log, purpose="script")
        script["lang"] = lang
        script["rotation"] = rot
        with open(sp, "w", encoding="utf-8") as f:
            json.dump(script, f, ensure_ascii=False, indent=2)
    with open(sp, encoding="utf-8") as f:
        script = json.load(f)
    beats = script["beats"]
    lang = script.get("lang", "zh")  # 舊的中文片沒有 lang 欄位
    L = LANGS[lang]
    unit = "個英文字" if lang == "en" else "字"
    log(f"腳本：{len(beats)} 段，旁白 {sum(_size(b['narration'], lang) for b in beats)} {unit}；標題「{script['youtube']['title']}」")

    # 1b. Blender 動畫模式：請 Claude 排每段的 3D 鏡頭（模型、動作、運動、燈光），存 工作檔/blender_shots.json
    shots = None
    if motion == "blender":
        bp = os.path.join(work, "blender_shots.json")
        if not os.path.exists(bp):
            shots = blender.plan(script, log, request=topic)
            with open(bp, "w", encoding="utf-8") as f:
                json.dump(shots, f, ensure_ascii=False, indent=2)
        with open(bp, encoding="utf-8") as f:
            shots = json.load(f)
        log("Blender 鏡頭：" + "、".join(f"{s['model']}／{s.get('action', '-')}／{s['move']}" for s in shots))
        for s in shots:
            if s.get("why"):
                log(f"  第 {s['beat'] + 1} 段：{s['why']}")
        script["synthetic_realistic"] = blender.realistic(shots)  # 畫面寫實與否看用的模型

    # 2–4. 本機生成（拿工作室鎖、卸載 9b、開 ComfyUI）
    names = [f"b{i:02d}" for i in range(len(beats))]
    img_paths = [os.path.join(assets, "img", f"{n}_00001_.png") for n in names]
    vo_paths = [os.path.join(assets, "voice", "vo", f"{n}.wav") for n in names]
    music_path = os.path.join(assets, "music", "bgm.mp3")
    style = variety.style_prompt(script, STYLE)
    # 每段素材記指紋：只有輸入改過的段落會重做（見 cache.py）
    cache = BeatCache(ep, work, log)
    fp_img = [fingerprint("img", IMAGE_MODEL, style, b["visual"], 1000 + i) for i, b in enumerate(beats)]
    fp_vo = [fingerprint("vo", VOICE_MODEL, L["speaker"], L["instruct"], L["tts_lang"], b["narration"]) for b in beats]
    fp_music = fingerprint("music", MUSIC_MODEL, script["music"]["tags"], script["music"]["bpm"], seconds + 5)
    need_img = [] if shots else [(n, b["visual"]) for n, b, p, f in zip(names, beats, img_paths, fp_img)
                                 if cache.need(p, f)]  # Blender 模式的圖從 3D 片段取格，不用生圖
    need_vo = [(n, b["narration"]) for n, b, p, f in zip(names, beats, vo_paths, fp_vo) if cache.need(p, f)]
    need_music = cache.need(music_path, fp_music)
    if need_img or need_vo or need_music:
        with studio.studio_session(log, need_comfy=bool(need_img or need_music)):
            if need_img:
                studio.images(need_img, stage_rel, work, log, style=style)
            if need_music:
                studio.music(script["music"]["tags"], script["music"]["bpm"], seconds + 5, stage_rel, work, log)
            if need_vo:
                studio.voice(need_vo, assets, work, log, speaker=L["speaker"], instruct=L["instruct"],
                             language=L["tts_lang"])
    _collect(stage, assets, "img")
    _collect(stage, assets, "music")
    for p, f in zip((vo_paths + [music_path]) if shots else (img_paths + vo_paths + [music_path]),
                    (fp_vo + [fp_music]) if shots else (fp_img + fp_vo + [fp_music])):
        cache.done(p, f)
    cache.save()
    missing = [p for p in (vo_paths if shots else img_paths + vo_paths) if not os.path.exists(p)]
    if missing:
        raise RuntimeError(f"生成後還缺檔案：{missing[:3]}")

    # 4b. 動態畫面：每段用圖生影片（FastWan2.2 5B），長度依旁白；做不出來的段落合成時自動改用推鏡
    clip_paths = [os.path.join(assets, "clips", f"{n}.mp4") for n in names]
    ov = overrides(work)
    for n in ov["redo"]:  # 控制台按了「重做這一段」：舊片搬到 _舊版，換一個種子重做
        cp = os.path.join(assets, "clips", f"{n}.mp4")
        if os.path.exists(cp):
            dst = os.path.join(assets, "_舊版", cache.stamp, "clips", f"{n}.mp4")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(cp, dst)
            log(f"{n}：照控制台的要求重做（種子 {ov['seed'].get(n)}，舊片在 素材/_舊版/{cache.stamp}/）")
    if ov["redo"] and os.path.exists(os.path.join(work, "drift.json")):  # 重做的段要重新量漂移
        with open(os.path.join(work, "drift.json"), encoding="utf-8") as f:
            dj = json.load(f)
        with open(os.path.join(work, "drift.json"), "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in dj.items() if k not in ov["redo"]}, f, ensure_ascii=False, indent=2)
    if motion == "i2v":
        clip_jobs = [(n, img, _motion_text(b), assemble.clip_frames(assemble.beat_seconds(vo, i, len(beats)),
                                                                    float(b.get("slow") or 1.0)))
                     for i, (n, b, img, vo) in enumerate(zip(names, beats, img_paths, vo_paths))]
        size = "x".join(map(str, studio.clip_size()))
        fp_clip = [fingerprint("clip", CLIP_MODEL, file_hash(img), t, fr, size, "lock-ref-v1") for _, img, t, fr in clip_jobs]
        need_clip = [j for j, cp, f in zip(clip_jobs, clip_paths, fp_clip) if cache.need(cp, f)]
        if need_clip:
            log(f"動態畫面：{len(need_clip)} 段要做（{size}），每段約 10–14 分鐘")
            with studio.studio_session(log, need_comfy=True):
                studio.clips(need_clip, stage_rel, work, log, seeds=ov["seed"])
            src = os.path.join(OUTPUT, "videos", stage_rel, "clips")
            os.makedirs(os.path.join(assets, "clips"), exist_ok=True)
            todo = {j[0] for j in need_clip}
            for n, cp, img in zip(names, clip_paths, img_paths):
                got = sorted(glob.glob(os.path.join(src, f"{n}_*.mp4")))
                if got and (n in todo or not os.path.exists(cp)):
                    shutil.move(got[-1], cp)
                    if studio.color_lock(cp, img, log):
                        log(f"{n}：已去掉開頭跳色、顏色鎖回起始圖")
        for cp, f in zip(clip_paths, fp_clip):
            cache.done(cp, f)
        cache.save()
        # 漂移把關（AI 工作室 training-method.md：先鎖色再量）：最後一格離起始圖太遠＝模型重畫了，這段改用推鏡
        dp = os.path.join(work, "drift.json")
        try:
            with open(dp, encoding="utf-8") as f:
                drifts = json.load(f)
        except (OSError, ValueError):
            drifts = {}
        lo = studio.drift_min()
        for i, (n, cp, img, f) in enumerate(zip(names, clip_paths, img_paths, fp_clip)):
            if not os.path.exists(cp):
                continue
            if (drifts.get(n) or {}).get("fp") != f:
                d = studio.drift(cp, img)
                if d:
                    drifts[n] = dict(d, fp=f)
            d = drifts.get(n)
            if d:
                ok = d["sim"] >= lo
                d["ok"] = ok
                log(f"{n}：漂移 開頭 {d['d08']:.1f}、後段 {d['d8e']:.1f}、最後一格像起始圖 {d['sim']:.1f}%"
                    + ("" if ok else f"（低於 {lo:.0f}%，這段改用推鏡）"))
                if not ok:
                    clip_paths[i] = None
        with open(dp, "w", encoding="utf-8") as f:
            json.dump(drifts, f, ensure_ascii=False, indent=2)
    elif shots:
        # Blender 動畫：每段渲染剛好旁白長度的 3D 片段（AI 工作室 blender_shot.py），再取一格當這段的圖
        bw, bh = blender.size()
        secs = [assemble.beat_seconds(vo, i, len(beats)) for i, vo in enumerate(vo_paths)]
        fp_clip = [fingerprint("blender", s, blender.model_version(s), round(sec, 2), bw, bh, "shot-v1")
                   for s, sec in zip(shots, secs)]
        need = [(n, s, sec, cp) for n, s, sec, cp, f in zip(names, shots, secs, clip_paths, fp_clip) if cache.need(cp, f)]
        if need:
            log(f"Blender 動畫：{len(need)} 段要渲染（{bw}x{bh}），每段約 3–10 分鐘")
            with studio.studio_session(log, need_comfy=False):
                if studio._comfy_up():
                    studio._free_comfy(log)  # 使用者開著的 ComfyUI 先釋放記憶體
                blender.render(need, work, stage, log, title=f"shorts-pilot {_slug(topic)[:30]}")
        for cp, f in zip(clip_paths, fp_clip):
            cache.done(cp, f)
        cache.save()
        for cp, img in zip(clip_paths, img_paths):
            if not os.path.exists(img) or os.path.getmtime(cp) > os.path.getmtime(img):
                blender.still(cp, img)
        beats = [dict(b, slow=1.0) for b in beats]  # 3D 片段本來就是正確長度，不再放慢
    else:
        clip_paths = [None] * len(beats)
    for n in ov["still"]:  # 控制台按了「這段改用推鏡」
        if n in names and clip_paths[names.index(n)]:
            clip_paths[names.index(n)] = None
            log(f"{n}：照控制台的要求改用推鏡")
    if ov["redo"]:
        _save_overrides(work, dict(ov, redo=[]))

    # 5. 合成
    final, timing = assemble.assemble(ep, work, beats, img_paths, vo_paths, music_path, log, lang=lang,
                                      clips=clip_paths, clip_kind="Blender 3D 動畫" if shots else "AI 動態")
    if lang == "en" and all(b.get("narration_zh") for b in beats):
        # 繁中「可選字幕」：同一套時間軸，上傳時另外加成 YouTube 字幕軌（不燒進畫面）
        zh_timing = [(t0_, vsec, b["narration_zh"]) for (t0_, vsec, _), b in zip(timing, beats)]
        n_zh = assemble.build_srt(zh_timing, os.path.join(work, "subs.zh-Hant.srt"), lang="zh")
        log(f"繁中可選字幕 {n_zh} 句（工作檔/subs.zh-Hant.srt）")

    # 6. 出處紀錄
    prov = []
    if shots:
        for s, p, cp in zip(shots, img_paths, clip_paths):
            prov.append(dict(blender.provenance(s, os.path.relpath(p, ep)), kind="image", note="從 3D 片段取的一格"))
            prov.append(blender.provenance(s, os.path.relpath(cp, ep)))
    for i, (b, p) in enumerate([] if shots else zip(beats, img_paths)):
        prov.append({"file": os.path.relpath(p, ep), "kind": "image", "model": "z-image-turbo",
                     "license": "Apache-2.0", "prompt": f"{style}, {b['visual']}", "seed": 1000 + i})
    drifts = {}
    if not shots and os.path.exists(os.path.join(work, "drift.json")):
        with open(os.path.join(work, "drift.json"), encoding="utf-8") as f:
            drifts = json.load(f)
    for n, b, p in zip(names, beats, clip_paths):
        if p and os.path.exists(p) and not shots:
            d = drifts.get(n) or {}
            prov.append({"file": os.path.relpath(p, ep), "kind": "video-clip", "model": "FastWan2.2-TI2V-5B (Q6_K)",
                         "license": "Apache-2.0", "prompt": _motion_text(b),
                         **({"similarity": d["sim"]} if "sim" in d else {})})
    for p in vo_paths:
        prov.append({"file": os.path.relpath(p, ep), "kind": "voice", "model": "qwen3-tts-1.7b-customvoice",
                     "license": "Apache-2.0", "speaker": L["speaker"]})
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
                       "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False,
                       "defaultLanguage": L["yt_lang"], "defaultAudioLanguage": L["yt_lang"]},
           "instagram": script["instagram"], "sources": script["sources"]}
    pp = os.path.join(work, "publish.json")
    if os.path.exists(pp):  # 已經人工或大腦改過的文案要保留，不覆蓋
        with open(pp, encoding="utf-8") as f:
            pub = json.load(f)
        log("發佈文字：沿用既有的 publish.json")
    if shots:  # CC BY 模型的署名一定要在說明裡（既有的 publish.json 也補上）
        pub = blender.with_credits(pub, blender.attributions(shots))
        pub["youtube"]["aiStyleRealistic"] = script["synthetic_realistic"]
    with open(pp, "w", encoding="utf-8") as f:
        json.dump(pub, f, ensure_ascii=False, indent=2)
    _write_copy(ep, script, pub)

    # 8. 品管
    results = qc.run(ep, work, script, prov, lang=lang, pub=pub)
    with open(os.path.join(work, "qc.json"), "w", encoding="utf-8") as f:
        json.dump([{"check": c, "ok": ok, "detail": d} for c, ok, d in results], f, ensure_ascii=False, indent=2)
    for c, ok, d in results:
        log(("✅ " if ok else "❌ ") + f"{c}：{d}")
    bad = sum(1 for _, ok, _ in results if not ok)
    log(f"完成，{time.time() - t0:.0f} 秒。成品：{final}（品管 {len(results) - bad}/{len(results)} 通過）")
    return 0 if bad == 0 else 1
