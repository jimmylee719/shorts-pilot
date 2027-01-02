import datetime as dt

import pytest

from shorts_pilot.analytics import brand
from shorts_pilot.engine import channels, jobs

LONG = "Giant machines, falling towers and impossible physics tests, simulated in Blender. New test every day. https://example.com/a"


class Fake:
    def __init__(self):
        self.it = {"id": "x", "statistics": {"subscriberCount": "3"},
                   "brandingSettings": {"channel": {"title": "W", "country": "TW", "description": LONG, "keywords": 'physics "crash test"'}}}

    def channels(self):
        return self

    def list(self, **k):
        return type("R", (), {"execute": lambda s: {"items": [__import__("copy").deepcopy(self.it)]}})()

    def update(self, part, body):
        self.it["brandingSettings"] = body["brandingSettings"]
        return type("R", (), {"execute": lambda s: {}})()


def test_brand_change_once_a_month_and_undo(monkeypatch, tmp_path):
    monkeypatch.setattr(brand, "PATH", str(tmp_path / "b.json"))
    monkeypatch.setattr(brand, "wanted", lambda code: ["crash test", "physics simulation"])
    sent = []
    monkeypatch.setattr(jobs, "add", lambda *a, **k: sent.append(k["text"]))
    monkeypatch.setattr("shorts_pilot.analytics.quota.spend", lambda *a, **k: None)
    f, day = Fake(), dt.date(2027, 1, 4)
    r = brand.report("impact", brand.snapshot("impact", f, day), day)
    assert "physics simulation" in r.splitlines()[-1] and "crash test" not in r.splitlines()[-1]
    new = {"description": LONG + " Every physics simulation is real.", "keywords": ["physics simulation", "crash test", "physics"], "reason": "觀眾在搜"}
    for bad in ({**new, "description": new["description"].replace("https://example.com/a", "")}, {**new, "reason": ""},
                {**new, "keywords": ["viral", "a", "b"]}, {**new, "description": new["description"] + " guaranteed"}):
        with pytest.raises(RuntimeError):
            brand.apply("impact", bad, f, day)
    brand.apply("impact", new, f, day)
    c = f.it["brandingSettings"]["channel"]
    assert c["country"] == "TW" and c["title"] == "W" and c["keywords"] == '"physics simulation" "crash test" physics' and len(sent) == 1
    with pytest.raises(RuntimeError):
        brand.apply("impact", new, f, day + dt.timedelta(days=27))
    brand.apply("impact", None, f, day, undo=True)
    assert f.it["brandingSettings"]["channel"]["description"] == LONG


def test_brand_never_touches_a_channel_on_hold():
    if channels.on_hold("english"):
        assert any("hold" in x for x in brand.problems("english", {"description": LONG, "keywords": ["a", "b", "c"], "reason": "x"}, {"description": ""}))
