"""三頻道總覽：訂閱、總觀看、近 90 天 Shorts 觀看、營利門檻進度、最近上架的片（控制台「頻道」分頁、Telegram 日報）。

- channels.list（1 單位）＋ videos.list（每 50 支 1 單位）；90 天 Shorts 觀看用 YouTube Analytics API（另一套配額）。
- 營利門檻（2026 年，YouTube 說明頁為準）：
  完整版 1,000 訂閱＋90 天 1,000 萬 Shorts 觀看（或 12 個月 4,000 小時長片觀看）；
  入門版（部分地區）500 訂閱＋90 天 300 萬 Shorts 觀看＋90 天內 3 支公開影片。
  2027-02-01 起新申請者門檻加倍：2,000 萬 Shorts 觀看／8,000 小時。
- 存在 DATA/channel-stats.json；引擎每 6 小時跟觀看數一起更新。
"""
import datetime as dt
import json
import os
import time

from ..paths import DATA
from . import quota

PATH = os.path.join(DATA, "channel-stats.json")
YPP = {"full": {"subs": 1000, "shorts_views_90d": 10_000_000}, "entry": {"subs": 500, "shorts_views_90d": 3_000_000}}
NEW_RULES_FROM = "2027-02-01"


def load():
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"updated": None, "channels": {}}


def _save(d):
    os.makedirs(DATA, exist_ok=True)
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, PATH)


def _shorts_views_90d(code, today=None):
    from ..publish import youtube
    today = today or dt.date.today()
    ya = youtube.analytics_client(code)
    r = ya.reports().query(ids="channel==MINE", startDate=(today - dt.timedelta(days=90)).isoformat(),
                           endDate=today.isoformat(), metrics="views", dimensions="creatorContentType").execute()
    rows = {row[0]: row[1] for row in r.get("rows") or []}
    return int(sum(v for k, v in rows.items() if k.upper() == "SHORTS")), int(sum(rows.values()))   # API 回小寫 shorts


def refresh(log=print):
    from ..engine import channels
    from ..publish import youtube
    d = load()
    pubs = channels.published()
    for code in channels.managed():
        try:
            yt = youtube._client(code)
            quota.spend("channels.list", channel=code)
            s = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
            info = {"subs": int(s.get("subscriberCount", 0)), "views": int(s.get("viewCount", 0)),
                    "videos": int(s.get("videoCount", 0)), "hidden_subs": bool(s.get("hiddenSubscriberCount"))}
            try:
                info["shorts_views_90d"], info["views_90d"] = _shorts_views_90d(code)
            except Exception as e:
                info["analytics_error"] = f"{type(e).__name__}: {e}"[:200]
            ids = [p["video_id"] for p in pubs if p["channel"] == code and p.get("video_id")][-50:]
            vids = []
            if ids:
                quota.spend("videos.list", channel=code)
                r = yt.videos().list(part="snippet,statistics,status", id=",".join(ids)).execute()
                for it in r.get("items", []):
                    st = it.get("statistics") or {}
                    vids.append({"id": it["id"], "title": it["snippet"]["title"],
                                 "published_at": it["snippet"].get("publishedAt"),
                                 "privacy": it["status"]["privacyStatus"], "publish_at": it["status"].get("publishAt"),
                                 "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)),
                                 "comments": int(st.get("commentCount", 0))})
            sc = d.setdefault("is_short", {})  # 公開後確認被當成 Shorts（/shorts/<id> 不會被轉去 /watch）
            from ..research import trends as _tr
            for v in vids:
                if v["privacy"] == "public" and sc.get(v["id"]) is None:
                    sc[v["id"]] = _tr.is_short(v["id"])
                v["is_short"] = sc.get(v["id"])
            best = {b["id"]: b for b in d.setdefault("best", {}).get(code, [])}  # 最佳紀錄：歷來觀看最高的 10 支
            for v in vids:
                if v["privacy"] == "public":
                    best[v["id"]] = {k: v[k] for k in ("id", "title", "views", "likes", "comments", "published_at")}
            d["best"][code] = sorted(best.values(), key=lambda b: -b["views"])[:10]
            info["recent"] = sorted(vids, key=lambda v: v.get("publish_at") or v.get("published_at") or "", reverse=True)
            info["updated"] = dt.datetime.now().isoformat(timespec="seconds")
            d["channels"][code] = info
            log(f"{channels.channel(code).get('name', code)}：訂閱 {info['subs']}，總觀看 {info['views']}")
        except Exception as e:
            d["channels"].setdefault(code, {})["error"] = f"{type(e).__name__}: {e}"[:300]
            log(f"{code} 頻道數據失敗：{type(e).__name__}: {e}")
    d["updated"] = dt.datetime.now().isoformat(timespec="seconds")
    _save(d)
    return d


def ypp_progress(info):
    """營利門檻進度（0–1）。"""
    out = {}
    for tier, need in YPP.items():
        out[tier] = {"subs": min(1, info.get("subs", 0) / need["subs"]),
                     "shorts_views_90d": min(1, info.get("shorts_views_90d", 0) / need["shorts_views_90d"])}
    return out


