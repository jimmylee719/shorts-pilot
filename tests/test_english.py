import os

from shorts_pilot.pipeline.assemble import split_subs_en, SUB_MAX_EN
from shorts_pilot.pipeline.qc import _diffs, _norm_en


def test_split_subs_en_short_lines():
    out = split_subs_en("Your cat isn't being rude when it knocks your mug off the table. "
                        "It's actually running a tiny science experiment—on you!")
    assert all(len(x) <= SUB_MAX_EN + 4 for x in out)
    assert " ".join(out).startswith("Your cat isn't being rude")
    assert not any(len(x.split()) == 1 for x in out)


def test_norm_en_numbers_and_contractions():
    assert _diffs(_norm_en("It's three times faster."), _norm_en("Its 3 times faster")) == []
    assert _diffs(_norm_en("kittens knead their mom"), _norm_en("kittens need there mom")) == []
    assert _diffs(_norm_en("helps the milk flow"), _norm_en("P-huh. helps the milk flow")) != []


def test_norm_en_plural_not_a_misread():
    """whisper 聽掉尾音 s 不算唸錯；真的換字還是抓得到。"""
    assert _diffs(_norm_en("Now the walls crumble."), _norm_en("Now the wall crumble")) == []
    assert _diffs(_norm_en("press the glass"), _norm_en("push the glass")) == [(["press"], ["push"])]


def test_loudnorm_two_pass_hits_target(tmp_path):
    """兩段式響度：安靜的混音也要拉到 -14 ±1.5 LUFS（單段在 20 秒短片上會不到）。"""
    import re
    import subprocess
    from shorts_pilot.pipeline.scene import _loudnorm_af
    wav, out = tmp_path / "mix.wav", tmp_path / "out.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:d=20,volume=0.05", str(wav)], check=True)
    af = _loudnorm_af(str(wav))
    assert "linear=true" in af
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(wav), "-af", af, "-ar", "48000", str(out)], check=True)
    r = subprocess.run(["ffmpeg", "-nostats", "-i", str(out), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
    assert abs(float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)[-1]) + 14) <= 1.5


def test_english_voice_is_fixed_narrator(tmp_path, monkeypatch):
    """英文旁白一律用頻道固定的男聲（使用者 2026-12-26 選的），一支片一份工作檔；ComfyUI 開著要先放掉模型。"""
    from shorts_pilot.pipeline import run, studio
    assert os.path.getsize(studio.NARRATOR) > 100_000
    calls, ff = [], []
    monkeypatch.setattr(studio, "_comfy_up", lambda: True)
    monkeypatch.setattr(studio, "wait_comfy_idle", lambda log, max_wait=0: calls.append("wait"))
    monkeypatch.setattr(studio, "_free_comfy", lambda log: calls.append("free"))
    monkeypatch.setattr(studio, "_run", lambda py, script, jobs, *a, **k: calls.append((script, jobs)))
    monkeypatch.setattr(studio.subprocess, "run", lambda cmd, **k: (ff.append(cmd), open(cmd[-1], "w").close()))
    monkeypatch.setattr(studio, "pitch_off", lambda paths: {p: 0.3 for p in paths})
    os.makedirs(tmp_path / "voice/vo")
    L = run.LANGS["en"]
    studio.voice([("b00", "One."), ("b01", "Two.")], str(tmp_path), str(tmp_path), print,
                 speaker=L["speaker"], instruct=L["instruct"], language=L["tts_lang"])
    assert calls[:2] == ["wait", "free"] and len(calls) == 3 and len(ff) == 2
    script, jobs = calls[2]
    assert script == "gen-voice-vox.py" and {j["ref"] for j in jobs["jobs"]} == {studio.NARRATOR}
    assert (tmp_path / "voice/vo/b01.wav").exists()


def test_uneven_line_is_rerecorded_with_closest_pitch(tmp_path, monkeypatch):
    """使用者 2026-12-29：「整體配音有高有低」。偏掉的句子多錄幾版挑最接近的；量不成時照原樣出片，不能停。"""
    from shorts_pilot.pipeline import studio
    vo = tmp_path / "voice/vo"
    os.makedirs(vo)
    rec = []

    def record(lines, *a):
        rec.append([n for n, _ in lines])
        for n, _ in lines:
            (vo / f"{n}.wav").write_text(n)
    pitch = {"b00": 0.5, "b01": -6.8, "b02": None, "b01_s0": 3, "b01_s1": None, "b01_s2": -0.4, "b01_s3": 1,
             "b02_s0": None, "b02_s1": None, "b02_s2": None, "b02_s3": None}
    monkeypatch.setattr(studio, "_record_en", record)
    monkeypatch.setattr(studio, "pitch_off", lambda ps: {p: pitch[os.path.basename(p)[:-4]] for p in ps})
    lines = [("b00", "a"), ("b01", "b"), ("b02", "c")]
    studio.voice(lines, str(tmp_path), str(tmp_path), print, language="English")
    assert len(rec) == 2 and len(rec[1]) == 2 * studio.STEADY_TAKES
    assert (vo / "b01.wav").read_text() == "b01_s2" and (vo / "b02.wav").read_text() == "b02"
    assert sorted(os.listdir(vo)) == ["b00.wav", "b01.wav", "b02.wav"]
    rec.clear()
    monkeypatch.setattr(studio, "pitch_off", lambda ps: {})
    studio.voice(lines, str(tmp_path), str(tmp_path), print, language="English")
    assert len(rec) == 1


def test_pitch_check_never_blocks_a_video(tmp_path, monkeypatch):
    from shorts_pilot.pipeline import studio

    def record(lines, *a):
        if len(lines) > 1:
            raise RuntimeError("排隊等太久")
    monkeypatch.setattr(studio, "_record_en", record)
    with monkeypatch.context() as m:
        m.setattr(studio, "pitch_off", lambda ps: {p: -6.0 for p in ps})
        studio.voice([("b00", "a")], str(tmp_path), str(tmp_path), print, language="English")   # 不丟例外就是過
    monkeypatch.setattr(studio, "STUDIO", "/nonexistent")
    assert studio.pitch_off(["/x/b00.wav"]) == {}
