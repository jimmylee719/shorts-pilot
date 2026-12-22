"""控制台「運作圖」：整套自動化每個環節「真的有沒有在跑」。

每一格的狀態都從實際紀錄算出來（工作清單、DATA 裡的檔案時間、上架紀錄、git 紀錄），不看設定檔說它「應該」會跑：
- run：現在正在跑
- ok：最近照時間跑過
- wait：已接上，但還沒輪到第一次（或還沒遇到需要它的情況）
- warn：有在跑，但結果有問題或對三頻道沒幫助
- off：沒開（只有設定、沒在運作）

Claude App 的排程任務（每天新片型、每天遊戲進度、每週趨勢檢討）不在這台引擎裡，App 沒有把執行紀錄寫到檔案，
所以看它們留下的成果（git commit、遊戲版本）判斷；時間表寫在 TASKS，改排程時要一起改。
"""
import datetime as dt
import json
import os
import subprocess

from ..paths import DATA, HOME

TASK_LOG = os.path.join(DATA, "task-runs.jsonl")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GAME = os.path.join(HOME, "Game", "wreck-sandbox")

# Claude App 排程任務（~/.claude/scheduled-tasks/<id>）：要 Claude App 開著、Mac 沒睡才會跑
TASKS = {
    "shorts-daily-new-scene": {"at": "08:30", "more": ["15:30", "19:30"], "days": "每天 3 次"},
    "shorts-daily-game-devlog": {"at": "13:00", "days": "每天"},
    "shorts-weekly-trend-review": {"at": "18:30", "days": "每週一"},
}


