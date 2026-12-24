"""爆款趨勢：分析、標題熱門度、每週時間、Shorts 判定、整趟掃描（假資料，不連 YouTube／Claude）。"""
import datetime as dt
import json
import urllib.error

from shorts_pilot.research import trends

NOW = dt.datetime(2026, 12, 21, 12, tzinfo=dt.timezone.utc)


def _v(i, title, views, mult, days_ago=20, desc=""):
    return {"url": f"https://youtube.com/shorts/vid{i:08d}", "title": title, "description": desc, "views": views,
            "multiple": mult, "seconds": 20 + i, "likes": 0, "comments": 0, "channel": "c", "subscribers": 1,
            "published_at": (NOW - dt.timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")}


ROWS = [_v(1, "Wrecking ball vs 1000 bricks 💥", 9_000_000, 40, days_ago=3),
        _v(2, "Hydraulic press vs steel ball", 5_000_000, 30),
        _v(3, "10 kg vs 1 ton wrecking ball", 4_000_000, 25),
        _v(4, "Satisfying slow motion crash", 100_000, 0.5, desc="#shorts"),
        _v(5, "WHY does this break? #shorts", 50_000, 0.4),
        _v(6, "Watch what happens", 40_000, 0.3),
        _v(7, "Did you know this?", 30_000, 0.2),
        _v(8, "Is this real? #physics", 20_000, 0.1)]


def test_analyze_features_and_rising():
    an = trends.analyze(ROWS + [ROWS[0]], today=NOW)  # 重複的片只算一次
    assert an["n"] == 8 and len(an["top"]) == 2
    assert an["features"]["vs 比較"]["top"] == 1.0 and an["features"]["vs 比較"]["lift"] > 1.3
    assert an["features"]["問句"]["top"] == 0
    assert an["rising"][0]["title"].startswith("Wrecking")
    assert dict(an["words"]) == {"ball": 2}  # 前 1/4 至少 2 支用到才算常見字


def test_score_title_rewards_top_quartile_patterns():
    an = trends.analyze(ROWS, today=NOW)
    good = trends.score_title("Steel ball vs glass tower", an)
    bad = trends.score_title("Is this the most satisfying thing ever made by anyone on earth?", an)
    assert good["score"] > bad["score"]
    assert any("vs 比較" in w for w in good["why"])
    assert trends.score_title("x", {"n": 0})["score"] is None


def test_due_weekly(monkeypatch):
    monkeypatch.setattr(trends, "_cfg", lambda: {"trends_weekday": 0, "trends_at": "16:30"})
    mon = dt.datetime(2026, 12, 21, 17, 0)
    assert trends.due("impact", mon)
    assert not trends.due("impact", mon.replace(hour=16, minute=0))
    assert not trends.due("impact", mon + dt.timedelta(days=1))
    monkeypatch.setattr(trends, "latest", lambda c: {"date": "2026-12-21"})
    assert not trends.due("impact", mon)



def test_due_daily(monkeypatch):
    # 2026-12-22：trends_every_days: 1 → 每天 trends_at 之後掃一次，不限星期；只有週一傳 Telegram
    monkeypatch.setattr(trends, "_cfg", lambda: {"trends_weekday": 0, "trends_at": "16:30", "trends_every_days": 1})
    tue = dt.datetime(2026, 12, 22, 17, 0)
    monkeypatch.setattr(trends, "latest", lambda c: {"date": "2026-12-21"})
    assert trends.due("impact", tue)
    assert not trends.due("impact", tue.replace(hour=9))
    monkeypatch.setattr(trends, "latest", lambda c: {"date": "2026-12-22"})
    assert not trends.due("impact", tue)
    assert not trends.notify_today(tue) and trends.notify_today(tue - dt.timedelta(days=1))

class _Resp:
    status = 200


class _Op:
    def __init__(self, exc=None):
        self.exc = exc

    def open(self, req, timeout=None):
        if self.exc:
            raise self.exc
        return _Resp()


def test_is_short():
    assert trends.is_short("abc", opener=_Op()) is True
    redir = urllib.error.HTTPError("u", 303, "See Other", {"Location": "https://www.youtube.com/watch?v=abc"}, None)
    assert trends.is_short("abc", opener=_Op(redir)) is False
    assert trends.is_short("abc", opener=_Op(OSError("offline"))) is None


def test_scan_writes_report_history(tmp_path, monkeypatch):
    monkeypatch.setattr(trends, "queries", lambda c: ["q1"])
    monkeypatch.setattr(trends, "our_titles", lambda c: {"phys_x": {"title": "Ball vs bricks 💥", "state": "片庫"}})
    monkeypatch.setattr(trends, "_cfg", lambda: {"channels": {"impact": {"name": "Wrecktonic"}}})
    path = tmp_path / "q1.json"
    path.write_text(json.dumps({"videos": ROWS}), encoding="utf-8")
    adv = {"summary": "比較型最紅。", "title_tips": ["加 vs"], "visual_tips": ["同一擊中點"],
           "ideas": [{"title": "Ice vs fire", "angle": "對照"}]}
    r = trends.scan("impact", search=lambda q: str(path), ask=lambda *a, **k: adv, today=dt.date(2026, 12, 21))
    assert r["ours"]["phys_x"]["score"] is not None
    assert trends.latest("impact")["date"] == "2026-12-21"
    assert trends.history()[-1]["channel"] == "impact"
    txt = trends.telegram_text(r)
    assert "Wrecktonic" in txt and "比較型最紅" in txt
    assert "Claude 建議" in trends.report_md(r)
