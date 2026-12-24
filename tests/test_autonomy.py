"""全自動不能斷的地方（2026-12-22 全面檢查）：當掉要救、卡住要停、斷線要補傳、不能重複上傳、不重複花配額。"""
import datetime as dt
import json
import signal

import pytest

from shorts_pilot.engine import channels, jobs, worker
from shorts_pilot.pipeline import repair
from shorts_pilot.publish import youtube as yt

PUB = {"channel": "impact", "slot": "auto"}


@pytest.fixture(autouse=True)
def _repairs(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))


def _job(tmp_path, log="", **kw):
    p = tmp_path / "j.log"
    p.write_text(log, encoding="utf-8")
    j = jobs.add("make", {"topic": "T", "scene": "crash_s", "motion": "scene", **kw}, publish=PUB)
    return jobs.update(j["id"], state="running", started=dt.datetime.now().isoformat(timespec="seconds"), log=str(p))


def _of(j, kind):
    return [x for x in jobs.work() if x["kind"] == kind and x["id"] != j["id"] and (x.get("args") or {}).get("scene") == "crash_s"
            and x["state"] == "queued"]


def test_crashed_job_goes_to_repair_and_is_remade(tmp_path):
    j = _job(tmp_path, "做到一半\nTraceback (most recent call last):\nRuntimeError: 第 1 句配音 4.6 秒，時段只有 3.2 秒\n")
    worker.Engine(log=lambda m: None).finish(j, 1)
    rep = _of(j, "repair")
    assert jobs.get(j["id"])["state"] == "failed" and len(rep) == 1
    seen = []
    row = repair.run(j["id"], log=lambda m: None,
                     ask=lambda p, log=None: seen.append(p) or {"fixed": True, "summary": "縮短第 1 句"})
    assert row["fixed"] and "時段只有 3.2 秒" in seen[0]
    new = _of(j, "make")
    assert len(new) == 1 and new[0]["publish"] == PUB
    for x in rep + new:
        jobs.cancel(x["id"])


def test_interrupted_job_resumes_without_claude(tmp_path):
    j = _job(tmp_path)
    worker.Engine(log=lambda m: None).finish(j, None)
    new = _of(j, "make")
    assert len(new) == 1 and new[0]["args"]["resumed"] and not _of(j, "repair")
    jobs.cancel(new[0]["id"])


def test_watchdog_stops_stuck_job(tmp_path, monkeypatch):
    j = _job(tmp_path)
    old = (dt.datetime.now() - dt.timedelta(hours=3)).isoformat(timespec="seconds")
    j = jobs.update(j["id"], started=old)
    e, sent = worker.Engine(log=lambda m: None), []
    e.pid = 4242
    monkeypatch.setattr(worker, "_alive", lambda pid: True)
    monkeypatch.setattr(worker.os, "kill", lambda pid, sig: sent.append((pid, sig)))
    e.watchdog(j)
    assert sent == [(4242, signal.SIGINT)] and jobs.get(j["id"])["timed_out"]
    e._kill_at = 0.1
    e.watchdog(j)
    assert sent[-1] == (4242, signal.SIGKILL)
    jobs.update(j["id"], state="cancelled")


def test_network_failure_waits_for_retry_but_other_errors_do_not():
    assert yt.is_transient(ConnectionResetError()) and yt.is_transient(TimeoutError())
    assert not yt.is_transient(yt.YouTubeError("品管沒全過")) and not yt.is_transient(ValueError())
    base = {"state": "done", "publish": PUB}
    assert channels.waiting_upload({**base, "published": {"ok": False, "error": "ConnectionError", "retry": True}})
    assert not channels.waiting_upload({**base, "published": {"ok": False, "error": "上傳到一半斷線", "retry": False}})


