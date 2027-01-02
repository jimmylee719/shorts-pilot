"""IG 自動經營：每個頻道配一個 IG 帳號，照自己的時段把 YouTube 已公開的短片排成 Reels（透過 Buffer）。

- 設定在 channels.yaml 每個頻道的 instagram（auto、slots、days、skip）；帳號綁定在 settings.yaml（publish/instagram.py）。
- 不另外生成影音：只挑已公開滿 LAG 的成品，觀看數高的先發，同一個場景只發一支。
- instagram.cards（英文故事）：每集一組文法小卡（pipeline/storycards.py），長片公開後在自己的日子發，和 Reels 不同天。
- 每個帳號只先排 AHEAD 支，讓後面的能用最新的觀看數來挑，也不會碰到 Buffer 免費版一次 10 支的上限。
- 發送失敗自動重排，最多 TRIES 次；帳號斷線一天通知一次。
"""
import datetime as dt
import glob
import json
import os

from .. import paths
from ..publish import instagram as ig
from . import channels

LAG = dt.timedelta(hours=20)
LEAD = dt.timedelta(minutes=30)
AHEAD, TRIES = 2, 3


def conf(code):
    return channels.channel(code).get("instagram") or {}


def _utc(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def folders():
    """{YouTube 影片 ID: 成品資料夾}。"""
    out = {}
    for p in glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "youtube.json")):
        vid = (channels._load(p, {}) or {}).get("id")
        if vid:
            out[vid] = os.path.dirname(os.path.dirname(p))
    return out


def record_path(ep):
    return os.path.join(ep, "工作檔", "instagram.json")


def records(code):
    """這個帳號排過的：[(成品資料夾, 紀錄)]，照時間排。"""
    out = []
    for p in glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "instagram.json")):
        r = channels._load(p, {})
        if r.get("channel") == code:
            out.append((os.path.dirname(os.path.dirname(p)), r))
    return sorted(out, key=lambda x: x[1]["due_at"])


def _family(scene):
    """同一個場景的變化版算同一個；長片預告跟著那支長片。"""
    return scene.split(":")[0]


def candidates(code, now=None):
    """還能發的成品，觀看數高的在前：[(片型, 成品資料夾)]。"""
    from ..analytics import chanstats
    now = now or dt.datetime.now(dt.timezone.utc)
    stats = {v["id"]: v for v in (chanstats.load()["channels"].get(code) or {}).get("recent") or []}
    where, skip = folders(), tuple(conf(code).get("skip") or ())
    sent = {ep for ep, _ in records(code)}
    items = [p for p in channels.published() if p.get("channel") == code]
    used = {_family(p["scene"]) for p in items if where.get(p["video_id"]) in sent}
    best = {}
    for p in items:
        ep, st, fam = where.get(p["video_id"]), stats.get(p["video_id"]) or {}, _family(p["scene"])
        if (not ep or not p.get("publish_at") or _utc(p["publish_at"]) > now - LAG or fam in used
                or (skip and p["scene"].startswith(skip)) or st.get("privacy") == "private"
                or channels._load(os.path.join(ep, "工作檔", "ig-failed.json"), {}).get("count", 0) >= TRIES
                or not os.path.exists(os.path.join(ep, "final_9x16.mp4"))):
            continue
        v = st.get("views", 0)
        if fam not in best or v > best[fam][0]:
            best[fam] = (v, p["scene"], ep)
    return [(s, ep) for _, s, ep in sorted(best.values(), key=lambda x: -x[0])]


def card_candidates(code, now=None):
    """還能發的小卡，舊的先：[(代號, 成品資料夾)]。那集長片公開了才發。"""
    now, out = now or dt.datetime.now(dt.timezone.utc), []
    live = {p["scene"] for p in channels.published() if p.get("channel") == code and p.get("publish_at") and _utc(p["publish_at"]) <= now}
    for p in sorted(glob.glob(os.path.join(paths.SOCIAL_HOME, "20*", "*", "工作檔", "cards.json"))):
        work, d = os.path.dirname(p), channels._load(p, {})
        if (d.get("channel") == code and d.get("film") in live and not os.path.exists(os.path.join(work, "instagram.json"))
                and channels._load(os.path.join(work, "ig-failed.json"), {}).get("count", 0) < TRIES):
            out.append((f"{d['film']}:cards", os.path.dirname(work)))
    return out


