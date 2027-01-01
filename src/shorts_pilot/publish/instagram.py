"""Instagram Reels（透過 Buffer 的官方 API，https://developers.buffer.com；不用 Facebook、不用自己申請 Meta App）。

為什麼走 Buffer：Meta 規定新的 App 要先連到商家資產管理組合，帳號被限制過就建不起來（2026-12 卡在這裡）。
Buffer 用「Instagram 登入」連創作者／商業帳號，免費版可接 3 個帳號、每個最多同時排 10 支。

- 授權：shorts-pilot auth instagram：在終端機貼上 Buffer 的 API 金鑰（畫面不顯示），存進鑰匙圈 buffer-key。
- 綁定的帳號記在 settings.yaml 的 instagram.channel_id／username／organization_id；發佈時比對，不符就拒絕。
- 每支片只排一次：結果寫在 工作檔/instagram.json，已經有就不再排。
"""
import base64
import datetime as dt
import getpass
import json
import os
import time

from .. import secrets, settings

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
KEY = "buffer-key"
SINGLE_MAX = 100 * 1024 * 1024      # 一次送完的上限；我們的短片約 25MB
CAPTION_MAX, TAGS_MAX = 2200, 5     # 標籤上限照 copy-playbook.en.md


class InstagramError(RuntimeError):
    pass


def _key():
    k = secrets.get(KEY)
    if not k:
        raise InstagramError("還沒存 Buffer 金鑰：執行 shorts-pilot auth instagram")
    return k


def _q(s):
    """放進 GraphQL 字串（JSON 的跳脫規則相容）。"""
    return json.dumps(s, ensure_ascii=False)


