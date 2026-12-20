import datetime as dt

from shorts_pilot.analytics import engage
from shorts_pilot.engine import channels


def test_config_has_three_channels():
    c = channels.config()["channels"]
    for code in ("impact", "howitworks", "aibuilds"):
        assert c[code]["per_day"] == 2 and len(c[code]["slots"]) == 2 and c[code]["category"] in ("20", "28")


def test_bank_skips_published(monkeypatch):
    tpl = {"a": {"channel": "impact"}, "b": {"channel": "impact"}, "c": {"channel": "howitworks"}, "d": {}}
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "impact", "scene": "a"}])
    assert channels.bank("impact", tpl) == ["b"]
    assert channels.bank("impact", tpl, busy={"b"}) == []
    assert channels.bank("howitworks", tpl) == ["c"]


def test_next_slot_skips_taken(monkeypatch):
    monkeypatch.setattr(channels, "taken", lambda code: {"2026-12-21T19:00:00Z"})
    now = dt.datetime(2026, 12, 21, 13, 0, tzinfo=channels.ET)
    iso, slot = channels.next_slot("impact", now)
    assert (iso, slot) == ("2026-12-22T00:00:00Z", "19:00")   # 14:00 ET 已被占，下一個是 19:00 ET
    now = dt.datetime(2026, 12, 21, 18, 45, tzinfo=channels.ET)  # 離 19:00 不到 30 分鐘
    assert channels.next_slot("impact", now)[0] == "2026-12-22T19:00:00Z"


def test_keyword_match_whole_word():
    assert engage.matches("What's the PROMPT?", ["prompt"])
    assert not engage.matches("prompted me", ["prompt"])
    assert not engage.matches("", ["code"])
