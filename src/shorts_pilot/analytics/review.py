"""每週檢討：哪支片贏過頻道平常水準、觀眾在哪裡滑走、哪種格式／畫風表現好。

- 倍數＝這支的觀看數 ÷ 頻道最近 30 支公開影片的觀看中位數（借鏡 Verticals／研究報告的做法）。
- 留存曲線：Analytics API 的 audienceWatchRatio（依影片時間比例），看開頭 3 秒、一半、結尾還剩多少人。
- 依 script.json 的 rotation（格式、畫風、主題支柱）把成績分組，回饋給下一輪的輪替。
- 只讀資料，不改任何東西。報告寫到 社群經營/週檢討/YYYY-MM-DD.md。
"""
import datetime as dt
import glob
import json
import os
import statistics

from ..paths import SOCIAL_HOME
from ..publish import youtube as ytmod
from . import quota


def _episodes_by_video():
    """影片 ID → 這支片的 script.json（從各集的 youtube*.json 對回去）。"""
    out = {}
    for rec in glob.glob(os.path.join(SOCIAL_HOME, "*", "*", "工作檔", "youtube*.json")):
        try:
            with open(rec, encoding="utf-8") as f:
                vid = json.load(f)["id"]
            with open(os.path.join(os.path.dirname(rec), "script.json"), encoding="utf-8") as f:
                out[vid] = {"script": json.load(f), "ep": os.path.dirname(os.path.dirname(rec)),
                            "version": os.path.basename(rec)}
        except (OSError, KeyError, json.JSONDecodeError):
            continue
    return out


def _uploads(yt, channel, n=50):
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    items = yt.playlistItems().list(part="contentDetails", playlistId=up, maxResults=n).execute().get("items", [])
    ids = [i["contentDetails"]["videoId"] for i in items]
    quota.spend("channels.list", channel=channel)
    quota.spend("playlistItems.list", channel=channel)
    if not ids:
        return []
    quota.spend("videos.list", channel=channel)
    r = yt.videos().list(part="snippet,status,statistics,contentDetails", id=",".join(ids)).execute()
    return r.get("items", [])


def _retention(ya, vid, start, end):
    r = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end, metrics="audienceWatchRatio",
                           dimensions="elapsedVideoTimeRatio", filters=f"video=={vid}").execute()
    return [(row[0], row[1]) for row in r.get("rows", [])]


def _at(curve, x):
    """曲線在時間比例 x 的值（取最接近的點）。"""
    return min(curve, key=lambda p: abs(p[0] - x))[1] if curve else None


