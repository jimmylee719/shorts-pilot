"""YouTube 上傳（YouTube Data API v3）。

- 授權：shorts-pilot auth youtube --channel <代號> --client-file <下載的 OAuth 用戶端 JSON>
  用戶端設定和各頻道的授權 token 都存進鑰匙圈，不寫檔、不印出。
  每個頻道可以用自己的 Google Cloud 專案（各自 10,000 配額）：綁定時給那個專案的 JSON，
  存成 youtube-client:<代號>；沒有就用共用的 youtube-client。
- 多頻道：每個頻道一個代號（預設 test＝測試頻道），token 存在 youtube-token:<代號>，
  頻道 ID 記在 settings.yaml 的 youtube.channels.<代號>。
- 安全鎖：上傳時比對授權帳號的頻道 ID 和該代號綁定的 ID，不符就拒絕。
- 上傳後一定用 videos.list 查回實際狀態，寫進 工作檔/youtube.json。
"""
import datetime as dt
import json
import os
import re
import time

from .. import secrets, settings
from ..analytics import quota

# youtube.force-ssl：管理頻道（刪片、改標題說明、留言、播放清單），本身已包含上傳與讀取。
# yt-analytics.readonly：讀觀看數據（第 F 部分週檢討用）。
# 刪除與改公開影片都要先經過使用者確認（見 delete()）。
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
K_CLIENT = "youtube-client"


def _k_token(channel):
    if not re.fullmatch(r"[a-z0-9_-]{1,32}", channel):
        raise YouTubeError("頻道代號只能用小寫英文、數字、- 和 _（例如 test、cats）")
    return f"youtube-token:{channel}"


def bound(channel=None):
    channel = channel or settings.default_channel()
    return settings.load().get("youtube", {}).get("channels", {}).get(channel)


class YouTubeError(RuntimeError):
    pass


def auth(channel=None, client_file=None, no_browser=False, log=print):
    channel = channel or settings.default_channel()
    k_token = _k_token(channel)
    from google_auth_oauthlib.flow import InstalledAppFlow
    if client_file:
        with open(os.path.expanduser(client_file), encoding="utf-8") as f:
            cfg = json.load(f)
        if "installed" not in cfg:
            raise YouTubeError("這個 JSON 不是「電腦版應用程式」的 OAuth 用戶端，請重新建立（類型選電腦版應用程式）")
        # 第一個用戶端當共用的；之後給的 JSON 存成這個頻道專用（=這個頻道用自己的 Cloud 專案配額）
        key = K_CLIENT if not secrets.get(K_CLIENT) else f"{K_CLIENT}:{channel}"
        secrets.put(key, json.dumps(cfg))
        log("✅ OAuth 用戶端已存進鑰匙圈（之後可以把下載的 JSON 檔刪掉）")
    own = secrets.get(f"{K_CLIENT}:{channel}")
    raw = own or secrets.get(K_CLIENT)
    if not raw:
        raise YouTubeError("鑰匙圈裡沒有 OAuth 用戶端：加上 --client-file <JSON 路徑>")
    flow = InstalledAppFlow.from_client_config(json.loads(raw), SCOPES)
    log(f"瀏覽器會打開 Google 登入頁：請選要綁定到「{channel}」的頻道（品牌帳號），按允許。")
    msg = ("用這台 Mac 上的瀏覽器打開下面的網址登入（遠端操作時可用 Claude App 的瀏覽器窗格）：\n{url}\n"
           if no_browser else "")
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline", open_browser=not no_browser,
                                  authorization_prompt_message=msg, success_message="授權完成，可以關掉這個分頁。")
    if not creds.refresh_token:
        raise YouTubeError("沒拿到 refresh token，請再執行一次")
    secrets.put(k_token, creds.to_json())
    ch = whoami(channel)
    cfg = settings.load()
    chans = cfg.setdefault("youtube", {}).setdefault("channels", {})
    for other, info in chans.items():
        if other != channel and info.get("channel_id") == ch["id"]:
            log(f"⚠️ 這個頻道已經綁在代號「{other}」，同一個頻道綁了兩個代號")
    chans[channel] = {"channel_id": ch["id"], "channel_title": ch["title"],
                      "project": ((json.loads(own).get("installed") or {}).get("project_id") if own else None) or "default",
                      "bound_at": dt.datetime.now().isoformat(timespec="seconds")}
    settings.save(cfg)
    log(f"✅ 代號「{channel}」已綁定頻道：{ch['title']}（{ch['id']}）。用這個代號只會上傳到這個頻道。")
    return ch


