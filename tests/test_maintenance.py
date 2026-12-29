"""2026-12-18 整理：預設頻道、做片時暫停 Argus、素材空間清理。"""
import json
import os
import time

import pytest

from shorts_pilot import settings
from shorts_pilot.engine import schedule
from shorts_pilot.panel import storage
from shorts_pilot.pipeline import argus

YAML = ("youtube:\n  channels:\n    test:\n      channel_id: X1\n    main:\n      channel_id: X2\n\n"
        "# 公開\npublish:\n  allow_public: false\n")


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    p = tmp_path / "settings.yaml"
    p.write_text(YAML, encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", str(p))
    return p


def test_default_channel(cfg):
    assert settings.default_channel() == "test"  # 沒設就用第一個綁定的
    settings.set_default_channel("main")
    assert settings.default_channel() == "main"
    assert cfg.read_text(encoding="utf-8").startswith("youtube:\n  default: main\n  channels:")
    assert "# 公開\npublish:\n  allow_public: false\n" in cfg.read_text(encoding="utf-8")
    settings.set_default_channel("test")
    assert cfg.read_text(encoding="utf-8").count("default:") == 1 and settings.default_channel() == "test"
    with pytest.raises(ValueError):
        settings.set_default_channel("nope")


def test_default_channel_unbound_falls_back(cfg):
    cfg.write_text("youtube:\n  default: gone\n  channels:\n    main: {channel_id: X}\n", encoding="utf-8")
    assert settings.default_channel() == "main"
    cfg.write_text("", encoding="utf-8")
    assert settings.default_channel() == "test"


def test_schedule_rule_uses_default_channel(cfg):
    settings.set_default_channel("main")
    rule, _, err = schedule.rule_from_intent({"time": "02:00", "publish": "private"})
    assert not err and rule["publish"]["channel"] == "main"


def test_set_pause_openclaw(cfg):
    assert argus.enabled() is False
    settings.set_pause_openclaw(True)
    assert argus.enabled() is True and cfg.read_text(encoding="utf-8").startswith(YAML.rstrip("\n"))
    settings.set_pause_openclaw(False)
    assert argus.enabled() is False and cfg.read_text(encoding="utf-8").count("pause_openclaw") == 1


class FakeOC:
    def __init__(self, running=True):
        self.state, self.calls = running, []

    def __call__(self, *args, timeout=60):
        self.calls.append(args)
        if args[0] == "stop":
            self.state = False
        if args[0] == "start":
            self.state = True
        return type("R", (), {"returncode": 0, "stdout": ""})()


@pytest.fixture
def oc(monkeypatch):
    f = FakeOC()
    monkeypatch.setattr(argus, "_oc", f)
    monkeypatch.setattr(argus, "running", lambda: f.state)
    monkeypatch.setattr(argus, "available", lambda: True)
    monkeypatch.setattr(argus, "enabled", lambda: True)
    return f


def test_argus_pause_resume(oc):
    log = []
    assert argus.pause(log.append) is True and os.path.exists(argus.FLAG)
    assert oc.calls[0] == ("stop", "--disable", "--force")
    assert argus.pause(log.append) is False  # 已經停了，不重複停
    assert argus.resume(log.append) is True and not os.path.exists(argus.FLAG) and oc.state


def test_argus_skips_when_off_or_not_running(oc, monkeypatch):
    oc.state = False
    assert argus.pause(print) is False and oc.calls == []  # 原本就沒開的不動
    oc.state = True
    monkeypatch.setattr(argus, "enabled", lambda: False)
    assert argus.pause(print) is False and oc.calls == []


def test_argus_guard_restarts_after_crash(oc):
    argus.pause(print)
    assert argus.guard(print) is False  # 停它的行程（這個測試）還在
    with open(argus.FLAG, "w") as f:
        f.write('{"pid": 999999999}')
    assert argus.guard(print) is True and oc.state and not os.path.exists(argus.FLAG)


def _episode(home, day, slug, age_days, build_mb=1):
    ep = home / day / slug
    (ep / "工作檔" / "build").mkdir(parents=True)
    (ep / "工作檔" / "build" / "seg00.mp4").write_bytes(b"x" * build_mb * 1000)
    (ep / "工作檔" / "script.json").write_text("{}", encoding="utf-8")
    (ep / "素材" / "_舊版" / "20261215").mkdir(parents=True)
    (ep / "素材" / "_舊版" / "20261215" / "b00.mp4").write_bytes(b"y" * 500)
    (ep / "素材" / "img").mkdir()
    (ep / "素材" / "img" / "b00.png").write_bytes(b"z")
    v = ep / "final_9x16.mp4"
    v.write_bytes(b"v")
    t = time.time() - age_days * 86400
    os.utime(v, (t, t))
    return ep


def test_storage_clean_moves_only_old_intermediates(tmp_path):
    home, trash = tmp_path / "社群經營", tmp_path / "Trash"
    old = _episode(home, "2026-12-01", "old-one", 10)
    new = _episode(home, "2026-12-17", "new-one", 1)
    (home / "2026-12-02" / "no-final" / "工作檔" / "build").mkdir(parents=True)  # 沒成品的不算
    u = storage.usage(str(home), days=7)
    assert u["episodes"] == 1 and u["cleanable"] == 1500 and u["by_kind"] == {"build": 1000, "old": 500, "long": 0}
    with pytest.raises(RuntimeError):
        storage.clean(str(home), 7, busy=True)
    r = storage.clean(str(home), 7, trash=str(trash))
    assert r == {"moved": 2, "bytes": 1500, "errors": []}
    assert not (old / "工作檔" / "build").exists() and not (old / "素材" / "_舊版").exists()
    assert (old / "final_9x16.mp4").exists() and (old / "工作檔" / "script.json").exists() and (old / "素材" / "img" / "b00.png").exists()
    assert (new / "工作檔" / "build").exists()
    assert len(os.listdir(trash)) == 2


def _long(home, sid, public_days):
    ep, d = home / "2026-12-20" / sid, home / "長片製作" / sid
    (ep / "工作檔").mkdir(parents=True)
    (d / "frames").mkdir(parents=True)
    (d / "craft").mkdir()
    (ep / "final_16x9.mp4").write_bytes(b"f" * 50)
    at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - public_days * 86400))
    (ep / "工作檔" / "longform.json").write_text(json.dumps({"id": sid}), encoding="utf-8")
    (ep / "工作檔" / "youtube.json").write_text(json.dumps({"id": "x", "publishAt": at}), encoding="utf-8")
    for n, b in (("frames/0001.png", 100), ("craft/a.py", 9), ("v.mp4", 30), ("c0.mp4", 20), ("a_final.mp4", 50), ("b_final.mp4", 51), ("mix.wav", 7)):
        (d / n).write_bytes(b"x" * b)
    return ep, d


