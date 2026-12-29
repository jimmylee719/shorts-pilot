"""長片關卡：越來越好是程式擋的；每晚的 Shorts 排片不能碰到長片頻道。"""
from shorts_pilot.engine import channels
from shorts_pilot.pipeline import longform

OK = dict(model=72, motion=71, light=70, framing=75, clarity=80)


def test_review_must_beat_last_film():
    last = {"scores": dict(OK, model=70, motion=70)}
    assert longform.review_problems({"scores": OK}, last) == []
    assert any("模型" in p for p in longform.review_problems({"scores": dict(OK, model=70)}, last))
    assert longform.review_problems({"scores": dict(OK, model=60, light=60, framing=60)}, None)      # 平均不到
    assert longform.review_problems({"scores": {"model": 90}}, None)                                  # 少打分
    top = {"scores": dict(OK, model=90, motion=70)}
    assert longform.review_problems({"scores": dict(OK, model=86)}, top) == []                        # 85 以上不用一直往上
    assert longform.review_problems({"scores": dict(OK, model=84)}, top)
    assert any("構圖" in p for p in longform.review_problems({"scores": dict(OK, framing=74)}, last))         # 其他項不能退步
    films = [{"scores": dict(OK, light=80)}, {"scores": dict(OK, light=60, model=75)}]
    assert longform.best_scores(films)["scores"] == dict(OK, light=80, model=75) and longform.best_scores([]) == {"scores": {}}
    assert longform.review_problems({"user_approved": "yes"}, None)                                   # 只認 true


def test_narration_check_ignores_numbers():
    row = {"start": 0, "end": 3, "text": "One lap is forty thousand kilometers", "heard": "One lap is 40,000 kilometers."}
    assert longform.narration_problems([row], 10) == []
    assert longform.narration_problems([dict(row, heard="something else entirely here")], 10)
    assert longform.narration_problems([row, dict(row, start=2, end=5)], 10)                          # 重疊
    assert longform.narration_problems([], 10)


def test_long_channel_never_in_nightly_plan(monkeypatch):
    from shorts_pilot import settings
    monkeypatch.setattr(settings, "load", lambda: {"youtube": {"channels": {"impact": {}, "howitworks": {}, "aibuilds": {}}}})
    assert "aibuilds" not in channels.active()
    assert channels.longform() == ["aibuilds"] and channels.managed()[-1] == "aibuilds"
    assert channels.channel("aibuilds")["slots"] and channels.channel("aibuilds")["per_day"] == 0


def test_two_fixed_days_a_week(monkeypatch):
    """每週固定 2 支：只排美東二、六 14:00，排滿就往後，不會擠到別天。"""
    import datetime as dt
    monkeypatch.setattr(channels, "taken", lambda code: {"2026-12-24T19:00:00Z"})
    now, got = dt.datetime(2026, 12, 24, 17, 0, tzinfo=dt.timezone.utc), []
    for _ in range(5):
        got.append(channels.next_slot("aibuilds", now, exclude=got)[0])
    assert got == [f"{d}T19:00:00Z" for d in ("2026-12-26", "2026-12-29", "2027-01-02", "2027-01-05", "2027-01-09")]


def test_cover_retry_until_channel_is_verified(monkeypatch, tmp_path):
    import datetime as dt
    import json
    from unittest.mock import MagicMock
    from shorts_pilot import paths
    from shorts_pilot.analytics import quota
    ep = tmp_path / dt.date.today().isoformat() / "film"
    (ep / "工作檔").mkdir(parents=True)
    for f in ("final_16x9.mp4", "cover.jpg"):
        (ep / f).write_bytes(b"x")
    rec = ep / "工作檔" / "youtube.json"
    rec.write_text(json.dumps({"id": "v1", "title": "T", "thumbnail": "失敗：HTTP 403 …"}))
    monkeypatch.setattr(paths, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr(channels, "published", lambda: [{"video_id": "v1", "channel": "aibuilds"}])
    monkeypatch.setattr(quota, "remaining", lambda c: 9999)
    monkeypatch.setattr(quota, "spend", lambda *a, **k: None)
    no, yes = MagicMock(side_effect=RuntimeError("403")), MagicMock()
    assert longform.retry_covers(log=lambda m: None, client=no) == []
    assert longform.retry_covers(log=lambda m: None, client=yes) == ["T"]
    assert json.loads(rec.read_text())["thumbnail"] == "已設定"
    assert longform.retry_covers(log=lambda m: None, client=yes) == []       # 換好了不再試


# ---------- 直式預告：一支長片配一支，隔天公開 ----------
def test_teaser_goes_out_the_day_after_the_film():
    import datetime as dt
    from shorts_pilot.pipeline import teaser
    utc = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc)
    days = ["tue", "sat"]
    assert teaser.pick_time("2026-12-29T19:00:00Z", set(), days, utc(2026, 12, 27)) == "2026-12-30T19:00:00Z"
    assert teaser.pick_time("2027-01-02T19:00:00Z", set(), days, utc(2026, 12, 30)) == "2027-01-03T19:00:00Z"
    assert teaser.pick_time("2026-12-29T19:00:00Z", {"2026-12-30T19:00:00Z"}, days, utc(2026, 12, 27)) == "2026-12-31T19:00:00Z"
    assert teaser.pick_time("2026-12-29T19:00:00Z", set(), days, utc(2027, 1, 1, 18)) == "2027-01-03T19:00:00Z"   # 來不及就往後，跳過長片那天


