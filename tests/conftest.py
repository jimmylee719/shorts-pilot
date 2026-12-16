"""所有測試都把資料夾導到暫存區：不寫進真的工作清單、排程、窗口紀錄、生成鎖。"""
import pytest


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path, monkeypatch):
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
    return d
