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
            "要恢復：控制台「系統」分頁按「打開公開發文」，或在 config/settings.yaml 設 publish: {allow_public: true}")


def public_allowed():
    """總開關：publish.allow_public 沒設或 false ＝ 任何排程公開都拒絕，影片一律只能是私人。"""
    return bool((load().get("publish") or {}).get("allow_public", False))


def set_public(on):
    """控制台的發文開關：只改 publish.allow_public 那一行，檔案其他內容和註解不動；改完讀回確認。"""
    import re
    on = bool(on)
    text = open(PATH, encoding="utf-8").read() if os.path.exists(PATH) else ""
    pat = re.compile(r"^([ \t]+allow_public:[ \t]*)(true|false|yes|no|on|off)[ \t]*$", re.M | re.I)
    if len(pat.findall(text)) == 1 and re.search(r"^publish:[ \t]*$", text, re.M):
        text = pat.sub(lambda m: m.group(1) + ("true" if on else "false"), text)
    elif not re.search(r"^publish:", text, re.M):
        text = text.rstrip("\n") + ("\n" if text else "") + f"publish:\n  allow_public: {'true' if on else 'false'}\n"
    else:  # publish 區塊長得不一樣：整份重寫
        cfg = load()
        cfg.setdefault("publish", {})["allow_public"] = on
        save(cfg)
        text = None
    if text is not None:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH, "w", encoding="utf-8") as f:
            f.write(text)
    if public_allowed() != on:
        raise RuntimeError("設定檔寫了但讀回來不對，請檢查 config/settings.yaml 的 publish 區塊")
    return on


def save(cfg):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False)
