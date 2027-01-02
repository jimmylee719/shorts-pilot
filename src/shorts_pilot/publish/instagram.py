"""Instagram Reels（透過 Buffer 的官方 API，https://developers.buffer.com；不用 Facebook、不用自己申請 Meta App）。

為什麼走 Buffer：Meta 規定新的 App 要先連到商家資產管理組合，帳號被限制過就建不起來（2026-12 卡在這裡）。
Buffer 用「Instagram 登入」連創作者／商業帳號，免費版可接 3 個帳號、每個最多同時排 10 支。

- 授權：shorts-pilot auth instagram：在終端機貼上 Buffer 的 API 金鑰（畫面不顯示），存進鑰匙圈 buffer-key。
- 一個頻道配一個 IG 帳號：shorts-pilot instagram bind <頻道代號> <IG 帳號>，記在 settings.yaml 的
  instagram.accounts.<代號>；發佈時用 channel_id 比對，不符就拒絕，不會發錯帳號。
- 每支片只排一次：結果寫在 工作檔/instagram.json，已經有就不再排；送出前再查 Buffer 有沒有同文案的貼文（上次斷線其實已排進去）。
- 每天自動挑片、排時段在 engine/reels.py。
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


class BadEpisode(InstagramError):
    """這支片本身不能發（品管、文案、排過了）：換下一支，不是帳號或網路的問題。"""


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
    """存 Buffer 金鑰（一把管全部 IG 帳號），列出看得到的帳號；哪個頻道用哪個帳號由 bind 決定。"""
    key = prompt("貼上 Buffer 的 API 金鑰（畫面不會顯示），按 Enter：").strip()
    if not key or any(c.isspace() for c in key):
        raise InstagramError("金鑰是空的或格式不對，請重新複製")
    chans = channels(key)
    if not chans:
        raise InstagramError("Buffer 裡還沒有連任何 IG 帳號，先到 Buffer 的 Channels 連接")
    secrets.put(KEY, key)
    log("✅ 金鑰已存進鑰匙圈。看得到的 IG 帳號：" + "、".join("@" + c["name"] for c in chans))
    log("接著綁定：shorts-pilot instagram bind <頻道代號> <IG 帳號>")
    return chans


def accounts():
    """{頻道代號: 綁定資料}。"""
    return (settings.load().get("instagram") or {}).get("accounts") or {}


def bind(code, username):
    """把一個頻道綁到一個 IG 帳號；同一個帳號不能給兩個頻道。"""
    username = username.lstrip("@").lower()
    c = next((c for c in channels() if c["name"].lower() == username), None)
    if not c:
        raise InstagramError(f"Buffer 裡沒有 @{username}，先到 publish.buffer.com 的 Channels 連接")
    other = next((k for k, v in accounts().items() if v["channel_id"] == c["id"] and k != code), None)
    if other:
        raise InstagramError(f"@{username} 已經綁給 {other} 了")
    cfg = settings.load()
    cfg["instagram"] = {"accounts": {**accounts(), code: {
        "channel_id": c["id"], "username": c["name"], "organization_id": c["organizationId"],
        "bound_at": dt.datetime.now().isoformat(timespec="seconds")}}}
    settings.save(cfg)
    return c


def whoami(code):
    """這個頻道綁定的 IG 帳號現在還連著嗎；不是同一個就拒絕。"""
    b = accounts().get(code)
    if not b:
        raise InstagramError(f"{code} 還沒綁定 IG 帳號：shorts-pilot instagram bind {code} <IG 帳號>")
    c = next((c for c in channels() if c["id"] == b["channel_id"]), None)
    if not c:
        raise InstagramError(f"{code} 綁定的 IG 帳號不在 Buffer 裡，重新連接後再綁一次")
    if c["isDisconnected"] or c["isLocked"]:
        raise InstagramError(f"@{c['name']} 在 Buffer 斷線或被鎖住了：到 publish.buffer.com 的 Channels 重新連接")
    return c


def upload(path, org, log=print, sleep=time.sleep):
    """影片或圖片傳到 Buffer，處理好才回傳素材 ID。"""
    import requests
    size = os.path.getsize(path)
    if size > SINGLE_MAX:
        raise InstagramError(f"檔案 {size / 1e6:.0f}MB 超過 100MB，IG 用的版本要先壓小")
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    with open(path, "rb") as f:
        r = requests.post(UPLOADS, data=f, timeout=600, headers={
            "Authorization": f"Bearer {_key()}", "Tus-Resumable": "1.0.0",
            "Content-Type": "application/offset+octet-stream", "Upload-Length": str(size),
            "Upload-Metadata": f"filename {b64('media' + os.path.splitext(path)[1])},organizationId {b64(org)}"})
    if r.status_code != 201:
        raise InstagramError(f"檔案傳到 Buffer 失敗：HTTP {r.status_code} {r.text[:200]}")
    a, wait = r.json(), 5
    log(f"  已傳到 Buffer（{size / 1e6:.0f}MB），等它處理")
    while a["status"] == "processing":
        if wait > 300:
            raise InstagramError("Buffer 處理檔案太久，還沒排程；晚點再試")
        sleep(min(wait, 60))
        wait *= 2
        edges = gql(f"{{ assets(input: {{ organizationId: {_q(org)}, ids: [{_q(a['id'])}] }}) "
                    "{ edges { node { id status } } } }")["assets"]["edges"]
        a = next((e["node"] for e in edges if e["node"]["id"] == a["id"]), a)
    if a["status"] != "ready":
        raise InstagramError("Buffer 說檔案處理失敗，還沒排程")
    return a["id"]


def post(pid):
    return gql(f"{{ post(input: {{ id: {_q(pid)} }}) "
               "{ id status dueAt sentAt externalLink error { message } } }")["post"]


def same_post(c, text):
    """這個帳號在 Buffer 已經有同文案的貼文（排著或發過）就回傳它的 id。"""
    after = ""
    for _ in range(10):
        d = gql(f"{{ posts(first: 50{after}, input: {{ organizationId: {_q(c['organizationId'])}, filter: {{ "
                f"channelIds: [{_q(c['id'])}], status: [scheduled, sending, sent] }} }}) "
                "{ edges { node { id text } } pageInfo { hasNextPage endCursor } } }")["posts"]
        for e in d.get("edges") or []:
            if (e["node"]["text"] or "").strip() == text.strip():
                return e["node"]["id"]
        if not d["pageInfo"]["hasNextPage"]:
            return None
        after = f", after: {_q(d['pageInfo']['endCursor'])}"
    return None


def _teaser_text(y, name):
    """長片預告沒有另寫 IG 文案：標題＋說明第一段＋去哪看完整版（不寫 @帳號：YouTube 的帳號在 IG 可能是別人）。"""
    first = "\n".join(x for x in y["description"].strip().split("\n\n")[0].splitlines() if "@" not in x)
    return {"caption": f"{y['title']}\n\n{first}\n\n▶️ Full film on YouTube: {name}",
            "hashtags": ["#" + "".join(ch for ch in t if ch.isalnum()) for t in (y.get("tags") or [])[:4]]}


def load_episode(ep, name="", code=None):
    """品管全過、沒排過、文案合格才回傳 (影片路徑, 文案)；小卡（工作檔/cards.json）回傳 ([(圖, 替代文字)…], 文案)。給 code 就照那個帳號的結論和這週測試整理文案（analytics/iglab.py）。"""
    work = os.path.join(ep, "工作檔")
    try:
        with open(os.path.join(work, "qc.json"), encoding="utf-8") as f:
            bad = [c["check"] for c in json.load(f) if not c["ok"]]
        with open(os.path.join(work, "publish.json"), encoding="utf-8") as f:
            pub = json.load(f)
    except (OSError, ValueError) as e:
        raise BadEpisode(f"讀不到品管或文案：{type(e).__name__}")
    if bad:
        raise BadEpisode(f"品管沒全過，不發：{bad}")
    if os.path.exists(os.path.join(work, "instagram.json")):
        raise BadEpisode("這支已經排過 IG 了，避免重複")
    video = os.path.join(ep, "final_9x16.mp4")
    if os.path.exists(os.path.join(work, "cards.json")):
        with open(os.path.join(work, "cards.json"), encoding="utf-8") as f:
            alts = json.load(f)["alt"]
        video = [(os.path.join(ep, f"card_{n}.jpg"), a) for n, a in enumerate(alts, 1)]
        if not 2 <= len(video) <= 10 or not all(os.path.exists(p) for p, _ in video):
            raise BadEpisode(f"小卡圖不齊（{len(video)} 張，要 2–10 張）")
    elif not os.path.exists(video):
        raise BadEpisode("沒有直式影片")
    ig = pub.get("instagram") or _teaser_text(pub["youtube"], name)
    text, tags = ig["caption"].strip(), list(ig.get("hashtags") or [])
    if code and isinstance(video, str):        # 小卡的文案每組各寫，不加 Reels 的固定句
        from ..analytics import iglab
        text, tags = iglab.compose(code, text, tags)
    tags = " ".join(t if t.startswith("#") else "#" + t for t in tags)
    if tags and tags not in text:
        text += "\n\n" + tags
    if len(text) > CAPTION_MAX or text.count("#") > TAGS_MAX:
        raise BadEpisode(f"IG 文案不合格：{len(text)} 字、{text.count('#')} 個標籤（上限 {CAPTION_MAX}／{TAGS_MAX}）")
    return video, text


def schedule(ep, due, code, cover_ms=None, name="", log=print):
    """排一支 Reel（或一組小卡）到 code 這個頻道的 IG。due：有時區的 datetime，要在 10 分鐘以後。排完讀回確認狀態和時間。"""
    if not settings.public_allowed():
        raise InstagramError(settings.HOLD_MSG)
    if due.tzinfo is None or due < dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=10):
        raise InstagramError("發佈時間要帶時區，而且至少在 10 分鐘以後")
    video, text = load_episode(ep, name, code)
    c = whoami(code)
    at = due.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    pid = same_post(c, text)
    if pid:
        log("  Buffer 已經有這支（上次其實排進去了），直接記錄")
    else:
        if isinstance(video, str):
            kinds, meta = ["reel"], f", metadata: {{ thumbnailOffset: {int(cover_ms)} }}" if cover_ms is not None else ""
            assets = f"{{ video: {{ id: {_q(upload(video, c['organizationId'], log))}{meta} }} }}"
        else:
            kinds = ["carousel", "post"]        # API 兩種都有列，說明沒寫多圖用哪個：不收第一種才試第二種（沒收＝沒有建立，不會重複）
            assets = ", ".join(f"{{ image: {{ id: {_q(upload(p, c['organizationId'], log))}, metadata: {{ altText: {_q(a)} }} }} }}" for p, a in video)
        for kind in kinds:
            r = gql(f"""mutation {{ createPost(input: {{
      text: {_q(text)}, channelId: {_q(c['id'])}, schedulingType: automatic, mode: customScheduled, dueAt: {_q(at)},
      assets: [{assets}],
      metadata: {{ instagram: {{ type: {kind}, shouldShareToFeed: true, isAiGenerated: true }} }}
    }}) {{ ... on PostActionSuccess {{ post {{ id }} }} ... on MutationError {{ message }} }} }}""")["createPost"]
            if r.get("post"):
                break
        if not r.get("post"):
            raise InstagramError(f"Buffer 沒有接受這支：{r.get('message')}")
        pid = r["post"]["id"]
    rec = {"post_id": pid, "channel": code, "username": c["name"], "due_at": at, "text": text, "status": "scheduled",
           "kind": "reel" if isinstance(video, str) else "cards",
           "created": dt.datetime.now().isoformat(timespec="seconds")}
    done = os.path.join(ep, "工作檔", "instagram.json")
    with open(done, "w", encoding="utf-8") as f:    # 已經排進去了：先記，後面出錯也不會再排一次
        json.dump(rec, f, ensure_ascii=False, indent=2)
    return refresh(ep)


def metrics(pid):
    """這支的數據 {reach, views, shares, saves, comments, averageTimeWatched…}；還沒有就是空的。"""
    p = gql(f"{{ post(input: {{ id: {_q(pid)} }}) {{ metrics {{ type value }} }} }}")["post"]
    return {m["type"]: m["value"] for m in p.get("metrics") or []}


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
