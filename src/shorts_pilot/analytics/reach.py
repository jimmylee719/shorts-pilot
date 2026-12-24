"""封面點閱率（YouTube Reporting API 的 channel_reach_basic_a1；2026-12-24 使用者開啟）。

一般的 Analytics API 查不到封面曝光和點閱率，只有這個「每日報表」有：先建一次報表工作，約 2 天後開始有檔案，
並回補前 30 天。YouTube 的檔案 30–60 天後就刪，所以每週收下來存在 DATA/reach.json。同一天有新版就用新版。
只讀資料，不改任何影片。
"""
import csv
import io
import json
import os

from ..paths import DATA

FILE = os.path.join(DATA, "reach.json")
REPORT = "channel_reach_basic_a1"
MIN_IMPRESSIONS = 200          # 曝光太少，點閱率只是運氣


def _load():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(d):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(FILE + ".tmp", FILE)


def _open(code):
    from google.auth.transport.requests import AuthorizedSession
    from googleapiclient.discovery import build
    from ..publish import youtube as yt
    creds = yt._creds(code)

    def fetch(url):
        r = AuthorizedSession(creds).get(url, timeout=60)
        r.raise_for_status()
        return r.text
    return build("youtubereporting", "v1", credentials=creds, cache_discovery=False), fetch


def parse(text):
    """{影片: [曝光, 點閱率原始值]}；照欄位名稱讀，不照順序。"""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        n = int(float(r["video_thumbnail_impressions"] or 0))
        if n:
            out[r["video_id"]] = [n, float(r["video_thumbnail_impressions_ctr"] or 0)]
    return out


def update(code, opened=None):
    """沒有報表工作就建一個，收下新的報表。回傳這次收了幾天。"""
    api, fetch = opened or _open(code)
    d = _load()
    c = d.setdefault(code, {"days": {}})
    job = next((j["id"] for j in api.jobs().list().execute().get("jobs", []) if j["reportTypeId"] == REPORT), None)
    if not job:
        job = api.jobs().create(body={"reportTypeId": REPORT, "name": "shorts-pilot reach"}).execute()["id"]
    new, token = 0, None
    while True:
        r = api.jobs().reports().list(jobId=job, pageToken=token).execute()
        for x in r.get("reports", []):
            if x["createTime"] > c["days"].get(x["startTime"], {}).get("created", ""):
                c["days"][x["startTime"]] = {"created": x["createTime"], "rows": parse(fetch(x["downloadUrl"]))}
                new += 1
        token = r.get("nextPageToken")
        if not token:
            break
    _save(d)
    return new


def by_video(code):
    """{影片: {"impressions", "ctr"（%）}}。官方沒寫點閱率是 0–1 還是 0–100：整批都不超過 1 就當比例。"""
    days = [x["rows"] for x in (_load().get(code) or {}).get("days", {}).values()]
    scale = 100 if max((v[1] for r in days for v in r.values()), default=0) <= 1 else 1
    tot = {}
    for r in days:
        for vid, (n, ctr) in r.items():
            t = tot.setdefault(vid, [0, 0.0])
            t[0] += n
            t[1] += n * ctr * scale
    return {vid: {"impressions": n, "ctr": round(s / n, 1)} for vid, (n, s) in tot.items()}