def view():
    """控制台「頻道」分頁要的全部資料。"""
    from ..engine import channels, jobs
    d = load()
    cfg = channels.config().get("channels") or {}
    busy = {(j.get("args") or {}).get("scene") for j in jobs.work() if j["state"] in ("queued", "running")}
    out = []
    for code in channels.managed():
        info = d["channels"].get(code) or {}
        nxt = [t.isoformat(timespec="minutes") for t, _ in channels.slot_times(code) if t.timestamp() > time.time()][:4]
        queued = [{"scene": (j.get("args") or {}).get("scene"), "state": j["state"], "id": j["id"]} for j in jobs.work()
                  if (j.get("publish") or {}).get("channel") == code and j["state"] in ("queued", "running")]
        lf = bool((cfg[code].get("longform") or {}).get("enabled"))
        out.append({"code": code, "name": cfg[code].get("name", code), "per_day": cfg[code].get("per_day"), "longform": lf,
                    "paused": bool(cfg[code].get("paused")),
                    "slots_et": cfg[code].get("slots"), "next_slots": nxt, "stats": info,
                    "ypp": ypp_progress(info), "bank": [] if lf else channels.bank(code, busy=busy), "queued": queued,
                    "published": [p for p in channels.published() if p["channel"] == code][-10:],
                    "best": (d.get("best") or {}).get(code, []), "trends": _trend_view(code)})
    return {"updated": d.get("updated"), "channels": out, "ypp": YPP, "new_rules_from": NEW_RULES_FROM}


def _trend_view(code):
    """最新一次爆款趨勢的摘要（控制台用）。"""
    from ..research import trends
    r = trends.latest(code)
    if not r:
        return None
    an = r["analysis"]
    return {"date": r["date"], "n": an["n"], "len_top": an["len_top"], "seconds_top_median": an["seconds_top_median"],
            "features": an["features"], "top": [{k: v.get(k) for k in ("title", "url", "views", "multiple", "seconds")}
                                                for v in an["top"][:5]],
            "rising": [{k: v.get(k) for k in ("title", "url", "per_day", "seconds")} for v in an["rising"][:5]],
            "ours": sorted(({"scene": k, **o} for k, o in r["ours"].items()), key=lambda o: o.get("score") or 0),
            "advice": r.get("advice")}