def test_storage_cleans_long_film_frames_only_after_public(tmp_path, monkeypatch):
    from shorts_pilot.pipeline import longform
    home, trash = tmp_path / "社群經營", tmp_path / "Trash"
    cur = tmp_path / "current.json"
    cur.write_text('{"id": "cmp_now"}', encoding="utf-8")
    monkeypatch.setattr(longform, "CURRENT", str(cur))
    ep, d = _long(home, "cmp_old", 3)
    _, soon = _long(home, "cmp_soon", 1)          # 公開還沒滿 2 天
    _, tomorrow = _long(home, "cmp_tomorrow", -1)  # 還沒公開
    _, busy = _long(home, "cmp_now", 9)            # 正在做（重做）的那支
    r = storage.clean(str(home), 7, trash=str(trash))
    assert r == {"moved": 4, "bytes": 200, "errors": []}
    assert sorted(os.listdir(d)) == ["b_final.mp4", "craft", "mix.wav"] and (ep / "final_16x9.mp4").exists()
    assert all((x / "frames" / "0001.png").exists() and (x / "v.mp4").exists() for x in (soon, tomorrow, busy))


def test_storage_auto_weekly(tmp_path):
    import datetime as dt
    home, trash = tmp_path / "社群經營", tmp_path / "Trash"
    _episode(home, "2026-12-01", "old-one", 10)
    st, now, kw = {}, dt.datetime(2027, 1, 5, 9), {"home": str(home), "trash": str(trash)}
    assert storage.auto(st, busy=True, now=now, **kw) is None and st == {}      # 有片在做：下一輪再清
    assert "2 份" in storage.auto(st, now=now, **kw) and st == {"clean": "2027-01-05"}
    _episode(home, "2026-12-02", "old-two", 10)
    assert storage.auto(st, now=now + dt.timedelta(days=6), **kw) is None       # 一週一次
    assert "2 份" in storage.auto(st, now=now + dt.timedelta(days=7), **kw)
    assert storage.auto(st, now=now + dt.timedelta(days=14), **kw) is None and st["clean"] == "2027-01-19"   # 沒東西可清就不吵
