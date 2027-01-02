"""長片（16:9）：品管與上傳。和每晚的 Shorts 流程分開（2026-12-24 使用者認可「繞地球一圈」，要上傳、下一支要越來越好）。

長片由 Claude App 的排程任務照 .claude/skills/long-compare/SKILL.md 做，這裡只負責最後一關：
資料夾（社群經營/日期/主題）要有 final_16x9.mp4、cover.jpg、工作檔/longform.json、工作檔/review.json、工作檔/subs.zh-Hant.srt。

longform.json：id（場景代號）、title、description、tags、subjects（每位選手 {name, value, kind, source}）、
              narration（每段 {start, end, text, heard}；heard＝成片混音聽寫出來的字）
review.json：scores（評審各項 0–100，至少有 SCORES 那幾項）、cover（封面縮成手機大小的分數，見 cover.py）、user_approved（使用者看過說可以才寫 true）、note

「越來越好」是程式擋的：評審分數要到門檻，模型、動作要高過以前最高分，其他項目不能比以前最高分低。
"""
import datetime as dt
import json
import os
import re
import subprocess

from ..paths import DATA

HISTORY = os.path.join(DATA, "longform.json")     # 上架過的長片和評審分數
CURRENT = os.path.join(DATA, "longform-current.json")   # 製作中的那一支做到哪一步（排程每天接著做）
PENDING = "upload-pending.json"                   # 工作檔/ 裡：沒傳成功的紀錄，引擎看它重試
SCORES = {"model": "模型精細度", "motion": "動作流暢", "light": "材質與光", "framing": "構圖", "clarity": "看得懂"}
BETTER = ("model", "motion")                      # 這兩項每一支都要更高（使用者 2026-12-24）；其他項不能退步
MIN_AVG, CAP = 70, 85                             # 平均門檻（和新場景一樣 70）；上一支已經到 85 分的項目，只要維持 85 以上
KINDS = {"REAL", "FICTION", "VIRTUAL", "INSIDE YOU", "SIMULATION"}