def _creds(channel=None):
    channel = channel or settings.default_channel()
    with secrets.lock(_k_token(channel)):       # 同一個頻道一次一個人換憑證，後到的直接用剛換好的
        return _load_creds(channel)


def _load_creds(channel):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    k_token = _k_token(channel)
    raw = secrets.get(k_token)
    if not raw:
        raise YouTubeError(f"代號「{channel}」還沒授權：執行 shorts-pilot auth youtube --channel {channel}")
    info = json.loads(raw)
    missing = [x.rsplit("/", 1)[-1] for x in SCOPES if x not in (info.get("scopes") or SCOPES)]
    if missing:
        raise YouTubeError(f"代號「{channel}」的授權少了新權限（{', '.join(missing)}）："
                           f"請重新執行 shorts-pilot auth youtube --channel {channel}")
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except Exception as e:
            raise YouTubeError(f"授權失效，請重新執行 shorts-pilot auth youtube --channel {channel}（{type(e).__name__}）") from None
        secrets.put(k_token, creds.to_json())
    return creds


def preload():
    """先在一條執行緒把 Google 套件載好。引擎一啟動就有好幾條背景執行緒（補封面、讀留言）同時第一次載入，
    會互相等到 _DeadlockError（2026-12-25 換新版後補封面就這樣失敗）。"""
    import google.auth.transport.requests  # noqa: F401
    import google.oauth2.credentials  # noqa: F401
    import googleapiclient.discovery  # noqa: F401
    import googleapiclient.http  # noqa: F401


def _client(channel=None):
    channel = channel or settings.default_channel()
    from googleapiclient.discovery import build
    return build("youtube", "v3", credentials=_creds(channel), cache_discovery=False)


def analytics_client(channel=None):
    """YouTube Analytics API v2（週檢討用；授權時已包含 yt-analytics.readonly）。"""
    channel = channel or settings.default_channel()
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=_creds(channel), cache_discovery=False)


def whoami(channel=None):
    channel = channel or settings.default_channel()
    r = _client(channel).channels().list(part="snippet", mine=True).execute()
    items = r.get("items", [])
    if not items:
        raise YouTubeError("這個 Google 帳號底下沒有 YouTube 頻道")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"], "handle": items[0]["snippet"].get("customUrl") or ""}


def _body(pub, publish_at=None, channel=None):
    y = pub["youtube"]
    title = y["title"].strip()
    if not 0 < len(title) <= 100:
        raise YouTubeError(f"標題長度 {len(title)}，要 1–100 字")
    if len(y["description"]) > 5000:
        raise YouTubeError("說明超過 5000 字")
    tags, total = [], 0
    from ..analytics.copylab import tags_for   # 去重複、去蹭流量的字、補上觀眾真的搜過的（每週更新）
    for t in tags_for(channel, y.get("tags") or [], title):
        total += len(t) + (2 if " " in t else 0) + 1
        if total > 480:
            break
        tags.append(t)
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(y["selfDeclaredMadeForKids"]),
              "containsSyntheticMedia": bool(y["containsSyntheticMedia"])}
    if publish_at:
        status["publishAt"] = publish_at
    return {"snippet": {"title": title, "description": y["description"], "tags": tags,
                        "categoryId": y.get("categoryId", "27"),
                        "defaultLanguage": y.get("defaultLanguage", "zh-Hant"),
                        "defaultAudioLanguage": y.get("defaultAudioLanguage", "zh-Hant")},
            "status": status,
            "paidProductPlacementDetails": {"hasPaidProductPlacement": bool(y["hasPaidProductPlacement"])}}


def is_transient(e):
    """斷線、逾時、Google 暫時出錯：之後再試就會好。上傳到一半斷掉的（UploadInterrupted）不算，影片可能已經在 YouTube 上。"""
    if isinstance(e, YouTubeError):
        return False
    status = getattr(getattr(e, "resp", None), "status", None)
    if status is not None:
        return int(status) in (500, 502, 503, 504)
    names = {c.__name__ for c in type(e).__mro__}
    return isinstance(e, (ConnectionError, TimeoutError)) or bool(
        names & {"ServerNotFoundError", "TransportError", "ConnectionError", "Timeout", "SSLError", "gaierror", "HTTPException"})


