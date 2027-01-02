"""上傳沒成功、傳上去卻沒公開，都要通知（使用者 2027-01-02）。"""
import datetime as dt
import json

import pytest

from shorts_pilot.analytics import chanstats, quota
from shorts_pilot.engine import channels, jobs, watch
from shorts_pilot.pipeline import longform, teaser
from shorts_pilot.publish import youtube as yt

NOW = dt.datetime(2027, 1, 5, 12, 30, tzinfo=dt.timezone.utc)


def item(privacy="public", up="processed", **kw):
    return {"snippet": {"title": "T"}, "status": {"privacyStatus": privacy, "uploadStatus": up, **kw}, "processingDetails": {"processingStatus": "succeeded"}}


@pytest.mark.parametrize("at,it,word", [
    ("2027-01-05T12:00:00Z", item(), ""),
    ("2027-01-05T12:00:00Z", item("private"), "還沒公開"),
    ("2027-01-05T12:25:00Z", item("private"), ""),                                  # 剛到時間，給 10 分鐘
    ("2027-01-06T12:00:00Z", item("private", publishAt="2027-01-06T12:00:00Z"), ""),
    ("2027-01-06T12:00:00Z", item("private"), "時間不見了"),
    ("2027-01-06T12:00:00Z", item("private", "failed", failureReason="codec"), "codec"),
    ("2027-01-06T12:00:00Z", item("private", "rejected", rejectionReason="duplicate"), "duplicate"),
    ("2027-01-06T12:00:00Z", item("private", "uploaded", publishAt="x"), "還沒處理完"),
    ("2027-01-05T12:00:00Z", None, "找不到"),
])
def test_problem(at, it, word):
    got = watch.problem({"publish_at": at, "uploaded": "2027-01-05T01:00:00+00:00"}, it, NOW)
    assert (word in got) if word else got == ""


@pytest.fixture
def one(tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "STATE", str(tmp_path / "watch.json"))
    monkeypatch.setattr(longform, "pending", lambda: [])
    monkeypatch.setattr(channels, "published", lambda: [
        {"channel": "english", "scene": "a", "video_id": "v1", "publish_at": "2027-01-05T12:00:00Z", "uploaded": "2027-01-02T03:00:00"},
        {"channel": "english", "scene": "old", "video_id": "v0", "publish_at": "2026-12-20T12:00:00Z"}])


def test_tick_tells_once_and_when_fixed(one):
    asked = []
    run = lambda it: watch.tick(NOW, log=lambda m: None, get=lambda c, ids: asked.append(ids) or {"v1": it})
    assert "還沒公開" in run(item("private"))[0]
    assert run(item("private")) == []
    assert "還沒公開" in "\n".join(watch.report_lines(NOW))
    assert "恢復正常" in run(item())[0]
    assert "公開 1 支" in "\n".join(watch.report_lines(NOW))
    assert all(ids == ["v1"] for ids in asked)          # 公開超過兩天的不再查


def test_tick_api_down(one):
    def boom(e):
        def get(code, ids):
            raise e
        return lambda: watch.tick(NOW, log=lambda m: None, get=get)
    net = boom(ConnectionError("斷線"))
    assert [len(net()) for _ in range(5)] == [0, 0, 0, 1, 0]          # 斷線約 2 小時才講，只講一次
    assert "恢復" in watch.tick(NOW, log=lambda m: None, get=lambda c, i: {"v1": item()})[0]
    assert "連不上" in boom(yt.YouTubeError("授權失效"))()[0]          # 授權失效馬上講


