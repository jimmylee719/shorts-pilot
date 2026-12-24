"""場景片「變化版」（2026-12-20）：同一個 AI 工作室場景腳本換參數＝一支新片，片庫才撐得住每頻道每天 2 支。

寫法（resources/scenes.yaml，在片型底下）：
  variant_knobs:            # 這個片型允許改哪些參數、範圍多少（人寫的變化版和 Claude 提的都照這個驗證）
    masses: {list: 3, min: 1, max: 2000, increasing: true}
    layers: {min: 30, max: 52, int: true}
  variants:
  - id: heavy               # 片庫代號會是「片型:id」，例如 phys_wrecking_v2:heavy
    params: {masses: [100, 300, 1000]}     # 傳給 render_scene.py --params-json
    expect: [smash, smash, smash]          # 量測結果（每一輪）；和 stats.json 對不上就不進片庫
    topic / menu / labels / narration / hook / sfx / cover_at / instagram / youtube: {title, description, tags}  # 蓋過範本

規則：
- 只能改 variant_knobs 有列的參數、要在範圍內、至少要和原片不一樣、不能和別的變化版參數一模一樣（每支片要看得出差別，
  YouTube「不真實內容」政策）。
- 有 expect 的片型（物理片）一定要先跑過模擬（render_scene.py --sim-only），stats.json 量出來的結果和 expect 一致才算 ready；
  沒跑過、或結果不同的不會被每晚排片挑到。正式渲染完會再比一次，對不上就不上傳（旁白不能講模擬沒發生的事）。
- 有量測器的片型，音效時間點照量測結果自動排（撞擊、倒塌的那一格），不用手寫。
- 片庫不夠時，Claude 可以提新的變化版（refill）：先提參數→模擬→看量測結果寫文案→驗證→存進 DATA/scene-variants.json。
"""
import datetime as dt
import importlib.util
import json
import os
import re

from ..paths import DATA, OUTPUT

SEP = ":"
AUTO = os.path.join(DATA, "scene-variants.json")
OVERRIDE = ("topic", "menu", "labels", "narration", "hook", "sfx", "cover_at", "instagram", "youtube", "label_style", "captions")
BASE_ONLY = ("variants", "variant_knobs", "variant_defaults", "variant_max_params")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_]{1,30}$")


def split(key):
    """「片型:變化版」→ (片型, 變化版或 None)。"""
    sid, _, vid = str(key).partition(SEP)
    return sid, (vid or None)


# ---------- 參數範圍 ----------
def check_value(name, spec, v):
    """一個參數照 variant_knobs 的規格檢查，回傳問題（空字串＝沒問題）。"""
    if "choices" in spec:
        return "" if v in spec["choices"] else f"{name} 只能是 {spec['choices']}"
    if "list" in spec:
        if not isinstance(v, list) or len(v) != int(spec["list"]):
            return f"{name} 要是 {spec['list']} 個數字的清單"
        vals = v
    else:
        vals = [v]
    for x in vals:
        if isinstance(x, bool) or not isinstance(x, (int, float)):
            return f"{name} 要是數字"
        if spec.get("int") and int(x) != x:
            return f"{name} 要是整數"
        if "min" in spec and x < spec["min"] or "max" in spec and x > spec["max"]:
            return f"{name}={x} 超出範圍 {spec.get('min')}–{spec.get('max')}"
    if spec.get("increasing") and any(b <= a for a, b in zip(vals, vals[1:])):
        return f"{name} 要由小到大（一輪比一輪大，才是同一個變數的比較）"
    return ""


def problems(base, v, siblings=()):
    """一個變化版有什麼問題（空清單＝可以用）。base＝scenes.yaml 裡的片型（含 variant_knobs、params 預設）。"""
    out = []
    vid = v.get("id") or ""
    if not ID_RE.match(vid):
        out.append(f"id「{vid}」只能用小寫英數和底線（2–31 字）")
    knobs = base.get("variant_knobs") or {}
    params = v.get("params") or {}
    if not params:
        out.append("沒有 params：參數跟原片一樣，就不是新的一支片")
    if len(params) > int(base.get("variant_max_params", 1)):
        out.append(f"一次只能改 {base.get('variant_max_params', 1)} 個參數（一次一個變數，才看得出是什麼造成差別）")
    for k, val in params.items():
        if k not in knobs:
            out.append(f"參數 {k} 不在 variant_knobs（允許：{', '.join(knobs) or '無'}）")
            continue
        p = check_value(k, knobs[k], val)
        if p:
            out.append(p)
    defaults = base.get("variant_defaults") or {}
    if params and all(defaults.get(k) == val for k, val in params.items()):
        out.append("參數和原片完全一樣")
    for s in siblings:
        if s is not v and s.get("id") != vid and (s.get("params") or {}) == params:
            out.append(f"參數和變化版 {s.get('id')} 一模一樣")
        if s is not v and s.get("id") == vid:
            out.append(f"id {vid} 重複")
    for k in v:
        if k not in OVERRIDE + ("id", "params", "expect", "measured", "source", "created", "note"):
            out.append(f"不認得的欄位 {k}")
    if base.get("variant_measure") and not v.get("expect"):
        out.append("物理片的變化版要寫 expect（每一輪的量測結果）")
    return out


