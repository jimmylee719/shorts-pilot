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
