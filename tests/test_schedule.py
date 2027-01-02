"""整間工廠的時間表：製作一棒接一棒、公開時段每個頻道和 IG 帳號各用一個小時（2027-01-02 使用者：每天每週都要錯開）。"""
import datetime as dt

from shorts_pilot.engine import channels, turn
from shorts_pilot.panel import automap


def _min(s):
    h, m = map(int, s.split(":"))
    return h * 60 + m


def test_every_channel_and_ig_account_has_its_own_hour(monkeypatch, tmp_path):
    monkeypatch.setattr(channels, "CONTROL", str(tmp_path / "none.json"))
    used = [s for _, s in channels.hours()]
    assert len(used) == len(set(used)), sorted(channels.hours(), key=lambda x: x[1])
    who = {w for w, _ in channels.hours()}
    assert {"impact", "howitworks", "aibuilds", "english", "ig:impact", "ig:howitworks", "ig:aibuilds", "ig:english"} <= who   # 還沒綁的 IG 也先留位置


def test_long_films_and_their_shorts_never_share_a_day(monkeypatch, tmp_path):
    from shorts_pilot.pipeline import teaser
    monkeypatch.setattr(channels, "CONTROL", str(tmp_path / "none.json"))
    c = channels.channel("aibuilds")
    assert [f"{teaser.HOUR:02d}:00"] == c["slots"]                       # 同一個小時、不同天
    wk = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
    for code in ("aibuilds", "english"):
        d = [wk[x] for x in channels.channel(code)["slot_days"]]
        assert len(d) == 2 and all((x + 1) % 7 not in d for x in d)      # 每支長片的隔天空著給直式短片


def test_heavy_work_runs_one_after_another():
    t = sorted(_min(a) for a, _ in turn.starts())
    gaps = [(b - a) % 1440 for a, b in zip(t, t[1:] + [t[0] + 1440])]
    assert min(gaps) >= 60 and len(t) == 8


def test_turn_ends_when_the_next_one_starts(monkeypatch, tmp_path):
    now = dt.datetime(2027, 1, 2, 13, 5)
    assert turn.deadline(now) == (dt.datetime(2027, 1, 2, 16, 0), "shorts-daily-new-scene")
    assert turn.deadline(now.replace(hour=23)) == (dt.datetime(2027, 1, 3, 0, 0), "引擎每晚排片")
    monkeypatch.setattr(turn, "PATH", str(tmp_path / "t.json"))
    monkeypatch.setattr(turn, "booted", lambda: dt.datetime.min)
    soon = dt.datetime.now() + dt.timedelta(minutes=5)
    monkeypatch.setattr(turn, "deadline", lambda now=None: (soon, "b"))
    assert turn.take("a")["task"] == "b"                                 # 快輪到別人了就不開工
    monkeypatch.setattr(turn, "deadline", lambda now=None: (soon + dt.timedelta(hours=2), "b"))
    assert turn.take("a") is None


def test_one_film_a_day_even_after_moving_the_hour(monkeypatch, tmp_path):
    """改時段時，已經排好的那天不會再排第二支。"""
    monkeypatch.setattr(channels, "CONTROL", str(tmp_path / "none.json"))
    monkeypatch.setattr(channels, "taken", lambda code: {"2027-01-05T19:00:00Z"})
    now = dt.datetime(2027, 1, 4, 12, tzinfo=dt.timezone.utc)
    assert channels.next_slot("aibuilds", now)[0][:10] == "2027-01-09"


def test_stock_lists_neediest_first(monkeypatch):
    """庫存：兩個短片頻道每天各 2 支＋存糧 2 支；不到 2 個場景就是快斷片。"""
    from shorts_pilot.engine import channels
    have = {"impact": ["a"], "howitworks": ["b", "c", "d", "e"]}
    monkeypatch.setattr(channels, "active", lambda: list(have))
    monkeypatch.setattr(channels, "bank", lambda code, t=None, busy=(): have[code])
    rows = channels.stock(templates={})
    assert [(r["channel"], r["need"], r["urgent"]) for r in rows] == [("impact", 3, True), ("howitworks", 0, False)]


def test_film_short_caption_on_instagram_has_no_youtube_handle():
    """YouTube 的 @帳號在 IG 可能是別人，長片直式短片的 IG 文案要拿掉那一行。"""
    from shorts_pilot.publish import instagram
    t = instagram._teaser_text({"title": "T", "description": "Did you hear it?\nFull story: X on @someone\n\nmore", "tags": ["learn english"]}, "Clue")
    assert "@" not in t["caption"] and "Did you hear it?" in t["caption"] and "YouTube: Clue" in t["caption"] and t["hashtags"] == ["#learnenglish"]


def test_cards_and_reels_never_share_a_day():
    """同一個 IG 帳號的小卡和 Reels 用不同天。"""
    for code in channels.managed():
        c = channels.channel(code).get("instagram") or {}
        if c.get("cards"):
            assert c["days"] and not set(c["days"]) & set(c["cards"]["days"])
