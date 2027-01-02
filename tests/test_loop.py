"""每週分析接回內容、AI 工作室的訓練接進來、清理只碰能重做的檔案（2027-01-02）。"""
import json
import os
import time

from shorts_pilot.analytics import copylab
from shorts_pilot.panel import storage
from shorts_pilot.pipeline import studio_rules
from shorts_pilot.research import audience, trends


def test_long_channels_get_trends_too(monkeypatch):
    monkeypatch.setattr(trends, "_cfg", lambda: {"trends_weekday": 0, "trends_at": "16:30", "trends_every_days": 1})
    assert {"impact", "howitworks", "aibuilds", "english"} == set(trends.codes())


def test_keywords_need_two_channels_and_never_add_foreign_words(monkeypatch):
    v = lambda ch, t, tags=(): {"channel": ch, "url": ch, "title": t, "tags": list(tags)}
    an = {"top": [v("a", "Learn English Through Story", ["english listening"]), v("b", "Learn English with a mystery", ["english listening"]),
                  v("c", "Some Brand Show", ["brand show"])], "rising": []}
    monkeypatch.setattr(trends, "latest", lambda code: {"analysis": an})
    k = trends.keywords("english")
    assert "learn english" in k and "english listening" in k and "brand show" not in k
    monkeypatch.setattr(copylab, "_load", lambda: {})
    tags = copylab.tags_for("english", ["english story", "learn a word"], "One small word")
    assert "learn english" in tags and "english listening" not in tags      # listening 沒出現在這支片，不蹭


def test_level_in_title_is_not_a_digit():
    assert not copylab.features("One Small Word | English Story (B1)")["digit"]
    assert not copylab.features("One Small Word | B1+ Story")["digit"] and copylab.features("5 Clues (B1)")["digit"]


def test_story_channel_asks_for_story_topics():
    p = audience.prompt("english", [])
    assert "mystery" in p and "Blender" not in p and "金錶" in p
    assert "comparison films" in audience.prompt("aibuilds", [])


def test_studio_lessons_flow_in(monkeypatch, tmp_path):
    (tmp_path / "references").mkdir()
    f = tmp_path / "references" / "shorts-prompt-rules.md"
    f.write_text("RULES", encoding="utf-8")
    rows = [{"kind": "image", "result": "approved", "lesson": "good", "date": "2027-01-01"}, {"kind": "image", "result": "failed", "lesson": "bad"},
            {"kind": "music", "result": "approved", "lesson": "song"}]
    (tmp_path / "training-log.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    monkeypatch.setattr(studio_rules, "path", lambda: str(f))
    b = studio_rules.block()
    assert "RULES" in b and "good" in b and "bad" not in b and "song" not in b


def test_clean_only_what_can_be_made_again(monkeypatch, tmp_path):
    from shorts_pilot.pipeline import longform
    monkeypatch.setattr(longform, "_load", lambda p, default=None: {})
    def put(p):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x")
        for x in (p, p.parent):
            os.utime(x, (1, 1))
    ep, d = tmp_path / "2026-01-01" / "s", tmp_path / "長片製作" / "my-story"
    for p in (ep / "final_16x9.mp4", d / "build" / "a", d / "short" / "build" / "a", d / "voice" / "a.wav", d / "shots" / "a.png", d / "story.py", d / "frames_v2" / "1.png"):
        put(p)
    (ep / "工作檔").mkdir()
    (ep / "工作檔" / "longform.json").write_text('{"id": "my-story"}', encoding="utf-8")
    yt = ep / "工作檔" / "youtube.json"
    e = {"id": "2026-01-01/s"}
    yt.write_text("{}", encoding="utf-8")
    assert storage._long_targets(e, str(tmp_path), time.time()) == []                     # 還沒公開：不動
    yt.write_text('{"publishAt": "2026-01-02T12:00:00Z"}', encoding="utf-8")
    got = {os.path.relpath(p, d) for _, _, p, _ in storage._long_targets(e, str(tmp_path), time.time())}
    assert got == {"build", "short/build", "frames_v2"}
    monkeypatch.setattr(longform, "_load", lambda p, default=None: {"id": "my-story"})
    assert storage._long_targets(e, str(tmp_path), time.time()) == []                     # 正在做的那支：不動


def test_low_disk_cleans_daily_and_warns(monkeypatch):
    import datetime as dt
    monkeypatch.setattr(storage, "clean", lambda **k: {"moved": 0, "bytes": 0, "errors": []})
    st = {"clean": "2027-01-01"}
    now = dt.datetime(2027, 1, 2, 10)
    assert storage.auto(dict(st), now=now, free=200e9) is None
    assert "清空垃圾桶" in storage.auto(st, now=now, free=20e9) and st["clean"] == "2027-01-02"