def merge(base, v):
    """範本＋變化版 → 一個完整片型（youtube 逐欄合併，其他欄位整個蓋過）。"""
    out = {k: val for k, val in base.items() if k not in BASE_ONLY}
    for k in OVERRIDE:
        if k not in v:
            continue
        if k == "youtube":
            out["youtube"] = {**(base.get("youtube") or {}), **v["youtube"]}
        else:
            out[k] = v[k]
    if "menu" not in v:
        out["menu"] = f"{base.get('menu', '')}・變化版 {v.get('id')}"
    out["params"] = dict(v.get("params") or {})
    out["variant"] = v["id"]
    out["expect"] = v.get("expect")
    out["variant_source"] = v.get("source", "scenes.yaml")
    return out


# ---------- Claude 提的變化版（DATA，不進 repo） ----------
def load_auto():
    try:
        with open(AUTO, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_auto(sid, v):
    d = load_auto()
    d.setdefault(sid, [])
    d[sid] = [x for x in d[sid] if x.get("id") != v["id"]] + [v]
    os.makedirs(DATA, exist_ok=True)
    tmp = AUTO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, AUTO)


def all_for(sid, base):
    """這個片型的所有變化版：scenes.yaml 寫的在前，Claude 提的（DATA）在後。"""
    return list(base.get("variants") or []) + [dict(v, source=v.get("source", "brain")) for v in load_auto().get(sid, [])]


# ---------- AI 工作室：指紋、模擬結果 ----------
_RS = {}


def render_scene(tool):
    """把 AI 工作室的 render_scene.py 當模組載入（只用 fingerprint/params，不在這裡跑 Blender）。"""
    m = _RS.get(tool)
    st = os.stat(tool).st_mtime if os.path.exists(tool) else None
    if m is None or m[0] != st:
        spec = importlib.util.spec_from_file_location("render_scene_studio", tool)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _RS[tool] = m = (st, mod)
    return m[1]


def out_dir(sid, fp):
    """渲染／模擬輸出資料夾（和 scene._render 同一個地方）：AI素材/3d/scenes/<片型>/<指紋>/。"""
    return os.path.join(OUTPUT, "3d", "scenes", sid, fp)


def stats_path(tool, sid, params):
    try:
        fp = render_scene(tool).fingerprint(sid, params or None)
    except Exception:
        return None, None
    return fp, os.path.join(out_dir(sid, fp), "stats.json")


# ---------- 量測器：stats.json → 每一輪的結果 ----------
WRECK_SEG_START = {"R1": 0.0, "R2": 4.5, "R3": 9.5, "RP": 14.5}   # 輸出時間軸（world_phys_wrecking_v2 的 SEG）
OUTCOMES = {
    "stands": "tower stands, ball bounces off (under 60 bricks moving)",
    "chips": "60–299 bricks knocked loose, most of the tower stands",
    "topple": "300+ bricks fall, but more than 0.75 s after the hit (tower tips/collapses late)",
    "smash": "300+ bricks moving within 0.75 s of the hit (ball punches through)",
}


