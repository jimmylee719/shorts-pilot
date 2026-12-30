"""場景片「變化版」（2026-12-20）：同一個 AI 工作室場景腳本換參數。

**不再做新的**（2026-12-30 使用者：不要重複題材）：一個場景只上架一次（engine/channels.bank）。
這裡留著是因為 12-21～12-30 上架過的破壞球變化版還要查標題、參數和量測結果。

寫法（resources/scenes.yaml，在片型底下）：
  variant_knobs:            # 這個片型允許改哪些參數、範圍多少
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
"""
import datetime as dt
import importlib.util
import json
import os
import re

from ..paths import DATA, OUTPUT

SEP = ":"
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


def all_for(sid, base):
    """這個片型在 scenes.yaml 寫的變化版。"""
    return list(base.get("variants") or [])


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
