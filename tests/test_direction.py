"""賣座題材出續作、選題讀路線圖、公開時段自動換（2026-12-28 使用者：「接上這三個」）。"""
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


def st(tpl):
    return direction.status("impact", tpl, NOW)


def test_hot_needs_enough_films_and_counts_a_young_hit(env):
    env(OLD[:5] + [("win", 1, 900, "14:00")])
    assert st(TPL)["hot"] == [] and st(TPL)["follow"] is None
    env(OLD + [("win", 1, 900, "14:00")])          # 還沒滿 48 小時也算，觀看只會往上
    assert st(TPL)["follow"] == "win" and st(TPL)["hot"][0]["times"] == 9
    env(OLD + [("win", 1, 150, "14:00")])
    assert st(TPL)["follow"] is None


def test_follow_up_one_at_a_time_then_explore(env):
    more = {**TPL, "win2": T("2027-01-06", follows="win")}
    env(OLD + [("win", 5, 900, "14:00")])
    assert "還沒有成績" in st(more)["hot"][0]["why"]
    env(OLD + [("win", 5, 900, "14:00"), ("win2", 3, 400, "14:00")])
    s = st(more)
    assert s["hot"][0]["open"] and s["follow"] is None and "新題材" in s["why"]          # 剛做過續作：換新題材
    later = {**more, "n1": T("2027-01-07"), "n2": T("2027-01-08")}
    assert st(later)["follow"] == "win"
    env(OLD + [("win", 5, 900, "14:00"), ("win2", 3, 50, "14:00")])                      # 續作不好：這個題材停
    assert st(later)["follow"] is None and direction.boost("impact", ["a", "win2"], more, NOW) == ["a", "win2"]


def test_boost_puts_follow_up_first_and_never_blocks(env, monkeypatch):
    more = {**TPL, "win2": T(follows="win")}
    env(OLD + [("win", 5, 900, "14:00")])
    assert direction.boost("impact", ["a", "b", "win2"], more, NOW) == ["win2", "a", "b"]
    monkeypatch.setattr(channels, "active", lambda: ["impact"])
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 1})
    monkeypatch.setattr(channels, "config", lambda: {"reserve": 0})
    real = direction.hot
    monkeypatch.setattr(direction, "hot", lambda c, t, now=None: real(c, t, NOW))
    assert channels.plan_tonight({"zz": T(), **more})[0] == {"impact": ["win2"]}
    monkeypatch.setattr(direction, "hot", lambda *a: 1 / 0)
    assert direction.boost("impact", ["a", "win2"], more, NOW) == ["a", "win2"]


def test_roadmap_line_exists_for_every_short_channel():
    for code, c in channels.config()["channels"].items():
        if c["per_day"]:
            assert direction.roadmap(c["name"]), f"{code}：路線圖要有「{direction.NEXT}」那一行"
    t = "### A（x）\n- 別的\n### B（y）\n- 接下來先做：b1\n## C\n- 接下來先做：c1"
    assert direction.roadmap("A", t) == "" and direction.roadmap("B", t) == "b1"


def test_follows_points_to_a_real_scene():
    from shorts_pilot.pipeline import scene
    tpl = scene.templates()
    for sid, t in tpl.items():
        if t.get("follows"):
            assert t["follows"] in tpl and not tpl[t["follows"]].get("follows"), sid     # 指向最早那支，不是上一支續作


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
    assert len(msg) == 1 and "14:00 換成 12:00" in msg[0]           # 15、20 是別的頻道的，13 用不到
    assert channels.channel("impact")["slots"] == ["12:00", "19:00"]
    assert slots.apply(NOW) == []                                   # 新時段還沒有成績
    channels.set_control("impact", per_day=1)
    assert channels.channel("impact")["slots"] == ["12:00", "19:00"] and channels.channel("impact")["per_day"] == 1


def test_yaml_slots_win_after_edit(ctl):
    channels.set_slots("impact", ["12:00", "19:00"])
    d = channels._load(channels.CONTROL, {})
    d["impact"]["slots"]["from"] = ["10:00", "11:00"]
    channels._save(channels.CONTROL, d)
    assert channels.channel("impact")["slots"] == ["14:00", "19:00"]


def test_new_slot_is_not_compared_with_old_films(env, ctl):
    films = [(f"o{i}", 60 - i, 9000, "14:00") for i in range(8)] + [(f"n{i}", 10 - i, 100, s) for i in range(6) for s in ("14:00", "19:00")]
    env(films)
    got = slots.by_slot("impact", NOW)
    assert 9000 not in got["14:00"] and slots.suggest("impact", NOW) is None