def measure_wrecking(stats):
    """world_phys_wrecking_v2 的 stats.json → [{seg, kg, outcome, hit_t, onset_t, peak}]（時間＝成品秒數）。
    分類看該輪畫面裡（不是整段模擬）同時在動的積木數：<60 stands、<300 chips、撞擊後 0.75 秒內就 ≥300 smash、之後才 ≥300 topple。"""
    rounds = []
    tl = {x["seg"]: x for x in stats["timeline"]}
    for seg in ("R1", "R2", "R3"):
        hit_f = stats["hit_out_frame"][seg]
        rows = stats["debris_active"][seg]
        after = [(f, n) for f, n in rows if f >= hit_f - 1]
        peak = max([n for _, n in after] or [0])
        big = next((f for f, n in after if n >= 300), None)
        some = next((f for f, n in after if n >= 60), None)
        if peak < 60:
            oc = "stands"
        elif peak < 300:
            oc = "chips"
        elif (big - hit_f) / 24 <= 0.75:
            oc = "smash"
        else:
            oc = "topple"
        on = big if big is not None else some
        rounds.append({"seg": seg, "kg": tl[seg]["kg"], "outcome": oc, "peak": peak,
                       "hit_t": round((hit_f - 1) / 24, 2), "onset_t": round((on - 1) / 24, 2) if on else None})
    rp = stats["hit_out_frame"].get("RP")
    return {"rounds": rounds, "replay_hit_t": round((rp - 1) / 24, 2) if rp else None,
            "pendulum": stats.get("pendulum"), "masses": stats.get("masses")}


# 音效照量測結果排（字串和原片一樣，earshot 做過的就沿用）
_SWING = ["swinging chain rattle, soft air whoosh", "swinging chain rattle, soft air whoosh", "deep whoosh, heavy chain clank"]
_HIT = ["hollow plastic ball knocking a plastic brick tower, short dull thunk", "metal ball clunk into plastic bricks, dull heavy knock",
        "heavy steel ball smashing through plastic bricks, deep thud, sharp plastic crack burst"]


def sfx_wrecking(m):
    out = []
    for i, r in enumerate(m["rounds"]):
        st = WRECK_SEG_START[r["seg"]]
        out.append({"sound": _SWING[i], "volume": 0.5 if i < 2 else 0.6, "at": [st]})
        out.append({"sound": _HIT[i], "volume": 0.7 if i < 2 else 0.8, "at": [round(r["hit_t"] + 0.04, 2)]})
        oc, on = r["outcome"], r["onset_t"]
        if oc == "stands":
            out.append({"sound": "a few small plastic bricks clattering on a hard floor", "volume": 0.6, "at": [round(r["hit_t"] + 0.08, 2)]})
        elif oc == "chips":
            out.append({"sound": "a few small plastic bricks clattering on a hard floor", "volume": 0.7, "at": [round((on or r["hit_t"]) + 0.05, 2)]})
        elif oc == "topple":
            out.append({"sound": "faint plastic creaks and ticks as bricks shift", "volume": 0.5, "at": [round(r["hit_t"] + 0.16, 2)]})
            # 量測每 4 格取一次樣，真正開始倒在前一個取樣點之後：提早 0.17 秒（原片手排 6.83，量到 7.17）
            out.append({"sound": "cascade of hundreds of plastic toy bricks clattering onto a hard floor", "volume": 0.75,
                        "at": [round(max(r["hit_t"] + 0.3, on - 0.17), 2)]})
        else:
            out.append({"sound": "dense plastic brick avalanche, crisp clicky clatter", "volume": 0.75, "at": [round(r["hit_t"] + 0.12, 2)]})
    out.append({"sound": "low slow motion air swell", "volume": 0.6, "at": [14.5]})
    if m.get("replay_hit_t"):
        last = m["rounds"][-1]["outcome"]
        out.append({"sound": "pitched down slow motion deep impact boom with plastic crunch", "volume": 0.8, "at": [m["replay_hit_t"]]})
        if last == "smash":   # 重播只到撞擊後約 1 秒（玩具時間）：慢慢倒的塔在重播裡還沒倒，不加碎塊聲
            out.append({"sound": "slow motion plastic debris rain, pitched down", "volume": 0.6, "at": [round(m["replay_hit_t"] + 0.04, 2)]})
    out.append({"sound": "last plastic bricks settling and ticking", "volume": 0.5, "at": [17.29]})
    return out


MEASURE = {"wrecking": (measure_wrecking, sfx_wrecking)}


def measured(t, tool):
    """量測結果（dict）或 None（還沒模擬）。t＝合併後的片型（有 variant_measure、params）。"""
    kind = t.get("variant_measure")
    if not kind:
        return None
    fp, path = stats_path(tool, t.get("base") or t["id"], t.get("params"))
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return dict(MEASURE[kind][0](json.load(f)), fingerprint=fp)


def outcomes_of(m):
    return [r["outcome"] for r in (m or {}).get("rounds", [])]


