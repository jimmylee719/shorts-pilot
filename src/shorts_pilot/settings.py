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


def save(cfg):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
