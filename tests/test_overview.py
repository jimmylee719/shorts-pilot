"""控制台 1.0：頻道開關真的影響每晚排片；首頁／題庫／長片／學到的事四個端點；長片進素材庫但不能在控制台上傳。"""
import json
import os
import re

import pytest

from shorts_pilot.engine import channels
from shorts_pilot.panel import library, server
from test_panel import call, home, srv  # noqa: F401  （pytest fixture）


@pytest.fixture
def bound(monkeypatch):
    from shorts_pilot import settings
    s = settings.load()
    monkeypatch.setattr(settings, "load", lambda: {**s, "youtube": {"channels": {c: {} for c in ("impact", "howitworks", "aibuilds")}}})


def test_pause_and_per_day_change_the_nightly_list(bound):
    assert channels.active() == ["impact", "howitworks"]
    channels.set_control("impact", paused=True)
    assert channels.active() == ["howitworks"] and "impact" in channels.shorts()
    channels.set_control("impact", per_day=1)
    assert channels.channel("impact")["paused"] is True and channels.channel("impact")["per_day"] == 1
    channels.set_control("impact", paused=False)
    assert channels.active() == ["impact", "howitworks"] and channels.channel("impact")["per_day"] == 1


@pytest.mark.parametrize("args", [("aibuilds", {"paused": True}), ("nope", {"paused": True}), ("impact", {}),
                                  ("impact", {"per_day": 3}), ("impact", {"per_day": True}), ("impact", {"paused": "yes"})])
def test_control_refuses_bad_values(bound, args):
    with pytest.raises(ValueError):
        channels.set_control(args[0], **args[1])
    assert not os.path.exists(channels.CONTROL)


def test_control_endpoint(srv, bound):  # noqa: F811
    code, body, _ = call(srv + "/api/channel-control", {"channel": "impact", "paused": True})
    assert code == 200 and "已暫停" in json.loads(body)["msg"]
    assert call(srv + "/api/channel-control", {"channel": "impact", "paused": False}, token=False)[0] == 403
    assert "error" in json.loads(call(srv + "/api/channel-control", {"channel": "aibuilds", "paused": True})[1])
    assert channels.active() == ["howitworks"]


@pytest.mark.parametrize("path,keys", [("overview", {"channels", "day", "attention"}), ("bank", {"channels"}),
                                       ("long", {"stages", "slots", "topics", "history"}), ("learn", {"tests", "scores", "repairs"})])
def test_views_answer_without_errors(srv, bound, path, keys):  # noqa: F811
    code, body, _ = call(srv + "/api/" + path)
    d = json.loads(body)
    assert code == 200 and keys <= set(d) and d["errors"] == []


def test_channels_page_lists_only_future_slots(srv, bound):  # noqa: F811
    import datetime as dt
    d = json.loads(call(srv + "/api/channels")[1])
    assert [c["code"] for c in d["channels"]] == ["impact", "howitworks", "aibuilds"]
    now = dt.datetime.now().astimezone()
    for c in d["channels"]:
        assert len(c["next_slots"]) >= 2 and all(dt.datetime.fromisoformat(t) > now for t in c["next_slots"])


def test_day_track_clips_stay_inside_the_day(srv, bound):  # noqa: F811
    d = json.loads(call(srv + "/api/overview")[1])["day"]
    assert 0 <= d["now"] <= 100
    for c in (c for t in d["tracks"] for c in t["clips"]):
        assert 0 <= c["from"] <= c["to"] <= 100 and c["state"] in ("done", "next", "run", "bad", "miss", "off")


def test_long_film_is_listed_but_not_uploadable(srv, home):  # noqa: F811
    ep = home / "2026-12-20" / "moon"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "final_16x9.mp4").write_bytes(b"x")
    e = next(e for e in library.scan() if e["id"].endswith("moon"))
    assert e["wide"] is True
    assert "error" in json.loads(call(srv + "/api/upload", {"id": e["id"]})[1])


def test_every_page_has_a_section_and_menu_entry():
    html = open(os.path.join(os.path.dirname(server.__file__), "index.html"), encoding="utf-8").read()
    js = html[html.index("const PAGES = {"):]
    pages = re.findall(r"^  (\w+): \[", js[:js.index("};")], re.M)
    assert len(pages) == 13
    for p in pages:
        assert f'id="t-{p}"' in html and f'data-t="{p}"' in html
    ids = re.findall(r'\bid="([\w-]+)"', html[html.index("<body"):html.index("<script")])
    assert len(ids) == len(set(ids)), "有重複的 id"
    assert "__" not in re.sub(r"__(TOKEN|VERSION)__", "", html[html.index("<body"):html.index("<script")])
