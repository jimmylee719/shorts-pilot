"""每週選題與週曆：不真的呼叫 Claude。"""
import datetime as dt

from shorts_pilot.engine import jobs, planner, schedule, worker


def fake_ask(topics):
    return lambda *a, **k: {"topics": [{"topic": t, "pillar": "behavior", "angle": "surprising"} for t in topics]}


def test_plan_skips_duplicates(monkeypatch):
    monkeypatch.setattr(planner, "_done_topics", lambda: ["Why cats knead blankets"])
    monkeypatch.setattr(planner, "_review_summary", lambda: "")
    schedule.add_topic("Why cats love cardboard boxes")
    added = planner.plan(5, log=lambda m: None, ask=fake_ask([
        "Why cats knead soft blankets",       # 跟做過的太像
        "Why cats love cardboard boxes!",     # 跟清單裡的太像
        "Why cats chatter at birds", "Why cats chatter at birds outside",  # 彼此太像，只留一個
        "How cats see in the dark"]))
    assert added == ["Why cats chatter at birds", "How cats see in the dark"]
    assert [t["source"] for t in schedule.topics()] == ["manual", "plan", "plan"]


def test_planner_due_weekly_once():
    assert schedule.planner_due(dt.datetime(2026, 12, 20, 10, 5)) is None  # 預設關閉
    schedule.set_planner(enabled=True, day="sun", time="10:00", count=5)
    sunday = dt.datetime(2026, 12, 20, 10, 5)
    assert schedule.planner_due(sunday)["count"] == 5
    assert schedule.planner_due(sunday) is None
    assert schedule.planner_due(dt.datetime(2026, 12, 21, 10, 5)) is None
    assert "週日 10:00" in schedule.describe_planner()


def test_empty_list_triggers_planner_before_making(monkeypatch):
    schedule.set_rule({"id": "nightly", "enabled": True, "days": schedule.DAYS, "time": "01:00", "count": 1})
    schedule.set_planner(enabled=True)
    monkeypatch.setattr(planner, "plan", lambda n, log=None: [schedule.add_topic("How cats see in the dark", "plan")])
    eng = worker.Engine(log=lambda m: None)
    eng.check_schedule(dt.datetime(2026, 12, 17, 1, 5))
    made = [j for j in jobs.all_jobs() if j["kind"] == "make"]
    assert [j["args"]["topic"] for j in made] == ["How cats see in the dark"]
    assert any("Claude 想了 1 個" in (j.get("text") or "") for j in jobs.all_jobs())


def test_upcoming_assigns_topics():
    schedule.set_rule({"id": "nightly", "enabled": True, "days": ["thu", "fri"], "time": "01:00", "count": 2,
                       "motion": "kenburns", "publish": {"mode": "off"}})
    schedule.set_planner(enabled=True, day="sun", time="10:00")
    for t in ("Topic one here", "Topic two here", "Topic three here"):
        schedule.add_topic(t)
    ev = schedule.upcoming(7, now=dt.datetime(2026, 12, 16, 12, 0))  # 週三中午
    makes = [e for e in ev if e["kind"] == "make"]
    assert [e["at"] for e in makes] == ["2026-12-17T01:00", "2026-12-18T01:00"]
    assert makes[0]["topics"] == ["Topic one here", "Topic two here"] and makes[1]["missing"] == 1
    assert [e["at"] for e in ev if e["kind"] == "plan"] == ["2026-12-20T10:00"]
