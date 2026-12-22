import datetime as dt

from shorts_pilot.analytics import engage
from shorts_pilot.engine import channels


def test_config_has_three_channels():
    c = channels.config()["channels"]
    for code in ("impact", "howitworks", "aibuilds"):
        assert c[code]["per_day"] >= 2 and len(c[code]["slots"]) == c[code]["per_day"] and c[code]["category"] in ("20", "28")
        assert c[code].get("trends") and c[code].get("about")


def test_one_scene_family_per_night(monkeypatch):
    """2026-12-22：同一個場景的變化版一晚最多 1 支，片庫只有一個場景時當晚就只上一支。"""
    tpl = {"a": {"channel": "impact", "base": "a"}, "a:x": {"channel": "impact", "base": "a"},
           "a:y": {"channel": "impact", "base": "a"}, "b": {"channel": "impact", "base": "b"}}
    monkeypatch.setattr(channels, "published", lambda: [])
    monkeypatch.setattr(channels, "active", lambda: ["impact"])
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 2})
    picks, short = channels.plan_tonight(tpl)
    assert picks == {"impact": ["a", "b"]} and short == {}
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "impact", "scene": "b"}])
    picks, short = channels.plan_tonight(tpl)
    assert picks == {"impact": ["a"]} and short == {"impact": 1}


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


def test_no_duplicate_upload_of_same_scene(tmp_path, monkeypatch):
    """2026-12-21：等配額補傳的片，隔晚又被排了同一個片型，兩支都傳上去。現在兩道關：排片跳過、上傳前再擋。"""
    from shorts_pilot.engine import jobs, worker
    from shorts_pilot.publish import youtube as yt
    a = jobs.add("make", {"topic": "T", "scene": "s1", "motion": "scene"}, publish={"channel": "impact", "slot": "auto"})
    a = jobs.update(a["id"], state="done", result={"path": str(tmp_path / "x" / "f.mp4"), "ok": 3, "all": 3},
                    published={"ok": False, "error": "YouTubeError: 配額不夠"})
    assert channels.waiting_upload(a)
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "impact", "scene": "s1", "video_id": "V1"}])
    monkeypatch.setattr(yt, "upload", lambda *a, **k: 1 / 0)
    log = tmp_path / "log.txt"
    jobs.update(a["id"], log=str(log))
    eng = worker.Engine(log=lambda m: None)
    eng.publish(jobs.get(a["id"]))
    pb = jobs.get(a["id"])["published"]
    assert pb["ok"] is False and "不重複上傳" in pb["error"] and "配額" not in pb["error"]