def upload(ep, publish_at=None, channel=None, log=print):
    """ep：社群經營/日期/主題 資料夾。一律以「私人」上傳；publish_at（ISO 8601、UTC）給了就排程公開。
    總開關 publish.allow_public 沒打開時，給了 publish_at 直接拒絕（最後一道關卡，入口也各自擋）。"""
    channel = channel or settings.default_channel()
    if publish_at and not settings.public_allowed():
        raise YouTubeError(settings.HOLD_MSG)
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    work = os.path.join(ep, "工作檔")
    wide = os.path.join(ep, "final_16x9.mp4")   # 長片（pipeline/longform.py）
    video, cover = (wide if os.path.exists(wide) else os.path.join(ep, "final_9x16.mp4")), os.path.join(ep, "cover.jpg")
    with open(os.path.join(work, "publish.json"), encoding="utf-8") as f:
        pub = json.load(f)
    with open(os.path.join(work, "qc.json"), encoding="utf-8") as f:
        bad = [c["check"] for c in json.load(f) if not c["ok"]]
    if bad:
        raise YouTubeError(f"品管沒全過，不上傳：{bad}")
    done = os.path.join(work, "youtube.json")
    if os.path.exists(done):
        raise YouTubeError(f"這支已經上傳過了（{done}），避免重複上傳")
    allowed = (bound(channel) or {}).get("channel_id")
    yt = _client(channel)
    me = whoami(channel)
    if not allowed or me["id"] != allowed:
        raise YouTubeError(f"授權的頻道 {me['title']}（{me['id']}）不是設定裡綁定的頻道，停止上傳")
    need = quota.upload_cost()
    if quota.remaining(channel) < need:
        raise YouTubeError(f"今天的 API 配額只剩 {quota.remaining(channel)} 單位，上傳一支要約 {need}；明天（太平洋時間午夜後）再傳")
    keep = quota.reserved_for_others(channel)
    if quota.remaining(channel) - need < keep:
        raise YouTubeError(f"這個頻道和正式頻道共用配額：今天要先留 {keep} 單位給正式頻道上傳，"
                           f"剩 {quota.remaining(channel)} 不夠再傳一支測試片；明天（太平洋時間午夜後）再傳")
    body = _body(pub, publish_at, channel)
    log(f"上傳到「{me['title']}」：{body['snippet']['title']}（私人{'，排程 ' + publish_at if publish_at else ''}）")
    req = yt.videos().insert(part=",".join(body), body=body,
                             media_body=MediaFileUpload(video, mimetype="video/mp4", chunksize=8 * 1024 * 1024,
                                                        resumable=True))
    resp, tries, st_seen = None, 0, False
    while resp is None:
        try:
            st, resp = req.next_chunk()
            if st:
                st_seen = True
                log(f"  上傳中 {st.progress() * 100:.0f}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 5:
                tries += 1
                time.sleep(2 ** tries)
                continue
            raise YouTubeError(f"上傳失敗：HTTP {e.resp.status} {e._get_reason()}") from None
        except Exception as e:  # 斷線：可續傳，等一下從斷掉的地方接著傳
            if not is_transient(e):
                raise
            if tries < 8:
                tries += 1
                log(f"  斷線（{type(e).__name__}），{min(2 ** tries, 60)} 秒後續傳")
                time.sleep(min(2 ** tries, 60))
                continue
            if not st_seen:  # 一個位元組都沒送成：YouTube 上不會有這支，之後整支補傳
                raise
            raise YouTubeError(f"上傳到一半斷線（{type(e).__name__}），請到 YouTube 工作室確認有沒有這支") from None
    vid = resp["id"]
    quota.spend("videos.insert", channel=channel)
    log(f"  影片 ID：{vid}")
    base = {"id": vid, "channel": me, "channel_code": channel, "url": f"https://youtube.com/{'watch?v=' if video == wide else 'shorts/'}{vid}",
            "uploaded_at": dt.datetime.now().isoformat(timespec="seconds")}
    with open(done, "w", encoding="utf-8") as f:   # 影片已經在 YouTube 上：馬上記，後面的步驟出錯也不會再傳一次
        json.dump(base, f, ensure_ascii=False, indent=2)
    try:
        rec = _finish_upload(yt, vid, resp, body, cover, work, channel, log)
    except Exception as e:  # 封面、字幕、核對沒做完不算上傳失敗
        log(f"  ⚠️ 影片已上傳，但後續設定沒做完：{type(e).__name__}: {e}")
        rec = {"warning": f"{type(e).__name__}: {e}"}
    rec = {**rec, **base}
    with open(done, "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=2)
    return rec


def _finish_upload(yt, vid, resp, body, cover, work, channel, log):
    """影片傳上去之後：核對 AI 標示、設封面、加字幕、讀回來確認。"""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    # AI 標示只會出現在「寫入的回應」裡，videos.list 不回傳（官方 schema 寫明），所以在這裡核對
    sent = body["status"]["containsSyntheticMedia"]
    echo = (resp.get("status") or {}).get("containsSyntheticMedia")
    if echo is not sent:
        log(f"  AI 標示回應不符（送 {sent}、回 {echo}），改用 videos.update 補標")
        echo = set_ai_label(vid, sent, yt=yt, channel=channel)
    log(f"  AI 標示（變造或合成內容）：{'是' if echo else '否'}（YouTube 回應已確認）")
    thumb = "未設定"
    if os.path.exists(cover):
        try:
            quota.spend("thumbnails.set", channel=channel)
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(cover, mimetype="image/jpeg")).execute()
            thumb = "已設定"
        except HttpError as e:
            thumb = f"失敗：HTTP {e.resp.status} {e._get_reason()}（自訂縮圖要先完成頻道手機驗證）"
    log(f"  封面：{thumb}")
    caps = add_captions(yt, vid, work, log, channel=channel)
    rec = verify(vid, yt, channel)
    rec["containsSyntheticMedia"] = echo
    rec["aiLabelSource"] = "write-response"
    rec.update({"thumbnail": thumb, "captions": caps})
    return rec


CAPTION_TRACKS = [("subs.zh-Hant.srt", "zh-Hant", "繁體中文")]


def add_captions(yt, vid, work, log=print, channel=None):
    """把「可選字幕」上傳成 YouTube 字幕軌（觀眾自己切換，不燒在畫面上）。每軌約 400 單位配額。"""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload
    done = []
    for fname, lang, name in CAPTION_TRACKS:
        path = os.path.join(work, fname)
        if not os.path.exists(path):
            continue
        try:
            quota.spend("captions.insert", channel=channel)
            r = yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": lang, "name": name}},
                                     media_body=MediaFileUpload(path, mimetype="application/octet-stream")).execute()
            done.append({"language": lang, "id": r["id"]})
            log(f"  字幕軌：{name}（{lang}）已加上")
        except HttpError as e:
            log(f"  字幕軌 {name} 失敗：HTTP {e.resp.status} {e._get_reason()}")
            done.append({"language": lang, "error": e.resp.status})
    return done


