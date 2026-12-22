"""控制室的生產線：從工作紀錄判斷做到第幾步、找最新畫面。"""
from shorts_pilot.panel import progress


def _job(tmp_path, monkeypatch, lines, state="running"):
    home = tmp_path / "social"
    ep = home / "2026-12-17" / "Cats"
    (ep / "素材" / "img").mkdir(parents=True)
    monkeypatch.setattr(progress, "SOCIAL_HOME", str(home))
    monkeypatch.setattr(progress, "STAGING", str(tmp_path / "stage"))
    monkeypatch.setattr(progress, "OUTPUT", str(tmp_path / "out"))
    log = tmp_path / "job.log"
    log.write_text("\n".join([f"09:00:00 開始：Cats（目標 30 秒，語言 en）→ {ep}"] + [f"09:00:01 {x}" for x in lines]), encoding="utf-8")
    return {"log": str(log), "state": state}, ep


def test_steps_follow_log(tmp_path, monkeypatch):
    j, _ = _job(tmp_path, monkeypatch, ["腳本：5 段", "生圖 完成，300 秒", "配音 完成，30 秒",
                                        "Blender 動畫：5 段要渲染（1080x1920）", "b00：完成，141 秒", "b01：完成，120 秒"])
    s = progress.state(j)
    assert s["step"] == 3 and s["seg"] == [2, 5] and len(s["steps"]) == 7


def test_done_and_qc(tmp_path, monkeypatch):
    j, _ = _job(tmp_path, monkeypatch, ["畫面完成：5 段", "✅ 解析度 1080×1920"])
    assert progress.state(j)["step"] == 5
    assert progress.state(dict(j, state="done"))["step"] == 6


def test_human_sentence(tmp_path, monkeypatch):
    j, _ = _job(tmp_path, monkeypatch, ["ComfyUI 正在跑別的工作（1 個），先等它做完"])
    assert progress.state(j)["detail"] == "AI 工作室正在忙別的，排隊等它"


def test_preview_newest_image(tmp_path, monkeypatch):
    j, ep = _job(tmp_path, monkeypatch, [])
    assert progress.preview(j) is None
    (ep / "素材" / "img" / "b00.png").write_bytes(b"x" * 4096)
    assert progress.preview(j).endswith("b00.png")


def test_inspire_lang_filter_and_pool():
    from shorts_pilot.research import inspire
    assert inspire._lang_ok("Why Do Cats Wiggle?", "en")
    assert not inspire._lang_ok("বিড়াল কেন পায়ে গা ঘষে? Cat", "en")
    assert inspire._lang_ok("貓咪為什麼", "zh-Hant")
    d = {"ranks": [{"query": "a", "videos": [{"id": "x", "multiple": 2, "views": 5}, {"id": "y", "multiple": 9, "views": 1}]},
                   {"query": "b", "videos": [{"id": "x", "multiple": 2, "views": 5}]}]}
    assert [v["id"] for v in inspire._pool(d)] == ["y", "x"]


def test_inspire_ideas_drop_similar(monkeypatch):
    from shorts_pilot.engine import planner
    from shorts_pilot.research import inspire
    monkeypatch.setattr(planner, "_done_topics", lambda: ["Why cats knead soft blankets"])
    d = {"ranks": [{"query": "a", "videos": [{"id": "x", "multiple": 3, "views": 9, "title": "T", "url": "u", "thumb": "t"}]}]}
    fake = lambda *a, **k: {"ideas": [
        {"topic": "Why cats knead soft blankets!", "pillar": "behavior", "angle": "aaaa", "why": "很紅很紅", "inspired_by": [1]},
        {"topic": "Why cats stare at walls at night", "pillar": "behavior", "angle": "bbbb", "why": "很紅很紅", "inspired_by": [1, 7]}]}
    out = inspire.ideas(d, ask=fake, log=lambda m: None)
    assert [i["topic"] for i in out] == ["Why cats stare at walls at night"] and len(out[0]["refs"]) == 1


def test_inspire_follows_each_channel(monkeypatch, tmp_path):
    # 2026-12-22 使用者：靈感照各頻道主題找；開新頻道只要在 channels.yaml 寫 trends／category／about
    from shorts_pilot.engine import channels as chs
    from shorts_pilot.research import inspire
    cfg = {"channels": {"newch": {"name": "New", "per_day": 1, "trends": ["a", "b", "c", "d", "e"], "category": "20",
                                  "about": "robots"},
                        "off": {"name": "Off", "per_day": 0, "trends": ["x"]}}}
    monkeypatch.setattr(chs, "config", lambda: cfg)
    monkeypatch.setattr(chs, "active", lambda: ["newch"])
    monkeypatch.setattr(inspire, "PATH", str(tmp_path / "inspire.json"))
    assert inspire.channels() == ["newch"]
    st = inspire.settings("newch")
    assert st["queries"] == ["a", "b", "c", "d"] and st["category"] == "20" and st["about"] == "robots"
    inspire._put("newch", {"fetched_at": "2026-12-22T06:00:00", "ranks": []})
    assert inspire.load("newch")["ranks"] == [] and inspire.load() == inspire.load("newch")
    assert inspire.load("other") == {}