def slots(code, now=None, days=10, c=None):
    """接下來的時段（美東時間寫、回傳帶時區的 datetime）。"""
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(channels.ET)
    c, out = conf(code) if c is None else c, []
    for add in range(days):
        day = now.date() + dt.timedelta(days=add)
        if c.get("days") and channels.WEEK[day.weekday()] not in c["days"]:
            continue
        use = c.get("slots") or []
        if c.get("one_a_day_until") and day.isoformat() < str(c["one_a_day_until"]):
            use = use[-1:]                          # 新帳號先每天 1 支；另一個時段照樣留著，別的頻道不會搬過來
        for s in use:
            t = dt.datetime.combine(day, dt.time(*map(int, s.split(":"))), tzinfo=channels.ET)
            if t >= now + LEAD:
                out.append(t)
    return sorted(out)


def open_slots(code, now=None, c=None):
    """接下來 AHEAD 個時段裡還空著的（前後 3 小時內已經排了一支就算有人）。"""
    due = [_utc(r["due_at"]) for _, r in records(code)]
    return [t for t in slots(code, now, c=c)[:AHEAD] if all(abs(t - d) > dt.timedelta(hours=3) for d in due)]


def cover_ms(scene):
    """封面用那支片自己的封面秒數。"""
    if ":teaser" in scene:
        return 1600
    if scene.endswith(":cards"):
        return None
    from ..pipeline import scene as sc
    at = (sc.templates().get(scene) or {}).get("cover_at")
    return None if at is None else int(float(at) * 1000)


def _once_a_day(code, now):
    st = channels._load(channels.STATE, {})
    if (st.get("ig_alert") or {}).get(code) == now.date().isoformat():
        return False
    st.setdefault("ig_alert", {})[code] = now.date().isoformat()
    channels._save(channels.STATE, st)
    return True


def check_sent(code, now, log=print):
    """時間到了的：讀回有沒有真的發出去。失敗就放回去重排，到 TRIES 次才放棄。回傳通知文字。"""
    out, name = [], channels.channel(code).get("name", code)
    for ep, r in records(code):
        if r.get("status") == "sent" or _utc(r["due_at"]) > now:
            continue
        r = ig.refresh(ep)
        if r["status"] == "sent":
            out.append(f"📸 IG 發出去了：{name} @{r['username']}\n{os.path.basename(ep)}\n{r.get('url') or '（Buffer 還沒給連結）'}")
        elif r["status"] == "error":
            p = os.path.join(ep, "工作檔", "ig-failed.json")
            d = channels._load(p, {"count": 0, "errors": []})
            d = {"count": d["count"] + 1, "errors": d["errors"] + [{"at": now.isoformat(), "error": r.get("error"), "post_id": r["post_id"]}]}
            channels._save(p, d)
            os.remove(record_path(ep))          # 紀錄留在 ig-failed.json；拿掉才排得進下一個時段
            log(f"IG {code}：{os.path.basename(ep)} 發送失敗（第 {d['count']} 次）：{r.get('error')}")
            out.append(f"⚠️ IG 沒發成功：{name}，{os.path.basename(ep)}\n{r.get('error') or '沒有說明'}\n"
                       + ("試了 3 次，這支不再發，換下一支。" if d["count"] >= TRIES else "會自動重排到下一個時段。"))
    return out


def snapshot(code, now):
    """公開滿 72 小時的存一次數據，每週分析用（齡期一樣才能比）。"""
    from ..analytics import iglab
    for ep, r in records(code):
        if r.get("status") == "sent" and r.get("sent_at") and not r.get("m72") and _utc(r["sent_at"]) <= now - iglab.AGE:
            m = ig.metrics(r["post_id"])
            if m.get("reach"):
                channels._save(record_path(ep), {**r, "m72": m, "m72_at": now.isoformat()})


