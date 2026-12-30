"""不重複題材（2026-12-30 使用者）。"""
from shorts_pilot.pipeline import fresh, scene

S = lambda date, *subject, **k: {"channel": "impact", "judge": {"score": 90, "date": date}, "subject": list(subject), **k}


def test_same_subject_is_blocked_only_for_the_newer_scene():
    m = {"new": S("2027-01-02", "Hydraulic Presses"), "old": S("2026-12-20", "hydraulic press")}
    assert "題材重複：old" in fresh.problem("new", m) and fresh.problem("old", m) == ""
    m["new"] = S("2027-01-02", "press")                       # 說得比較籠統也算同一個
    assert fresh.problem("new", m)
    m["new"] = S("2027-01-02", "sewing machine")
    assert fresh.problem("new", m) == ""
    m["new"] = S("2027-01-02")
    assert "還沒寫" in fresh.problem("new", m)
    assert fresh.text(m, [], "hydraulic press").startswith("❌") and fresh.text(m, [], "kite").startswith("✅")


def test_every_short_scene_has_its_own_subject():
    mine = scene.load_yaml()
    for sid, t in mine.items():
        if t.get("channel") in ("impact", "howitworks"):
            assert fresh.subjects(t), sid
            assert [h for s in fresh.subjects(t) for h in fresh.clash(s, mine, before=sid)] == [], sid
