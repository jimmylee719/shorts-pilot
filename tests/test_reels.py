"""IG 自動排程：每個帳號照自己的時段、只發 YouTube 公開過的、觀看高的先、同場景一支、失敗重排、帳號壞掉不影響別人。"""
import datetime as dt
import json

import pytest

from shorts_pilot.analytics import chanstats
from shorts_pilot.engine import channels, reels

NOW = dt.datetime(2027, 1, 4, 20, 0, tzinfo=dt.timezone.utc)      # 週一 15:00 ET
CFG = {"impact": {"name": "W", "instagram": {"auto": True, "slots": ["19:00"], "skip": ["ball"]}},
       "aibuilds": {"name": "CV", "instagram": {"auto": True, "slots": ["18:00"], "days": ["mon", "thu"]}}}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(reels.paths, "SOCIAL_HOME", str(tmp_path / "s"))
    monkeypatch.setattr(channels, "STATE", str(tmp_path / "state.json"))
    monkeypatch.setattr(channels, "config", lambda: {"channels": CFG})
    monkeypatch.setattr(reels, "cover_ms", lambda s: 1000)
    pubs, views = [], {"impact": [], "aibuilds": []}
    monkeypatch.setattr(channels, "published", lambda: pubs)
    monkeypatch.setattr(chanstats, "load", lambda: {"channels": {c: {"recent": v} for c, v in views.items()}})
    monkeypatch.setattr(reels.ig, "accounts", lambda: {"impact": {"username": "w"}, "aibuilds": {"username": "cv"}})
    calls = []

    def schedule(ep, due, code, cover, name, log):
        calls.append((code, ep.rsplit("/", 1)[1], due))
        channels._save(reels.record_path(ep), {"post_id": "p", "channel": code, "username": code, "text": "t", "status": "scheduled",
                                               "due_at": due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")})
    monkeypatch.setattr(reels.ig, "schedule", schedule)

    def add(scene, n, code="impact", hours=48, privacy="public", video=True):
        w = tmp_path / "s" / "2027-01-01" / scene.replace(":", "_") / "工作檔"
        w.mkdir(parents=True)
        (w / "youtube.json").write_text(json.dumps({"id": scene}))
        if video:
            (w.parent / "final_9x16.mp4").write_bytes(b"0")
        pubs.append({"channel": code, "scene": scene, "video_id": scene, "publish_at": (NOW - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")})
        views[code].append({"id": scene, "views": n, "privacy": privacy})
        return w
    add.calls = calls
    return add


def test_each_account_has_its_own_schedule_and_best_first(env):
    env("low", 5), env("top", 900), env("mid", 50), env("mid:b", 60), env("ball:x", 9999)
    env("fresh", 800, hours=3), env("hidden", 800, privacy="private")
    env("film", 1, "aibuilds", video=False), env("film:teaser1", 3, "aibuilds")
    assert reels.tick(NOW, lambda *_: 0) == []
    got = [(c, n, d.astimezone(channels.ET).strftime("%a %H:%M")) for c, n, d in env.calls]
    assert got == [("impact", "top", "Mon 19:00"), ("impact", "mid_b", "Tue 19:00"), ("aibuilds", "film_teaser1", "Mon 18:00")]
    reels.tick(NOW, lambda *_: 0)                         # 再跑一次不會重複排
    assert len(env.calls) == 3
    assert [s for s, _ in reels.candidates("impact", NOW)] == ["low"]


def test_auto_off_never_posts(env, monkeypatch):
    env("a", 1)
    monkeypatch.setattr(reels, "conf", lambda c: {**CFG[c]["instagram"], "auto": False})
    assert reels.tick(NOW, lambda *_: 0) == [] and not env.calls
    assert "還沒開" in "".join(reels.report_lines(NOW))


def test_failed_send_requeues_then_gives_up(env, monkeypatch):
    w = env("a", 1)

    def refresh(ep):
        r = {**channels._load(reels.record_path(ep), {}), "status": "error", "error": "boom"}
        channels._save(reels.record_path(ep), r)
        return r
    monkeypatch.setattr(reels.ig, "refresh", refresh)
    now, notes = NOW, []
    for _ in range(6):
        notes += reels.tick(now, lambda *_: 0)
        now += dt.timedelta(days=1)
    assert len(env.calls) == reels.TRIES and len(notes) == reels.TRIES
    assert "自動重排" in notes[0] and "不再發" in notes[-1]
    assert json.loads((w / "ig-failed.json").read_text())["count"] == reels.TRIES


def test_bad_episode_is_skipped_and_broken_account_alerts_once(env, monkeypatch):
    env("bad", 9), env("good", 1), env("film:teaser1", 3, "aibuilds")
    real = reels.ig.schedule

    def schedule(ep, due, code, *a):
        if code == "impact" and ep.endswith("bad"):
            raise reels.ig.BadEpisode("文案")
        if code == "aibuilds":
            raise reels.ig.InstagramError("斷線")
        return real(ep, due, code, *a)
    monkeypatch.setattr(reels.ig, "schedule", schedule)
    first = reels.tick(NOW, lambda *_: 0)
    assert [c[1] for c in env.calls] == ["good"]
    assert len(first) == 1 and "CV" in first[0]
    assert reels.tick(NOW, lambda *_: 0) == []


def test_cards_wait_for_the_film_and_use_their_own_days(env, monkeypatch, tmp_path):
    monkeypatch.setitem(CFG["aibuilds"]["instagram"], "cards", {"slots": ["18:00"], "days": ["tue"]})
    env("film", 1, "aibuilds", video=False), env("later", 1, "aibuilds", hours=-48, video=False)
    for f in ("film", "later"):
        w = tmp_path / "s" / "2027-01-02" / f"{f}-cards" / "工作檔"
        w.mkdir(parents=True)
        (w / "cards.json").write_text(json.dumps({"channel": "aibuilds", "film": f}))
    reels.tick(NOW, lambda *_: 0)
    assert [(n, d.astimezone(channels.ET).strftime("%a")) for _, n, d in env.calls] == [("film-cards", "Tue")]


def test_new_account_starts_with_one_a_day():
    c = {"slots": ["12:00", "22:00"], "one_a_day_until": "2027-01-10"}
    got = [t.strftime("%d %H") for t in reels.slots("x", dt.datetime(2027, 1, 8, 12, tzinfo=dt.timezone.utc), days=3, c=c)]
    assert got == ["08 22", "09 22", "10 12", "10 22"]