@pytest.fixture
def film(tmp_path, monkeypatch):
    from shorts_pilot import paths
    ep = tmp_path / "home" / "2027-01-05" / "film"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "工作檔" / "longform.json").write_text(json.dumps({"id": "f", "title": "FILM", "description": "d", "format": "story"}))
    monkeypatch.setattr(paths, "SOCIAL_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(longform, "DATA", str(tmp_path / "data"))
    monkeypatch.setattr(longform, "HISTORY", str(tmp_path / "data" / "longform.json"))
    monkeypatch.setattr(longform, "qc", lambda e: [{"check": "x", "ok": True, "detail": ""}])
    monkeypatch.setattr(channels, "published", lambda: [])
    monkeypatch.setattr(channels, "on_hold", lambda c: False)
    monkeypatch.setattr(channels, "next_slot", lambda c: ("2027-01-08T12:00:00Z", "07:00"))
    monkeypatch.setattr(channels, "record", lambda *a, **k: None)
    monkeypatch.setattr(quota, "remaining", lambda c=None: 9000)
    said = []
    monkeypatch.setattr(jobs, "add", lambda *a, **k: said.append(k["text"]))
    return ep, said


def test_long_upload_failure_is_told_and_retried(film, monkeypatch):
    ep, said = film
    def down(*a):
        raise ConnectionError("斷線")
    monkeypatch.setattr(yt, "upload", down)
    with pytest.raises(ConnectionError):
        longform.upload(str(ep), "english", log=lambda m: None)
    assert len(said) == 1 and "沒有上傳成功" in said[0] and "自動重試" in said[0]
    longform.retry_uploads(log=lambda m: None)
    assert len(said) == 1 and longform.pending()[0][1]["count"] == 2          # 還是斷線：不重複吵
    monkeypatch.setattr(yt, "upload", lambda *a: {"id": "v", "url": "u"})
    longform.retry_uploads(log=lambda m: None)
    assert "上傳好了" in said[-1] and not longform.pending()


def test_long_upload_refused_is_not_retried(film, monkeypatch):
    ep, said = film
    calls = []
    def refuse(*a):
        calls.append(1)
        raise yt.YouTubeError("上傳到一半斷線，請到 YouTube 工作室確認")          # 可能已經在 YouTube 上，重傳會變兩支
    monkeypatch.setattr(yt, "upload", refuse)
    with pytest.raises(yt.YouTubeError):
        longform.upload(str(ep), "english", log=lambda m: None)
    longform.retry_uploads(log=lambda m: None)
    assert len(calls) == 1 and "需要處理" in said[0]


def test_retry_blocked_before_upload_is_told(film, monkeypatch):
    ep, said = film
    (ep / "工作檔" / longform.PENDING).write_text(json.dumps({"channel": "english", "title": "FILM", "error": "斷線", "retry": True, "count": 1}))
    monkeypatch.setattr(longform, "qc", lambda e: [{"check": "音量", "ok": False, "detail": ""}])
    longform.retry_uploads(log=lambda m: None)
    longform.retry_uploads(log=lambda m: None)
    assert len(said) == 1 and "品管" in said[0]


def test_short_told_after_repeated_disconnects(tmp_path, monkeypatch):
    ep = tmp_path / "s"
    (ep / "工作檔").mkdir(parents=True)
    path = ep / "工作檔" / "teaser.json"
    path.write_text(json.dumps({"film": "f", "n": 1, "title": "SHORT", "comment": "", "format": "story"}))
    monkeypatch.setattr(teaser, "ready", lambda: [(str(ep), json.loads(path.read_text()))])
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "english", "scene": "f", "publish_at": "2027-01-05T12:00:00Z"}])
    monkeypatch.setattr(quota, "remaining", lambda c=None: 9000)
    (ep / "工作檔" / "publish.json").write_text(json.dumps({"youtube": {"description": ""}}))
    def down(*a):
        raise ConnectionError("x")
    n = [len(teaser.upload_ready(log=lambda m: None, now=NOW, up=down, who=lambda c: {"handle": "@x"})) for _ in range(6)]
    assert n == [0, 0, 0, 1, 0, 0]


def test_english_channel_gets_empty_slot_warning(monkeypatch, tmp_path):
    monkeypatch.setattr(longform, "HISTORY", str(tmp_path / "h.json"))
    monkeypatch.setattr(longform, "DATA", str(tmp_path))
    monkeypatch.setattr(channels, "next_slot", lambda c: ("2027-01-08T12:00:00Z", "07:00"))
    far, near = (chanstats.longform_line("english", dt.datetime(2027, 1, d, 20, tzinfo=dt.timezone.utc)) for d in (5, 7))
    assert "趕不上" not in far and "趕不上" in near
