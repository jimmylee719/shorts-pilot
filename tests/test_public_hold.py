"""暫停公開發文的總開關：沒打開時，所有排程公開入口都拒絕。"""
import pytest

from shorts_pilot import settings
from shorts_pilot.engine import schedule
from shorts_pilot.panel import server
from shorts_pilot.publish import youtube

REAL = settings.public_allowed


@pytest.fixture
def hold(tmp_path, monkeypatch):
    p = tmp_path / "settings.yaml"
    p.write_text("youtube: {channels: {test: {channel_id: X}}}\n", encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", str(p))
    monkeypatch.setattr(settings, "public_allowed", REAL)
    return p


def test_default_is_hold(hold):
    assert settings.public_allowed() is False


def test_upload_refuses_publish_at(hold):
    with pytest.raises(youtube.YouTubeError, match="暫停公開"):
        youtube.upload("/nope", publish_at="2030-01-01T00:00:00Z")


def test_panel_refuses_scheduled(hold):
    spec, err = server._publish_spec({"mode": "scheduled", "channel": "test", "at_local": "2030-01-01T18:00"})
    assert spec is None and "暫停公開" in err
    spec, err = server._publish_spec({"mode": "private", "channel": "test"})
    assert err is None and spec["at"] is None


def test_schedule_rule_refuses_scheduled(hold):
    r = {"id": "x", "time": "01:00", "days": ["mon"], "count": 1, "publish": {"mode": "scheduled", "at": "18:00"}}
    assert "暫停公開" in (schedule.check_rule(r) or "")


def test_allow_public_reopens(hold):
    hold.write_text("publish: {allow_public: true}\n", encoding="utf-8")
    assert settings.public_allowed() is True
