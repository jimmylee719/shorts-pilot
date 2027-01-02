"""做片引擎、排程、生成閘門：不真的做片，用假的子程式代替 shorts-pilot make。"""
import datetime as dt
import fcntl
import os
import signal
import sys
import threading
import time

import pytest

from shorts_pilot import cli
from shorts_pilot.engine import jobs, schedule, worker
from shorts_pilot.pipeline import gate


def fake_make(monkeypatch, tmp_path, script):
    """把 make 換成一支小 Python 程式。"""
    f = tmp_path / "fake_make.py"
    f.write_text(script, encoding="utf-8")
    monkeypatch.setattr(worker, "PY", [sys.executable, str(f)])


def run_until_idle(eng, limit=10):
    t = time.time()
    while time.time() - t < limit:
        eng.step()
        if not eng.job_id and not jobs.queued():
            return
        time.sleep(0.05)
    raise AssertionError("引擎沒有做完")


def test_engine_runs_jobs_one_by_one(monkeypatch, tmp_path):
    video = tmp_path / "ep" / "final_9x16.mp4"
    video.parent.mkdir()
    video.write_bytes(b"0")
    fake_make(monkeypatch, tmp_path, f"import sys\nprint('成品：{video}（品管 16/16 通過）')\n")
    a = jobs.add("make", {"topic": "cats"}, notify=["telegram"])
    b = jobs.add("make", {"topic": "dogs", "motion": "kenburns"})
    eng = worker.Engine(log=lambda m: None)
    eng.step()
    assert jobs.get(a["id"])["state"] == "running" and jobs.get(b["id"])["state"] == "queued"
    run_until_idle(eng)
    for j in (a, b):
        got = jobs.get(j["id"])
        assert got["state"] == "done" and got["result"] == {"path": str(video), "ok": 16, "all": 16}


@pytest.fixture
def sigint():
    """測試用 & 放背景跑時 SIGINT 會被忽略、子程式也會繼承：先設成正常的，結束後還原。"""
    old = signal.signal(signal.SIGINT, signal.default_int_handler)
    yield
    signal.signal(signal.SIGINT, old)


def test_cancel_kills_job_that_ignores_ctrl_c(monkeypatch, tmp_path, sigint):
    """Ctrl-C 沒生效的工作：過了 KILL_AFTER 要強制結束，不能一直佔著引擎。"""
    ready = tmp_path / "ready"
    fake_make(monkeypatch, tmp_path, "import pathlib, signal, time\nsignal.signal(signal.SIGINT, signal.SIG_IGN)\n"
                                     f"pathlib.Path({str(ready)!r}).touch()\ntime.sleep(30)\n")
    monkeypatch.setattr(worker, "KILL_AFTER", 0.5)
    j = jobs.add("make", {"topic": "stubborn"})
    eng = worker.Engine(log=lambda m: None)
    eng.step()
    proc, t = eng.proc, time.time()
    while not ready.exists() and time.time() - t < 10:
        time.sleep(0.02)
    assert ready.exists()
    jobs.cancel(j["id"])
    run_until_idle(eng)
    assert jobs.get(j["id"])["state"] == "cancelled" and proc.returncode == -signal.SIGKILL


def test_cli_restores_ctrl_c_when_started_in_background(sigint):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    cli._restore_sigint()
    assert signal.getsignal(signal.SIGINT) is signal.default_int_handler


def test_engine_failure_and_cancel(monkeypatch, tmp_path, sigint):
    fake_make(monkeypatch, tmp_path, "import time, sys\nprint('開始', flush=True)\ntime.sleep(30)\n")
    j = jobs.add("make", {"topic": "slow"})
    eng = worker.Engine(log=lambda m: None)
    eng.step()
    jobs.cancel(j["id"])
    run_until_idle(eng)
    assert jobs.get(j["id"])["state"] == "cancelled"
    fake_make(monkeypatch, tmp_path, "import sys\nprint('出錯了')\nsys.exit(1)\n")
    k = jobs.add("make", {"topic": "broken"})
    run_until_idle(eng)
    assert jobs.get(k["id"])["state"] == "failed" and "結束代碼 1" in jobs.get(k["id"])["error"]


def test_queued_cancel_and_single_engine():
    j = jobs.add("make", {"topic": "never"})
    jobs.cancel(j["id"])
    assert jobs.get(j["id"])["state"] == "cancelled" and jobs.queued() == []
    first, second = worker.Engine(log=lambda m: None), worker.Engine(log=lambda m: None)
    assert first.claim() and not second.claim()  # 整台只能有一個引擎


def test_recover_marks_dead_jobs():
    j = jobs.add("make", {"topic": "crashed"})
    jobs.update(j["id"], state="running", pid=999999)
    worker.Engine(log=lambda m: None).recover()
    assert jobs.get(j["id"])["state"] == "failed"


