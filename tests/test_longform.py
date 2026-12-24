"""長片關卡：越來越好是程式擋的；每晚的 Shorts 排片不能碰到長片頻道。"""
from shorts_pilot.engine import channels
from shorts_pilot.pipeline import longform

OK = dict(model=72, motion=71, light=70, framing=75, clarity=80)


def test_review_must_beat_last_film():
    last = {"scores": dict(OK, model=70, motion=70)}
    assert longform.review_problems({"scores": OK}, last) == []
    assert any("模型" in p for p in longform.review_problems({"scores": dict(OK, model=70)}, last))
    assert longform.review_problems({"scores": dict(OK, model=60, light=60, framing=60)}, None)      # 平均不到
    assert longform.review_problems({"scores": {"model": 90}}, None)                                  # 少打分
    top = {"scores": dict(OK, model=90, motion=70)}
    assert longform.review_problems({"scores": dict(OK, model=86)}, top) == []                        # 85 以上不用一直往上
    assert longform.review_problems({"scores": dict(OK, model=84)}, top)
    assert longform.review_problems({"user_approved": "yes"}, None)                                   # 只認 true


def test_narration_check_ignores_numbers():
    row = {"start": 0, "end": 3, "text": "One lap is forty thousand kilometers", "heard": "One lap is 40,000 kilometers."}
    assert longform.narration_problems([row], 10) == []
    assert longform.narration_problems([dict(row, heard="something else entirely here")], 10)
    assert longform.narration_problems([row, dict(row, start=2, end=5)], 10)                          # 重疊
    assert longform.narration_problems([], 10)


def test_long_channel_never_in_nightly_plan(monkeypatch):
    from shorts_pilot import settings
    monkeypatch.setattr(settings, "load", lambda: {"youtube": {"channels": {"impact": {}, "howitworks": {}, "aibuilds": {}}}})
    assert "aibuilds" not in channels.active()
    assert channels.longform() == ["aibuilds"] and channels.managed()[-1] == "aibuilds"
    assert channels.channel("aibuilds")["slots"] and channels.channel("aibuilds")["per_day"] == 0


def test_three_fixed_days_a_week(monkeypatch):
    """每週固定 3 支：只排美東二、四、六 14:00，排滿就往後，不會擠到別天。"""
    import datetime as dt
    monkeypatch.setattr(channels, "taken", lambda code: {"2026-12-24T19:00:00Z"})
    now, got = dt.datetime(2026, 12, 24, 17, 0, tzinfo=dt.timezone.utc), []
    for _ in range(5):
        got.append(channels.next_slot("aibuilds", now, exclude=got)[0])
    assert got == [f"{d}T19:00:00Z" for d in ("2026-12-26", "2026-12-29", "2026-12-31", "2027-01-02", "2027-01-05")]
