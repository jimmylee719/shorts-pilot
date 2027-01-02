"""上傳之後的確認（使用者 2027-01-02：沒有上傳成功要通知我）。引擎每 30 分鐘跑一次。

上傳成功不等於觀眾看得到：YouTube 可能處理失敗、拒絕影片，或時間到了沒有真的公開。這裡到 YouTube 讀回每支片的實際狀態，
有問題用 Telegram 通知，同一件事只講一次，好了再講一次。只讀、不改影片：使用者自己取消公開或刪掉的片，不能被改回去。
"""
import datetime as dt
import os

from ..paths import DATA
from . import channels

STATE = os.path.join(DATA, "watch.json")
GRACE = dt.timedelta(minutes=10)        # 公開時間過了多久還沒公開才算有問題
STUCK = dt.timedelta(hours=3)           # 傳上去多久還沒處理完才算卡住
KEEP = dt.timedelta(hours=48)           # 公開後看兩天就不再看
API_TRIES = 4                           # 連線失敗連續幾次（約 2 小時）才通知；授權失效這類錯誤馬上通知


def _utc(s):
    t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.astimezone()


def recent(now):
    """還沒公開的，和公開不到兩天的。{頻道: [上架紀錄]}"""
    out = {}
    for p in channels.published():
        if p.get("video_id") and p.get("publish_at") and _utc(p["publish_at"]) > now - KEEP:
            out.setdefault(p["channel"], []).append(p)
    return out


def problem(p, item, now):
    """這支片現在有什麼問題（沒有就回傳空字串）。item＝videos.list 的一筆，查不到是 None。"""
    if item is None:
        return "在 YouTube 上找不到（被刪除或被移除）"
    s, proc = item.get("status") or {}, (item.get("processingDetails") or {}).get("processingStatus")
    up, seen = s.get("uploadStatus"), s.get("privacyStatus")
    if up == "rejected":
        return f"被 YouTube 拒絕：{s.get('rejectionReason') or '沒有說明'}"
    if up in ("failed", "deleted") or proc in ("failed", "terminated"):
        return f"YouTube 處理失敗：{s.get('failureReason') or up or proc}"
    if _utc(p["publish_at"]) <= now - GRACE:
        return "" if seen == "public" else f"公開時間過了還沒公開（現在是「{ {'private': '私人', 'unlisted': '不公開'}.get(seen, seen) }」）"
    if seen == "private" and not s.get("publishAt") and _utc(p["publish_at"]) > now:
        return "排程公開的時間不見了，時間到不會自己公開"
    if up == "uploaded" and p.get("uploaded") and _utc(p["uploaded"]) < now - STUCK:
        return "傳上去超過 3 小時，YouTube 還沒處理完"
    return ""


def fetch(code, ids):
    """{影片 ID: videos.list 的一筆}；查不到的不會出現。"""
    from ..analytics import quota
    from ..publish import youtube as yt
    got, client = {}, yt._client(code)
    for i in range(0, len(ids), 50):
        quota.spend("videos.list", channel=code)
        r = client.videos().list(part="snippet,status,processingDetails", id=",".join(ids[i:i + 50])).execute()
        got.update({x["id"]: x for x in r.get("items") or []})
    return got


def tick(now=None, log=print, get=fetch):
    """回傳要通知的文字。"""
    from ..publish import youtube as yt
    now = now or dt.datetime.now(dt.timezone.utc)
    st, out, rows = channels._load(STATE, {}), [], recent(now)
    old, api = st.get("videos") or {}, st.get("api") or {}
    new = {}
    for code, ps in rows.items():
        name = channels.channel(code).get("name", code)
        try:
            got = get(code, [p["video_id"] for p in ps])
        except Exception as e:
            new.update({p["video_id"]: old[p["video_id"]] for p in ps if p["video_id"] in old})
            a = api.get(code) or {"count": 0}
            a["count"] += 1
            log(f"確認公開 {code}：讀不到 YouTube（第 {a['count']} 次）：{type(e).__name__}: {e}")
            if not a.get("told") and (not yt.is_transient(e) or a["count"] >= API_TRIES):
                a["told"] = True
                out.append(f"⚠️ 連不上 {name} 的 YouTube，沒辦法確認影片有沒有公開，這段時間的上傳可能也會失敗\n{type(e).__name__}: {str(e)[:200]}")
            api[code] = a
            continue
        if (api.pop(code, None) or {}).get("told"):
            out.append(f"✅ {name} 的 YouTube 連線恢復了")
        for p in ps:
            vid, item = p["video_id"], got.get(p["video_id"])
            bad, before = problem(p, item, now), (old.get(vid) or {}).get("problem") or ""
            title = ((item or {}).get("snippet") or {}).get("title") or (old.get(vid) or {}).get("title") or p.get("scene")
            live = not bad and _utc(p["publish_at"]) <= now
            new[vid] = {"channel": code, "title": title, "problem": bad, "live": live, "publish_at": p["publish_at"]}
            if bad and bad != before:
                when = _utc(p["publish_at"]).astimezone().strftime("%m/%d %H:%M")
                out.append(f"⚠️ 影片有問題：{title}\n{name}，台灣 {when} 公開\n{bad}\nhttps://youtube.com/watch?v={vid}\n（如果是你自己改的，不用理會）")
            elif before and not bad:
                out.append(f"✅ 影片恢復正常：{title}（{name}）")
    channels._save(STATE, {"videos": new, "api": api, "checked": now.isoformat(timespec="seconds")})
    return out


def report_lines(now=None):
    """日報用：過去一天公開的有沒有都真的公開、還沒解決的問題、還在等重傳的長片。"""
    from ..pipeline import longform
    now, st = now or dt.datetime.now(dt.timezone.utc), channels._load(STATE, {})
    vs, out = list((st.get("videos") or {}).values()), []
    done = [v for v in vs if v.get("live") and _utc(v["publish_at"]) > now - dt.timedelta(hours=24)]
    if done:
        out.append(f"✅ 過去一天公開 {len(done)} 支，都到 YouTube 確認過真的公開了")
    out += [f"⚠️ {v['title'][:40]}：{v['problem']}" for v in vs if v.get("problem")]
    out += [f"⚠️ 長片還沒傳成功：{p['title'][:40]}（{'會自動重試' if p.get('retry') else '要處理'}）：{p['error'][:80]}" for _, p in longform.pending()]
    if st.get("checked") and now - _utc(st["checked"]) > dt.timedelta(hours=3):
        out.append("⚠️ 超過 3 小時沒有確認影片狀態")
    return ["\n🔎 公開確認"] + out if out else []