def gql(query, key=None):
    import requests
    r = requests.post(API, json={"query": query}, headers={"Authorization": f"Bearer {key or _key()}"}, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or data.get("errors"):
        msg = "；".join(e.get("message", "") for e in data.get("errors") or []) or f"沒有說明（HTTP {r.status_code}）"
        raise InstagramError(f"Buffer API {r.status_code}：{msg[:300]}")
    return data["data"]


def channels(key=None):
    """這把金鑰看得到的 IG 帳號（含所屬組織）。"""
    out = []
    for o in gql("{ account { organizations { id } } }", key)["account"]["organizations"]:
        for c in gql(f"{{ channels(input: {{ organizationId: {_q(o['id'])} }}) "
                     "{ id name service isDisconnected isLocked } }", key)["channels"]:
            if c["service"] == "instagram":
                out.append({**c, "organizationId": o["id"]})
    return out


def auth(log=print, prompt=getpass.getpass):
    key = prompt("貼上 Buffer 的 API 金鑰（畫面不會顯示），按 Enter：").strip()
    if not key or any(c.isspace() for c in key):
        raise InstagramError("金鑰是空的或格式不對，請重新複製")
    chans = channels(key)
    if len(chans) != 1:
        raise InstagramError(f"Buffer 裡要剛好連一個 IG 帳號，現在有 {len(chans)} 個")
    c = chans[0]
    secrets.put(KEY, key)
    cfg = settings.load()
    cfg["instagram"] = {"channel_id": c["id"], "username": c["name"], "organization_id": c["organizationId"],
                        "bound_at": dt.datetime.now().isoformat(timespec="seconds")}
    settings.save(cfg)
    log(f"✅ 已綁定 IG 帳號：@{c['name']}，金鑰已存進鑰匙圈")
    return c


def whoami():
    """綁定的帳號現在還連著嗎；不是同一個就拒絕。"""
    b = settings.load().get("instagram") or {}
    c = next((c for c in channels() if c["id"] == b.get("channel_id")), None)
    if not c:
        raise InstagramError("設定裡綁定的 IG 帳號不在 Buffer 裡，重新執行 shorts-pilot auth instagram")
    if c["isDisconnected"] or c["isLocked"]:
        raise InstagramError(f"@{c['name']} 在 Buffer 斷線或被鎖住了：到 publish.buffer.com 的 Channels 重新連接")
    return c


def upload_video(path, org, log=print, sleep=time.sleep):
    import requests
    size = os.path.getsize(path)
    if size > SINGLE_MAX:
        raise InstagramError(f"影片 {size / 1e6:.0f}MB 超過 100MB，IG 用的版本要先壓小")
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    with open(path, "rb") as f:
        r = requests.post(UPLOADS, data=f, timeout=600, headers={
            "Authorization": f"Bearer {_key()}", "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream", "Upload-Length": str(size),
            "Upload-Metadata": f"filename {b64('reel.mp4')},organizationId {b64(org)}"})
    if r.status_code != 201:
        raise InstagramError(f"影片傳到 Buffer 失敗：HTTP {r.status_code} {r.text[:200]}")
    a, wait = r.json(), 5
    log(f"  影片已傳到 Buffer（{size / 1e6:.0f}MB），等它處理")
    while a["status"] == "processing":
        if wait > 300:
            raise InstagramError("Buffer 處理影片太久，還沒排程；晚點再試")
        sleep(min(wait, 60))
        wait *= 2
        edges = gql(f"{{ assets(input: {{ organizationId: {_q(org)}, ids: [{_q(a['id'])}] }}) "
                    "{ edges { node { id status } } } }")["assets"]["edges"]
        a = next((e["node"] for e in edges if e["node"]["id"] == a["id"]), a)
    if a["status"] != "ready":
        raise InstagramError("Buffer 說影片處理失敗，還沒排程")
    return a["id"]


def post(pid):
    return gql(f"{{ post(input: {{ id: {_q(pid)} }}) "
               "{ id status dueAt sentAt externalLink error { message } } }")["post"]


def load_episode(ep):
    """品管全過、沒排過、文案合格才回傳 (影片路徑, 文案)。"""
    work = os.path.join(ep, "工作檔")
    with open(os.path.join(work, "qc.json"), encoding="utf-8") as f:
        bad = [c["check"] for c in json.load(f) if not c["ok"]]
    if bad:
        raise InstagramError(f"品管沒全過，不發：{bad}")
    if os.path.exists(os.path.join(work, "instagram.json")):
        raise InstagramError("這支已經排過 IG 了，避免重複")
    with open(os.path.join(work, "publish.json"), encoding="utf-8") as f:
        ig = json.load(f)["instagram"]
    tags = " ".join(t if t.startswith("#") else "#" + t for t in ig.get("hashtags") or [])
    text = ig["caption"].strip()
    if tags and tags not in text:
        text += "\n\n" + tags
    if len(text) > CAPTION_MAX or text.count("#") > TAGS_MAX:
        raise InstagramError(f"IG 文案不合格：{len(text)} 字、{text.count('#')} 個標籤（上限 {CAPTION_MAX}／{TAGS_MAX}）")
    return os.path.join(ep, "final_9x16.mp4"), text


def schedule(ep, due, cover_ms=None, log=print):
    """排一支 Reel。due：有時區的 datetime，要在 10 分鐘以後。排完讀回確認狀態和時間。"""
    if not settings.public_allowed():
        raise InstagramError(settings.HOLD_MSG)
    if due.tzinfo is None or due < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
        raise InstagramError("發佈時間要帶時區，而且至少在 10 分鐘以後")
    video, text = load_episode(ep)
    c = whoami()
    asset = upload_video(video, c["organizationId"], log)
    at = due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    meta = f", metadata: {{ thumbnailOffset: {int(cover_ms)} }}" if cover_ms is not None else ""
    r = gql(f"""mutation {{ createPost(input: {{
      text: {_q(text)}, channelId: {_q(c['id'])}, schedulingType: automatic, mode: customScheduled, dueAt: {_q(at)},
      assets: [{{ video: {{ id: {_q(asset)}{meta} }} }}],
      metadata: {{ instagram: {{ type: reel, shouldShareToFeed: true, isAiGenerated: true }} }}
    }}) {{ ... on PostActionSuccess {{ post {{ id }} }} ... on MutationError {{ message }} }} }}""")["createPost"]
    if not r.get("post"):
        raise InstagramError(f"Buffer 沒有接受這支：{r.get('message')}")
    rec = {"post_id": r["post"]["id"], "username": c["name"], "due_at": at, "text": text,
           "created": dt.datetime.now().isoformat(timespec="seconds")}
    done = os.path.join(ep, "工作檔", "instagram.json")
    with open(done, "w", encoding="utf-8") as f:    # 已經排進去了：先記，後面出錯也不會再排一次
        json.dump(rec, f, ensure_ascii=False, indent=2)
    return refresh(ep)


def refresh(ep):
    """向 Buffer 查這支現在的狀態（scheduled／sending／sent／error），寫回 instagram.json。"""
    done = os.path.join(ep, "工作檔", "instagram.json")
    with open(done, encoding="utf-8") as f:
        rec = json.load(f)
    p = post(rec["post_id"])
    rec.update(status=p["status"], due_at=p["dueAt"] or rec["due_at"], sent_at=p["sentAt"], url=p["externalLink"],
               error=(p["error"] or {}).get("message"))
    with open(done, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    return rec
