"""看片檢查：評分存檔、評分整理成規則、單段重做／改推鏡。"""
import json

import pytest

from shorts_pilot.engine import jobs
from shorts_pilot.panel import check
from shorts_pilot.pipeline import lessons, run


@pytest.fixture
def ep(tmp_path, monkeypatch):
    e = tmp_path / "2026-12-17" / "Why-cats-purr"
    (e / "工作檔").mkdir(parents=True)
    (e / "素材" / "clips").mkdir(parents=True)
    (e / "素材" / "clips" / "b00.mp4").write_bytes(b"x")
    (e / "final_9x16.mp4").write_bytes(b"x")
    (e / "工作檔" / "script.json").write_text(json.dumps({"topic": "purr", "beats": [{"narration": "a"}, {"narration": "b"}]}),
                                            encoding="utf-8")
    (e / "工作檔" / "run.log").write_text("09:00:00 開始：Why cats purr（目標 30 秒，語言 en）→ x\n", encoding="utf-8")
    monkeypatch.setattr(check, "_ep", lambda eid: str(e))
    monkeypatch.setattr(lessons, "PATH", str(tmp_path / "lessons.json"))
    monkeypatch.setattr(lessons, "DATA", str(tmp_path))
    monkeypatch.setattr(lessons, "distill_bg", lambda log=None: False)
    return e


def test_feedback_saved_and_validated(ep):
    r = check.action({"id": "x", "action": "feedback", "stars": 4, "tags": ["主角太小", "亂寫"], "comment": "貓太小",
                      "beats": {"b01": "太暗", "zz": "x"}})
    fb = json.loads((ep / "工作檔" / "feedback.json").read_text(encoding="utf-8"))
    assert r["ok"] and fb["stars"] == 4 and fb["tags"] == ["主角太小"] and fb["beats"] == {"b01": "太暗"}
    assert "error" in check.action({"id": "x", "action": "feedback", "stars": 9})


def test_redo_writes_override_and_queues_same_folder(ep):
    r = check.action({"id": "x", "action": "redo", "beat": "b01"})
    assert r["ok"], r
    ov = run.overrides(str(ep / "工作檔"))
    assert ov["redo"] == ["b01"] and ov["seed"]["b01"] == 102
    j = jobs.queued()[0]
    assert j["args"]["topic"] == "Why cats purr" and j["args"]["day"] == "2026-12-17"
    assert jobs.argv(j)[:2] == ["make", "--motion"] and "--day" in jobs.argv(j)
    assert "重做第 2 段" in jobs.label(j)
    assert "error" in check.action({"id": "x", "action": "still", "beat": "b00"})  # 已經在佇列裡


def test_still_and_unstill(ep):
    assert check.action({"id": "x", "action": "still", "beat": "b00"})["ok"]
    assert run.overrides(str(ep / "工作檔"))["still"] == ["b00"]
    assert check.view("x")["beats"][0]["still"] is True


def test_lessons_block_and_dismiss(ep):
    fake = lambda *a, **k: {"rules": [
        {"rule": "Keep the cat filling half the frame height in Blender shots.", "zh": "貓要占畫面一半高", "applies": "blender", "evidence": "評語：貓太小"},
        {"rule": "Open with the surprising answer in the first sentence.", "zh": "第一句就講答案", "applies": "script", "evidence": "4 星"}]}
    lessons.save_feedback(str(ep), 2, ["主角太小"], "貓太小")
    monkey = lessons.all_feedback
    lessons.all_feedback = lambda limit=40, home=None: [{"title": "t", "stars": 2}]
    try:
        d = lessons.distill(ask=fake, log=lambda m: None)
    finally:
        lessons.all_feedback = monkey
    assert len(d["rules"]) == 2
    assert "Blender" in lessons.block(["blender"]) and lessons.block(["visual"]) == ""
    assert lessons.dismiss(d["rules"][0]["id"])
    assert lessons.block(["blender"]) == "" and len(lessons.load()["dismissed"]) == 1
