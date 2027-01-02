"""引擎：照工作清單一次做一支片，並檢查排程規則。

- 整台 Mac 只會有一個引擎（DATA/engine.lock）。Telegram 窗口啟動時會順便把引擎帶起來；
  沒用 Telegram 的人可以單獨跑 `shorts-pilot engine`。
- 做片用子程式跑 `shorts-pilot make`，紀錄寫在 DATA/jobs/<id>.log。
- 引擎重開時，上次沒做完的工作：子程式還活著就接著等它；已經結束就從紀錄判斷成敗。
- 品管全過、而且這件工作有指定發佈，才上傳（一律先私人；有排程時間就到時間由 YouTube 公開）。
"""
import datetime as dt
import fcntl
import os
import re
import signal
import subprocess
import sys
import threading
import time

from .. import settings
from ..paths import DATA
from . import jobs, schedule

LOCK = os.path.join(DATA, "engine.lock")
PY = [sys.executable, "-m", "shorts_pilot.cli"]
# 一件工作最久做多久（秒）：超過就停掉，不讓一支卡住的片堵住整晚（場景片平常 1–17 分鐘）
MAX_SECONDS = {"repair": 60 * 60, "scene": 2 * 3600, None: 6 * 3600}
KILL_AFTER = 120     # 先請它自己收尾（Ctrl-C），這麼久還沒停才強制結束
RETRY_DAYS = 2       # 上傳因為斷線／配額沒成的，最多補傳幾天
DONE_RE = re.compile(r"成品：(?P<path>.+?\.mp4)（品管 (?P<ok>\d+)/(?P<all>\d+) 通過）")


def parse_done(text):
    """從 make 的輸出找最後一行「成品：…（品管 x/y 通過）」。"""
    found = None
    for m in DONE_RE.finditer(text or ""):
        found = {"path": m["path"].strip(), "ok": int(m["ok"]), "all": int(m["all"])}
    return found


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, TypeError):
        return ""


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


