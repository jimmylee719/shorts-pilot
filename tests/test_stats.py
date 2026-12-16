"""第 4 階段：YouTube 數據（觀看、倍數、實際公開狀態）與週檢討接到控制台、引擎。"""
import json

from shorts_pilot.analytics import quota, stats


class FakeYT:
    """假的 YouTube 客戶端：記下查了哪些 ID。"""
    def __init__(self, data):
        self.data, self.asked = data, []

    def videos(self):
        return self

    def list(self, part, id):
        ids = id.split(",")
        self.asked.append(ids)
        items = [{"id": v, "snippet": {"title": f"T {v}", "publishedAt": "2026-12-15T11:00:00Z"},
                  "statistics": {"viewCount": str(self.data[v][0]), "likeCount": "3", "commentCount": "1"},
                  "status": {"privacyStatus": self.data[v][1]}} for v in ids if v in self.data]
        return type("R", (), {"execute": lambda s: {"items": items}})()


def _items(ids, channel="test"):
    return [{"id": f"2026-12-15/{v}", "platforms": {"youtube": {"video_id": v, "channel": channel,
             "state": {"label": "私人", "tone": "mute", "publish_at": None}}, "instagram": None}} for v in ids]


def test_refresh_multiples_and_missing():
    yt = FakeYT({"a": (100, "public"), "b": (300, "public"), "c": (900, "public"), "p": (5, "private")})
    items = _items(["a", "b", "c", "p", "gone"])
    did, msg = stats.refresh(log=lambda m: None, items=items, client=lambda ch: yt)
    assert did and "4 支" in msg
    d = stats.load()
    assert d["medians"]["test"] == 300
    assert d["videos"]["c"]["multiple"] == 3.0 and d["videos"]["p"]["multiple"] is None
    assert d["videos"]["gone"]["missing"]
    assert quota.used_today()["units"] == 1  # 5 支一次查完＝1 單位
    merged = stats.merge(items, d)
    labels = {e["platforms"]["youtube"]["video_id"]: e["platforms"]["youtube"]["state"]["label"] for e in merged}
    assert labels["a"] == "公開" and "查不到" in labels["gone"]
    # 10 分鐘內不重抓
    did, msg = stats.refresh(log=lambda m: None, items=items, client=lambda ch: yt)
    assert not did and "才更新過" in msg


def test_refresh_batches_of_50():
    data = {f"v{i}": (i, "public") for i in range(120)}
    yt = FakeYT(data)
    stats.refresh(log=lambda m: None, items=_items(list(data)), client=lambda ch: yt)
    assert [len(x) for x in yt.asked] == [50, 50, 20]


def test_refresh_keeps_old_numbers_when_auth_breaks():
    yt = FakeYT({"a": (100, "public")})
    items = _items(["a"])
    stats.refresh(log=lambda m: None, items=items, client=lambda ch: yt)

    def broken(ch):
        raise RuntimeError("授權失效")
    did, _ = stats.refresh(log=lambda m: None, items=items, client=broken, force=True)
    d = stats.load()
    assert did and d["videos"]["a"]["views"] == 100 and "test" in d["errors"]


def test_due_and_nothing_uploaded():
    assert stats.due()
    assert stats.refresh(log=lambda m: None, items=[]) == (False, "素材庫裡還沒有上傳過的影片")


def test_engine_weekly_reviews_then_plans(monkeypatch):
    from shorts_pilot import settings
    from shorts_pilot.analytics import review
    from shorts_pilot.engine import jobs, planner, worker
    order = []
    monkeypatch.setattr(settings, "load", lambda: {"youtube": {"channels": {"test": {}}}})
    monkeypatch.setattr(review, "review", lambda days, ch, log=None: order.append(("review", ch)) or "x.md")
    monkeypatch.setattr(planner, "plan", lambda n, log=None: order.append(("plan", n)) or [])
    worker.Engine(log=lambda m: None).weekly()
    assert order == [("review", "test"), ("plan", 7)]
    note = [j for j in jobs.all_jobs() if j["kind"] == "notice"][-1]
    assert "週檢討已更新" in note["text"]


def test_engine_stats_check_throttled(monkeypatch):
    from shorts_pilot.engine import worker
    calls = []
    monkeypatch.setattr(worker.Engine, "auto_stats", True)
    monkeypatch.setattr(stats, "refresh", lambda **k: calls.append(1) or (True, "ok"))
    eng = worker.Engine(log=lambda m: None)
    eng.check_stats()
    eng.check_stats()  # 10 分鐘內不會再看
    import time
    time.sleep(0.2)
    assert calls == [1]


def test_bot_stats_text(monkeypatch):
    from shorts_pilot.bot import server
    from shorts_pilot.panel import library
    items = _items(["a", "b"])
    for e, t in zip(items, ["Cats A", "Cats B"]):
        e["title"] = t
    monkeypatch.setattr(library, "scan", lambda: items)
    assert "還沒有數據" in server.stats_text(refresh=False)
    yt = FakeYT({"a": (1200, "public"), "b": (30, "public")})
    stats.refresh(log=lambda m: None, items=items, client=lambda ch: yt)
    t = server.stats_text(refresh=False)
    assert t.index("Cats A") < t.index("Cats B") and "1,200 次觀看" in t
    import json as _j
    from shorts_pilot.providers.brain import load_schema
    assert "stats" in load_schema("bot_intent.v1.json")["properties"]["action"]["enum"]
