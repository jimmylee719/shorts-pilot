import datetime as dt

from shorts_pilot.analytics import engage
from shorts_pilot.engine import channels


def test_config_has_three_channels():
    c = channels.config()["channels"]
    for code in ("impact", "howitworks"):   # aibuilds 2026-12-24 起暫停換主題
        assert c[code]["per_day"] >= 2 and len(c[code]["slots"]) == c[code]["per_day"] and c[code]["category"] in ("20", "28")
        assert c[code].get("trends") and c[code].get("about")


def test_one_scene_family_per_night(monkeypatch):
    """2026-12-22：同一個場景的變化版一晚最多 1 支，片庫只有一個場景時當晚就只上一支。"""
    tpl = {"a": {"channel": "impact", "base": "a"}, "a:x": {"channel": "impact", "base": "a"},
           "a:y": {"channel": "impact", "base": "a"}, "b": {"channel": "impact", "base": "b"}}
    monkeypatch.setattr(channels, "published", lambda: [])
    monkeypatch.setattr(channels, "active", lambda: ["impact"])
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 2})
    monkeypatch.setattr(channels, "config", lambda: {"reserve": 0})
    picks, short = channels.plan_tonight(tpl)
    assert picks == {"impact": ["a", "b"]} and short == {}
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "impact", "scene": "b"}])
    picks, short = channels.plan_tonight(tpl)
    assert picks == {"impact": ["a"]} and short == {"impact": 1}


def test_reserve_keeps_stock_for_next_days(monkeypatch):
    """片庫薄時每晚只上 1 支、留存糧；夠多才照 per_day。片庫只剩 1 支也照樣上（每天至少 1 支）。"""
    monkeypatch.setattr(channels, "published", lambda: [])
    monkeypatch.setattr(channels, "active", lambda: ["howitworks"])
    monkeypatch.setattr(channels, "channel", lambda c: {"per_day": 3})
    monkeypatch.setattr(channels, "config", lambda: {"min_per_day": 1, "reserve": 2})
    for stock, made in ((0, 0), (1, 1), (2, 1), (3, 1), (4, 2), (5, 3), (9, 3)):
        tpl = {f"s{i}": {"channel": "howitworks"} for i in range(stock)}
        picks, _ = channels.plan_tonight(tpl)
        assert len(picks["howitworks"]) == made, stock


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


def test_deleted_video_is_read_only_once(tmp_path, monkeypatch):
    """2026-12-25：刪掉的片每 30 分鐘還在讀留言。確認不在才記下；只是讀不到（403、查得到片）要繼續試。"""
    from types import SimpleNamespace as NS

    class Err(Exception):
        def __init__(self, status, reason):
            self.resp, self.error_details = NS(status=status), [{"reason": reason}]

    errs = {"DEL": Err(404, "videoNotFound"), "ODD": Err(404, "videoNotFound"), "PRIV": Err(403, "forbidden")}
    read = []

    def comments(**k):
        read.append(k["videoId"])
        def execute():
            raise errs[k["videoId"]]
        return NS(execute=execute)

    yt = NS(commentThreads=lambda: NS(list=comments),
            videos=lambda: NS(list=lambda **k: NS(execute=lambda: {"items": [] if k["id"] == "DEL" else [{"id": k["id"]}]})))
    monkeypatch.setattr(engage, "DATA", str(tmp_path))
    monkeypatch.setattr(engage, "PATH", str(tmp_path / "engage.json"))
    monkeypatch.setattr(engage.quota, "spend", lambda *a, **k: None)
    monkeypatch.setattr(engage.quota, "remaining", lambda code: 9999)
    monkeypatch.setattr(channels, "channel", lambda c: {"keyword_reply": {"words": ["code"], "reply": "hi"}})
    monkeypatch.setattr(channels, "published", lambda: [
        {"channel": "aibuilds", "video_id": v, "publish_at": "2026-12-20T00:00:00Z"} for v in errs])
    engage.run(log=lambda m: None, client=lambda c: yt)
    assert sorted(read) == ["DEL", "ODD", "PRIV"] and list(engage._load()["gone"]) == ["DEL"]
    read.clear()
    engage.run(log=lambda m: None, client=lambda c: yt)
    assert sorted(read) == ["ODD", "PRIV"]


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


def _guard_env(monkeypatch, tmp_path, tpl, pub=()):
    from shorts_pilot.engine import jobs
    from shorts_pilot.pipeline import scene
    now = dt.datetime.now()
    monkeypatch.setattr(channels, "STATE", str(tmp_path / "st.json"))
    channels._save(channels.STATE, {"nightly": now.date().isoformat()})
    monkeypatch.setattr(channels, "active", lambda: ["impact"])
    monkeypatch.setattr(channels, "published", lambda: list(pub))
    monkeypatch.setattr(scene, "templates", lambda: tpl)
    return jobs, now


def test_guard_replaces_failed_with_other_scene(monkeypatch, tmp_path):
    """2026-12-22 使用者：每個頻道每天至少上傳 1 支。失敗了換另一個場景補，做到一半的不重複排。"""
    tpl = {"a": {"channel": "impact", "topic": "A"}, "a:x": {"channel": "impact", "topic": "AX", "base": "a"}, "b": {"channel": "impact", "topic": "B"}}
    jobs, now = _guard_env(monkeypatch, tmp_path, tpl)
    j = jobs.add("make", {"scene": "a"}, source="nightly:impact", publish={"channel": "impact", "slot": "auto"})
    assert channels.guard(now, log=lambda m: None) == []              # 還在排隊：等它
    jobs.update(j["id"], state="failed")
    got = channels.guard(now, log=lambda m: None)
    assert [(c, s) for c, s, _ in got] == [("impact", "b")]           # 先換不同場景
    assert jobs.get(got[0][2])["publish"] == {"channel": "impact", "slot": "auto"}
    assert channels.guard(now, log=lambda m: None) == []              # 補的那支還在排隊
    jobs.update(got[0][2], state="failed")
    got = channels.guard(now, log=lambda m: None)
    assert got[0][1] == "a:x"                                         # 沒別的場景才用變化版
    jobs.update(got[0][2], state="failed")
    before = len(jobs.all_jobs())
    assert channels.guard(now, log=lambda m: None) == [] == channels.guard(now, log=lambda m: None)
    assert len(jobs.all_jobs()) == before + 1                         # 沒片可補：只通知一次


def test_guard_quiet_when_uploaded_or_waiting(monkeypatch, tmp_path):
    tpl = {"b": {"channel": "impact", "topic": "B"}}
    today = dt.datetime.now().isoformat(timespec="seconds")
    jobs, now = _guard_env(monkeypatch, tmp_path, tpl, [{"channel": "impact", "scene": "z", "uploaded": today}])
    assert channels.guard(now, log=lambda m: None) == []              # 今天已經上傳過
    monkeypatch.setattr(channels, "published", lambda: [])
    j = jobs.add("make", {"scene": "a"}, source="nightly:impact", publish={"channel": "impact"})
    jobs.update(j["id"], state="done", published={"ok": False, "error": "配額不夠"})
    assert channels.guard(now, log=lambda m: None) == []              # 等補傳，不重複做
    channels._save(channels.STATE, {})
    assert channels.guard(now, log=lambda m: None) == []              # 今晚還沒排片
