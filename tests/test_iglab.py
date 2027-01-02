"""IG 每週分析：文案只加減固定句、hook 不動、一次試一項輪流寫、樣本不夠不下結論、72 小時才存數據。"""
import datetime as dt

import pytest

from shorts_pilot.analytics import iglab
from shorts_pilot.engine import channels, reels

CONF = {"about_line": "A 3D simulation.", "question_line": "Did you guess right?", "follow_line": "Follow for more."}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    for k in ("HINTS", "FOLLOWERS"):
        monkeypatch.setattr(iglab, k, str(tmp_path / f"{k}.json"))
    monkeypatch.setattr(iglab, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr(channels, "config", lambda: {"channels": {"impact": {"name": "W", "instagram": CONF}}})
    recs = []
    monkeypatch.setattr(reels, "records", lambda c: recs)
    monkeypatch.setattr("shorts_pilot.publish.instagram.accounts", lambda: {"impact": {"username": "w"}})
    return recs


def _rec(text, reach=0, **kw):
    return ("/x/ep", {"text": text, "m72": {"reach": reach, "shares": 2, "saves": 1, "comments": 0, "averageTimeWatched": 9}, **kw})


def test_compose_keeps_hook_and_alternates_the_test(lab):
    text, tags = iglab.compose("impact", "Hook?", ["#a", "#b", "#c", "#d"])
    assert text == "Hook?\nA 3D simulation.\nDid you guess right?\nFollow for more." and len(tags) == 4
    assert iglab.features("impact", text + "\n\n#a #b #c #d") == {"follow": True, "about": True, "question": True, "fewtags": False}
    lab.append(_rec(text))                                   # 上一支有寫追蹤，這一支就不寫，其他一樣
    assert iglab.compose("impact", "Hook?", [])[0] == "Hook?\nA 3D simulation.\nDid you guess right?"


def test_own_question_is_kept_not_doubled(lab):
    assert iglab.compose("impact", "Hook\nWhat next?", [])[0].count("?") == 1
    one = iglab.compose("impact", "It just listens. 📍 What next?", [])[0]      # 問題寫在同一行的句尾
    assert one.startswith("It just listens. 📍\n") and one.count("?") == 1


def test_verdict_drives_next_caption(lab):
    for i in range(6):
        lab.append(_rec("H\nFollow for more.\n\n#a", 300 + i))
        lab.append(_rec("H\n\n#a", 100 + i))
    d = iglab.run(log=lambda m: None)["channels"]["impact"]
    assert d["features"]["follow"]["verdict"] == "yes" and d["experiment"] != "follow"
    assert iglab.choose("impact")["follow"] is True
    assert "要這樣寫" in iglab.report({"channels": {"impact": d}})


def test_empty_account_and_followers(lab):
    d = iglab.run(log=lambda m: None)
    assert d["channels"]["impact"]["experiment"] == "follow" and "還沒有" in iglab.telegram(d)
    iglab.note_followers("impact", 4, dt.date(2027, 1, 4))
    iglab.note_followers("impact", 10, dt.date(2027, 1, 11))
    assert "10 人" in iglab.followers_text("impact") and "+6" in iglab.followers_text("impact")


def test_snapshot_once_after_72h(tmp_path, monkeypatch):
    now, asked = dt.datetime(2027, 1, 10, tzinfo=dt.timezone.utc), []
    (tmp_path / "工作檔").mkdir()
    r = {"status": "sent", "post_id": "p", "sent_at": "2027-01-08T00:00:00Z"}
    monkeypatch.setattr(reels, "records", lambda c: [(str(tmp_path), channels._load(reels.record_path(str(tmp_path)), r))])
    monkeypatch.setattr(reels.ig, "metrics", lambda p: asked.append(p) or {"reach": 5})
    reels.snapshot("impact", now)
    assert not asked
    for d in (1, 2):
        reels.snapshot("impact", now + dt.timedelta(days=d))
    assert asked == ["p"]
