"""短片評審關卡：分數只能更高或相等；到 85 後維持就好。"""
from shorts_pilot.pipeline import quality as q


def S(score, date, ch="impact"):
    return {"channel": ch, "judge": {"score": score, "date": date}}


def test_score_never_goes_down():
    base = {"old": S(84, "2026-12-24"), "older_low": S(60, "2026-12-20"), "other": S(90, "2026-12-24", "howitworks")}
    assert q.problem("older_low", base) == ""                       # 舊規則過的不回頭擋
    assert "84" in q.problem("n", {**base, "n": S(83, "2026-12-25")})
    assert q.problem("n", {**base, "n": S(84, "2026-12-25")}) == ""
    two = {**base, "a": S(88, "2026-12-26"), "b": S(85, "2026-12-26"), "c": S(84, "2026-12-27")}
    assert q.problem("a", two) == q.problem("b", two) == "" and q.problem("c", two)
    assert q.bar("impact", two) == (85, "a")


def test_missing_score_blocks_and_floor_is_70():
    assert q.problem("n", {"n": {"channel": "impact"}}) and q.problem("n", {"n": S(None, "2026-12-26")})
    assert q.problem("n", {"n": S(True, "2026-12-26")})
    assert q.problem("n", {"n": {}}) == ""                          # 沒進頻道的不管
    assert q.problem("n", {"n": S(69, "2026-12-26")}) and not q.problem("n", {"n": S(70, "2026-12-26")})


def test_bank_scenes_all_have_judge_field():
    from shorts_pilot.pipeline import scene
    s = scene.load_yaml()
    assert [k for k, t in s.items() if t.get("channel") and not t.get("judge")] == []
    assert [q.problem(k, s) for k in s if q.problem(k, s)] == []
