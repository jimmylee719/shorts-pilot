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


class Seen(list):
    posts = ()


@pytest.fixture
def api(monkeypatch):
    seen = Seen()

    def gql(q, key=None):
        seen.append(q)
        if "organizations" in q:
            return {"account": {"organizations": [{"id": "o1"}]}}
        if "channels(" in q:
            return {"channels": [dict(CH), {**CH, "id": "yt", "service": "youtube"}]}
        if "posts(" in q:
            return {"posts": {"edges": [{"node": n} for n in seen.posts], "pageInfo": {"hasNextPage": False, "endCursor": None}}}
        if "createPost" in q:
            return {"createPost": {"post": {"id": "p1"}}}
        return {"post": {"id": "p1", "status": "scheduled", "dueAt": "T", "sentAt": None, "externalLink": None, "error": None}}
    monkeypatch.setattr(ig, "gql", gql)
    monkeypatch.setattr(ig, "upload", lambda *a, **k: "a1")
    monkeypatch.setattr(ig.settings, "public_allowed", lambda: True)
    monkeypatch.setattr("shorts_pilot.analytics.iglab.compose", lambda code, text, tags: (text, tags))   # 固定句在 test_iglab.py 測
    monkeypatch.setattr(ig.settings, "load", lambda: {"instagram": {"accounts": {"impact": {"channel_id": "c1", "username": "me"}}}})
    return seen


def test_schedule_once_and_read_back(tmp_path, api):
    ep = _ep(tmp_path)
    r = ig.schedule(ep, SOON, "impact", 1500)
    assert r["status"] == "scheduled" and "post(" in api[-1]
    q = next(q for q in api if "createPost" in q)
    assert r'"Say \"hi\"\nnow\n\n#a #b"' in q and "type: reel" in q and "isAiGenerated: true" in q and "thumbnailOffset: 1500" in q
    with pytest.raises(ig.InstagramError, match="排過"):
        ig.schedule(ep, SOON, "impact")
    assert sum("createPost" in q for q in api) == 1


@pytest.mark.parametrize("kw", [{"ok": False}, {"tags": ["#t"] * 6}, {"caption": "x" * 2300}])
def test_bad_episode_never_posts(tmp_path, api, kw):
    with pytest.raises(ig.InstagramError):
        ig.schedule(_ep(tmp_path, **kw), SOON, "impact")
    assert not api


def test_time_hold_and_account_gates(tmp_path, api, monkeypatch):
    ep = _ep(tmp_path)
    for due in (dt.datetime.now(), dt.datetime.now(dt.timezone.utc)):
        with pytest.raises(ig.InstagramError, match="時間"):
            ig.schedule(ep, due, "impact")
    monkeypatch.setattr(ig.settings, "load", lambda: {"instagram": {"accounts": {"impact": {"channel_id": "other"}}}})
    with pytest.raises(ig.InstagramError, match="綁定"):
        ig.schedule(ep, SOON, "impact")
    monkeypatch.setattr(ig.settings, "public_allowed", lambda: False)
    with pytest.raises(ig.InstagramError):
        ig.schedule(ep, SOON, "impact")
    assert not any("createPost" in q for q in api)


def test_lost_reply_is_adopted_not_posted_twice(tmp_path, api):
    """上次 createPost 其實成功、但回應斷線：Buffer 已有同文案就記下來，不再傳、不再排。"""
    api.posts = [{"id": "p1", "text": 'Say "hi"\nnow\n\n#a #b'}]
    assert ig.schedule(_ep(tmp_path), SOON, "impact")["post_id"] == "p1"
    assert not any("createPost" in q for q in api)


def test_auth_stores_key_only_when_it_works(monkeypatch, api):
    put, lines = [], []
    monkeypatch.setattr(ig.secrets, "put", lambda *a: put.append(a))
    ig.auth(lines.append, lambda _: " k1 ")
    assert put == [(ig.KEY, "k1")] and "@me" in lines[0] and "k1" not in "".join(lines)
    with pytest.raises(ig.InstagramError):
        ig.auth(print, lambda _: "")


def test_bind_one_account_per_channel(monkeypatch, api):
    saved = []
    monkeypatch.setattr(ig.settings, "save", saved.append)
    ig.bind("impact", "@Me")
    assert saved[0]["instagram"]["accounts"]["impact"]["organization_id"] == "o1"
    with pytest.raises(ig.InstagramError, match="已經綁給"):
        ig.bind("howitworks", "me")
    with pytest.raises(ig.InstagramError, match="沒有"):
        ig.bind("howitworks", "nobody")
    with pytest.raises(ig.InstagramError, match="還沒綁定"):
        ig.whoami("howitworks")


def test_cards_post_as_one_carousel(tmp_path, api, monkeypatch):
    """文法小卡：每張圖各自上傳、帶替代文字、合成一則；圖不齊不發；Buffer 不收 carousel 才改用 post。"""
    ep = _ep(tmp_path)
    (tmp_path / "工作檔" / "cards.json").write_text(json.dumps({"alt": ["one", 'say "two"']}))
    (tmp_path / "card_1.jpg").write_bytes(b"1")
    with pytest.raises(ig.BadEpisode, match="不齊"):
        ig.schedule(ep, SOON, "impact")
    (tmp_path / "card_2.jpg").write_bytes(b"2")
    real = ig.gql
    monkeypatch.setattr(ig, "gql", lambda q, key=None: (api.append(q), {"createPost": {"message": "no"}})[1] if "type: carousel" in q else real(q, key))
    ig.schedule(ep, SOON, "impact")
    made = [q for q in api if "createPost" in q]
    assert ["type: carousel" in made[0], "type: post" in made[1], len(made)] == [True, True, 2]
    assert made[1].count("image:") == 2 and "video:" not in made[1] and r'altText: "say \"two\""' in made[1]
    assert json.loads((tmp_path / "工作檔" / "instagram.json").read_text())["kind"] == "cards"
