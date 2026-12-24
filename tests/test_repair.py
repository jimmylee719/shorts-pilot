"""品管沒過 → 自動修 → 重做回到排程（不連網、不叫真的 Claude）。"""
import json
import os

from shorts_pilot.engine import jobs
from shorts_pilot.pipeline import repair


def _failed_job(tmp_path, scene="how_x"):
    ep = tmp_path / "ep"
    (ep / "工作檔").mkdir(parents=True)
    (ep / "final_9x16.mp4").write_bytes(b"x")
    (ep / "工作檔" / "qc.json").write_text(json.dumps([{"check": "響度 -14 ±1.5 LUFS", "ok": False, "detail": "-16.0 LUFS"},
                                                   {"check": "解析度", "ok": True, "detail": ""}]), encoding="utf-8")
    j = jobs.add("make", {"topic": "T", "scene": scene, "motion": "scene", "day": "2026-12-21"}, source="nightly:howitworks",
                 publish={"channel": "howitworks", "slot": "auto"})
    return jobs.update(j["id"], state="done", result={"path": str(ep / "final_9x16.mp4"), "ok": 18, "all": 19})


def test_repair_requeues_with_same_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))
    j = _failed_job(tmp_path)
    seen = {}

    def fake(prompt, log=None):
        seen["p"] = prompt
        return {"fixed": True, "summary": "響度不到：改兩段式", "files": ["src/x.py"], "commit": "abc1234"}

    row = repair.run(j["id"], log=lambda m: None, ask=fake)
    assert "響度 -14" in seen["p"] and "不能改鬆" in seen["p"]
    assert row["fixed"] and row["remake"]
    nj = jobs.get(row["remake"])
    assert nj["kind"] == "make" and nj["publish"] == {"channel": "howitworks", "slot": "auto"}
    assert nj["args"]["attempt"] == 1 and nj["args"]["repair_of"] == j["id"] and "day" not in nj["args"]
    assert jobs.argv({"kind": "repair", "args": {"job": j["id"]}}) == ["repair", j["id"]]


def test_repair_stops_after_max(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))
    j = _failed_job(tmp_path, scene="how_y")
    for _ in range(repair.MAX_REPAIRS):
        repair.record({"scene": "how_y", "fixed": True, "summary": "x"})
    row = repair.run(j["id"], log=lambda m: None, ask=lambda p, log=None: 1 / 0)
    assert not row["fixed"] and "明晚" in row["summary"]
    assert not [x for x in jobs.work() if x["kind"] == "make" and (x.get("args") or {}).get("repair_of")]


def test_not_fixed_does_not_requeue(tmp_path, monkeypatch):
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))
    j = _failed_job(tmp_path, scene="how_z")
    row = repair.run(j["id"], log=lambda m: None, ask=lambda p, log=None: {"fixed": False, "needs_user": True, "summary": "要新素材"})
    assert "retry" not in row
    assert not row["fixed"] and "remake" not in row
    with open(repair.LOG, encoding="utf-8") as f:
        assert json.loads(f.readlines()[-1])["summary"] == "要新素材"


def test_engine_queues_repair_when_qc_fails(tmp_path, monkeypatch):
    """排程片做好但品管沒過：引擎不上傳，排一件「自動修」。"""
    from shorts_pilot.engine import worker
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))
    j = _failed_job(tmp_path, scene="how_q")
    log = tmp_path / "j.log"
    log.write_text("", encoding="utf-8")
    j = jobs.update(j["id"], state="running", log=str(log))
    eng = worker.Engine(log=lambda m: None)
    monkeypatch.setattr(worker, "parse_done", lambda text: {"path": j["result"]["path"], "ok": 18, "all": 19})
    eng.finish(j, 0)
    rep = [x for x in jobs.work() if x["kind"] == "repair"]
    assert len(rep) == 1 and rep[0]["args"]["job"] == j["id"]
    assert "自動修" in jobs.get(j["id"])["published"]["error"]


def test_failed_repair_tries_again_with_what_was_learned(tmp_path, monkeypatch):
    """使用者 2026-12-24：沒過不能就結束；換做法接著修，也看得到前幾天試過什麼。"""
    monkeypatch.setattr(repair, "LOG", str(tmp_path / "repairs.jsonl"))
    old = (repair.dt.datetime.now() - repair.dt.timedelta(days=1)).isoformat(timespec="seconds")
    with open(repair.LOG, "w", encoding="utf-8") as f:
        f.write(json.dumps({"scene": "how_x", "at": old, "summary": "昨天換過旁白沒用"}, ensure_ascii=False) + "\n")
    j = _failed_job(tmp_path)
    seen = []

    def ask(p, log=None):
        seen.append(p)
        return {"fixed": False, "summary": "改了時段還是不行"}
    for _ in range(repair.MAX_REPAIRS):
        row = repair.run(j["id"], log=lambda m: None, ask=ask)
    assert "昨天換過旁白沒用" in seen[0] and "改了時段還是不行" in seen[1]
    assert "retry" not in row                                       # 今天的次數用完；昨天的不算在內
    assert len([x for x in jobs.work() if x["kind"] == "repair"]) == repair.MAX_REPAIRS - 1
