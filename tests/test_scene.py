"""Blender 程式場景片型：範本合併、旁白時段檢查、控制台送單、工作指令。"""
import json

import pytest

from shorts_pilot.engine import jobs
from shorts_pilot.pipeline import scene


@pytest.fixture
def studio_scenes(tmp_path, monkeypatch):
    d = tmp_path / "scenes"
    d.mkdir()
    (d / "scenes.json").write_text(json.dumps({
        "_說明": "x",
        "turntable_exploded": {"title": "黑膠", "kind": "exploded", "summary": "s", "script": "w.py", "fps": 30, "frames": 1607,
                               "params": {}, "est_min": 15},
        "cat_street_build": {"title": "貓街", "kind": "build", "summary": "s", "script": "c.py", "fps": 24, "frames": 1260,
                             "params": {}, "est_min": 40}}), encoding="utf-8")
    monkeypatch.setattr(scene, "TOOL", str(d / "render_scene.py"))
    return d


def test_templates_merge_and_windows(studio_scenes):
    t = scene.templates()
    assert {k for k, v in t.items() if v["kind"] != "footage"} == {"turntable_exploded", "cat_street_build"}
    assert t["cat_street_build"]["seconds"] == 54.5          # 52.5 秒渲染＋2 秒鉤子
    tt = t["turntable_exploded"]
    w = scene.windows(tt)
    assert len(w) == 7 and w[0] == round(7.29 - 0.3 - 0.15, 2) and w[-1] > 6
    # 預設旁白都過得了檢查
    assert scene.check_lines(tt, None) == [n["text"] for n in tt["narration"]]
    assert all(n.get("zh") for n in tt["narration"])   # 繁中字幕軌要有翻譯


def test_check_lines_rejects_bad_input(studio_scenes):
    tt = scene.get("turntable_exploded")
    ok = [n["text"] for n in tt["narration"]]
    with pytest.raises(ValueError, match="7 句"):
        scene.check_lines(tt, ok[:6])
    with pytest.raises(ValueError, match="空的"):
        scene.check_lines(tt, [""] + ok[1:])
    with pytest.raises(ValueError, match="太長"):
        scene.check_lines(tt, [ok[0], "word " * 40] + ok[2:])
    assert scene.check_lines(tt, ["  Every   record.  "] + ok[1:])[0] == "Every record."
    with pytest.raises(ValueError, match="沒有這個場景"):
        scene.get("nope")


def test_job_argv_for_scene():
    j = jobs.add("make", {"topic": "Every Record", "motion": "scene", "scene": "turntable_exploded", "lines": ["a", "b"]})
    a = jobs.argv(j)
    assert a[:7] == ["make", "--motion", "scene", "--scene", "turntable_exploded", "--lines-json", '["a", "b"]']
    assert a[-2:] == ["--", "Every Record"] and "（Blender 場景）" in jobs.label(j)


def test_panel_make_scene(studio_scenes, monkeypatch, tmp_path):
    from shorts_pilot.panel import server
    monkeypatch.setattr(server, "LOG", str(tmp_path / "panel.log"))
    r = server.make({"motion": "scene", "scene": "turntable_exploded", "topic": "ignored", "seconds": 99})
    assert r["ok"] and r["job"]["args"] == {"topic": scene.get("turntable_exploded")["topic"], "motion": "scene",
                                            "scene": "turntable_exploded"}   # 預設旁白不另外存
    lines = [n["text"] for n in scene.get("turntable_exploded")["narration"]]
    lines[1] = "Here is how it works."
    r = server.make({"motion": "scene", "scene": "turntable_exploded", "lines": lines})
    assert r["job"]["args"]["lines"][1] == "Here is how it works."
    assert "error" in server.make({"motion": "scene", "scene": "nope"})
    v = server.scenes_view()["scenes"]
    assert {x["id"] for x in v if x["kind"] != "footage"} == {"turntable_exploded", "cat_street_build"} and v[0]["narration"] is not None


def test_game_footage_template(studio_scenes, tmp_path, monkeypatch):
    """遊戲實機錄影當畫面：檔案在就列為片型，秒數由錄影長度決定；檔案不在就不列。"""
    import subprocess
    vid = tmp_path / "short.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=60:d=3", "-y", str(vid)], check=True)
    yml = tmp_path / "scenes.yaml"
    yml.write_text(f"game_v01:\n  menu: g\n  topic: t\n  narration: []\n  footage: {{path: '{vid}', title: 遊戲 v0.1}}\n"
                   f"game_missing:\n  menu: m\n  topic: t\n  narration: []\n  footage: {{path: '{tmp_path}/nope.mp4'}}\n",
                   encoding="utf-8")
    real_open = open

    def fake_open(path, *a, **k):
        if str(path).endswith(os.path.join("resources", "scenes.yaml")):
            path = yml
        return real_open(path, *a, **k)
    import builtins
    import os
    monkeypatch.setattr(builtins, "open", fake_open)
    t = scene.templates()
    assert "game_missing" not in t
    g = t["game_v01"]
    assert g["kind"] == "footage" and g["title"] == "遊戲 v0.1" and abs(g["render_seconds"] - 3) < 0.1
    path, info = scene._render("game_v01", lambda m: None, g)
    assert path == str(vid) and info["fingerprint"]


def test_render_resume_keeps_going_while_progress(tmp_path):
    """2026-12-22：Blender 隨機閃退時，有進度就一直接著渲；連續 3 次沒進度才放棄。"""
    from types import SimpleNamespace as NS
    from shorts_pilot.pipeline import scene
    calls = []

    def run(cmd, **k):
        calls.append(1)
        if len(calls) <= 10:
            (tmp_path / f"f{len(calls):04d}.png").write_bytes(b"x")
            return NS(returncode=1, stderr="Blender 結束代碼 -11", stdout="")
        return NS(returncode=0, stderr="", stdout="")
    assert scene._render_resume([], str(tmp_path), lambda m: None, run=run).returncode == 0 and len(calls) == 11
    calls.clear()

    def dead(cmd, **k):
        calls.append(1)
        return NS(returncode=1, stderr="Blender 結束代碼 -11", stdout="")
    assert scene._render_resume([], str(tmp_path), lambda m: None, run=dead).returncode == 1 and len(calls) == 3


def test_label_text_not_cut_by_yaml_comma():
    """字卡文字有逗號沒加引號，YAML 會把後半截當成另一個欄位（2026-12-26：Same cart, 3 wheels 只剩 Same cart）。"""
    import os

    import yaml
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "resources", "scenes.yaml"), encoding="utf-8") as f:
        doc = yaml.safe_load(f)
    for sid, t in doc.items():
        for lab in (t.get("labels") or []) if isinstance(t, dict) else []:
            assert set(lab) <= {"at", "until", "big", "note", "small"}, f"{sid}：{lab}（文字有逗號要加引號）"
