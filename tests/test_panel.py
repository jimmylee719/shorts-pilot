"""控制台：用暫存資料夾開一個真的本機伺服器，測素材庫、路徑安全、通行碼、做片表單。"""
import datetime as dt
import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from shorts_pilot.engine import jobs, schedule
from shorts_pilot.panel import library, server


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "社群經營"
    ep = h / "2026-12-16" / "cats"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "final_9x16.mp4").write_bytes(b"0123456789")
    (ep / "cover.jpg").write_bytes(b"jpg")
    (ep / "文案.md").write_text("# Why cats <b>purr</b>", encoding="utf-8")
    (ep / "工作檔" / "publish.json").write_text(json.dumps({"youtube": {"title": "Why Cats Purr"}}), encoding="utf-8")
    (ep / "工作檔" / "qc.json").write_text(json.dumps([{"check": "a", "ok": True}, {"check": "b", "ok": False, "detail": "x"}]),
                                         encoding="utf-8")
    (ep / "工作檔" / "youtube.json").write_text(json.dumps(
        {"privacyStatus": "private", "publishAt": "2020-12-16T11:00:00Z", "url": "https://youtube.com/shorts/x",
         "channel_code": "test"}), encoding="utf-8")
    (h / "2026-12-16" / "half-done" / "工作檔").mkdir(parents=True)  # 沒有成品的不列
    (h / "週檢討").mkdir()
    (tmp_path / "secret.txt").write_text("no")
    monkeypatch.setattr(library, "SOCIAL_HOME", str(h))
    monkeypatch.setattr(library.scan, "__defaults__", (str(h),))
    monkeypatch.setattr(library.episode, "__defaults__", (str(h), False))
    monkeypatch.setattr(library.safe_path, "__defaults__", (str(h),))
    monkeypatch.setattr(server, "_channels", lambda: ["test"])
    return h


@pytest.fixture
def srv(home, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LOG", str(tmp_path / "panel.log"))
    s = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


def call(url, body=None, token=True, headers=None):
    h = dict(headers or {})
    if body is not None:
        h["Content-Type"] = "application/json"
        if token:
            h["X-Panel-Token"] = server.TOKEN
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(), headers=h)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


def test_library_scan(home):
    items = library.scan()
    assert [e["slug"] for e in items] == ["cats"]
    e = items[0]
    assert e["title"] == "Why Cats Purr" and e["qc"] == {"ok": 1, "all": 2}
    assert e["platforms"]["youtube"]["state"]["label"].startswith("應已公開")
    future = library.youtube_state({"publishAt": "2099-01-01T00:00:00Z"})
    assert future["label"].startswith("排程") and library.youtube_state({"privacyStatus": "private"})["label"] == "私人"


def test_safe_path(home):
    assert library.safe_path("2026-12-16/cats/cover.jpg")
    assert library.safe_path("../secret.txt") is None and library.safe_path("/etc/passwd") is None


def test_http_basics(srv):
    code, body, _ = call(srv + "/")
    assert code == 200 and server.TOKEN.encode() in body
    code, body, _ = call(srv + "/api/library")
    assert json.loads(body)[0]["slug"] == "cats"
    code, body, h = call(srv + "/media/2026-12-16/cats/final_9x16.mp4", headers={"Range": "bytes=2-5"})
    assert code == 206 and body == b"2345" and h["Content-Range"] == "bytes 2-5/10"
    assert call(srv + "/media/..%2Fsecret.txt")[0] == 404
    assert call(srv + "/api/status", headers={"Host": "evil.example"})[0] == 403
    code, body, _ = call(srv + "/api/episode?id=2026-12-16/cats")
    assert "<b>purr</b>" in json.loads(body)["copy"]  # 原文回傳，畫面上由 esc() 處理


def test_post_needs_token_and_local_origin(srv):
    assert call(srv + "/api/make", {"topic": "cats"}, token=False)[0] == 403
    assert call(srv + "/api/make", {"topic": "cats"}, headers={"Origin": "https://evil.example"})[0] == 403
    assert jobs.queued() == []


