"""場景片變化版：參數範圍、合併、量測分類、和文案比對、片庫排序、Claude 補片流程（不跑 Blender）。"""
import json

import pytest

from shorts_pilot.engine import channels
from shorts_pilot.pipeline import scene, variants as V

BASE = {
    "channel": "impact", "menu": "破壞球", "topic": "10 kg vs 20 kg vs 1 Ton", "variant_measure": "wrecking",
    "variant_max_params": 1,
    "variant_defaults": {"masses": [10, 20, 1000], "layers": 45},
    "variant_knobs": {"masses": {"list": 3, "min": 1, "max": 2000, "increasing": True}, "layers": {"min": 30, "max": 52, "int": True}},
    "labels": [{"at": 0, "until": 4.46, "big": "Round 1 · 10 kg", "note": "a"}, {"at": 4.5, "until": 9.46, "big": "Round 2 · 20 kg", "note": "b"},
               {"at": 9.5, "until": 14.46, "big": "Round 3 · 1,000 kg", "note": "c"}, {"at": 14.5, "until": 17.96, "big": "Replay", "note": "d"}],
    "youtube": {"title": "old", "description": "d", "tags": ["x"]}, "instagram": {"caption": "c", "hashtags": ["#a"]},
}


def test_check_value_ranges():
    k = BASE["variant_knobs"]
    assert V.check_value("masses", k["masses"], [5, 50, 500]) == ""
    assert "由小到大" in V.check_value("masses", k["masses"], [50, 5, 500])
    assert "3 個" in V.check_value("masses", k["masses"], [5, 50])
    assert "超出範圍" in V.check_value("masses", k["masses"], [5, 50, 5000])
    assert "整數" in V.check_value("layers", k["layers"], 40.5)
    assert "超出範圍" in V.check_value("layers", k["layers"], 60)
    assert "數字" in V.check_value("layers", k["layers"], True)


def test_problems():
    ok = {"id": "heavy", "params": {"masses": [100, 300, 1000]}, "expect": ["smash"] * 3}
    assert V.problems(BASE, ok, [ok]) == []
    assert any("variant_knobs" in p for p in V.problems(BASE, dict(ok, params={"fric": 0.3}), []))
    assert any("一次只能改" in p for p in V.problems(BASE, dict(ok, params={"masses": [1, 2, 3], "layers": 40}), []))
    assert any("和原片完全一樣" in p for p in V.problems(BASE, dict(ok, params={"layers": 45}), []))
    assert any("一模一樣" in p for p in V.problems(BASE, ok, [ok, dict(ok, id="dup")]))
    assert any("expect" in p for p in V.problems(BASE, {"id": "x1", "params": {"layers": 40}}, []))
    assert any("id" in p for p in V.problems(BASE, dict(ok, id="Bad-Id"), []))
    assert any("不認得" in p for p in V.problems(BASE, dict(ok, voice="x"), []))


def test_merge_overrides_youtube_fields_only():
    v = {"id": "tall", "params": {"layers": 52}, "expect": ["stands", "topple", "smash"], "topic": "Taller tower",
         "youtube": {"title": "new"}}
    t = V.merge(BASE, v)
    assert t["topic"] == "Taller tower" and t["youtube"] == {"title": "new", "description": "d", "tags": ["x"]}
    assert t["params"] == {"layers": 52} and t["variant"] == "tall" and "variant_knobs" not in t
    assert t["menu"].endswith("變化版 tall") and t["labels"] == BASE["labels"]


def _stats(r1, r2, r3, masses=(10, 20, 1000)):
    """debris_active 每 4 格一筆；擊中在 6／114／234 格。"""
    def rows(start, seq):
        return [[start + 4 * i, n] for i, n in enumerate(seq)]
    return {"timeline": [{"seg": s, "kg": m} for s, m in zip(("R1", "R2", "R3"), masses)] + [{"seg": "RP", "kg": masses[2]}],
            "hit_out_frame": {"R1": 6.0, "R2": 114.0, "R3": 234.0, "RP": 368.2}, "masses": list(masses),
            "debris_active": {"R1": rows(1, r1), "R2": rows(109, r2), "R3": rows(229, r3)}}


def test_measure_wrecking_classes():
    st = _stats([0, 0, 6, 4, 0], [0, 0, 7, 5] + [0] * 12 + [579, 1169], [0, 0, 1023, 1043, 610])
    m = V.measure_wrecking(st)
    assert V.outcomes_of(m) == ["stands", "topple", "smash"]           # 原片：10 kg 彈開、20 kg 慢慢倒、1 噸打穿
    assert m["rounds"][1]["onset_t"] == round(172 / 24, 2) and m["replay_hit_t"] == round(367.2 / 24, 2)
    assert V.outcomes_of(V.measure_wrecking(_stats([0, 120, 80], [0], [0]))) == ["chips", "stands", "stands"]
    sfx = V.sfx_wrecking(m)
    cascade = next(s for s in sfx if s["sound"].startswith("cascade"))
    assert cascade["at"] == [round(172 / 24 - 0.17, 2)]                # 倒塌音效照量測時間
    assert not any(s["sound"].startswith("cascade") and s["at"][0] < 4.5 for s in sfx)