def test_upload_is_recorded_even_if_followup_fails(tmp_path, monkeypatch):
    """影片已經在 YouTube 上、加字幕時斷線：要算上傳成功，不然隔晚會再傳一次。"""
    work = tmp_path / "工作檔"
    work.mkdir()
    (tmp_path / "final_9x16.mp4").write_bytes(b"x")
    (work / "publish.json").write_text("{}")
    (work / "qc.json").write_text("[]")

    class Req:
        n = 0

        def next_chunk(self):
            self.n += 1
            if self.n == 1:
                raise ConnectionResetError()   # 第一次斷線要自己續傳
            return None, {"id": "VID"}

    class Client:
        def videos(self):
            return self

        def insert(self, **k):
            return Req()
    monkeypatch.setattr(yt, "_client", lambda c: Client())
    monkeypatch.setattr(yt, "bound", lambda c: {"channel_id": "C"})
    monkeypatch.setattr(yt, "whoami", lambda c: {"id": "C", "title": "t"})
    monkeypatch.setattr(yt, "_body", lambda pub, at, channel=None: {"snippet": {"title": "t"}, "status": {"containsSyntheticMedia": True}})
    monkeypatch.setattr(yt.quota, "remaining", lambda c: 10000)
    monkeypatch.setattr(yt.quota, "reserved_for_others", lambda c: 0)
    monkeypatch.setattr(yt.quota, "spend", lambda *a, **k: None)
    monkeypatch.setattr(yt.time, "sleep", lambda s: None)
    monkeypatch.setattr(yt, "_finish_upload", lambda *a: (_ for _ in ()).throw(ConnectionResetError()))
    rec = yt.upload(str(tmp_path), None, "impact", log=lambda m: None)
    assert rec["id"] == "VID" and "warning" in rec
    assert json.loads((work / "youtube.json").read_text())["id"] == "VID"


def test_bank_prefers_scene_not_shown_recently(monkeypatch):
    tpl = {"a": {"channel": "impact", "base": "a"}, "a:x": {"channel": "impact", "base": "a"}, "b": {"channel": "impact", "base": "b"}}
    monkeypatch.setattr(channels, "published", lambda: [{"channel": "impact", "scene": "a", "uploaded": "2026-12-21T00:00:00"}])
    assert channels.bank("impact", tpl) == ["b", "a:x"]


def test_same_search_is_shared_within_a_day(tmp_path, monkeypatch):
    from shorts_pilot.research import viral
    monkeypatch.setattr(viral, "DATA", str(tmp_path))
    (tmp_path / "research").mkdir()
    p = viral._path("hydraulic press vs")
    with open(p, "w") as f:
        json.dump({"query": "hydraulic press vs", "days": 30, "region": "US", "lang": "en", "videos": []}, f)
    assert viral.search("hydraulic press vs", days=30, region="US", lang="en", fresh=False) == p   # 沒連 API
    assert viral.cached("hydraulic press vs", 90, "US", "en") is None


def test_service_reloads_only_when_new_commit_idle_and_loadable(tmp_path, monkeypatch):
    from shorts_pilot.engine import reload
    monkeypatch.setenv("XPC_SERVICE_NAME", "com.shorts-pilot.test")
    monkeypatch.setattr(reload, "FLAG", str(tmp_path / "f-{}"))
    ver, dirty, exits = ["aaa"], [""], []
    monkeypatch.setattr(reload, "version", lambda: ver[0])
    monkeypatch.setattr(reload, "_git", lambda *a: dirty[0])
    r = reload.Reloader(log=lambda m: None, exit_=exits.append)

    def go(idle=True):
        r.next = 0
        r.check(lambda: idle)
        return list(exits)
    assert go() == []                      # 沒有新 commit
    ver[0] = "bbb"
    assert go(idle=False) == []            # 正在做片
    dirty[0] = " M src/x.py"
    assert go() == []                      # 有人改到一半
    dirty[0] = ""
    monkeypatch.setattr(reload, "CHECK", "raise SystemExit('壞掉')")
    assert go() == [] and r.bad == "bbb"   # 新版載入不了：留在舊版
    ver[0] = "ccc"
    monkeypatch.setattr(reload, "CHECK", "pass")
    assert go() == [0] and reload.just_reloaded() and not reload.just_reloaded()
