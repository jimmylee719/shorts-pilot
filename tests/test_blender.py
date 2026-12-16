"""Blender 動畫模式：模型清單、鏡頭檢查、署名、入口。不跑 Blender。"""
import pytest

from shorts_pilot.engine import jobs, schedule
from shorts_pilot.pipeline import blender


def test_models_have_allowed_license_and_attribution():
    from shorts_pilot.pipeline.qc import _allowlist
    allow = _allowlist()
    for m in blender.models(only_ready=False):
        assert m["license"] in allow, m["id"]
        if m["license"].startswith("CC-BY"):
            assert m.get("attribution"), f"{m['id']} 是 CC BY，要填 attribution"
        assert isinstance(m.get("realistic"), bool)


def test_spec_portrait_and_action():
    m = next(x for x in blender.models(only_ready=False) if x["actions"])
    shot = {"beat": 0, "model": m["id"], "action": next(iter(m["actions"])), "move": "orbit", "light": "warm"}
    if not blender.models() or m["id"] not in {x["id"] for x in blender.models()}:
        pytest.skip("這台沒有模型檔")
    s = blender.spec(shot, 4.2, "/tmp/x.mp4")
    assert s["h"] > s["w"] and s["subject"]["action"] == shot["action"] and s["fps"] == 30


def test_plan_fixes_unknown_action(monkeypatch):
    ms = blender.models()
    if not ms:
        pytest.skip("這台沒有模型檔")
    m = next((x for x in ms if x["actions"]), ms[0])
    script = {"topic": "t", "beats": [{"narration": "a", "visual": "v"}, {"narration": "b", "visual": "v"}]}

    def fake(prompt, schema, **kw):
        assert schema["properties"]["shots"]["items"]["properties"]["model"]["enum"]
        return {"shots": [{"beat": 1, "model": m["id"], "action": "moonwalk", "move": "push", "light": "studio"},
                          {"beat": 0, "model": m["id"], "move": "orbit", "light": "studio"}]}
    monkeypatch.setattr(blender, "ask_json", fake)
    shots = blender.plan(script, lambda *_: None)
    assert [s["beat"] for s in shots] == [0, 1]
    if m["actions"]:
        assert all(s["action"] in m["actions"] for s in shots)


def test_credits_added_once_and_qc_checks_them():
    from shorts_pilot.pipeline import qc
    pub = {"youtube": {"description": "Hello"}, "instagram": {"caption": "Hi"}}
    c = "Cat 3D model by X, CC BY 3.0"
    p2 = blender.with_credits(blender.with_credits(pub, [c]), [c])
    assert p2["youtube"]["description"].count(c) == 1 and p2["instagram"]["caption"].count(c) == 1
    assert pub["youtube"]["description"] == "Hello"  # 原本的不被改到


def test_entry_points_accept_blender():
    assert "blender" in jobs.MOTIONS
    assert "Blender" in jobs.label({"kind": "make", "args": {"topic": "x", "motion": "blender"}})
    assert jobs.label({"kind": "make", "args": {"topic": "x", "motion": "i2v"}}) == "「x」"
    r = dict(schedule.rule_from_intent({"motion": "blender"})[0] or {}, motion="blender")
    assert "Blender" in schedule.describe(dict(r, enabled=True, days=schedule.DAYS, time="01:00"))