def test_verify_needs_matching_outcome():
    t = dict(V.merge(BASE, {"id": "heavy", "params": {"masses": [10, 20, 1000]}, "expect": ["stands", "topple", "smash"]}))
    m = V.measure_wrecking(_stats([0, 0, 6], [0] * 16 + [579], [0, 0, 1023]))
    assert V.verify(t, m)[0]
    assert not V.verify(t, None)[0]                                       # 沒模擬過＝不能用
    assert "不一樣" in V.verify(dict(t, expect=["smash"] * 3), m)[1]
    calm = V.measure_wrecking(_stats([0], [0], [5]))
    assert "沒有看點" in V.verify(dict(t, expect=["stands"] * 3), calm)[1]
    assert "球重" in V.verify(dict(t, params={"masses": [1, 2, 3]}), m)[1]


def test_numbers_in_copy_must_match_params():
    assert V._numbers_ok("100 kg vs 300 kg vs 1,000 kg 💥", {"masses": [100, 300, 1000]})
    assert not V._numbers_ok("10 kg vs 1 ton", {"masses": [100, 300, 1000]})
    assert V._numbers_ok("Taller tower, same balls", {"layers": 52})


def test_bank_ready_only_and_interleaved(monkeypatch):
    monkeypatch.setattr(channels, "published", lambda: [])
    tpl = {"a": {"channel": "impact", "base": "a"}, "a:x": {"channel": "impact", "base": "a", "ready": True},
           "a:y": {"channel": "impact", "base": "a", "ready": False}, "a:z": {"channel": "impact", "base": "a", "ready": True},
           "b": {"channel": "impact", "base": "b"}, "b:x": {"channel": "impact", "base": "b", "ready": True}}
    assert channels.bank("impact", tpl) == ["a", "b", "a:x", "b:x", "a:z"]   # 片型輪流，沒 ready 的不挑


def test_refill_simulates_then_writes_copy(monkeypatch):
    calls = []

    def ask(prompt, schema, purpose):
        calls.append(purpose)
        if schema == V.SCHEMA:
            return {"variants": [{"id": "huge", "params": {"masses": [10, 20, 9000]}, "predict": ["smash"] * 3, "why": "w"},
                                 {"id": "calm", "params": {"masses": [1, 2, 3]}, "predict": ["stands"] * 3, "why": "w"},
                                 {"id": "heavy", "params": {"masses": [100, 300, 1000]}, "predict": ["smash"] * 3, "why": "w"}]}
        assert "100 kg" in prompt and "smash" not in prompt.split("Blender 模擬實際量到的結果")[0][-5:]
        return {"topic": "100 kg vs 300 kg vs 1,000 kg", "title": "100 kg vs 300 kg vs 1,000 kg 💥",
                "description": "x" * 50, "tags": ["a"] * 6, "notes": ["n1", "n2", "n3", "n4"]}

    sims = []
    monkeypatch.setattr(scene, "load_yaml", lambda: {"phys_wrecking_v2": BASE})
    fake = {(1, 2, 3): V.measure_wrecking(_stats([0], [0], [0], (1, 2, 3))),
            (100, 300, 1000): V.measure_wrecking(_stats([0, 0, 400], [0, 0, 900], [0, 0, 1000], (100, 300, 1000)))}
    monkeypatch.setattr(V, "measured", lambda t, tool: dict(fake[tuple(t["params"]["masses"])], fingerprint="f"))
    added = V.refill("impact", 1, log=lambda s: None, simulate=lambda sid, p, log: sims.append(p), ask=ask)
    assert added == ["phys_wrecking_v2:heavy"]
    assert sims == [{"masses": [1, 2, 3]}, {"masses": [100, 300, 1000]}]   # 9000 kg 超出範圍，沒模擬
    saved = json.load(open(V.AUTO))["phys_wrecking_v2"][0]
    assert saved["expect"] == ["smash"] * 3 and saved["source"] == "brain"
    assert [l["big"] for l in saved["labels"]][:3] == ["Round 1 · 100 kg", "Round 2 · 300 kg", "Round 3 · 1,000 kg"]
    assert calls == ["variants:propose", "variants:copy"]
    assert V.all_for("phys_wrecking_v2", BASE)[-1]["id"] == "heavy"


def test_real_yaml_variants_are_valid():
    """scenes.yaml 裡寫的變化版都要通過參數規則（模擬結果在 Mac mini 上由 shorts-pilot variants 驗）。"""
    mine = scene.load_yaml()
    for sid, base in mine.items():
        vs = base.get("variants") or []
        for v in vs:
            assert V.problems(base, v, vs) == [], (sid, v.get("id"))
            t = V.merge(base, v)
            masses = v["params"].get("masses") or base["variant_defaults"]["masses"]
            assert len(v["expect"]) == len(masses)
            assert V._numbers_ok(t["youtube"]["title"], {"masses": masses}) and V._numbers_ok(t["topic"], {"masses": masses})
            bigs = [l["big"] for l in t["labels"][:3]]
            assert all(f"{m:,g} kg" in b for m, b in zip(masses, bigs)), bigs
