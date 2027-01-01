"""控制台運作圖：狀態從實際紀錄算，Claude 排程任務沒有執行紀錄就不能顯示「跑過」。"""
from shorts_pilot.panel import automap


def test_task_without_record_is_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(automap, "TASK_LOG", str(tmp_path / "task-runs.jsonl"))
    st, t, note = automap._task_status("shorts-daily-new-scene", automap.dt.datetime(2026, 12, 21, 12))
    assert st == "wait" and t is None and "還沒自動跑過" in note
    automap.record_task("shorts-daily-new-scene", "做了 how_x", True)
    st, t, note = automap._task_status("shorts-daily-new-scene", automap.dt.datetime.now())
    assert st == "ok" and "做了 how_x" in note
    automap.record_task("shorts-daily-new-scene", "渲染失敗", False)
    assert automap._task_status("shorts-daily-new-scene", automap.dt.datetime.now())[0] == "warn"


def test_build_has_lanes_and_channels(tmp_path, monkeypatch):
    monkeypatch.setattr(automap, "TASK_LOG", str(tmp_path / "task-runs.jsonl"))
    d = automap.build()
    lanes = {n["lane"] for n in d["nodes"]}
    assert {"idea", "make", "pub", "data"} <= lanes
    assert all(n["status"] in ("run", "ok", "wait", "warn", "off") for n in d["nodes"])
    assert {c["code"] for c in d["channels"]} == {"impact", "howitworks", "aibuilds", "english"}
