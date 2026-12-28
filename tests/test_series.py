"""每週固定系列：排片節奏、該不該做下一集、和其他片比訂閱（2026-12-28 使用者：「做成每週系列」）。"""
import datetime as dt

import yaml

from shorts_pilot.analytics import contentlab
from shorts_pilot.engine import channels, series

NOW = dt.datetime(2026, 12, 30, 0, 0)
CFG = {"s": {"name": "系列", "channel": "impact", "max_per_week": 2, "gap_days": 3, "due_days": 6}}
TPL = {"a": {"channel": "impact"}, "b": {"channel": "impact"}, "x1": {"channel": "impact", "series": "s"},
       "x2": {"channel": "impact", "series": "s"}, "x3": {"channel": "impact", "series": "s"}}


def _env(monkeypatch, *days):
    pub = [{"channel": "impact", "scene": s, "uploaded": (NOW - dt.timedelta(days=d)).isoformat()} for s, d in days]
    monkeypatch.setattr(channels, "published", lambda: pub)
    monkeypatch.setattr(series, "config", lambda: CFG)
    monkeypatch.setattr(channels, "active", lambda: ["impact"])


def test_pace(monkeypatch):
    p = lambda *s: series.pace("impact", s, TPL, NOW)
    _env(monkeypatch)
    assert p("a", "b", "x1", "x2") == ["x1", "a", "b"]           # 從沒上過：排第一，一晚只一集
    _env(monkeypatch, ("x1", 1))
    assert p("a", "x2", "b") == ["a", "b"]                       # 昨天才上：先不排
    _env(monkeypatch, ("x1", 4))
    assert p("a", "x2", "b") == ["a", "x2", "b"]                 # 隔夠了、還不急：照原本順序
    _env(monkeypatch, ("x1", 6))
    assert p("a", "b", "x2") == ["x2", "a", "b"]                 # 快滿一週：排第一
    _env(monkeypatch, ("x1", 6.8), ("x2", 3))
    assert p("a", "x3") == ["a"]                                 # 7 天內已經 2 集
    assert p("x3") == ["x3"]                                     # 只剩系列片：每天至少 1 支比較重要
    assert series.pace("howitworks", ["a", "x1"], TPL, NOW) == ["a", "x1"]


def test_plan_tonight_uses_pace(monkeypatch):
    _env(monkeypatch)
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 1})
    monkeypatch.setattr(channels, "config", lambda: {"reserve": 0})
    assert channels.plan_tonight(TPL)[0] == {"impact": ["x1"]}


def test_status_make_or_not(monkeypatch):
    topics = {"impact": [{"id": "t1", "series": "s", "idea": "跳", "priority": 2, "status": "todo"},
                         {"id": "t2", "series": "s", "idea": "跑", "priority": 1, "status": "todo"},
                         {"id": "t3", "idea": "別的", "priority": 1, "status": "todo"}]}
    st = lambda tpl, t=topics: series.status(tpl, t, NOW)[0]
    _env(monkeypatch)
    assert st(TPL)["make"] is False                              # 手上還有
    old = {k: v for k, v in TPL.items() if k in "abx1"}
    _env(monkeypatch, ("x1", 2))
    s = st(old)
    assert s["make"] and s["next"]["id"] == "t2" and s["left"] == 2 and s["days_since"] == 2
    thin = {k: v for k, v in TPL.items() if k in ("a", "x1")}
    assert st(thin)["make"] is False                             # 片庫快空：先補一般場景
    _env(monkeypatch, ("x1", 5))
    assert st(thin)["make"] is True                              # 但系列不拖過一週
    assert st(old, {"impact": []})["make"] is False
    monkeypatch.setattr(channels, "active", lambda: [])
    assert st(old)["make"] is False


def test_real_config_matches_bank():
    with open(channels.ROOT + "/resources/topic_bank.yaml", encoding="utf-8") as f:
        bank = yaml.safe_load(f)
    for sid, c in series.config().items():
        assert c["channel"] in channels.config()["channels"] and 1 <= c["max_per_week"] <= 2
        items = [t for t in bank[c["channel"]] if t.get("series") == sid]
        assert items and all(t["hook"] and t["how"] and t["source"] for t in items)


def test_series_report_compares_subs(monkeypatch):
    monkeypatch.setattr(series, "config", lambda: CFG)
    v = [{"series": "s", "views": 2000, "subs": 4}, {"series": None, "views": 1000, "subs": 0}]
    line = contentlab.series_lines(v)[0]
    assert "2.00" in line and "0.00" in line and "滿 6 支" in line
    assert contentlab.series_lines([v[1]]) == []