def test_make_form(srv):
    code, body, _ = call(srv + "/api/make", {"topic": "Why cats purr", "motion": "kenburns", "seconds": 30})
    j = json.loads(body)["job"]
    assert code == 200 and j["args"] == {"topic": "Why cats purr", "motion": "kenburns", "seconds": 30}
    assert jobs.queued()[0]["source"] == "panel" and jobs.queued()[0]["publish"] is None
    assert call(srv + "/api/make", {"topic": "ab"})[0] == 400
    assert call(srv + "/api/make", {"topic": "cats", "publish": {"mode": "private", "channel": "main"}})[0] == 400
    soon = (dt.datetime.now() + dt.timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M")
    code, body, _ = call(srv + "/api/make", {"topic": "cats", "publish": {"mode": "scheduled", "channel": "test", "at_local": soon}})
    assert code == 400 and "一小時後" in json.loads(body)["error"]
    later = (dt.datetime.now() + dt.timedelta(days=1)).replace(hour=18, minute=0).strftime("%Y-%m-%dT%H:%M")
    code, body, _ = call(srv + "/api/make", {"topic": "dogs", "publish": {"mode": "scheduled", "channel": "test", "at_local": later}})
    assert code == 200 and jobs.queued()[-1]["publish"]["at_iso"].endswith(":00:00Z")


def test_ask_confirm_and_schedule(srv, monkeypatch):
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "schedule_set", "time": "02:00", "reply": "好"})
    r = json.loads(call(srv + "/api/ask", {"text": "每天兩點做"})[1])
    assert "02:00" in r["plan"] and schedule.rules() == []
    r2 = json.loads(call(srv + "/api/confirm", {"key": r["key"]})[1])
    assert r2["ok"] and schedule.rules()[0]["time"] == "02:00"
    assert call(srv + "/api/confirm", {"key": r["key"]})[0] == 400  # 只能確認一次
    call(srv + "/api/schedule", {"action": "topic_add", "topic": "Why cats purr"})
    assert schedule.topics()[0]["source"] == "panel"
    assert call(srv + "/api/schedule", {"action": "off", "id": "nightly"})[0] == 200 and not schedule.rules()[0]["enabled"]
    bad = {"action": "set", "rule": {"time": "02:00", "days": ["mon"], "publish": {"mode": "private", "channel": "main"}}}
    assert call(srv + "/api/schedule", bad)[0] == 400


