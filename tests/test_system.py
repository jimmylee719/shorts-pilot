"""系統分頁：公開發文開關寫檔、健康檢查整理、開關 API 的確認字。"""
from shorts_pilot import settings
from shorts_pilot.panel import health, server


def test_set_public_keeps_other_lines(tmp_path, monkeypatch):
    p = tmp_path / "settings.yaml"
    p.write_text("# 我的設定\ncontent:\n  lang: en\npublish:\n  allow_public: false\n", encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", str(p))
    monkeypatch.setattr(settings, "public_allowed", lambda: bool((settings.load().get("publish") or {}).get("allow_public")))
    settings.set_public(True)
    assert p.read_text(encoding="utf-8") == "# 我的設定\ncontent:\n  lang: en\npublish:\n  allow_public: true\n"
    settings.set_public(False)
    assert "allow_public: false" in p.read_text(encoding="utf-8")


def test_set_public_adds_block(tmp_path, monkeypatch):
    p = tmp_path / "settings.yaml"
    p.write_text("content:\n  lang: en\n", encoding="utf-8")
    monkeypatch.setattr(settings, "PATH", str(p))
    monkeypatch.setattr(settings, "public_allowed", lambda: bool((settings.load().get("publish") or {}).get("allow_public")))
    settings.set_public(False)
    assert settings.load() == {"content": {"lang": "en"}, "publish": {"allow_public": False}}


def test_health_parse():
    out = health.parse("✅ AI 工作室 /x\n❌ ffprobe\n   → brew install ffmpeg\n"
                       "✅ 控制台沒開（選用）→ shorts-pilot panel --open\n✅ 可用空間只剩 8 GB（少於 15 GB 可能做不完片）→ 清掉舊版\n\n2/3 項通過\n")
    assert out["summary"] == "2/3 項通過" and out["bad"] == 1 and out["warn"] == 2
    assert out["items"][1]["fix"] == "brew install ffmpeg"
    assert out["items"][2] == {"ok": True, "label": "控制台沒開（選用）", "fix": "shorts-pilot panel --open", "optional": True, "warn": True}


def test_public_switch_needs_confirm_word(monkeypatch):
    calls = []
    monkeypatch.setattr(settings, "set_public", lambda on: calls.append(on) or on)
    assert "error" in server.settings_action({"action": "public", "on": True})
    assert calls == []
    assert server.settings_action({"action": "public", "on": True, "confirm": "公開"})["public_allowed"] is True
    assert server.settings_action({"action": "public", "on": False})["ok"] and calls == [True, False]