def tick(now=None, log=print):
    """引擎每 30 分鐘呼叫：每個綁定的帳號各自讀回結果、把空的時段補滿。回傳要通知的文字。"""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for code in ig.accounts():
        name = channels.channel(code).get("name", code)
        try:
            out += check_sent(code, now, log)
            snapshot(code, now)
            if not conf(code).get("auto") or channels.channel(code).get("paused") or not ig.settings.public_allowed():
                continue
            todo = [(t, candidates) for t in open_slots(code, now)]
            todo += [(t, card_candidates) for t in (open_slots(code, now, conf(code)["cards"]) if conf(code).get("cards") else [])]
            pools = {f: f(code, now) for f in {f for _, f in todo}}
            for t, f in todo:
                pool = pools[f]
                while pool:
                    sid, ep = pool.pop(0)
                    try:
                        ig.schedule(ep, t, code, cover_ms(sid), name, log)
                    except ig.BadEpisode as e:
                        log(f"IG {code}：{sid} 不能發，換下一支：{e}")
                        continue
                    log(f"IG {code}：{sid} 排在 {t.astimezone():%m-%d %H:%M}")
                    break
        except ig.InstagramError as e:
            log(f"IG {code}：{e}")
            if _once_a_day(code, now):
                out.append(f"⚠️ IG {name} 這次沒排成：{e}\n每 30 分鐘會自動再試；同一天不重複通知。")
        except OSError as e:                    # 斷線：下一輪再試（requests 的錯誤也是 OSError）
            log(f"IG {code} 連不上，下一輪再試：{type(e).__name__}")
    return out


def plan_text(now=None):
    lines = []
    for code, c in (channels.config().get("channels") or {}).items():
        if not c.get("instagram"):
            continue
        acct = ig.accounts().get(code)
        lines.append(f"\n【{c.get('name', code)}】" + (f"@{acct['username']}" if acct else "還沒綁定 IG 帳號")
                     + ("" if c["instagram"].get("auto") else "（自動排程還沒開）"))
        for _, r in records(code):
            if r.get("status") != "sent":
                lines.append(f"  已排 {_utc(r['due_at']).astimezone():%m-%d %H:%M} {r['text'].splitlines()[0][:50]}")
        pool = candidates(code, now)
        for t, (sid, _) in zip(open_slots(code, now), pool):
            lines.append(f"  預計 {t.astimezone():%m-%d %H:%M} {sid}")
        lines.append(f"  可以發的還有 {len(pool)} 支")
        if c["instagram"].get("cards"):
            pool = card_candidates(code, now)
            lines += [f"  預計 {t.astimezone():%m-%d %H:%M} {sid}" for t, (sid, _) in zip(open_slots(code, now, c["instagram"]["cards"]), pool)]
            lines.append(f"  可以發的小卡還有 {len(pool)} 組")
    return "\n".join(lines).strip()


def report_lines(now=None):
    """日報的 IG 段：昨天發了幾支、下一支什麼時候、還有幾支可以發。沒綁定的帳號不列。"""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for code, acct in ig.accounts().items():
        rec = records(code)
        sent = [r for _, r in rec if r.get("status") == "sent" and r.get("sent_at") and _utc(r["sent_at"]) > now - dt.timedelta(hours=24)]
        nxt = next((r for _, r in rec if _utc(r["due_at"]) > now), None)
        line = f"• @{acct['username']}：昨天發 {len(sent)} 支"
        line += f"，下一支台灣 {_utc(nxt['due_at']).astimezone():%m-%d %H:%M}" if nxt else "，目前沒有排著的"
        line += f"，可以發的還有 {len(candidates(code, now))} 支" if conf(code).get("auto") else "（自動排程還沒開）"
        out.append(line)
    return ["\n📸 Instagram"] + out if out else []