def night_summary(hours=26):
    """日報的「昨晚做片」段：每支排程片的最後結果（上傳網址／等配額補傳／品管沒過），以及自動修了什麼。"""
    import datetime as dt
    from ..engine import jobs, channels
    from ..pipeline import repair
    since = (dt.datetime.now() - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
    mk = [j for j in jobs.work() if j["kind"] == "make" and (j.get("created") or "") >= since
          and str(j.get("source", "")).startswith("nightly:")]
    if not mk:
        return []
    last = {}
    for j in mk:  # 同一支片型重做過的，看最後一次
        last[(j["source"], (j.get("args") or {}).get("scene"))] = j
    fixes = {}
    for r in repair.recent(hours):
        fixes.setdefault(r.get("scene"), []).append(r)
    lines = ["\n🎬 昨晚做片（品管沒過會自動修、重做，過了才上傳）"]
    ok = 0
    for (src, sid), j in sorted(last.items()):
        code = src.split(":", 1)[1]
        name = (channels.channel(code) or {}).get("name", code)
        pb = j.get("published") or {}
        if j["state"] in ("queued", "running"):
            res = "還在做"
        elif pb.get("ok"):
            ok += 1
            at = pb.get("publish_at")
            when = (dt.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone().strftime("，台灣 %m/%d %H:%M 公開")
                    if at else "")
            res = f"✅ 已上傳{when}：{pb.get('url')}"
        elif "配額" in (pb.get("error") or ""):
            res = "⏳ 做好了、品管全過，配額不夠：太平洋時間午夜（台灣 16:00）後自動補傳"
        else:
            res = f"❌ 沒上傳：{(pb.get('error') or j.get('error') or '原因不明')[:80]}"
        lines.append(f"• {name}｜{sid}：{res}")
        for f in fixes.get(sid, []):
            lines.append(f"   🔧 {'修好' if f.get('fixed') else '沒修好'}：{f.get('summary', '')[:120]}"
                         + (f"（commit {f['commit'][:7]}）" if f.get("commit") else ""))
    lines.append(f"共 {len(last)} 支，上傳 {ok} 支")
    return lines


def daily_report():
    """Telegram 日報文字。"""
    v = view()
    lines = ["📊 三頻道日報"]
    try:
        lines += night_summary()
    except Exception as e:  # 日報其他部分照樣要發
        lines.append(f"\n⚠️ 昨晚做片結果讀不到：{type(e).__name__}: {e}")
    longs = [c["code"] for c in v["channels"] if c["longform"]]
    for c in v["channels"]:
        s = c["stats"]
        lines.append(f"\n【{c['name']}】訂閱 {s.get('subs', '?')}、總觀看 {s.get('views', '?')}、"
                     f"90 天 Shorts 觀看 {s.get('shorts_views_90d', '?')}")
        for r in (s.get("recent") or [])[:3]:
            lines.append(f"• {r['title'][:40]}：{r['views']} 觀看／{r['likes']} 讚／{r['comments']} 留言")
        for r in s.get("recent") or []:
            if r.get("is_short") is False and not c["longform"]:
                lines.append(f"⚠️ 「{r['title'][:40]}」沒有被當成 Shorts（檢查是不是直式、3 分鐘內）")
        fams = len({b.split(":")[0] for b in c["bank"]})   # 同一個場景一晚只排 1 支，看的是不同場景數
        if c["longform"]:
            lines.append("🎬 " + longform_line(c["code"]))
            from ..pipeline import teaser
            if c["code"] != longs[0]:
                continue                                 # 預告的提醒包含所有長片頻道，只講一次
            if teaser.missing():
                lines.append(f"⚠️ 還沒做直式預告的長片：{'、'.join(t[:40] for t in teaser.missing())}")
            if teaser.related():
                lines.append(f"⚠️ 預告還沒設「相關影片」：{'、'.join(r['title'][:40] for r in teaser.related())}（在 Claude App 看「預告相關影片」任務，多半是內建瀏覽器的 YouTube 登出了）")
        elif c.get("paused"):
            lines.append("⏸ 這個頻道在控制台暫停中，每晚不排片")
        else:
            lines.append(f"{'⚠️ ' if fams < c['per_day'] else ''}片庫剩 {fams} 個不同場景（每晚要 {c['per_day']} 支）")
            try:
                from ..engine import direction
                tip = direction.report_line(c["code"])
            except Exception as e:
                tip = f"⚠️ 題材方向讀不到：{type(e).__name__}: {e}"
            if tip:
                lines.append(tip)
    try:
        from ..engine import watch
        lines += watch.report_lines()
    except Exception as e:
        lines.append(f"\n⚠️ 公開確認讀不到：{type(e).__name__}: {e}")
    try:
        from ..engine import reels
        lines += reels.report_lines()
    except Exception as e:
        lines.append(f"\n⚠️ IG 狀況讀不到：{type(e).__name__}: {e}")
    from . import copylab
    if copylab.summary():
        lines += ["", copylab.summary()]
    lines += task_alerts()
    return "\n".join(lines)


def longform_line(code, now=None):
    """日報的長片進度：上一支、下一個空的公開時段（不到一天還沒片就警告）、現在做到哪一步。"""
    import datetime as dt
    from ..pipeline import longform
    from ..engine import channels
    fmt = (channels.channel(code).get("longform") or {}).get("format", "compare")
    path = longform.CURRENT if fmt == "compare" else os.path.join(longform.DATA, "story-current.json")
    h, cur = longform.history(fmt), longform._load(path) or {}
    last = f"已上架 {len(h)} 支長片，最近一支「{h[-1]['title'][:40]}」" if h else "還沒有上架的長片"
    if not channels.on_hold(code):
        n = len(channels.channel(code).get("slot_days") or [])
        at, _ = channels.next_slot(code)
        if n and at:
            left = dt.datetime.fromisoformat(at.replace("Z", "+00:00")) - (now or dt.datetime.now().astimezone())
            when = dt.datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone().strftime("%m-%d %H:%M")
            last += f"；每週固定 {n} 支，下一個空的公開時段是台灣 {when}（剩 {left.total_seconds() / 3600:.0f} 小時）"
            if left < dt.timedelta(hours=24):
                last += "⚠️ 可能趕不上"
    return last + (f"；製作中：{cur.get('title') or cur.get('id')}（{cur.get('stage', '?')}）" if cur else "；下一支還沒開始")


def task_alerts(now=None):
    """Claude App 的每日排程任務（做新場景）超過 26 小時沒有跑完的紀錄：片庫會斷，日報要講。"""
    import datetime as dt
    from ..panel import automap
    now, out, runs = now or dt.datetime.now(), [], automap.task_runs()
    for task, zh in (("shorts-daily-new-scene", "做新場景"), ("shorts-daily-long-compare", "做長片"), ("english-daily-story", "做英文故事")):
        r = runs.get(task)
        if not r:
            out.append(f"⚠️ 「{zh}」還沒有跑完的紀錄：Claude App 要開著它才會跑")
        elif now - dt.datetime.fromisoformat(r["at"]) > dt.timedelta(hours=26):
            out.append(f"⚠️ 「{zh}」上次跑完是 {r['at'][5:16].replace('T', ' ')}，超過一天了：確認 Claude App 開著")
        elif not r.get("ok"):
            out.append(f"⚠️ 「{zh}」上次沒做成：{(r.get('note') or '看 Claude App 該任務')[:100]}")
    for task in ("shorts-weekly-trend-review", "ai-studio-weekly-upgrade-scan"):   # 每週一；12-28 是第一次會留紀錄
        r = runs.get(task)
        if now >= dt.datetime(2026, 12, 29) and (not r or now - dt.datetime.fromisoformat(r["at"]) > dt.timedelta(days=8)):
            out.append(f"⚠️ 「{automap.TASK_ZH[task]}」這週沒有跑完的紀錄：確認 Claude App 開著")
    return ["\n🤖 排程"] + out if out else []