def test_schedule_rule_fires_once_and_uses_topics():
    with pytest.raises(ValueError):
        schedule.set_rule({"id": "x", "days": ["mon"], "time": "25:00"})
    schedule.set_rule({"id": "nightly", "enabled": True, "days": schedule.DAYS, "time": "01:00", "count": 2,
                       "motion": "kenburns", "seconds": 40,
                       "publish": {"mode": "scheduled", "channel": "test", "at": "18:00"}})
    schedule.add_topic("Why cats knead")
    eng = worker.Engine(log=lambda m: None)
    early = dt.datetime(2026, 12, 17, 0, 59)
    eng.check_schedule(early)
    assert jobs.all_jobs() == []
    assert schedule.next_run(early) == dt.datetime(2026, 12, 17, 1, 0)
    at = dt.datetime(2026, 12, 17, 1, 5)
    eng.check_schedule(at)
    eng.check_schedule(at)  # 同一天不會重複
    made = [j for j in jobs.all_jobs() if j["kind"] == "make"]
    notes = [j for j in jobs.all_jobs() if j["kind"] == "notice"]
    assert len(made) == 1 and made[0]["args"] == {"topic": "Why cats knead", "seconds": 40, "motion": "kenburns"}
    assert made[0]["publish"] == {"channel": "test", "at": "18:00"} and made[0]["source"] == "schedule:nightly"
    assert len(notes) == 1 and "主題清單是空的" in notes[0]["text"]  # 第二支沒有主題
    late = dt.datetime(2026, 12, 18, 5, 0)  # 超過 3 小時就不補做
    eng.check_schedule(late)
    assert len([j for j in jobs.all_jobs() if j["kind"] == "make"]) == 1


def test_disabled_rule_and_publish_time():
    schedule.set_rule({"id": "nightly", "enabled": False, "days": schedule.DAYS, "time": "01:00"})
    assert schedule.due(dt.datetime(2026, 12, 17, 1, 5)) == [] and schedule.next_run() is None
    tz = dt.timezone(dt.timedelta(hours=8))
    assert schedule.publish_time("18:00", dt.datetime(2026, 12, 17, 2, 0, tzinfo=tz)) == "2026-12-17T10:00:00Z"
    assert schedule.publish_time("18:00", dt.datetime(2026, 12, 17, 17, 50, tzinfo=tz)) == "2026-12-18T10:00:00Z"


def test_publish_only_when_qc_passes(monkeypatch, tmp_path):
    j = jobs.add("make", {"topic": "cats"}, publish={"channel": "test", "at": None})
    log = tmp_path / "j.log"
    log.write_text("", encoding="utf-8")
    jobs.update(j["id"], log=str(log), result={"path": str(tmp_path / "x.mp4"), "ok": 15, "all": 16})
    worker.Engine(log=lambda m: None).publish(jobs.get(j["id"]))
    assert jobs.get(j["id"])["published"]["ok"] is False


def test_gate_waits_only_for_the_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "console_busy", lambda *a: True)   # 控制台有工作排隊也不讓：大家排同一把鎖
    lock = tmp_path / "studio.lock"
    msgs, entered = [], []
    holder = open(lock, "w")
    fcntl.flock(holder, fcntl.LOCK_EX)

    def go():
        with gate.hold(msgs.append, poll=0.05, lock_path=str(lock)):
            entered.append(time.time())

    t = threading.Thread(target=go)
    t.start()
    time.sleep(0.3)
    assert not entered and "另一個工作正在算圖" in msgs[0] and os.path.getmtime(f"{lock}.next") > time.time() - 5
    fcntl.flock(holder, fcntl.LOCK_UN)
    t.join(3)
    assert entered and "輪到我們了" in msgs[-1]
    assert os.path.getmtime(f"{lock}.next") == 0 and "STUDIO_LOCK_HELD" not in os.environ


def test_one_scheduled_task_at_a_time(tmp_path, monkeypatch):
    from shorts_pilot.engine import turn
    monkeypatch.setattr(turn, "PATH", str(tmp_path / "turn.json"))
    monkeypatch.setattr(turn, "booted", lambda: dt.datetime.min)
    monkeypatch.setattr(turn, "deadline", lambda now=None: (dt.datetime.now() + dt.timedelta(hours=2), "c"))   # 不看現在幾點（整點前 20 分鐘本來就不開工）
    assert turn.take("a") is None and turn.take("b")["task"] == "a" and turn.take("a")["task"] == "a"   # 同一個排程的另一次也要等
    assert turn.take("a", extend=True) is None
    turn.give_back("b")
    assert turn.wait("b", minutes=.005)["task"] == "a"
    turn.give_back("a")
    assert turn.take("b") is None
    monkeypatch.setattr(turn, "booted", lambda: dt.datetime.now() + dt.timedelta(minutes=1))   # 重開機過：舊號碼牌作廢
    assert turn.take("a") is None