def review(days=7, channel=None, log=print):
    from .. import settings
    channel = channel or settings.default_channel()
    yt, ya = ytmod._client(channel), ytmod.analytics_client(channel)
    today = dt.date.today()
    start, end = (today - dt.timedelta(days=days)).isoformat(), today.isoformat()
    vids = _uploads(yt, channel)
    public = [v for v in vids if v["status"]["privacyStatus"] == "public"]
    views_all = [int(v["statistics"].get("viewCount", 0)) for v in public[:30]]
    median = statistics.median(views_all) if views_all else 0
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    recent = [v for v in public
              if dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")) >= since]
    eps = _episodes_by_video()

    rows = []
    for v in recent:
        vid = v["id"]
        m = ya.reports().query(ids="channel==MINE", startDate=start, endDate=end,
                               metrics="views,averageViewDuration,averageViewPercentage,subscribersGained,likes,shares",
                               filters=f"video=={vid}").execute().get("rows") or [[0, 0, 0, 0, 0, 0]]
        views, avd, avp, subs, likes, shares = m[0]
        dur = ytmod_duration(v["contentDetails"]["duration"])
        curve = _retention(ya, vid, start, end)
        rot = (eps.get(vid, {}).get("script") or {}).get("rotation") or {}
        rows.append({"id": vid, "title": v["snippet"]["title"], "views_total": int(v["statistics"].get("viewCount", 0)),
                     "views_week": views, "multiple": round(int(v["statistics"].get("viewCount", 0)) / median, 2) if median else None,
                     "avg_view_sec": avd, "avg_view_pct": avp, "subs": subs, "likes": likes, "shares": shares,
                     "keep_3s": _at(curve, 3 / dur) if dur else None, "keep_half": _at(curve, 0.5),
                     "keep_end": _at(curve, 0.95), "format": rot.get("format", "—"), "style": rot.get("style", "—"),
                     "pillar": (eps.get(vid, {}).get("script") or {}).get("pillar", "—")})
    rows.sort(key=lambda r: r["multiple"] or 0, reverse=True)
    path = _write(rows, median, len(public), len(vids), days, channel)
    log(f"週檢討 → {path}")
    return path


def diagnose(rows):
    """整理自 yt-retention、yt-audit 技能：只點名一個最大的流失點和一個改法，再列出做得好的地方。
    門檻是初始假設（Shorts 前 3 秒留 70%），累積 30 支以上公開影片後改用頻道自己的中位數。"""
    have = [r for r in rows if r.get("keep_3s") is not None and r.get("keep_half") is not None
            and r.get("keep_end") is not None]
    if not have:
        return ["還沒有留存曲線數據（影片太新或觀看太少），先不下結論。"]
    med = lambda k: statistics.median(r[k] for r in have)
    k3, kh, ke = med("keep_3s"), med("keep_half"), med("keep_end")
    leaks = {"hook": 1 - k3, "middle": max(0.0, k3 - kh), "tail": max(0.0, kh - ke)}
    fixes = {
        "hook": ("開頭流失", f"前 3 秒就走了 {1 - k3:.0%}", "改開頭第一句和第一個畫面：更具體、對「你」說、不要自己先給答案。"),
        "middle": ("中段滑落", f"3 秒到一半之間又走了 {k3 - kh:.0%}", "中段太慢或重複：每段只留一個新重點、換重點時加提示，總長縮短 5–10 秒。"),
        "tail": ("結尾前離開", f"後半又走了 {kh - ke:.0%}", "答案太晚出現：把答案提前到倒數第二段，結尾只留回扣開頭的一句。"),
    }
    # 開頭流失超過 30% 一律先修開頭（yt-retention：永遠先修開頭）
    worst = "hook" if leaks["hook"] > 0.30 else max(leaks, key=leaks.get)
    name, what, fix = fixes[worst]
    out = [f"**最該改的一件事：{name}。** {what}（{len(have)} 支片的中位數）。{fix}"]
    good = []
    if k3 >= 0.70:
        good.append(f"開頭留得住人（3 秒後還有 {k3:.0%}）")
    if ke >= 0.50:
        good.append(f"看到最後的人有 {ke:.0%}")
    best = max(have, key=lambda r: r.get("multiple") or 0)
    if (best.get("multiple") or 0) >= 2:
        good.append(f"「{best['title'][:30]}」是頻道平常的 {best['multiple']}×，格式 {best['format']}，同角度可以多做")
    if good:
        out.append("做得好、不要改壞的：" + "；".join(good) + "。")
    return out


def ytmod_duration(iso):
    import re
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return None
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s or None


def _pct(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def _write(rows, median, n_public, n_all, days, channel):
    q = quota.used_today()
    lines = [f"# 週檢討 {dt.date.today()}（頻道代號 {channel}，最近 {days} 天）", "",
             f"- 頻道公開影片 {n_public} 支（全部 {n_all} 支，含私人），最近 30 支公開影片觀看中位數：{median:.0f}",
             f"- 今天 API 配額已用 {q['units']} / {quota.DAILY} 單位", ""]
    if not rows:
        lines += ["這段期間沒有公開發佈的影片，沒有數據可以檢討。（私人或排程中的影片 YouTube 不給觀看數據）"]
    else:
        lines += ["## 每支片", "",
                  "| 影片 | 倍數 | 本週觀看 | 平均看了 | 3 秒後還在 | 一半還在 | 看到最後 | 新訂閱 | 格式 | 畫風 | 支柱 |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            lines.append(f"| [{r['title'][:40]}](https://youtube.com/shorts/{r['id']}) | {r['multiple'] or '—'}× | "
                         f"{r['views_week']} | {r['avg_view_sec']:.0f} 秒（{r['avg_view_pct']:.0f}%） | {_pct(r['keep_3s'])} | "
                         f"{_pct(r['keep_half'])} | {_pct(r['keep_end'])} | {r['subs']} | {r['format']} | {r['style']} | {r['pillar']} |")
        lines += ["", "## 這週的結論", ""] + diagnose(rows)
        lines += ["", "## 依格式／畫風分組（倍數中位數）", ""]
        for key in ("format", "style", "pillar"):
            groups = {}
            for r in rows:
                if r["multiple"] is not None:
                    groups.setdefault(r[key], []).append(r["multiple"])
            if groups:
                lines.append(f"- {key}：" + "、".join(f"{k} {statistics.median(v):.2f}×（{len(v)} 支）"
                                                      for k, v in sorted(groups.items(), key=lambda kv: -statistics.median(kv[1]))))
        lines += ["", "## 怎麼看", "",
                  "- 倍數 ≥ 2：贏過頻道平常水準，同格式、同角度可以多做。",
                  "- 3 秒後還在 < 70%：開頭沒抓住人，先改開頭第一句和第一個畫面。",
                  "- 一半還在明顯掉：中段太慢或重複，縮短段落。"]
    out_dir = os.path.join(SOCIAL_HOME, "週檢討")
    os.makedirs(out_dir, exist_ok=True)
    from .. import settings
    tail = "" if channel == settings.default_channel() else f"-{channel}"  # 預設頻道維持原檔名
    path = os.path.join(out_dir, f"{dt.date.today()}{tail}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