def test_teaser_captions_follow_the_cut():
    from shorts_pilot.pipeline import teaser
    segs = [{"id": "a", "from": 10, "to": 14, "vo_from": 11}, {"id": "b", "from": 20, "to": 23, "delay": .5}]
    got = teaser.remap([(9.9, 10.7, "skipped"), (10.7, 13, "one"), (13, 19, "two"), (19.8, 21, "three"), (22.9, 24, "late")], segs)
    assert [t for *_, t in got] == ["one", "two", "three"]
    assert got[0][:2] == (1, 3) and got[1][1] == 4 and abs(got[2][0] - 4.3) < 1e-6
    assert teaser._srt([(0, 1.5, "x")]).startswith("1\n00:00:00,000 --> 00:00:01,500\nx")


def test_teaser_upload_one_per_film(monkeypatch, tmp_path):
    import datetime as dt
    import json
    from shorts_pilot import paths
    from shorts_pilot.analytics import quota
    from shorts_pilot.pipeline import teaser
    from shorts_pilot.publish.youtube import YouTubeError
    for n in (1, 2):
        w = tmp_path / "2026-12-29" / f"t{n}" / "工作檔"
        w.mkdir(parents=True)
        (w / "teaser.json").write_text(json.dumps({"film": "f", "n": n, "title": f"T{n}", "comment": "see {handle}"}))
        (w / "qc.json").write_text(json.dumps([{"check": "x", "ok": True}]))
        (w / "publish.json").write_text(json.dumps({"youtube": {"description": "on {handle}"}}))
    pubs, now = [], dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
    monkeypatch.setattr(paths, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr(channels, "published", lambda: pubs)
    monkeypatch.setattr(channels, "taken", lambda c: {p["publish_at"] for p in pubs})
    monkeypatch.setattr(channels, "channel", lambda c: {"name": "CV", "slot_days": ["tue", "sat"]})
    monkeypatch.setattr(channels, "record", lambda c, s, v, at, slot, comment=None: pubs.append(
        {"channel": c, "scene": s, "video_id": v, "publish_at": at, "slot": slot, "comment": comment}))
    monkeypatch.setattr(quota, "remaining", lambda c: 9999)
    sent = []
    go = lambda up: teaser.upload_ready(log=lambda m: None, now=now, up=up, who=lambda c: {"handle": "@cv"})
    ok = lambda ep, at, code, log: sent.append((ep, at)) or {"id": "v", "url": "u"}
    assert go(ok) == [] and not sent                                  # 長片還沒上傳：不傳
    pubs.append({"channel": "aibuilds", "scene": "f", "video_id": "F", "publish_at": "2026-12-29T19:00:00Z"})

    def cut(*a):
        raise ConnectionError("斷線")
    assert go(cut) == []                                              # 斷線：下次再傳
    assert len(go(ok)) == 1 and [a for _, a in sent] == ["2026-12-30T19:00:00Z"]
    assert pubs[-1]["scene"] == "f:teaser1" and pubs[-1]["comment"] == "see @cv" and pubs[-1]["slot"] == "teaser"
    assert "on @cv" in (tmp_path / "2026-12-29" / "t1" / "工作檔" / "publish.json").read_text()
    assert go(ok) == [] and len(sent) == 1                            # 同一支長片不傳第二支
    p2 = tmp_path / "2026-12-29" / "t2" / "工作檔" / "teaser.json"
    p2.write_text(json.dumps({**json.loads(p2.read_text()), "extra": True}))

    def bad(*a):
        raise YouTubeError("上傳到一半斷線")
    assert "沒有上傳" in go(bad)[0] and go(ok) == []                   # 不確定有沒有傳上去：停下來通知，不重複傳


def test_related_video_waits_for_the_film(monkeypatch, tmp_path):
    import datetime as dt
    import json
    from shorts_pilot import paths
    from shorts_pilot.pipeline import teaser
    w = tmp_path / "2026-12-29" / "t" / "工作檔"
    w.mkdir(parents=True)
    (w / "teaser.json").write_text(json.dumps({"film": "f", "n": 1, "title": "T", "film_title": "F"}))
    (w / "youtube.json").write_text(json.dumps({"id": "v"}))
    monkeypatch.setattr(paths, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr(channels, "published", lambda: [{"scene": "f", "video_id": "F1", "publish_at": "2020-01-02T19:00:00Z"}])
    assert teaser.related(dt.datetime(2020, 1, 2, 18, tzinfo=dt.timezone.utc)) == []      # 長片還沒公開，YouTube 選不到
    assert [r["film_id"] for r in teaser.related()] == ["F1"]
    assert teaser.related_done("v") and teaser.related() == [] and not teaser.related_done("v")