def verify(vid, yt=None, channel=None):
    """查回實際狀態（不相信上傳回應）。"""
    channel = channel or settings.default_channel()
    yt = yt or _client(channel)
    quota.spend("videos.list", channel=channel)
    r = yt.videos().list(part="snippet,status,processingDetails,contentDetails", id=vid).execute()
    if not r.get("items"):
        raise YouTubeError(f"videos.list 查不到 {vid}")
    it = r["items"][0]
    s = it["status"]
    return {"id": vid, "title": it["snippet"]["title"], "uploadStatus": s.get("uploadStatus"),
            "privacyStatus": s.get("privacyStatus"), "publishAt": s.get("publishAt"),
            "containsSyntheticMedia": s.get("containsSyntheticMedia"),
            "selfDeclaredMadeForKids": s.get("selfDeclaredMadeForKids"),
            "processingStatus": it.get("processingDetails", {}).get("processingStatus"),
            "duration": it.get("contentDetails", {}).get("duration")}


def set_ai_label(vid, value=True, yt=None, channel=None):
    """用 videos.update 設定 AI 標示，回傳 YouTube 回應裡的值（這是唯一能用 API 確認的地方）。
    part=status 會整段覆寫，所以先讀回現有的 status（含排程時間）原樣送回，只改這一欄。"""
    channel = channel or settings.default_channel()
    yt = yt or _client(channel)
    it = _check_owner(yt, vid, channel)
    cur = it["status"]
    keep = ("privacyStatus", "publishAt", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids")
    status = {k: cur[k] for k in keep if k in cur}
    status["containsSyntheticMedia"] = bool(value)
    quota.spend("videos.update", channel=channel)
    r = yt.videos().update(part="status", body={"id": vid, "status": status}).execute()
    echo = r.get("status", {}).get("containsSyntheticMedia")
    if echo is not bool(value):
        raise YouTubeError(f"AI 標示設定後回應是 {echo}，不是 {value}")
    for k in ("privacyStatus", "publishAt"):
        if r["status"].get(k) != cur.get(k):
            raise YouTubeError(f"更新後 {k} 變了：{cur.get(k)} → {r['status'].get(k)}")
    return echo


def make_private(vid, yt=None, channel=None):
    """把一支影片改成私人並取消排程公開（videos.update part=status，其他狀態原樣送回），讀回確認。"""
    channel = channel or settings.default_channel()
    yt = yt or _client(channel)
    it = _check_owner(yt, vid, channel)
    cur = it["status"]
    if cur.get("privacyStatus") == "private" and not cur.get("publishAt"):
        return "private"
    keep = ("embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "containsSyntheticMedia")
    status = {k: cur[k] for k in keep if k in cur}
    status["privacyStatus"] = "private"
    quota.spend("videos.update", channel=channel)
    yt.videos().update(part="status", body={"id": vid, "status": status}).execute()
    for wait in (2, 5, 10):          # update 的回應可能還帶著舊的 publishAt（2026-12-30），要重新查才準
        time.sleep(wait)
        got = _check_owner(yt, vid, channel)["status"]
        if got.get("privacyStatus") == "private" and not got.get("publishAt"):
            return "private"
    raise YouTubeError(f"改私人後查到的是 {got.get('privacyStatus')}／排程 {got.get('publishAt')}")


def _check_owner(yt, vid, channel):
    r = yt.videos().list(part="snippet,status", id=vid).execute()
    if not r.get("items"):
        raise YouTubeError(f"查不到影片 {vid}")
    it = r["items"][0]
    b = bound(channel)
    if not b or it["snippet"]["channelId"] != b["channel_id"]:
        raise YouTubeError(f"影片 {vid} 不屬於代號「{channel}」綁定的頻道，拒絕操作")
    return it


def list_videos(channel=None, n=20):
    """列出這個頻道最近上傳的影片（含私人），每支 1 單位配額左右。"""
    channel = channel or settings.default_channel()
    yt = _client(channel)
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=min(n, 50)).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    if not ids:
        return []
    r = yt.videos().list(part="snippet,status", id=",".join(ids)).execute()
    return [{"id": v["id"], "title": v["snippet"]["title"], "privacyStatus": v["status"]["privacyStatus"],
             "publishAt": v["status"].get("publishAt"), "publishedAt": v["snippet"]["publishedAt"]}
            for v in r.get("items", [])]


def delete(vid, channel=None, confirm=input, log=print):
    """刪除一支影片（不可復原）。一定先顯示標題、要使用者輸入影片 ID 才刪。"""
    channel = channel or settings.default_channel()
    yt = _client(channel)
    it = _check_owner(yt, vid, channel)
    log(f"即將「永久刪除」：{it['snippet']['title']}（{vid}，{it['status']['privacyStatus']}）")
    log("刪除後無法復原，觀看數、留言都會一起消失。")
    if confirm(f"確定要刪除的話，請輸入影片 ID（{vid}）：").strip() != vid:
        log("已取消，沒有刪除")
        return False
    yt.videos().delete(id=vid).execute()
    for _ in range(6):  # YouTube 刪除後要幾秒才會查不到
        time.sleep(3)
        if not yt.videos().list(part="id", id=vid).execute().get("items"):
            break
    else:
        raise YouTubeError(f"刪除指令送出了，但 {vid} 還查得到，請到 YouTube Studio 確認")
    log(f"✅ 已刪除 {vid}（videos.list 已查不到）")
    return True
