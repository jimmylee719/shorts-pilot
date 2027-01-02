"""所有測試都把資料夾導到暫存區：不寫進真的工作清單、排程、窗口紀錄、生成鎖。"""
import pytest


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
    from shorts_pilot.analytics import quota, stats
    from shorts_pilot.engine import jobs, schedule, worker
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setattr(jobs, "DIR", str(d / "jobs"))
    monkeypatch.setattr(schedule, "DATA", str(d))
    monkeypatch.setattr(schedule, "RULES", str(d / "schedule.json"))
    monkeypatch.setattr(schedule, "STATE", str(d / "schedule-state.json"))
    monkeypatch.setattr(schedule, "TOPICS", str(d / "topics.json"))
    monkeypatch.setattr(worker, "DATA", str(d))
    monkeypatch.setattr(worker, "LOCK", str(d / "engine.lock"))
    monkeypatch.setattr(worker.Engine, "auto_stats", False)  # 不在測試裡連 YouTube
    monkeypatch.setattr(stats, "PATH", str(d / "stats.json"))
    monkeypatch.setattr(stats, "DATA", str(d))
    monkeypatch.setattr(quota, "PATH", str(d / "quota.json"))
    monkeypatch.setattr(quota, "DATA", str(d))
    from shorts_pilot.research import trends
    monkeypatch.setattr(trends, "DIR", str(d / "trends"))
    monkeypatch.setattr(trends, "HISTORY", str(d / "trends" / "history.json"))
    monkeypatch.setattr(trends, "REPORTS", str(d / "trend-reports"))
    from shorts_pilot.analytics import iglab
    monkeypatch.setattr(iglab, "HINTS", str(d / "ig-hints.json"))
    monkeypatch.setattr(iglab, "FOLLOWERS", str(d / "ig-followers.json"))
    from shorts_pilot.engine import channels
    monkeypatch.setattr(channels, "CONTROL", str(d / "channel-control.json"))
    from shorts_pilot.engine import watch
    monkeypatch.setattr(watch, "STATE", str(d / "watch.json"))
    from shorts_pilot.bot import server as bot_server
    monkeypatch.setattr(bot_server, "LOG", str(d / "bot.log"))
    from shorts_pilot.pipeline import argus
    monkeypatch.setattr(argus, "FLAG", str(d / "openclaw_paused"))
    from shorts_pilot.panel import activity
    monkeypatch.setattr(activity, "PATH", str(d / "activity.jsonl"))
    monkeypatch.setattr(activity, "DATA", str(d))
    # 既有測試要能走「排程公開」流程；暫停公開的總開關在 test_public_hold.py 另外測
    from shorts_pilot import settings
    monkeypatch.setattr(settings, "public_allowed", lambda: True)
    return d
