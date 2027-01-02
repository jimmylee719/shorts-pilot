"""看哪種片最多人看、選題讀路線圖、公開時段自動換。"""
import datetime as dt

import pytest

from shorts_pilot.analytics import chanstats, slots
from shorts_pilot.engine import channels, direction

NOW = dt.datetime(2027, 1, 10, tzinfo=dt.timezone.utc)
T = lambda date="2027-01-01", **k: {"channel": "impact", "judge": {"score": 90, "date": date}, **k}


@pytest.fixture
def env(monkeypatch):
    def go(films):
        """films：[(場景, 幾天前公開, 觀看, 時段)]"""
        pub = [{"channel": "impact", "scene": s, "video_id": str(i), "slot": slot,
                "publish_at": (NOW - dt.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")} for i, (s, d, _, slot) in enumerate(films)]
        monkeypatch.setattr(channels, "published", lambda: pub)
        monkeypatch.setattr(chanstats, "load", lambda: {"channels": {"impact": {
            "recent": [{"id": str(i), "views": v} for i, (_, _, v, _) in enumerate(films)]}}})
    return go


OLD = [(f"s{i}", 20 - i, 100, "14:00") for i in range(6)]
TPL = {**{f"s{i}": T() for i in range(6)}, "win": T("2027-01-05")}


def test_hot_needs_enough_films_and_counts_a_young_hit(env):
    env(OLD[:5] + [("win", 1, 900, "14:00")])
    assert direction.hot("impact", TPL, NOW) == []
    env(OLD + [("win", 1, 900, "14:00")])          # 還沒滿 48 小時也算，觀看只會往上
    assert [(h["base"], h["times"]) for h in direction.hot("impact", TPL, NOW)] == [("win", 9)]
    assert direction.hot("impact", {**TPL, "win": T(series="x")}, NOW) == []
    env(OLD + [("win", 1, 150, "14:00")])
    assert direction.hot("impact", TPL, NOW) == []


def test_roadmap_line_exists_for_every_short_channel():
    for code, c in channels.config()["channels"].items():
        if c["per_day"]:
            assert direction.roadmap(c["name"]), f"{code}：路線圖要有「{direction.NEXT}」那一行"
    t = "### A（x）\n- 別的\n### B（y）\n- 接下來先做：b1\n## C\n- 接下來先做：c1"
    assert direction.roadmap("A", t) == "" and direction.roadmap("B", t) == "b1"


@pytest.fixture
def ctl(monkeypatch, tmp_path):
    monkeypatch.setattr(channels, "CONTROL", str(tmp_path / "c.json"))
    monkeypatch.setattr(channels, "active", lambda: ["impact"])
    monkeypatch.setattr(channels, "managed", lambda: ["impact", "howitworks", "aibuilds"])


def _films(n, bad, good=1000):
    return [(f"a{i}", 20 - i, bad + i, "14:00") for i in range(n)] + [(f"b{i}", 20 - i, good + i, "19:00") for i in range(n)]


def test_slot_changes_itself_once(env, ctl):
    env(_films(5, 100))
    assert slots.apply(NOW) == []                                   # 樣本不夠
    env(_films(6, 800))
    assert slots.apply(NOW) == []                                   # 差不多
    env(_films(6, 100))
    msg = slots.apply(NOW, log=lambda m: None)
    assert len(msg) == 1 and "14:00 換成 13:00" in msg[0]           # 12、15–18、20 是別的頻道或 IG 帳號的
    assert channels.channel("impact")["slots"] == ["13:00", "19:00"]
    assert slots.apply(NOW) == []                                   # 新時段還沒有成績
    channels.set_control("impact", per_day=1)
    assert channels.channel("impact")["slots"] == ["13:00", "19:00"] and channels.channel("impact")["per_day"] == 1


def test_yaml_slots_win_after_edit(ctl):
    channels.set_slots("impact", ["13:00", "19:00"])
    d = channels._load(channels.CONTROL, {})
    d["impact"]["slots"]["from"] = ["10:00", "11:00"]
    channels._save(channels.CONTROL, d)
    assert channels.channel("impact")["slots"] == ["14:00", "19:00"]


def test_new_slot_is_not_compared_with_old_films(env, ctl):
    films = [(f"o{i}", 60 - i, 9000, "14:00") for i in range(8)] + [(f"n{i}", 10 - i, 100, s) for i in range(6) for s in ("14:00", "19:00")]
    env(films)
    got = slots.by_slot("impact", NOW)
    assert 9000 not in got["14:00"] and slots.suggest("impact", NOW) is None