def test_console_busy_reads_history(tmp_path, monkeypatch):
    h = tmp_path / "history.json"
    h.write_text('[{"status": "完成"}, {"status": "排隊中"}]', encoding="utf-8")
    monkeypatch.setattr(gate.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    assert gate.console_busy(str(h))
    h.write_text('[{"status": "完成"}]', encoding="utf-8")
    assert not gate.console_busy(str(h))
    monkeypatch.setattr(gate.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 1})())
    h.write_text('[{"status": "執行中"}]', encoding="utf-8")
    assert not gate.console_busy(str(h))  # 控制台沒在跑，舊紀錄不算


def test_console_job_waiting_for_lock_is_not_busy(tmp_path, monkeypatch):
    """控制台工作卡在 heavy.py 排隊（等同一把鎖）時不算忙（控制台首頁顯示用）。"""
    import json
    monkeypatch.setattr(gate.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})())
    log, h = tmp_path / "job.log", tmp_path / "history.json"
    h.write_text(json.dumps([{"status": "排隊中", "log": str(log)}]), encoding="utf-8")
    log.write_text("[指揮台 00:25] 開始：python -I gen-voice-vox.py\n[排隊] 每晚做片在排隊，讓它先\n", encoding="utf-8")
    assert not gate.console_busy(str(h))
    log.write_text("[排隊] 每晚做片在排隊，讓它先\n[指揮台 00:30] 生成中 50%\n", encoding="utf-8")
    assert gate.console_busy(str(h))  # 真的在跑
    log.unlink()
    assert gate.console_busy(str(h))  # 還沒開始（沒有紀錄）照舊算忙


def test_topic_cannot_inject_options():
    from shorts_pilot import cli
    argv = jobs.argv({"kind": "make", "args": {"topic": "--day 2020-01-01", "motion": "kenburns", "seconds": 30}})
    seen = {}
    import shorts_pilot.pipeline.run as run
    orig = run.make
    run.make = lambda topic, **kw: seen.update(topic=topic, **kw) or 0
    try:
        cli.main(argv)
    finally:
        run.make = orig
    assert seen["topic"] == "--day 2020-01-01" and seen["day"] is None and seen["motion"] == "kenburns"
    with pytest.raises(ValueError):
        jobs._path("../../etc/passwd")
    assert jobs.get("../x") is None


def test_auto_revoice_once_on_asr_only(tmp_path):
    import json
    ep = tmp_path / "2026-12-20" / "Key"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "素材" / "voice" / "vo").mkdir(parents=True)
    (ep / "素材" / "voice" / "vo" / "b01.wav").write_bytes(b"x")
    (ep / "工作檔" / "qc.json").write_text(json.dumps([
        {"check": "響度", "ok": True, "detail": ""},
        {"check": "配音逐段聽寫比對（抓唸錯字）", "ok": False, "detail": "第 2 段 腳本「push」→ 聽到「pushed」"}]), encoding="utf-8")
    j = jobs.add("make", {"topic": "k", "scene": "how_pin_lock_v2", "motion": "scene"}, publish={"channel": "howitworks", "slot": "auto"})
    jobs.update(j["id"], result={"path": str(ep / "final_9x16.mp4"), "ok": 18, "all": 19})
    eng = worker.Engine(log=lambda m: None)
    assert eng.auto_revoice(jobs.get(j["id"]))
    assert not (ep / "素材" / "voice" / "vo" / "b01.wav").exists()
    assert (ep / "工作檔" / "build" / "b01_asr.wav").exists()
    nj = jobs.queued()[-1]
    assert nj["args"]["day"] == "2026-12-20" and nj["args"]["revoiced"] and nj["publish"]["channel"] == "howitworks"
    assert not eng.auto_revoice(nj | {"result": {"path": str(ep / "final_9x16.mp4"), "ok": 18, "all": 19}})  # 只重做一次


def test_fix_hint_for_every_known_check():
    from shorts_pilot.pipeline import qc
    for name in ("響度 -14 ±1.5 LUFS", "配音逐段聽寫比對（抓唸錯字）", "畫面不卡（沒有停住 ≥1.2 秒、停住總長 ≤10%）",
                 "沒有黑畫面（≥0.2 秒）", "場景片 60 格原生輸出", "跟最近作品不雷同（頻道整體處罰風險）"):
        assert qc.fix_hint(name), name


def test_google_loaded_before_engine_threads(monkeypatch):
    """2026-12-25：補封面和讀留言兩條執行緒同時第一次載入 Google 套件，_DeadlockError。要先載好才開執行緒。"""
    from shorts_pilot.engine import worker
    from shorts_pilot.publish import youtube
    order = []
    monkeypatch.setattr(youtube, "preload", lambda: order.append("preload"))
    monkeypatch.setattr(worker.Engine, "claim", lambda self: True)
    monkeypatch.setattr(worker.threading, "Thread",
                        lambda **k: type("T", (), {"start": lambda self: order.append("thread")})())
    assert worker.Engine(log=lambda m: None).start_thread()
    assert order == ["preload", "thread"]
