"""本機設定 config/settings.yaml（不進 git，不放機密）。"""
import os

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
PATH = os.environ.get("SHORTS_PILOT_SETTINGS", os.path.join(ROOT, "config", "settings.yaml"))


def load():
    if not os.path.exists(PATH):
        return {}
    with open(PATH, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


HOLD_MSG = ("目前暫停公開發文（使用者 2026-12-17 決定：先只做私人影片，等 AI 工作室再練一陣子）。"
            "要恢復，在 config/settings.yaml 加 publish: {allow_public: true}")


def public_allowed():
    """總開關：publish.allow_public 沒設或 false ＝ 任何排程公開都拒絕，影片一律只能是私人。"""
    return bool((load().get("publish") or {}).get("allow_public", False))


def save(cfg):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