def verify(t, m):
    """expect 和量測一致？回傳 (ok, 說明)。"""
    if not t.get("variant_measure"):
        return True, "不用量測"
    if m is None:
        return False, "還沒跑模擬（render_scene.py --sim-only）"
    got, want = outcomes_of(m), list(t.get("expect") or [])
    if got != want:
        return False, f"模擬結果 {got} 和文案寫的 {want} 不一樣"
    if got and all(x == "stands" for x in got):
        return False, "三輪塔都沒倒：沒有看點，不做成片"
    masses = (t.get("params") or {}).get("masses")
    if masses and [r["kg"] for r in m["rounds"]] != list(masses):
        return False, "模擬的球重和參數對不上"
    return True, "模擬結果和文案一致：" + "、".join(f"{r['kg']:g} kg {r['outcome']}" for r in m["rounds"])


def apply_measure(t, m):
    """把量測結果套進片型：音效時間點照實測（撞擊、倒塌）。"""
    kind = t.get("variant_measure")
    if kind and m:
        t["sfx"] = MEASURE[kind][1](m)
        t["measured"] = {"outcomes": outcomes_of(m), "fingerprint": m["fingerprint"],
                         "rounds": [{k: r[k] for k in ("kg", "outcome", "peak", "hit_t", "onset_t")} for r in m["rounds"]]}
    return t


# ---------- 片庫不夠時：請 Claude 提變化版 ----------
SCHEMA = "scene_variants.v1.json"
COPY_SCHEMA = "scene_variant_copy.v1.json"


def _summary(t):
    return {"id": t["id"], "topic": t["topic"], "title": t["youtube"]["title"]}


def propose_prompt(sid, base, existing, n):
    knobs = json.dumps(base.get("variant_knobs") or {}, ensure_ascii=False)
    have = json.dumps([{"id": v["id"], "params": v.get("params"), "expect": v.get("expect")} for v in existing], ensure_ascii=False)
    return (
        f"YouTube Shorts 物理模擬頻道，片型 {sid}：{base.get('menu')}。原片：{base['topic']}。\n"
        f"每支片只比較一個變數（三輪只有球重不同，同擺長、同擊中點），其他參數是整支片的條件。\n"
        f"可以改的參數和範圍（JSON）：{knobs}\n預設值：{json.dumps(base.get('variant_defaults') or {})}\n"
        f"已經有的變化版（不能重複，也不要只差一點點）：{have}\n"
        f"結果分類：{json.dumps(OUTCOMES, ensure_ascii=False)}\n"
        f"每個變化版的 params 只能有 {base.get('variant_max_params', 1)} 個鍵（一次只改一個條件），不要放和預設值一樣的參數。\n"
        f"請提 {n} 個新的變化版，每個要讓觀眾一眼看出和已有的不同（不同的球重組合、塔高、球大小、摩擦或彈性），"
        f"而且有可能出現有趣的結果差異。只填參數和你的預測（預測錯沒關係，系統會先模擬再決定）。"
    )


def copy_prompt(sid, base, v, m):
    from ..analytics.copylab import hint
    learned = hint(base.get("channel"))
    rounds = "；".join(f"第 {i + 1} 輪 {r['kg']:g} kg：{OUTCOMES[r['outcome']]}" for i, r in enumerate(m["rounds"]))
    ex = {"topic": base["topic"], "title": base["youtube"]["title"], "notes": [l.get("note") for l in base.get("labels") or []]}
    return (
        f"YouTube Shorts 物理模擬頻道 Impact Lab，片型 {sid}。這支的條件（和原片的差別）：{json.dumps(v['params'])}，"
        f"原片預設：{json.dumps(base.get('variant_defaults') or {})}。\n"
        f"Blender 模擬實際量到的結果（只能寫這些，不能誇大或寫沒發生的事）：{rounds}。\n"
        f"原片文案當參考：{json.dumps(ex, ensure_ascii=False)}\n"
        f"請寫英文文案：topic（影片主題，60 字元內）、title（標題含 1 個 emoji，球重數字要和參數一樣）、description（2–4 段，"
        f"講清楚這次改了什麼、結果是什麼，結尾問觀眾問題，最後一行 hashtags）、tags（8–15 個）、"
        f"notes（4 個標籤小字：前 3 個是每一輪的說明，第 4 個是慢動作重播的說明，每個 30 字元內）。"
        + (f"\n這個頻道自己的數據說（每週更新，照做，但不能違反上面的規定）：\n{learned}" if learned else "")
    )