def test_cross_site_requests_blocked(srv):
    assert call(srv + "/media/2026-12-16/cats/cover.jpg", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
    assert call(srv + "/api/status", headers={"Sec-Fetch-Site": "same-site"})[0] == 403
    code, _, h = call(srv + "/api/library", headers={"Sec-Fetch-Site": "same-origin"})
    assert code == 200 and h["X-Frame-Options"] == "DENY" and h["Cross-Origin-Resource-Policy"] == "same-origin"
    req = urllib.request.Request(srv + "/api/make", data=b"topic=x", headers={"X-Panel-Token": server.TOKEN,
                                 "Content-Type": "application/x-www-form-urlencoded"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 415
    assert call(srv + "/api/log?id=../../x")[0] == 404


def test_calendar_endpoint(srv):
    schedule.set_rule({"id": "nightly", "enabled": True, "days": schedule.DAYS, "time": "23:59", "count": 1})
    code, body, _ = call(srv + "/api/calendar?days=7")
    d = json.loads(body)
    assert code == 200 and d["days"] == 7 and any(e["kind"] == "make" for e in d["events"])
    code, body, _ = call(srv + "/api/schedule")
    assert "planner" in json.loads(body)


def test_insights_tab(srv, home, monkeypatch):
    from shorts_pilot.analytics import stats
    rec = home / "2026-12-16" / "cats" / "工作檔" / "youtube.json"
    d = json.loads(rec.read_text(encoding="utf-8"))
    d["id"] = "vid1"
    rec.write_text(json.dumps(d), encoding="utf-8")
    stats._save({"fetched_at": "2026-12-16T10:00:00+00:00", "errors": {}, "medians": {"test": 50},
                 "videos": {"vid1": {"channel": "test", "views": 120, "likes": 4, "comments": 2, "privacy": "public",
                                     "multiple": 2.4}}})
    monkeypatch.setattr(server, "REVIEW_DIR", str(home / "週檢討"))
    (home / "週檢討" / "2026-12-15.md").write_text("# 週檢討\n## 這週的結論\n**改開頭**", encoding="utf-8")
    (home / "週檢討" / "notes.md").write_text("不是週檢討", encoding="utf-8")
    code, body, _ = call(srv + "/api/insights")
    r = json.loads(body)
    assert code == 200 and r["uploaded"] == 1
    row = r["rows"][0]
    assert row["views"] == 120 and row["multiple"] == 2.4 and row["state"]["label"] == "公開"  # 以 YouTube 回傳為準
    assert r["review"]["all"] == ["2026-12-15.md"] and "改開頭" in r["review"]["text"]
    assert json.loads(call(srv + "/api/insights?review=../../secret.txt")[1])["review"]["name"] == "2026-12-15.md"
    lib = json.loads(call(srv + "/api/library")[1])
    assert lib[0]["platforms"]["youtube"]["stats"]["views"] == 120
    # 動作要通行碼；頻道要綁定過；天數有範圍
    assert call(srv + "/api/insights", {"action": "refresh"}, token=False)[0] == 403
    assert "綁定" in json.loads(call(srv + "/api/insights", {"action": "review", "channel": "main"})[1])["error"]
    assert call(srv + "/api/insights", {"action": "review", "days": 999})[0] == 400
    started = []
    monkeypatch.setattr(server, "_run_review", lambda ch, days: started.append((ch, days)))
    r = json.loads(call(srv + "/api/insights", {"action": "review"})[1])
    assert r["ok"] and started == [("test", 7)]
    assert call(srv + "/api/insights", {"action": "review"})[0] == 400  # 已經在跑
    server._review["running"] = False


def test_logs_tab_filter_clear_and_activity(srv):
    from shorts_pilot.panel import activity
    a = jobs.add("make", {"topic": "Why cats purr"}, source="panel")
    b = jobs.add("make", {"topic": "Why dogs dig"}, source="telegram", notify=["telegram"])
    jobs.update(a["id"], state="failed", finished="2026-12-18T10:00:00", error="ComfyUI 沒開")
    jobs.update(b["id"], state="done", finished="2026-12-18T10:00:00")  # Telegram 還沒送 → 不能清
    q = jobs.add("make", {"topic": "Queued one"})
    get = lambda u: json.loads(call(srv + u)[1])
    assert [j["id"] for j in get("/api/jobs?state=failed")["jobs"]] == [a["id"]]
    assert [j["id"] for j in get("/api/jobs?state=active")["jobs"]] == [q["id"]]
    assert [j["id"] for j in get("/api/jobs?q=comfyui")["jobs"]] == [a["id"]]
    assert call(srv + "/api/jobs", {"action": "remove", "id": q["id"]})[0] == 400   # 排隊中的不能刪
    assert call(srv + "/api/jobs", {"action": "remove", "id": b["id"]})[0] == 400   # 通知還沒送
    code, body, _ = call(srv + "/api/jobs", {"action": "clear"})
    assert code == 200 and "1 筆" in json.loads(body)["msg"]
    assert {j["id"] for j in jobs.all_jobs()} == {b["id"], q["id"]}
    # 會改東西的請求自動記操作紀錄；取消記工作名稱
    call(srv + "/api/cancel", {"id": q["id"]})
    items = get("/api/activity")["items"]
    assert items[0]["what"] == "停止／取消工作" and "Queued one" in items[0]["detail"]
    assert any(i["what"] == "清除已結束的工作紀錄" for i in items)
    assert get("/api/activity?q=queued")["items"][0]["what"] == "停止／取消工作"
    code, body, _ = call(srv + "/api/activity", {"action": "clear"})
    assert code == 200 and [i["what"] for i in activity.read()] == ["清除操作紀錄"]
    server.log("hello")
    assert get("/api/syslog")["lines"][-1].endswith("hello")
    assert call(srv + "/api/syslog", {})[0] == 200 and get("/api/syslog")["lines"][-1].endswith("系統紀錄已清除")


def test_episode_upload_and_trash(srv, home, tmp_path, monkeypatch):
    from shorts_pilot.panel import storage
    from shorts_pilot.publish import youtube as yt
    ep = home / "2026-12-17" / "dogs"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "final_9x16.mp4").write_bytes(b"0")
    (ep / "工作檔" / "qc.json").write_text(json.dumps([{"check": "a", "ok": True}]), encoding="utf-8")
    sent = []
    monkeypatch.setattr(yt, "upload", lambda e, at, ch, log=print: sent.append((e, at)) or {"url": "https://youtu.be/x"})
    # 已上傳過的、品管沒過的都不給傳
    code, body, _ = call(srv + "/api/episode", {"action": "upload", "id": "2026-12-16/cats"})
    assert code == 400 and "上傳過" in json.loads(body)["error"]
    code, body, _ = call(srv + "/api/episode", {"action": "upload", "id": "2026-12-17/dogs"})
    assert code == 200
    for _ in range(50):
        if server._uploads.get("2026-12-17/dogs", {}).get("state") == "done":
            break
        import time
        time.sleep(0.05)
    assert sent == [(str(ep), None)]   # 一律私人：不帶公開時間
    # 移到垃圾桶：佇列裡的不能刪；其他移到 Trash，不是直接刪
    monkeypatch.setattr(storage, "TRASH", str(tmp_path / "Trash"))
    jobs.add("make", {"topic": "dogs"})
    assert call(srv + "/api/episode", {"action": "trash", "id": "2026-12-17/dogs"})[0] == 400
    for j in jobs.all_jobs():
        jobs.cancel(j["id"])
    assert call(srv + "/api/episode", {"action": "trash", "id": "2026-12-17/dogs"})[0] == 200
    assert not ep.exists() and len(list((tmp_path / "Trash").iterdir())) == 1
    assert call(srv + "/api/episode", {"action": "trash", "id": "../secret.txt"})[0] == 400


def test_help_covers_every_button():
    """說明模式：每個固定按鈕都要有說明；說明表裡的 id 都要真的存在（按鈕改名時說明不會悄悄消失）。"""
    import re
    html = open(os.path.join(os.path.dirname(server.__file__), "index.html"), encoding="utf-8").read()
    js = html[html.index("const HELP = {"):]
    js = js[:js.index("};")]
    keys = re.findall(r"'([^']+)':", js)
    ids = set(re.findall(r'id="([^"$]+)"', html))
    for k in keys:
        for m in re.findall(r"#([\w-]+)", k):
            assert m in ids, f"說明表的 {k} 找不到對應的元素"
    body = html[html.index("<body"):html.index("<script")]
    missing = [i for i in re.findall(r'<button[^>]*id="([\w-]+)"', body)
               if f"#{i}'" not in js and not i.startswith(("tour-", "help-")) and i not in ("lb-close", "v-close", "v-up", "v-down")]
    assert not missing, f"這些按鈕沒有說明：{missing}"