def _load(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def history(fmt="compare"):
    """上架過的長片。英文故事（pipeline/story.py）另外算，分數不和 3D 比較片互比；fmt=None＝全部。"""
    return [f for f in _load(HISTORY, []) if fmt in (None, f.get("format", "compare"))]


def best_scores(films, scores=SCORES):
    """以前上架的長片，每一項的最高分（使用者 2026-12-24：分數只能更高或相等）。"""
    return {"scores": {k: max(v) for k in scores
                       if (v := [f["scores"][k] for f in films if isinstance((f.get("scores") or {}).get(k), (int, float))])}}


def review_problems(review, last=None, scores=SCORES, better=BETTER, min_avg=MIN_AVG):
    """評審關卡：last＝best_scores(以前的長片)。回傳沒過的原因（空＝過）。使用者親自看過認可的直接過。"""
    if review.get("user_approved") is True:
        return []
    s = review.get("scores") or {}
    miss = [scores[k] for k in scores if not isinstance(s.get(k), (int, float))]
    if miss:
        return [f"評審沒打分：{'、'.join(miss)}"]
    out, avg = [], sum(s[k] for k in scores) / len(scores)
    if avg < min_avg:
        out.append(f"評審平均 {avg:.0f}，要 {min_avg} 以上")
    for k in scores:
        old = ((last or {}).get("scores") or {}).get(k)
        if old is None or (old >= CAP and s[k] >= CAP):
            continue
        if k in better and s[k] <= old:
            out.append(f"{scores[k]} {s[k]}，沒有比以前最高（{old}）好")
        elif s[k] < old:
            out.append(f"{scores[k]} {s[k]}，比以前最高（{old}）低")
    return out


def _words(t):
    """比對旁白用：數字寫法不同（16／sixteen）不算錯，只比英文字。"""
    from .longform_num import NUM
    return [w for w in re.findall(r"[a-z']+", re.sub(r"[-’]", " ", t.lower())) if w not in NUM]


def narration_problems(rows, seconds):
    import difflib
    out = []
    if not rows:
        return ["沒有旁白比對（longform.json 的 narration）"]
    for n, r in enumerate(rows, 1):
        if not 0 <= r["start"] < r["end"] <= seconds + 0.1:
            out.append(f"第 {n} 段時間不對")
        elif n > 1 and r["start"] < rows[n - 2]["end"] - 0.05:
            out.append(f"第 {n} 段和前一段重疊")
        ratio = difflib.SequenceMatcher(None, _words(r["text"]), _words(r.get("heard") or "")).ratio()
        if ratio < 0.7:
            out.append(f"第 {n} 段聽寫只有 {ratio:.0%} 相符：{(r.get('heard') or '')[:50]}")
    return out


def _probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "json", path],
                       capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def _filters(path):
    """一次跑完停格、黑畫面、音量、靜音（畫面和聲音分兩個 ffmpeg 同時跑）。"""
    def go(*a):
        return subprocess.Popen(["ffmpeg", "-hide_banner", "-nostats", "-i", path, *a, "-f", "null", "-"],
                                stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    v = go("-an", "-vf", "scale=480:-1,freezedetect=n=0.0005:d=0.5,blackdetect=d=0.2")
    a = go("-vn", "-af", "ebur128=peak=true,silencedetect=n=-45dB:d=2.5")
    return v.communicate()[1], a.communicate()[1]


def qc(ep):
    """回傳 [{check, ok, detail}] 並寫進 工作檔/qc.json。"""
    work = os.path.join(ep, "工作檔")
    if _load(os.path.join(work, "longform.json"), {}).get("format") == "story":
        from . import story
        return story.qc(ep)
    video, cover = os.path.join(ep, "final_16x9.mp4"), os.path.join(ep, "cover.jpg")
    meta, review = _load(os.path.join(work, "longform.json"), {}), _load(os.path.join(work, "review.json"), {})
    rows = []

    def add(check, ok, detail=""):
        rows.append({"check": check, "ok": bool(ok), "detail": str(detail)})

    p = _probe(video) if os.path.exists(video) else {}
    st = {s.get("codec_type"): s for s in p.get("streams") or []}
    sec = float((p.get("format") or {}).get("duration") or 0)
    vs = st.get("video") or {}
    w, h = vs.get("width") or 0, vs.get("height") or 0
    num, den = (int(x) for x in (vs.get("r_frame_rate") or "0/1").split("/"))
    add("畫面規格", w >= 1920 and w * 9 == h * 16 and num / (den or 1) >= 59, f"{w}×{h} {num / (den or 1):.0f} fps（要 16:9、1080p 以上、60 fps）")
    add("片長", 150 <= sec <= 1200, f"{sec:.0f} 秒（要 150–1200）")
    if p and st.get("audio"):
        ve, ae = _filters(video)
        add("沒有停格", "freeze_start" not in ve, " ".join(re.findall(r"freeze_start: ([\d.]+)", ve)[:5]))
        add("沒有黑畫面", "black_start" not in ve, " ".join(re.findall(r"black_start:([\d.]+)", ve)[:5]))
        i, tp = re.findall(r"I:\s+(-?[\d.]+) LUFS", ae), re.findall(r"Peak:\s+(-?[\d.]+) dBFS", ae)
        i, tp = float(i[-1]) if i else -99, float(tp[-1]) if tp else 9
        add("音量", -16 <= i <= -13 and tp <= -1, f"{i} LUFS、真峰值 {tp} dBTP")
        add("沒有斷音", "silence_start" not in ae, " ".join(re.findall(r"silence_start: ([\d.]+)", ae)[:5]))
    else:
        add("畫面與聲音", False, "影片不在，或沒有聲音軌")
    bad = narration_problems(meta.get("narration") or [], sec)
    add("旁白對得上", not bad, "；".join(bad[:3]))
    subj = meta.get("subjects") or []
    bad = [s.get("name", "?") for s in subj if s.get("kind") not in KINDS or not (s.get("source") or "").strip()]
    add("每個數字有出處和分類", len(subj) >= 3 and not bad, f"{len(subj)} 項" + (f"；缺出處或分類：{'、'.join(bad)}" if bad else ""))
    t, d = (meta.get("title") or "").strip(), meta.get("description") or ""
    add("標題", 0 < len(t) <= 100, f"{len(t)} 字")
    add("說明有來源", 0 < len(d) <= 5000 and "sources" in d.lower() and "<" not in d + t and ">" not in d + t, f"{len(d)} 字")
    c = (_probe(cover).get("streams") or [{}])[0] if os.path.exists(cover) else {}
    add("封面", (c.get("width"), c.get("height")) == (1280, 720) and os.path.getsize(cover) < 2_000_000 if c else False, f"{c.get('width')}×{c.get('height')}")
    from .cover import gate
    bad = gate(work, review)
    add("封面在手機上看得清楚", not bad, "；".join(bad) or f"評審 {review.get('cover')}")
    from .qc import _srt_end
    srt = os.path.join(work, "subs.zh-Hant.srt")
    end = _srt_end(srt) if os.path.exists(srt) else None
    add("繁中字幕", end is not None and sec - 20 <= end <= sec + 0.1, f"最後一句到 {end}")
    past = [x for x in history() if x.get("id") != meta.get("id")]
    bad = review_problems(review, best_scores(past))
    add("評審（要比上一支好）", not bad, "；".join(bad) or ("使用者看過認可" if review.get("user_approved") is True else str(review.get("scores"))))
    os.makedirs(work, exist_ok=True)
    _save(os.path.join(work, "qc.json"), rows)
    return rows


def publish_json(meta, category):
    return {"youtube": {"title": meta["title"].strip(), "description": meta["description"], "tags": meta.get("tags") or [],
                        "categoryId": category, "privacyStatus": "private", "containsSyntheticMedia": True,
                        "selfDeclaredMadeForKids": False, "hasPaidProductPlacement": False,
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "sources": [s["source"] for s in meta.get("subjects") or []]}


def pending():
    """沒傳成功的長片 [(資料夾, 紀錄)]；retry＝斷線或配額不夠，引擎會自動重試。"""
    import glob
    from ..paths import SOCIAL_HOME
    out = []
    for path in sorted(glob.glob(os.path.join(SOCIAL_HOME, "20*", "*", "工作檔", PENDING))):
        ep = os.path.dirname(os.path.dirname(path))
        if not os.path.exists(os.path.join(ep, "工作檔", "youtube.json")) and (d := _load(path)):
            out.append((ep, d))
    return out


def _failed(ep, channel, title, e):
    """記下來並用 Telegram 通知。斷線、配額不夠的引擎會自動重試：只在第一次講，原因變了才再講。"""
    from ..engine import channels, jobs
    from ..publish import youtube as yt
    path = os.path.join(ep, "工作檔", PENDING)
    old, text = _load(path, {}), f"{type(e).__name__}: {e}"[:300]
    retry = yt.is_transient(e) or "配額" in str(e)
    _save(path, {"channel": channel, "title": title, "error": text, "retry": retry, "count": old.get("count", 0) + 1,
                 "at": dt.datetime.now().isoformat(timespec="seconds")})
    e.noted = True
    if not old or old.get("retry") != retry:
        jobs.add("notice", source="longform", notify=["telegram"],
                 text=f"⚠️ 長片沒有上傳成功：{title}\n{channels.channel(channel).get('name', channel)}\n{text}\n"
                      + ("會自動重試，傳好了再通知你。" if retry else "不會自動重試，需要處理。"))


def retry_uploads(log=print):
    """引擎每 30 分鐘呼叫：斷線或配額不夠沒傳成的長片再傳一次。傳成功的通知由 upload() 發。"""
    from ..analytics import quota
    for ep, d in pending():
        if not d.get("retry") or quota.remaining(d["channel"]) < quota.upload_cost():
            continue
        try:
            upload(ep, d["channel"], log)
        except Exception as e:
            log(f"長片重傳沒成功：{d['title']}：{type(e).__name__}: {e}")
            if not getattr(e, "noted", False):        # 上傳前就被擋（例如品管）：也要講
                _failed(ep, d["channel"], d["title"], e)


def upload(ep, channel, log=print):
    """同一時間只准一個上傳（排程場次和引擎重試可能撞在一起，會傳兩支一樣的）。"""
    import fcntl
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, "longform-upload.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        return _upload(ep, channel, log)


def _upload(ep, channel, log):
    """品管全過 → 私人上傳、排到下一個公開時段 → 記進上架紀錄（第一則留言、數據都靠它）→ 通知。"""
    from ..engine import channels, jobs
    from ..publish import youtube as yt
    if channels.on_hold(channel):
        raise yt.YouTubeError(f"頻道 {channel} 還沒正式開始（resources/channels.yaml 的 longform.hold），先不上傳")
    rows = qc(ep)
    for r in rows:
        log(f"{'✅' if r['ok'] else '❌'} {r['check']}：{r['detail']}")
    if not all(r["ok"] for r in rows):
        raise yt.YouTubeError("長片品管沒全過，不上傳")
    work = os.path.join(ep, "工作檔")
    meta, review = _load(os.path.join(work, "longform.json")), _load(os.path.join(work, "review.json"), {})
    if any(p.get("channel") == channel and p.get("scene") == meta["id"] for p in channels.published()):
        raise yt.YouTubeError(f"「{meta['id']}」已經在這個頻道上架過了")
    fmt = meta.get("format", "compare")
    if fmt != channels.channel(channel).get("longform", {}).get("format", "compare"):
        raise yt.YouTubeError(f"這支是 {fmt}，頻道 {channel} 不做這一種")
    at, slot = channels.next_slot(channel)
    if not at:
        raise yt.YouTubeError(f"頻道 {channel} 沒有設公開時段（resources/channels.yaml 的 slots）")
    _save(os.path.join(work, "publish.json"), publish_json(meta, channels.category(channel, "28")))
    try:
        rec = yt.upload(ep, at, channel, log)
    except Exception as e:
        _failed(ep, channel, meta["title"], e)
        raise
    if os.path.exists(os.path.join(work, PENDING)):
        os.remove(os.path.join(work, PENDING))
    channels.record(channel, meta["id"], rec["id"], at, slot)
    _save(HISTORY, history(None) + [{"id": meta["id"], "title": meta["title"], "format": fmt, **{k: meta[k] for k in ("focus", "theme") if meta.get(k)}, "scores": review.get("scores") or {},
                                 "uploaded": dt.datetime.now().isoformat(timespec="seconds")}])
    jobs.add("notice", source="longform", notify=["telegram"],
             text=f"🎬 長片上傳好了：{meta['title']}\n{channels.channel(channel).get('name', channel)}，美東 {slot} 公開\n{rec['url']}")
    return rec


def retry_covers(days=14, log=print, client=None):
    """封面因為頻道沒做手機驗證被拒（403）的長片：之後再試，使用者驗證完就會自己換上。回傳換好的標題。"""
    import glob
    from googleapiclient.http import MediaFileUpload
    from ..analytics import quota
    from ..engine import channels
    from ..paths import SOCIAL_HOME
    from ..publish import youtube as yt
    done, since = [], (dt.date.today() - dt.timedelta(days=days)).isoformat()
    for path in glob.glob(os.path.join(SOCIAL_HOME, "20*", "*", "工作檔", "youtube.json")):
        ep, rec = os.path.dirname(os.path.dirname(path)), _load(path, {})
        if (os.path.basename(os.path.dirname(ep)) < since or not str(rec.get("thumbnail") or "").startswith("失敗：HTTP 403")
                or not os.path.exists(os.path.join(ep, "final_16x9.mp4"))):
            continue
        code = next((p["channel"] for p in channels.published() if p.get("video_id") == rec.get("id")), None)
        if not code or quota.remaining(code) < quota.upload_cost() * 2:
            continue
        try:
            quota.spend("thumbnails.set", channel=code)
            (client or yt._client)(code).thumbnails().set(videoId=rec["id"], media_body=MediaFileUpload(
                os.path.join(ep, "cover.jpg"), mimetype="image/jpeg")).execute()
        except Exception as e:
            http = getattr(getattr(e, "resp", None), "status", None)
            log("封面補設還不行：頻道還沒做手機驗證（403）" if str(http) == "403" else f"封面補設失敗：{type(e).__name__}: {str(e)[:120]}")
            continue
        _save(path, {**rec, "thumbnail": "已設定"})
        done.append(rec.get("title") or os.path.basename(ep))
    return done