def _numbers_ok(text, params):
    """標題／主題裡寫的公斤數要是這支片真的有的球重。"""
    masses = set(float(x) for x in (params.get("masses") or []))
    for num in re.findall(r"(\d[\d,]*(?:\.\d+)?)\s*(?:kg|KG|Kg)", text):
        if masses and float(num.replace(",", "")) not in masses:
            return False
    return True


def build_auto_variant(sid, base, v, m, copy):
    """Claude 的文案＋量測結果 → 變化版（標籤大字由程式照球重產生）。"""
    tl = base.get("labels") or []
    labels = []
    for i, lab in enumerate(tl):
        big = lab["big"]
        if i < len(m["rounds"]):
            big = f"Round {i + 1} · {m['rounds'][i]['kg']:,g} kg"
        labels.append({**lab, "big": big, "note": copy["notes"][i] if i < len(copy["notes"]) else lab.get("note", "")})
    return {"id": v["id"], "params": v["params"], "expect": outcomes_of(m), "source": "brain",
            "created": dt.datetime.now().isoformat(timespec="seconds"), "topic": copy["topic"],
            "labels": labels, "youtube": {"title": copy["title"], "description": copy["description"], "tags": copy["tags"]},
            "instagram": {"caption": copy["title"], "hashtags": (base.get("instagram") or {}).get("hashtags", [])}}


def refill(code, need, log=print, simulate=None, ask=None):
    """片庫缺 need 支時，請 Claude 為這個頻道有 variant_knobs 的片型提新的變化版。
    流程：提參數 → 驗證範圍 → 模擬（--sim-only）→ 用量測結果請 Claude 寫文案 → 驗證 → 存 DATA/scene-variants.json。
    回傳新增的片庫代號清單。simulate(sid, params, log)、ask(prompt, schema, purpose) 可替換（測試用）。"""
    from . import scene
    from ..providers import brain
    ask = ask or (lambda p, s, purpose: brain.ask_json(p, brain.load_schema(s), log=log, purpose=purpose))
    simulate = simulate or scene.simulate
    mine = scene.load_yaml()
    added = []
    for sid, base in mine.items():
        if need <= 0:
            break
        if base.get("channel") != code or not base.get("variant_knobs") or not base.get("variant_measure"):
            continue
        existing = all_for(sid, base)
        try:
            got = ask(propose_prompt(sid, base, existing, min(4, need + 1)), SCHEMA, "variants:propose")
        except Exception as e:
            log(f"變化版：Claude 提案失敗（{e}）")
            continue
        for cand in got.get("variants") or []:
            if need <= 0:
                break
            dflt = base.get("variant_defaults") or {}
            prm = {k: x for k, x in cand["params"].items() if dflt.get(k) != x}   # 和預設一樣的參數不算改
            v = {"id": cand["id"], "params": prm, "expect": cand.get("predict") or ["stands"] * 3}
            bad = problems(base, v, existing)
            bad = [b for b in bad if "expect" not in b]
            if bad:
                log(f"變化版 {sid}:{v['id']} 不採用：" + "；".join(bad))
                continue
            try:
                simulate(sid, v["params"], log)
            except Exception as e:
                log(f"變化版 {sid}:{v['id']} 模擬失敗：{e}")
                continue
            t = merge(dict(base, id=sid, base=sid), v)
            t["base"] = sid
            m = measured(t, scene.TOOL)
            if not m:
                log(f"變化版 {sid}:{v['id']} 沒有模擬結果，不採用")
                continue
            if all(x == "stands" for x in outcomes_of(m)):
                log(f"變化版 {sid}:{v['id']} 三輪塔都沒倒，沒有看點，不採用")
                continue
            try:
                copy = ask(copy_prompt(sid, base, v, m), COPY_SCHEMA, "variants:copy")
            except Exception as e:
                log(f"變化版 {sid}:{v['id']} 文案失敗：{e}")
                continue
            if not (_numbers_ok(copy["title"], v["params"]) and _numbers_ok(copy["topic"], v["params"])):
                log(f"變化版 {sid}:{v['id']} 文案的公斤數和參數對不上，不採用")
                continue
            nv = build_auto_variant(sid, base, v, m, copy)
            save_auto(sid, nv)
            existing.append(nv)
            added.append(f"{sid}{SEP}{nv['id']}")
            need -= 1
            log(f"變化版：新增 {sid}{SEP}{nv['id']}（{'、'.join(outcomes_of(m))}）")
    return added