class Engine:
    auto_stats = True   # 每 6 小時自動抓一次 YouTube 數據（測試時關掉）

    def __init__(self, log=print, tick=2):
        self.log, self.tick = log, tick
        self.proc = None      # 這個引擎開的子程式
        self.pid = None       # 上一個引擎留下、還在跑的子程式
        self.job_id = None
        self.sigint_sent = False
        self._kill_at = None  # 被取消或超時的工作，到這個時間還沒停就強制結束
        self._lockf = None
        self._next_stats = 0

    # ---------- 啟動 ----------
    def claim(self):
        """拿引擎鎖；已經有別的引擎在跑就回傳 False。"""
        os.makedirs(DATA, exist_ok=True)
        f = open(LOCK, "w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            f.close()
            return False
        self._lockf = f
        return True

    def start_thread(self):
        if not self.claim():
            return False
        try:
            from ..publish import youtube
            youtube.preload()
        except ImportError as e:  # 沒裝 Google 套件也能做片，只是不能上傳
            self.log(f"Google 套件載不了：{e}")
        threading.Thread(target=self.loop, daemon=True, name="shorts-pilot-engine").start()
        return True

    def loop(self):
        from .reload import Reloader
        self.recover()
        self.log("引擎啟動")
        rl = Reloader(log=self.log)
        while True:
            try:
                self.step()
                rl.check(self.idle)
            except Exception as e:  # 一次出錯不能讓引擎停掉
                self.log(f"引擎出錯：{type(e).__name__}: {e}")
            time.sleep(self.tick)

    def recover(self):
        """上次沒做完的工作。"""
        for j in jobs.work():
            if j["state"] != "running":
                continue
            if _alive(j.get("pid")):
                self.pid, self.job_id = j["pid"], j["id"]
                self.log(f"接著等上次的工作 {jobs.label(j)}（pid {j['pid']}）")
            else:
                self.finish(j, None)

    def idle(self):
        """沒有在做片、排隊、上傳、抓資料：可以放心換新版。"""
        from ..research import inspire
        return not (self.job_id or jobs.queued() or inspire.RUN["running"] or getattr(self, "_trends_running", False)
                    or self.busy())

    def busy(self):
        """帶著引擎的程式（控制台）自己還有事在忙，例如手動上傳；由控制台換掉這個函式。"""
        return False

    # ---------- 每一輪 ----------
    def step(self, now=None):
        self.check_schedule(now)
        if self.job_id:
            job = jobs.get(self.job_id)
            if job and job.get("cancel") and not self.sigint_sent:
                pid = self.proc.pid if self.proc else self.pid
                if _alive(pid):
                    os.kill(pid, signal.SIGINT)  # 跟按 Ctrl-C 一樣：流水線會收尾、放掉生成鎖
                self.sigint_sent = True
                self._kill_at = self._kill_at or time.time() + KILL_AFTER  # Ctrl-C 沒生效也不能一直等
            self.watchdog(job)
            if self.proc is not None:
                code = self.proc.poll()
                if code is None:
                    return
                self.finish(job, code)
            elif _alive(self.pid):
                return
            else:
                self.finish(job, None)
            return
        nxt = jobs.queued()
        if nxt:
            self.start(nxt[0])

    def watchdog(self, job):
        """做太久就停掉：先 Ctrl-C，KILL_AFTER 秒後還活著就強制結束（被取消的也一樣）。超時的之後照一般失敗處理（會排自動修）。"""
        if not job or not job.get("started"):
            return
        pid = self.proc.pid if self.proc else self.pid
        if self._kill_at:
            if time.time() >= self._kill_at and _alive(pid):
                os.kill(pid, signal.SIGKILL)
            return
        kind = "repair" if job["kind"] == "repair" else (job.get("args") or {}).get("motion")
        limit = MAX_SECONDS.get(kind, MAX_SECONDS[None])
        if (dt.datetime.now() - dt.datetime.fromisoformat(job["started"])).total_seconds() > limit and _alive(pid):
            self.log(f"{jobs.label(job)}：超過 {limit // 60} 分鐘，停掉")
            jobs.update(job["id"], timed_out=True)
            os.kill(pid, signal.SIGINT)
            self._kill_at = time.time() + KILL_AFTER

    def check_schedule(self, now=None):
        if schedule.planner_due(now):
            threading.Thread(target=self.weekly, daemon=True).start()
        self.check_stats()
        self.check_inspire(now)
        self.check_argus()
        self.check_channels(now)
        for r in schedule.due(now):
            for _ in range(int(r.get("count", 1))):
                topic = schedule.pop_topic()
                if not topic and schedule.planner()["enabled"]:
                    self.log("主題清單空了，先請 Claude 想主題")
                    self.run_planner()
                    topic = schedule.pop_topic()
                if not topic:
                    jobs.add("notice", source="schedule", notify=["telegram"],
                             text=f"⏰ 排程「{r['id']}」到時間了，但主題清單是空的，這次沒做。用 /topic 加幾個主題。")
                    self.log(f"排程 {r['id']}：主題清單空了")
                    break
                p = r.get("publish") or {"mode": "off"}
                pub = None
                if p["mode"] != "off":
                    pub = {"channel": (p.get("channel") or settings.default_channel()), "at": p.get("at") if p["mode"] == "scheduled" else None}
                args = {"topic": topic, "seconds": r.get("seconds", 40)}
                if r.get("motion"):
                    args["motion"] = r["motion"]
                j = jobs.add("make", args, source=f"schedule:{r['id']}", notify=["telegram"], publish=pub)
                self.log(f"排程 {r['id']}：排進 {jobs.label(j)}")

    def check_channels(self, now=None):
        """三頻道每晚排片（resources/channels.yaml 的 nightly_at）＋每 30 分鐘看一次留言關鍵字自動回覆。"""
        from . import channels
        if self.auto_stats and channels.nightly_due(now):
            try:
                _, _, text = channels.queue_tonight(log=self.log)
            except Exception as e:
                text = f"⚠️ 每晚排片失敗：{type(e).__name__}: {e}"
                self.log(text)
            jobs.add("notice", source="nightly", notify=["telegram"], text=text)
        now_ = now or dt.datetime.now()
        if self.auto_stats and channels.active() and now_.hour >= 9 and getattr(self, "_report_day", None) != now_.date():
            self._report_day = now_.date()
            st = channels._load(channels.STATE, {})
            if st.get("report") != now_.date().isoformat():
                st["report"] = now_.date().isoformat()
                channels._save(channels.STATE, st)
                from ..analytics import chanstats
                try:
                    jobs.add("notice", source="report", notify=["telegram"], text=chanstats.daily_report())
                except Exception as e:
                    self.log(f"日報失敗：{type(e).__name__}: {e}")
        if self.auto_stats and time.time() >= getattr(self, "_next_engage", 0):
            self._next_engage = time.time() + 1800
            since = (now_ - dt.timedelta(days=RETRY_DAYS)).isoformat()
            for j in jobs.work():  # 配額不夠（太平洋時間午夜重置）或斷線沒傳成的：自動補傳
                if channels.waiting_upload(j) and (j.get("created") or "") >= since:
                    from ..analytics import quota
                    if quota.remaining(j["publish"].get("channel")) >= quota.upload_cost():
                        self.log(f"{jobs.label(j)}：補傳")
                        self.publish(j)
                        j = jobs.get(j["id"])
                        pb = j.get("published") or {}
                        if channels.waiting_upload(j):   # 還是斷線或配額不夠：下一輪再試，不用每次都通知
                            continue
                        jobs.add("notice", source="retry", notify=["telegram"],
                                 text=(f"📤 補傳成功：{jobs.label(j)} → {pb.get('channel')}，{pb.get('url')}" if pb.get("ok")
                                       else f"⚠️ 補傳失敗：{jobs.label(j)}：{pb.get('error')}"))
            try:
                channels.guard(now_, log=self.log)   # 每個頻道每天至少上傳 1 支
            except Exception as e:
                self.log(f"保底檢查失敗：{type(e).__name__}: {e}")
            self.check_trends(now_)
            self.check_copylab(now_)
            self.check_covers()
            self.check_teasers()
            self.check_uploads()
            self.check_reels()
            self.check_storage(now_)
            from ..analytics import engage
            threading.Thread(target=engage.run, kwargs={"log": lambda m: self.log("互動：" + m)}, daemon=True).start()

    def check_storage(self, now=None):
        """每週一次把做片暫存移到垃圾桶（panel/storage.py）；有片在做、在排隊就等下一輪。"""
        if getattr(self, "_cleaning", False):
            return
        self._cleaning = True
        from ..panel import storage
        from . import channels

        def go():
            try:
                st = channels._load(channels.STATE, {})
                before = st.get("clean")
                text = storage.auto(st, busy=bool(self.job_id or jobs.queued()), now=now)
                if st.get("clean") != before:
                    channels._save(channels.STATE, {**channels._load(channels.STATE, {}), "clean": st["clean"]})
                if text:
                    self.log(text)
                    jobs.add("notice", source="storage", notify=["telegram"], text=text)
            except Exception as e:
                self.log(f"每週清理失敗：{type(e).__name__}: {e}")
            finally:
                self._cleaning = False
        threading.Thread(target=go, daemon=True).start()

    def check_teasers(self):
        """長片的直式預告：品管全過、還沒上傳的就上傳（每 30 分鐘看一次；做預告的是長片排程）。"""
        if getattr(self, "_teasing", False):
            return
        self._teasing = True
        from ..pipeline import teaser

        def go():
            try:
                for t in teaser.upload_ready(log=self.log):
                    jobs.add("notice", source="longform", notify=["telegram"], text=t)
            except Exception as e:
                self.log(f"長片預告上傳失敗：{type(e).__name__}: {e}")
                self.tell_once("teaser", f"⚠️ 直式短片的上傳出錯：{type(e).__name__}: {str(e)[:200]}")
            finally:
                self._teasing = False
        threading.Thread(target=go, daemon=True).start()

    def tell_once(self, key, text):
        """同一類錯誤一天只通知一次。"""
        said = getattr(self, "_told", {})
        if said.get(key) != dt.date.today():
            self._told = {**said, key: dt.date.today()}
            jobs.add("notice", source="watch", notify=["telegram"], text=text)

    def check_uploads(self):
        """沒傳成的長片再傳；到 YouTube 確認每支片真的處理好、時間到真的公開（engine/watch.py）。"""
        if getattr(self, "_watching", False):
            return
        self._watching = True
        from . import watch
        from ..pipeline import longform

        def go():
            try:
                longform.retry_uploads(log=self.log)
                for t in watch.tick(log=self.log):
                    jobs.add("notice", source="watch", notify=["telegram"], text=t)
            except Exception as e:
                self.log(f"上傳確認失敗：{type(e).__name__}: {e}")
                self.tell_once("watch", f"⚠️ 上傳確認沒跑成：{type(e).__name__}: {str(e)[:200]}")
            finally:
                self._watching = False
        threading.Thread(target=go, daemon=True).start()

    def check_reels(self):
        """IG：每個綁定的帳號照自己的時段排 Reels，發出後讀回結果（每 30 分鐘看一次，見 engine/reels.py）。"""
        if getattr(self, "_reeling", False):
            return
        self._reeling = True
        from . import reels

        def go():
            try:
                for t in reels.tick(log=self.log):
                    jobs.add("notice", source="instagram", notify=["telegram"], text=t)
            except Exception as e:
                self.log(f"IG 排程失敗：{type(e).__name__}: {e}")
            finally:
                self._reeling = False
        threading.Thread(target=go, daemon=True).start()

    def check_covers(self):
        """每小時補設一次被 403 擋下的長片封面（頻道做完手機驗證就會成功）。"""
        if time.time() < getattr(self, "_next_covers", 0):
            return
        self._next_covers = time.time() + 3600
        from ..pipeline import longform

        def go():
            try:
                for t in longform.retry_covers(log=self.log):
                    jobs.add("notice", source="longform", notify=["telegram"], text=f"🖼️ 長片封面換上了：{t}")
            except Exception as e:
                self.log(f"封面補設失敗：{type(e).__name__}: {e}")
        threading.Thread(target=go, daemon=True).start()

    def check_copylab(self, now=None):
        """每週一 17:30 後做一次文案分析（18:00 的週檢討和之後寫的每支文案都讀它的結果）。"""
        from ..analytics import copylab
        if getattr(self, "_copylab_running", False) or not copylab.due(now):
            return
        self._copylab_running = True

        def go():
            try:
                copylab.run(log=lambda m: self.log(m))
                jobs.add("notice", source="copylab", notify=["telegram"], text=copylab.telegram())
                from ..analytics import iglab
                from ..publish import instagram
                if instagram.accounts():
                    jobs.add("notice", source="copylab", notify=["telegram"], text=iglab.telegram(iglab.run(log=self.log)))
            except Exception as e:
                self.log(f"文案分析失敗：{type(e).__name__}: {e}")
            finally:
                self._copylab_running = False
        threading.Thread(target=go, daemon=True).start()

    def check_trends(self, now=None):
        """照 channels.yaml 的 trends_every_days／trends_at 各頻道掃爆款趨勢（背景跑）；每週那天（trends_weekday）的結果發 Telegram。"""
        from . import channels
        from ..research import audience, trends
        due = [c for c in trends.codes() if trends.due(c, now)]
        # 每頻道 7 天一次、一天一個頻道：掃完趨勢接著讀爆紅片的留言找題材；沒做成 6 小時後再試
        talk = [c for c in audience.codes() if audience.due(c, now)][:1] if time.time() >= getattr(self, "_next_audience", 0) else []
        if not (due or talk) or getattr(self, "_trends_running", False):
            return
        self._trends_running = True

        def go():
            try:
                for code in due:
                    try:
                        r = trends.scan(code, log=lambda m: self.log("趨勢：" + m))
                        if trends.notify_today():
                            jobs.add("notice", source="trends", notify=["telegram"], text=trends.telegram_text(r))
                    except Exception as e:
                        self.log(f"趨勢 {code} 沒掃成：{type(e).__name__}: {e}")
                found = {}
                for code in talk:
                    try:
                        found[code] = audience.scan(code, log=lambda m: self.log("趨勢：" + m))
                    except Exception as e:
                        self._next_audience = time.time() + 6 * 3600
                        self.log(f"留言題材 {code} 沒做成：{type(e).__name__}: {e}")
                if found:
                    jobs.add("notice", source="trends", notify=["telegram"], text=audience.telegram_text(found))
            finally:
                self._trends_running = False
        threading.Thread(target=go, daemon=True).start()

    def check_argus(self):
        """保險：做片暫停了 Argus 卻沒開回來（做片的程式當掉、被取消），每分鐘檢查一次幫它開回來。"""
        if time.time() < getattr(self, "_next_argus", 0):
            return
        self._next_argus = time.time() + 60
        from ..pipeline import argus
        if os.path.exists(argus.FLAG):
            threading.Thread(target=argus.guard, args=(lambda m: self.log("Argus：" + m),), daemon=True).start()

    def check_stats(self):
        """每 10 分鐘看一次，數據超過 6 小時沒更新就在背景抓（只讀，videos.list 每 50 支 1 單位）。"""
        if not self.auto_stats or time.time() < self._next_stats:
            return
        self._next_stats = time.time() + 600
        from ..analytics import stats
        if stats.due():
            threading.Thread(target=self._refresh_stats, daemon=True).start()

    def check_inspire(self, now=None):
        """每天一次（預設早上 6 點後）在背景各頻道依序抓爆紅排行和靈感（關鍵字跟著 channels.yaml 各頻道的 trends）。"""
        if not self.auto_stats or time.time() < getattr(self, "_next_inspire", 0):
            return
        self._next_inspire = time.time() + 900
        from ..research import inspire
        cfg = inspire.settings()
        now = now or dt.datetime.now()
        due = [c for c in inspire.channels() if inspire.due(c)]
        if due and cfg["auto"] and now.hour >= cfg["hour"]:
            if inspire.run_bg(due, log=lambda m: self.log("靈感：" + m), fresh=False):
                self.log("靈感：開始每天的爆紅排行更新（" + "、".join(due) + "）")

    def _refresh_stats(self):
        from ..analytics import comments, stats
        try:
            stats.refresh(log=lambda m: self.log("數據：" + m))
        except Exception as e:
            self.log(f"數據更新失敗：{type(e).__name__}: {e}")
        try:  # 三頻道總覽（訂閱、90 天 Shorts 觀看、最近上架的片）
            from ..analytics import chanstats
            chanstats.refresh(log=lambda m: self.log("頻道：" + m))
        except Exception as e:
            self.log(f"頻道數據更新失敗：{type(e).__name__}: {e}")
        try:  # 有了新數據：哪個公開時段明顯比較差就自動換掉
            from ..analytics import slots
            for t in slots.apply(log=self.log):
                jobs.add("notice", source="slots", notify=["telegram"], text="⏰ " + t)
        except Exception as e:
            self.log(f"時段檢查失敗：{type(e).__name__}: {e}")
        try:  # 留言跟觀看數一起更新（有新留言才請 Claude 分類）
            comments.refresh(log=lambda m: self.log("留言：" + m))
        except Exception as e:
            self.log(f"留言更新失敗：{type(e).__name__}: {e}")

    def weekly(self):
        """每週一次：先做週檢討（有綁頻道才做），再請 Claude 想主題——想主題時會讀到剛出爐的結論。"""
        from .. import settings
        chans = list(settings.load().get("youtube", {}).get("channels", {}))
        note = None
        if chans:
            from ..analytics.review import review
            bad = []
            for ch in chans:  # 每個綁定的頻道各做一份
                try:
                    review(7, ch, log=self.log)
                except Exception as e:
                    bad.append(f"{ch}：{type(e).__name__}: {e}")
            note = ("📊 這週的週檢討已更新（控制台「數據」分頁、Telegram /review 都看得到）。" if not bad else
                    f"⚠️ 週檢討有頻道沒做成（{'；'.join(bad)}）" + ("，這次選題不參考數據。" if len(bad) == len(chans) else "。"))
            if bad:
                self.log(note)
        self.run_planner(note)

    def run_planner(self, note=None):
        """請 Claude 想主題，加進清單，並通知你想了哪些。"""
        from . import planner
        try:
            added = planner.plan(schedule.planner()["count"], log=self.log)
            text = (f"🧠 Claude 想了 {len(added)} 個新主題，已加進主題清單：\n" + "\n".join(f"• {t}" for t in added)
                    + "\n不要的用 /topics 看編號，到控制台或 shorts-pilot topics rm 刪掉。") if added else \
                "🧠 這次 Claude 想的主題都跟做過的太像，沒有加新的。"
        except Exception as e:
            text = f"⚠️ 自動選題失敗：{type(e).__name__}: {e}"
            self.log(text)
        jobs.add("notice", source="planner", notify=["telegram"], text=(note + "\n\n" + text) if note else text)

    def start(self, job):
        logpath = os.path.join(jobs.DIR, f"{job['id']}.log")
        out = open(logpath, "w", encoding="utf-8")
        self.proc = subprocess.Popen(PY + jobs.argv(job), stdout=out, stderr=subprocess.STDOUT,
                                     stdin=subprocess.DEVNULL, text=True)
        out.close()
        self.job_id, self.pid, self.sigint_sent, self._kill_at = job["id"], None, False, None
        jobs.update(job["id"], state="running", started=_now(), pid=self.proc.pid, log=logpath)
        self.log(f"開始做 {jobs.label(job)}")

    def finish(self, job, code):
        self.proc, self.pid, self.job_id, self._kill_at = None, None, None, None
        if not job:
            return
        text = _read(job.get("log"))
        if job["kind"] == "repair":  # 自動修：結果在 DATA/repairs.jsonl，修好的話已經排了重做
            state = "cancelled" if job.get("cancel") else ("done" if code == 0 else "failed")
            jobs.update(job["id"], state=state, finished=_now(), error=None if code == 0 else f"自動修沒跑完（結束代碼 {code}）")
            self.log(f"{jobs.label(job)}：{jobs.STATE_ZH[state]}")
            return
        done = parse_done(text)
        if job.get("cancel"):
            state, err = "cancelled", None
        elif done and os.path.exists(done["path"]):
            state, err = "done", None
        else:
            state = "failed"
            err = ("做太久，已停掉" if job.get("timed_out") else
                   "引擎重開時這支已經中斷" if code is None else f"沒有做出成品（結束代碼 {code}）")
        # 有要上傳的：先上傳完、記下結果，最後才標「完成」——Telegram 看到完成時上傳結果已經在了
        # （2026-12-20 以前順序相反，Telegram 會在上傳前就通知，顯示「沒有上傳：原因不明」）
        job = jobs.update(job["id"], result=done, error=err)
        if state == "done" and self.auto_revoice(job):
            jobs.update(job["id"], state=state, finished=_now(),
                        published={"ok": False, "error": "配音聽寫比對沒過，已自動重配那句、重做一次（看下一件工作）"})
            return
        if state == "done" and job.get("publish"):
            self.publish(job)
            if self.auto_repair(job):
                jobs.update(job["id"], published={"ok": False, "error": "品管沒過，已交給自動修，修好會重做再上傳（看下一件工作）"})
        job = jobs.update(job["id"], state=state, finished=_now())
        self.log(f"{jobs.label(job)}：{jobs.STATE_ZH[state]}" + (f"（{err}）" if err else ""))
        if state == "failed" and job.get("publish"):   # 要上傳的片中途當掉也要救（2026-12-22：配音太長當掉，整支就消失了）
            a = job.get("args") or {}
            if code is None and not a.get("resumed"):  # 只是被重開打斷：做好的步驟有快取，接著做就好，不用請 Claude
                nj = jobs.add("make", dict(a, resumed=True), source=job.get("source", "cli"),
                              notify=job.get("notify") or [], publish=job["publish"])
                self.log(f"{jobs.label(job)}：被中斷，接著做 → {nj['id']}")
            else:
                self.auto_repair(job)

    def auto_repair(self, job):
        """排程要上傳的片品管沒過（內建的重配配音也救不了）或中途當掉：排一件「自動修」，Claude 修好會自動重做、照原排程上傳。
        回傳有沒有排。每支片型每天最多修 pipeline/repair.py 的 MAX_REPAIRS 次。"""
        from ..pipeline import repair
        r = job.get("result") or {}
        a = job.get("args") or {}
        if r.get("path") and r.get("ok") == r.get("all"):
            return False
        if len(repair.history(a.get("scene") or a.get("topic"))) >= repair.MAX_REPAIRS:
            return False
        nj = jobs.add("repair", {"job": job["id"], "scene": a.get("scene"), "topic": a.get("topic")},
                      source=job.get("source", "cli"))
        self.log(f"{jobs.label(job)}：{'品管 %s/%s' % (r['ok'], r['all']) if r.get('path') else '沒做出來'}，排自動修 → {nj['id']}")
        return True

    def auto_revoice(self, job):
        """品管只差「配音逐段聽寫比對」時：把那句配音移到 工作檔/build/，同一個資料夾重做一次（只自動重做一次）。
        連兩次都被聽成別的字就停，等人換字（例 push→press）。回傳有沒有排重做。"""
        import json as _json
        import re as _re
        a = job.get("args") or {}
        r = job.get("result") or {}
        if not a.get("scene") or a.get("revoiced") or not r.get("path") or r["ok"] == r["all"]:
            return False
        ep = os.path.dirname(r["path"])
        try:
            with open(os.path.join(ep, "工作檔", "qc.json"), encoding="utf-8") as f:
                bad = [c for c in _json.load(f) if not c["ok"]]
        except (OSError, ValueError):
            return False
        if len(bad) != 1 or not bad[0]["check"].startswith("配音逐段聽寫比對"):
            return False
        segs = sorted({int(n) for n in _re.findall(r"第 (\d+) 段", bad[0]["detail"])})
        vo = [os.path.join(ep, "素材", "voice", "vo", f"b{n - 1:02d}.wav") for n in segs]
        if not segs or not all(os.path.exists(p) for p in vo):
            return False
        os.makedirs(os.path.join(ep, "工作檔", "build"), exist_ok=True)
        for p in vo:
            os.replace(p, os.path.join(ep, "工作檔", "build", os.path.basename(p)[:-4] + "_asr.wav"))
        day = os.path.basename(os.path.dirname(ep))
        args = dict(a, day=day, revoiced=True, note="自動重配第 " + "、".join(map(str, segs)) + " 句")
        nj = jobs.add("make", args, source=job.get("source", "cli"), notify=job.get("notify") or [], publish=job.get("publish"))
        self.log(f"{jobs.label(job)}：配音聽寫沒過，自動重配第 {segs} 句 → {nj['id']}")
        return True

    def publish(self, job):
        """品管全過才上傳（upload 自己也會再檢查一次品管、頻道、配額、有沒有傳過）。"""
        r, p = job["result"], job["publish"]
        if r["ok"] != r["all"]:
            jobs.update(job["id"], published={"ok": False, "error": f"品管 {r['ok']}/{r['all']}，沒過的不上傳"})
            return
        from ..publish import youtube as yt
        lines = []
        try:
            # at_iso：控制台指定的確切時間（UTC）；at：排程規則的 HH:MM（當天或隔天）
            from . import channels
            code = p.get("channel") or settings.default_channel()
            sid = (job.get("args") or {}).get("scene")
            dup = sid and next((x for x in channels.published() if x.get("channel") == code and x.get("scene") == sid), None)
            if dup:  # 同一個片型已經傳到這個頻道（例：等配額補傳時，隔晚又排了同一支）：不重複上傳
                info = {"ok": False, "error": f"片型 {sid} 已經傳到 {code}（{dup.get('video_id')}），不重複上傳"}
                jobs.update(job["id"], published=info)
                self.log(f"{jobs.label(job)}：{info['error']}")
                return
            slot = None
            if p.get("slot") == "auto":  # 每晚排片：做完才挑下一個空的公開時段（美東時間，見 channels.yaml）
                at, slot = channels.next_slot(code)
            else:
                at = p.get("at_iso") or (schedule.publish_time(p["at"]) if p.get("at") else None)
            res = yt.upload(os.path.dirname(r["path"]), at, code, log=lines.append)
            info = {"ok": True, "url": res.get("url"), "publish_at": at, "channel": code, "slot": slot}
            if sid and res.get("id"):
                channels.record(code, sid, res["id"], at, slot)  # 公開後 analytics/engage.py 會留第一則留言
        except Exception as e:  # 上傳失敗不影響成品，記下來通知你
            info = {"ok": False, "error": f"{type(e).__name__}: {e}", "retry": yt.is_transient(e)}  # retry：斷線，之後自動補傳
        with open(job["log"], "a", encoding="utf-8") as f:
            f.write("\n".join(["", "[上傳]"] + lines + [str(info)]) + "\n")
        jobs.update(job["id"], published=info)
        self.log(f"{jobs.label(job)} 上傳：{info}")


def main():
    eng = Engine(log=lambda m: print(f"{dt.datetime.now():%H:%M:%S} {m}", flush=True))
    if not eng.claim():
        print("已經有一個引擎在跑了（例如 Telegram 窗口裡），不用再開。")
        return 0
    try:
        eng.loop()
    except KeyboardInterrupt:
        return 0
