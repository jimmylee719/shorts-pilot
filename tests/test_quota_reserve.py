"""沙盒頻道和正式頻道共用 Cloud 專案時，要先留配額給正式頻道。"""
from shorts_pilot.analytics import quota
from shorts_pilot.engine import channels


def test_sandbox_reserves_for_production(monkeypatch, tmp_path):
    monkeypatch.setattr(quota, "PATH", str(tmp_path / "quota.json"))
    monkeypatch.setattr(quota, "_projects", lambda: {"test": "default", "impact": "default", "aibuilds": "own"})
    monkeypatch.setattr(channels, "active", lambda: ["impact", "aibuilds"])
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 2})
    assert quota.reserved_for_others("impact") == 0
    assert quota.reserved_for_others("test") == 2 * quota.upload_cost()  # aibuilds 是別的專案，不算
    quota.spend("videos.insert", channel="impact")
    assert quota.reserved_for_others("test") == quota.upload_cost()


def test_damaged_log_does_not_block_uploads(monkeypatch, tmp_path):
    p = tmp_path / "quota.json"
    monkeypatch.setattr(quota, "PATH", str(p))
    monkeypatch.setattr(quota, "DATA", str(tmp_path))
    p.write_text("")
    assert quota.remaining("impact") == quota.DAILY
    quota.spend("videos.insert", channel="impact")
    assert quota.used_today("impact")["units"] == 1600
