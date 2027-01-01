"""IG 走 Buffer：品管沒過、排過、文案超標、時間不對、帳號不對都不能發；GraphQL 字串要跳脫；排完一定讀回。"""
import datetime as dt
import json

import pytest

from shorts_pilot.publish import instagram as ig

SOON = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=2)
CH = {"id": "c1", "name": "me", "service": "instagram", "isDisconnected": False, "isLocked": False}


def _ep(tmp_path, ok=True, caption='Say "hi"\nnow', tags=("#a", "#b")):
    w = tmp_path / "工作檔"
    w.mkdir()
    (w / "qc.json").write_text(json.dumps([{"check": "x", "ok": ok}]))
    (w / "publish.json").write_text(json.dumps({"instagram": {"caption": caption, "hashtags": list(tags)}}))
    (tmp_path / "final_9x16.mp4").write_bytes(b"0" * 10)
    return str(tmp_path)


@pytest.fixture
def api(monkeypatch):
    seen = []

    def gql(q, key=None):
        seen.append(q)
        if "organizations" in q:
            return {"account": {"organizations": [{"id": "o1"}]}}
        if "channels(" in q:
            return {"channels": [dict(CH), {**CH, "id": "yt", "service": "youtube"}]}
        if "createPost" in q:
            return {"createPost": {"post": {"id": "p1"}}}
        return {"post": {"id": "p1", "status": "scheduled", "dueAt": "T", "sentAt": None, "externalLink": None, "error": None}}
    monkeypatch.setattr(ig, "gql", gql)
    monkeypatch.setattr(ig, "upload_video", lambda *a, **k: "a1")
    monkeypatch.setattr(ig.settings, "public_allowed", lambda: True)
    monkeypatch.setattr(ig.settings, "load", lambda: {"instagram": {"channel_id": "c1"}})
    return seen


def test_schedule_once_and_read_back(tmp_path, api):
    ep = _ep(tmp_path)
    r = ig.schedule(ep, SOON, 1500)
    assert r["status"] == "scheduled" and "post(" in api[-1]
    q = next(q for q in api if "createPost" in q)
    assert r'"Say \"hi\"\nnow\n\n#a #b"' in q and "type: reel" in q and "isAiGenerated: true" in q and "thumbnailOffset: 1500" in q
    with pytest.raises(ig.InstagramError, match="排過"):
        ig.schedule(ep, SOON)
    assert sum("createPost" in q for q in api) == 1


@pytest.mark.parametrize("kw", [{"ok": False}, {"tags": ["#t"] * 6}, {"caption": "x" * 2300}])
def test_bad_episode_never_posts(tmp_path, api, kw):
    with pytest.raises(ig.InstagramError):
        ig.schedule(_ep(tmp_path, **kw), SOON)
    assert not api


def test_time_hold_and_account_gates(tmp_path, api, monkeypatch):
    ep = _ep(tmp_path)
    for due in (dt.datetime.now(), dt.datetime.now(dt.timezone.utc)):
        with pytest.raises(ig.InstagramError, match="時間"):
            ig.schedule(ep, due)
    monkeypatch.setattr(ig.settings, "load", lambda: {"instagram": {"channel_id": "other"}})
    with pytest.raises(ig.InstagramError, match="綁定"):
        ig.schedule(ep, SOON)
    monkeypatch.setattr(ig.settings, "public_allowed", lambda: False)
    with pytest.raises(ig.InstagramError):
        ig.schedule(ep, SOON)
    assert not any("createPost" in q for q in api)


def test_auth_stores_key_only_when_it_works(monkeypatch, api):
    put, saved = [], []
    monkeypatch.setattr(ig.secrets, "put", lambda *a: put.append(a))
    monkeypatch.setattr(ig.settings, "save", saved.append)
    lines = []
    ig.auth(lines.append, lambda _: " k1 ")
    assert put == [(ig.KEY, "k1")] and saved[0]["instagram"]["username"] == "me" and "k1" not in "".join(lines)
    with pytest.raises(ig.InstagramError):
        ig.auth(print, lambda _: "")