def record_task(task, note="", ok=True):
    """Claude App 排程任務跑完時記一筆（任務提示詞最後一步呼叫 shorts-pilot taskrun）。"""
    os.makedirs(DATA, exist_ok=True)
    row = {"task": task, "at": dt.datetime.now().isoformat(timespec="seconds"), "ok": ok, "note": note[:300]}
    with open(TASK_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def task_runs():
    """{任務代號: 最後一筆}"""
    out = {}
    try:
        with open(TASK_LOG, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                    out[r["task"]] = r
                except (ValueError, KeyError):
                    pass
    except OSError:
        pass
    return out


def _task_status(task, now):
    """(狀態, 最後時間, 說明)：沒有 taskrun 紀錄就是還沒自動跑過，不拿手動做的成果冒充。"""
    r = task_runs().get(task)
    if not r:
        return "wait", None, "排程還沒自動跑過（之前的成果是手動做的）。"
    t = dt.datetime.fromisoformat(r["at"])
    if not r.get("ok"):
        return "warn", t, "上次沒做成：" + (r.get("note") or "看 Claude App 該任務的紀錄")
    late = (now - t).days >= (8 if "weekly" in task else 2)
    return ("warn" if late else "ok"), t, ("上次：" + r["note"] if r.get("note") else "") + ("（太久沒跑了，Claude App 有開著嗎？）" if late else "")


def _mtime(path):
    try:
        return dt.datetime.fromtimestamp(os.path.getmtime(path))
    except OSError:
        return None


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _git(repo, *args):
    try:
        out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=5).stdout.strip()
        return out
    except (OSError, subprocess.SubprocessError):
        return ""


def _last_commit(repo, *args):
    """(時間, 標題)；沒有就 (None, None)。"""
    out = _git(repo, "log", "-1", "--format=%cI%x09%s", *args)
    if not out:
        return None, None
    when, _, subj = out.partition("\t")
    try:
        return dt.datetime.fromisoformat(when).astimezone().replace(tzinfo=None), subj
    except ValueError:
        return None, subj


def _fmt(t, now):
    if not t:
        return "還沒有紀錄"
    d = (now.date() - t.date()).days
    day = ("今天" if d == 0 else "昨天" if d == 1 else "明天" if d == -1 else f"{d} 天前" if 1 < d < 7
           else t.strftime("%m-%d"))
    return f"{day} {t:%H:%M}"


def _next_daily(now, hhmm, weekday=None):
    h, m = map(int, hhmm.split(":"))
    for add in range(8):
        day = now.date() + dt.timedelta(days=add)
        t = dt.datetime.combine(day, dt.time(h, m))
        if t > now and (weekday is None or day.weekday() == weekday):
            return t
    return None


def _jobs():
    from ..engine import jobs
    return jobs.all_jobs()


def _node(id, lane, title, when, status, last=None, nxt=None, detail="", brain=False, now=None):
    return {"id": id, "lane": lane, "title": title, "when": when, "status": status, "brain": brain,
            "last": _fmt(last, now) if last is not False else "", "next": _fmt(nxt, now).replace("還沒有紀錄", "") if nxt else "",
            "detail": detail}


def build(now=None):
    now = now or dt.datetime.now()
    from ..engine import channels, schedule
    all_jobs = _jobs()
    st = _load(os.path.join(DATA, "channels-state.json"), {})
    nodes = []

    # ---------- 想題材、做片型（Claude）----------
    _, subj = _last_commit(REPO, "--", "resources/scenes.yaml")
    stt, t, note = _task_status("shorts-daily-new-scene", now)
    ns = TASKS["shorts-daily-new-scene"]
    nxt = min((x for x in (_next_daily(now, h) for h in [ns["at"], *ns.get("more", [])]) if x), default=None)
    nodes.append(_node("newscene", "idea", "每天找熱門題材、做新場景", "每天 08:30、15:30、19:30（Claude App 排程）",
                       stt, t, nxt,
                       "不同場景最少的頻道：從爆款趨勢、靈感、留言或題庫（resources/topic_bank.yaml）挑題材，寫 Blender 場景、評審 ≥70、品管全過才進片庫。" + note
                       + (f" 片庫最近一次變動：{subj[:50]}…" if subj else ""), True, now))

    gstt, gt, gnote = _task_status("shorts-daily-game-devlog", now)
    tag = _git(GAME, "describe", "--tags", "--abbrev=0")
    nxt_item = ""
    try:
        with open(os.path.join(GAME, "ROADMAP.md"), encoding="utf-8") as f:
            nxt_item = next((ln.strip()[6:] for ln in f if ln.strip().startswith("- [ ]")), "")
    except OSError:
        pass
    nodes.append(_node("game", "idea", "每天遊戲做一點進度", "每天 13:00（Claude App 排程）＋隨時叫遊戲子任務",
                       gstt, gt, _next_daily(now, TASKS["shorts-daily-game-devlog"]["at"]),
                       gnote + f" 目前版本 {tag or '—'}；下一格：{nxt_item or 'ROADMAP 全做完'}。做完錄「建構」「破壞」兩支，登記成 AI Builds a Game 的片型。",
                       True, now))

    hist = _load(os.path.join(DATA, "trends", "history.json"), [])
    tt = max((dt.datetime.fromisoformat(h["date"]) for h in hist if h.get("date")), default=None)
    nodes.append(_node("trends", "idea", "爆款趨勢掃描", "每天 16:30（引擎）",
                       "ok" if tt and (now - tt).days < 2 else "wait", tt, _next_daily(now, "16:30"),
                       "各頻道用自己的配額找美國近 30 天同類爆紅 Shorts，給新場景和標題用；週一那次結果發 Telegram。"
                       + (" 上次是手動掃的；排程第一次自動跑在下面寫的時間。" if tt and tt.weekday() != 0 else ""), False, now))
    rst, rt, rnote = _task_status("shorts-weekly-trend-review", now)
    nodes.append(_node("trendreview", "idea", "每週趨勢檢討、改文案守則", "每週一 18:30（Claude App 排程）",
                       rst, rt, _next_daily(now, "18:30", 0),
                       "讀趨勢報告和頻道數據，有數據撐才改 copy-playbook.md，commit+push。" + rnote, True, now))

    va = _mtime(os.path.join(DATA, "scene-variants.json"))
    nodes.append(_node("variants", "idea", "片庫不夠時補變化版", "每晚排片時、片庫不夠才觸發",
                       "ok" if va else "wait", va, None,
                       "Claude 提參數 → Blender 只跑模擬 → 用量到的結果寫文案 → 驗證過才進片庫。", True, now))

    # ---------- 每晚做片 ----------
    nd = st.get("nightly")
    nl = dt.datetime.fromisoformat(nd) if nd else None
    nodes.append(_node("nightly", "make", "每晚排片", "每天 00:00（引擎）",
                       "ok" if nl and (now.date() - nl.date()).days <= 1 else "warn", nl, _next_daily(now, "00:00"),
                       "三個頻道各從片庫拿 2 支排進工作清單（沙盒頻道不做）。", False, now))
    running = next((j for j in all_jobs if j.get("state") == "running"), None)
    makes = [j for j in all_jobs if j.get("kind") == "make" and j.get("finished")]
    lm = max((dt.datetime.fromisoformat(j["finished"]) for j in makes), default=None)
    queued = [j for j in all_jobs if j.get("state") == "queued"]
    nodes.append(_node("make", "make", "做片（Blender 場景＋配音＋字幕）", "工作清單有片就做，一次一支",
                       "run" if running else "ok" if lm else "wait", lm, None,
                       (f"正在做：{(running.get('args') or {}).get('topic', running.get('kind'))}。" if running else "")
                       + f"排隊中 {len(queued)} 件。", False, now))
    nodes.append(_node("qc", "make", "品管（19 項）", "每支做完馬上檢查", "ok" if lm else "wait", lm, None,
                       "響度、解析度、字幕、配音聽寫比對等全過才准上傳，沒過的不上傳。", False, now))
    rev = [j for j in all_jobs if (j.get("args") or {}).get("revoiced")]
    rvt = max((dt.datetime.fromisoformat(j["created"]) for j in rev), default=None)
    reps = []
    try:
        with open(os.path.join(DATA, "repairs.jsonl"), encoding="utf-8") as f:
            reps = [json.loads(x) for x in f if x.strip()]
    except (OSError, ValueError):
        pass
    rpt = max((dt.datetime.fromisoformat(r["at"]) for r in reps if r.get("at")), default=None)
    nodes.append(_node("repair", "make", "沒過就自動修", "品管沒過時馬上觸發",
                       "ok" if (rvt or rpt) else "wait", max([x for x in (rvt, rpt) if x], default=None), None,
                       f"第一層：只有配音聽錯就重配那句重做（觸發過 {len(rev)} 次）。第二層：Claude 找原因改片型或程式、跑測試、"
                       f"commit+push、重做，照原排程上傳，每支片型每天最多 2 次（修過 {len(reps)} 次"
                       + ("，還沒遇到需要第二層的片" if not reps else "") + "）。", True, now))

    # ---------- 上傳 ----------
    pubs = channels.published()
    ut = max((dt.datetime.fromisoformat(p["uploaded"]) for p in pubs if p.get("uploaded")), default=None)
    nodes.append(_node("upload", "pub", "上傳並排程公開", "品管全過就上傳",
                       "ok" if ut else "wait", ut, None,
                       "挑下一個空的公開時段（美東時間），同一個片型不會傳兩次。", False, now))
    wq = [j for j in all_jobs if channels.waiting_upload(j)]
    rty = [j for j in all_jobs if j.get("source") == "retry"]
    ryt = max((dt.datetime.fromisoformat(j["created"]) for j in rty), default=None)
    nodes.append(_node("retry", "pub", "配額不夠就補傳", "每 30 分鐘檢查",
                       "ok" if ryt or not wq else "wait", ryt, None,
                       f"現在等配額的片：{len(wq)} 支。每個頻道各有自己的 Cloud 專案（每天 10,000 單位）。", False, now))
    et = _mtime(os.path.join(DATA, "engage.json"))
    nodes.append(_node("engage", "pub", "第一則留言＋關鍵字自動回", "每 30 分鐘",
                       "ok" if et and (now - et).total_seconds() < 7200 else "warn", et, None,
                       "片公開後頻道自己留第一則留言；留言有關鍵字就回固定文字（不拿留言內容去生成）。", False, now))

    # ---------- 數據、回報 ----------
    ct = _mtime(os.path.join(DATA, "channel-stats.json"))
    nodes.append(_node("stats", "data", "頻道數據", "每 6 小時",
                       "ok" if ct and (now - ct).total_seconds() < 8 * 3600 else "warn", ct,
                       ct + dt.timedelta(hours=6) if ct else None, "訂閱、90 天 Shorts 觀看、每支片觀看數。", False, now))
    rd = st.get("report")
    rl = dt.datetime.combine(dt.date.fromisoformat(rd), dt.time(9, 0)) if rd else None
    nodes.append(_node("report", "data", "Telegram 日報", "每天 09:00",
                       "ok" if rl and (now.date() - rl.date()).days <= 1 else "warn", rl, _next_daily(now, "09:00"),
                       "昨晚每支片的結果（✅ 上傳網址／⏳ 等配額／❌ 原因）、自動修了什麼、頻道數據。", False, now))
    nodes.append(_node("tg", "data", "Telegram 預覽片", "每支片做完", "ok" if lm else "wait", lm, None,
                       "傳約 5 MB 的 720p 預覽版到手機，原檔留在 Mac mini。", False, now))

    # ---------- 沒在運作的（只有設定或關著）----------
    p = schedule.planner()
    rules = [r for r in schedule.rules() if r.get("enabled")]
    it = _mtime(os.path.join(DATA, "inspire.json"))
    from .. import settings
    off = [
        _node("planner", "off", "每週選題＋週檢討", f"每週{schedule.DAYS_ZH[p['day']]} {p['time']}",
              "ok" if p["enabled"] else "off", None, None,
              "舊流程（主題清單→做推鏡片）。三頻道改用片庫，所以沒開。" if not p["enabled"] else "", True, now),
        _node("rules", "off", "主題清單排程", "自訂", "ok" if rules else "off", None, None,
              "舊流程，沒有任何啟用的規則；三頻道每晚做片走上面的「每晚排片」。" if not rules else "", False, now),
        _node("inspire", "off", "每天爆紅排行（靈感分頁）", "每天 06:00 後", "warn" if it else "off", it, None,
              f"還在跑，但只看預設頻道「{settings.default_channel()}」的舊關鍵字，對三頻道沒幫助；三頻道的題材走週一趨勢掃描和每天新片型。",
              True, now),
    ]
    nodes += off

    # ---------- 三個頻道 ----------
    chans = []
    for code in channels.active():
        c = channels.channel(code)
        mine = [x for x in pubs if x.get("channel") == code]
        nowz = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        upcoming = sorted(x["publish_at"] for x in mine if (x.get("publish_at") or "") > nowz)
        chans.append({"code": code, "name": c.get("name", code), "per_day": c.get("per_day", 0),
                      "slots": c.get("slots") or [], "bank": len(channels.bank(code)),
                      "uploaded": len(mine), "upcoming": upcoming[:4]})

    return {"now": now.isoformat(timespec="seconds"), "nodes": nodes, "channels": chans,
            "lanes": [{"id": "idea", "title": "① 想題材、做片型"}, {"id": "make", "title": "② 每晚做片、品管、自動修"},
                      {"id": "pub", "title": "③ 上傳與互動"}, {"id": "data", "title": "④ 數據與回報"},
                      {"id": "off", "title": "沒在運作／對三頻道沒幫助"}],
            "control": CONTROL}


# 你能怎麼指揮（實際有做出來的；沒有的寫「沒有」）
CONTROL = [
    {"what": "做一支片、加主題、問進度／配額／數據", "telegram": "有（打字講）", "panel": "有", "claude": "有"},
    {"what": "暫停／恢復某個頻道、改每天幾支、改公開時段", "telegram": "沒有", "panel": "沒有", "claude": "有（改 channels.yaml）"},
    {"what": "新增頻道", "telegram": "沒有", "panel": "沒有", "claude": "有（要你登入 Google、按允許）"},
    {"what": "刪除／停用頻道", "telegram": "沒有", "panel": "沒有", "claude": "有（per_day 設 0 或移除）"},
    {"what": "遊戲加功能、改 ROADMAP 順序", "telegram": "沒有", "panel": "沒有", "claude": "有（Wreck Sandbox 子任務）"},
    {"what": "刪影片、改已上架影片", "telegram": "沒有", "panel": "沒有", "claude": "有（每次先問你）"},
]
