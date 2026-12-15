"""Instagram Reels（Instagram API with Instagram Login，graph.instagram.com；不用 Facebook 粉絲專頁）。

- 授權：在 Meta 開發者後台「使用 Instagram 登入設定 API」→ 產生權杖（60 天）。
  shorts-pilot auth instagram --account main：在終端機貼上權杖（畫面不顯示），直接存進鑰匙圈 ig-token:<代號>。
- 權杖每次使用前，超過 24 小時就自動續期（refresh_access_token），60 天內有跑過就不會過期。
- 帳號 user_id／username 記在 settings.yaml 的 instagram.accounts.<代號>；發佈時比對，不符就拒絕。
"""
import datetime as dt
import getpass
import json
import re
import time

from .. import secrets, settings

GRAPH = "https://graph.instagram.com"
VERSION = "v27.0"
DEFAULT_ACCOUNT = "main"


class InstagramError(RuntimeError):
    pass


def _k(account):
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", account):
        raise InstagramError("帳號代號只能用小寫英文、數字、- 和 _（例如 main）")
    return f"ig-token:{account}"


def _req(method, path, token, **params):
    import requests
    url = path if path.startswith("http") else f"{GRAPH}/{VERSION}/{path.lstrip('/')}"
    r = requests.request(method, url, params={**params, "access_token": token}, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or "error" in data:
        err = data.get("error", {})
        raise InstagramError(f"IG API {r.status_code}：{err.get('message', r.text[:200])}")
    return data


def bound(account=DEFAULT_ACCOUNT):
    return settings.load().get("instagram", {}).get("accounts", {}).get(account)


def auth(account=DEFAULT_ACCOUNT, log=print, prompt=getpass.getpass):
    k = _k(account)
    token = prompt("貼上 Meta 開發者後台產生的 Instagram 權杖（畫面不會顯示），按 Enter：").strip()
    if not token or " " in token:
        raise InstagramError("權杖是空的或格式不對，請重新複製")
    me = _req("GET", "me", token, fields="user_id,username,account_type")
    if me.get("account_type") not in ("BUSINESS", "MEDIA_CREATOR"):
        raise InstagramError(f"這個帳號類型是 {me.get('account_type')}，要先切成專業帳號（商業）")
    secrets.put(k, json.dumps({"token": token, "saved_at": time.time()}))
    cfg = settings.load()
    accs = cfg.setdefault("instagram", {}).setdefault("accounts", {})
    accs[account] = {"user_id": me["user_id"], "username": me["username"], "account_type": me["account_type"],
                     "bound_at": dt.datetime.now().isoformat(timespec="seconds")}
    settings.save(cfg)
    log(f"✅ 代號「{account}」已綁定 IG 帳號：@{me['username']}（{me['account_type']}），權杖已存進鑰匙圈")
    return me


def _token(account=DEFAULT_ACCOUNT, log=print):
    raw = secrets.get(_k(account))
    if not raw:
        raise InstagramError(f"代號「{account}」還沒授權：執行 shorts-pilot auth instagram --account {account}")
    info = json.loads(raw)
    if time.time() - info.get("saved_at", 0) > 24 * 3600:  # 官方規定：權杖至少 24 小時後才能續期
        try:
            r = _req("GET", f"{GRAPH}/refresh_access_token", info["token"], grant_type="ig_refresh_token")
            info = {"token": r["access_token"], "saved_at": time.time()}
            secrets.put(_k(account), json.dumps(info))
            log(f"IG 權杖已續期（{r.get('expires_in', 0) // 86400} 天）")
        except InstagramError as e:
            log(f"⚠️ IG 權杖續期失敗：{e}（過期的話要重新 auth instagram）")
    return info["token"]


def whoami(account=DEFAULT_ACCOUNT):
    me = _req("GET", "me", _token(account), fields="user_id,username,account_type,media_count")
    b = bound(account)
    if b and b["user_id"] != me["user_id"]:
        raise InstagramError(f"權杖對應的帳號 @{me['username']} 不是代號「{account}」綁定的 @{b['username']}")
    return me


def publishing_limit(account=DEFAULT_ACCOUNT):
    me = whoami(account)
    return _req("GET", f"{me['user_id']}/content_publishing_limit", _token(account),
                fields="config,quota_usage")
