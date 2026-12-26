"""Telegram 窗口：在手機上直接交辦，做好的片傳回來。

- 只回應鑰匙圈裡登記的那一個聊天（你自己）；其他人傳來的訊息一律不理，只記一行紀錄。
- 指令直接對應 shorts-pilot 的現有功能；打字說的話交給 Claude 判斷要做哪一件，先給你按鈕確認才開始。
- 這個 Claude 不能用任何工具，只能從固定的幾個動作裡選一個，所以改不了程式、刪不了檔。
- 做片交給共用的引擎（engine/）：Telegram、控制台、夜間排程排進同一份工作清單，一次做一支。
  窗口啟動時順便把引擎帶起來；做好的片不管是誰排的，只要有標要通知 Telegram，都由這裡傳給你。
- 這裡交辦的片不會上傳：測試期間上傳仍由你自己下指令；夜間排程有沒有上傳看排程規則。
"""
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid

from .. import secrets
from ..engine import jobs, schedule
from ..engine.worker import Engine, parse_done  # noqa: F401  （parse_done 給舊程式與測試用）
from ..paths import DATA, SOCIAL_HOME
from .telegram import CHAT_KEY, Bot, TelegramError

LOG = os.path.join(DATA, "bot.log")
PY = [sys.executable, "-m", "shorts_pilot.cli"]
FRESH = dt.timedelta(hours=24)  # 超過一天的舊結果不補傳

HELP = """我是 shorts-pilot 的窗口。可以這樣用：

/make 主題 — 做一支片（AI 圖生影片，約 1.5–2 小時）
/fast 主題 — 做一支片（圖片推鏡，比較快）
/status — 現在在做什麼、排隊中有幾支、下次排程
/cancel — 停掉正在做的那支
/topic 主題 — 加進主題清單（夜間排程從這裡拿）
/topics — 看主題清單
/plan — 請 Claude 想 7 個新主題加進清單
/channels — 每個頻道今晚做什麼；按按鈕暫停、恢復，或改每晚最多 1／2 支
/schedule — 看主題清單的排程規則；/schedule on、/schedule off 啟用或暫停
也可以打字設定排程，例如「每天凌晨 1 點做一支推鏡的」，確認後才會存
/stats — 上傳過的片各有多少觀看（前 5 名）
/review — 這週的檢討（最近 7 天）
/quota — 今天 YouTube 配額用了多少
/doctor — 環境檢查

也可以直接打字，例如「做一支 Blender 的電梯怎麼運作」或「為什麼昨晚的片都長一樣」。要做事的我會先回你要做什麼，按「開始」才會動；問問題就直接照實際紀錄回答。
做好會把成品、文案和品管結果傳給你。這裡交辦的片不會自動上傳。"""


def log(msg):
    os.makedirs(DATA, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def stats_text(n=5, refresh=True):
    """觀看數前幾名；數據超過 1 小時就先更新（videos.list，很省配額）。"""
    from ..analytics import stats
    from ..panel import library
    note = ""
    if refresh and (stats.age() is None or stats.age() > 3600):
        try:
            _, note = stats.refresh(log=lambda m: None)
        except Exception as e:
            note = f"更新失敗（{type(e).__name__}），顯示上次的數字"
    d = stats.load()
    rows = [e for e in stats.merge(library.scan(), d)
            if (e["platforms"]["youtube"] or {}).get("stats", {}).get("views") is not None]
    if not rows:
        return "還沒有數據：素材庫裡還沒有上傳過的影片，或還沒抓過。"
    rows.sort(key=lambda e: e["platforms"]["youtube"]["stats"]["views"], reverse=True)
    t = dt.datetime.fromisoformat(d["fetched_at"]).astimezone()
    lines = [f"📈 觀看數前 {min(n, len(rows))} 名（{t:%m/%d %H:%M} 更新，共 {len(rows)} 支）"]
    for i, e in enumerate(rows[:n], 1):
        y = e["platforms"]["youtube"]
        st = y["stats"]
        m = f"，平常的 {st['multiple']}×" if st.get("multiple") is not None else ""
        lines.append(f"{i}. {e['title'][:40]} — {st['views']:,} 次觀看、{st['likes']} 讚（{y['state']['label']}{m}）")
    if note and "更新了" not in note:
        lines.append(note)
    lines.append("完整的在控制台「數據」分頁。")
    return "\n".join(lines)


def parse_command(text):
    """'/make 主題' → ('make', '主題')；不是指令回傳 (None, 原文)。"""
    text = (text or "").strip()
    if not text.startswith("/"):
        return None, text
    head, _, rest = text.partition(" ")
    return head[1:].split("@")[0].lower(), rest.strip()


def qc_summary(ep):
    """讀 工作檔/qc.json，回傳 (沒過的項目, 總數)。"""
    try:
        with open(os.path.join(ep, "工作檔", "qc.json"), encoding="utf-8") as f:
            items = json.load(f)
    except (OSError, ValueError):
        return None, 0
    from ..pipeline.qc import fix_hint
    return [f"❌ {x['check']}：{x['detail']}" + (f"\n   → 怎麼修：{fix_hint(x['check'])}" if fix_hint(x["check"]) else "")
            for x in items if not x["ok"]], len(items)


def context_text(now=None):
    """給窗口的 Claude 看的現況：經營中的頻道、各頻道片庫、最近幾晚做了什麼。全部從實際設定和紀錄算，讀不到就略過。
    沒有這段，Claude 只能猜（以前猜成舊的貓咪頻道）。"""
    lines = []
    try:
        from ..engine import channels
        from ..pipeline import scene
        cfg = channels.config().get("channels") or {}
        ts = scene.templates()
        lines.append("經營中的頻道（每晚自動做片，從各頻道的「片庫」挑片型；片庫就是 resources/scenes.yaml 裡標了 channel 的片型）：")
        for code, c in cfg.items():
            if not int(c.get("per_day") or 0):
                if (c.get("longform") or {}).get("enabled"):
                    lines.append(f"- {c.get('name', code)}（{code}，長片頻道，每週固定 2 支，不能在這裡暫停）")
                continue
            mine = [k for k, t in ts.items() if t.get("channel") == code]
            fams = sorted({ts[k].get("base") or k for k in mine})
            left = len(channels.bank(code, ts))
            lines.append(f"- {c.get('name', code)}（{code}，每晚最多 {c['per_day']} 支{'，暫停中' if c.get('paused') else ''}）：片庫 {len(mine)} 個片型，"
                         f"其中 {len(fams)} 個不同場景（{', '.join(fams) or '無'}），還沒上傳過的 {left} 個")
            for k in mine[:10]:
                lines.append(f"    · {k}：{ts[k].get('menu') or ts[k].get('topic', '')}")
    except Exception as e:  # 設定讀不到時窗口照樣能用
        lines.append(f"（頻道／片庫讀不到：{type(e).__name__}）")
    try:
        now = now or dt.datetime.now()
        recent = [j for j in jobs.all_jobs() if str(j.get("source", "")).startswith("nightly:")
                  and j.get("created", "") >= (now - dt.timedelta(days=3)).isoformat()]
        if recent:
            lines.append("最近 3 晚的夜間做片：")
            for j in sorted(recent, key=lambda j: j.get("created", ""))[-12:]:
                r = j.get("result") or {}
                name = os.path.basename(os.path.dirname(r["path"])) if r.get("path") else "（沒做出來）"
                pub = j.get("published") or {}
                lines.append(f"- {j.get('created', '')[:16]} {j['source']}：{name}，品管 {r.get('ok', '?')}/{r.get('all', '?')}，"
                             + ("已上傳" if pub.get("ok") else f"沒上傳（{str(pub.get('error') or j.get('error') or '')[:60]}）"))
    except Exception as e:
        lines.append(f"（工作紀錄讀不到：{type(e).__name__}）")
    return "\n".join(lines)


def intent_prompt(text, context=None):
    ctx = context_text() if context is None else context
    return f"""你是 shorts-pilot（YouTube Shorts 自動製作系統）的 Telegram 窗口。把使用者的一句話轉成一個動作。

現況（從實際設定和紀錄算出來的，回答問題一律以這裡為準）：
{ctx}

重要：系統早就不做貓咪頻道了（2026-12-22 已清掉舊設定）。不要提貓、不要用貓舉例，除非使用者自己問貓。

可用的動作：
- make：做一支新片。topic 寫成清楚的影片主題（使用者用中文講也照他的意思寫，系統會自己處理語言）；
  說「快」「簡單」「圖片就好」用 motion=kenburns；說「Blender」「3D」「3D 動畫」用 motion=blender；
  其他不填；有說長度才填 seconds（20–60）。
- review：看週檢討（留存、哪種格式好）；有說天數才填 days。
- stats：問觀看數、哪支片表現最好、有多少人看。
- status：問現在在做什麼、進度、排隊。
- quota：問 YouTube 配額。
- topic：把一個主題加進主題清單，之後讓夜間排程做（不是現在做）；topic 寫成清楚的影片主題。
- schedule：問排程、什麼時候會自動做片、主題清單裡有什麼（只是問，不改）。
- schedule_set：新增或修改每天自動做片的規則。只填使用者有講到的欄位，沒講的不要填（會沿用目前的設定）：
  time（幾點開始做，24 小時制 HH:MM，「凌晨 1 點」＝01:00）、weekdays（只在星期幾做，例如 ["mon","wed","fri"]；
  「每天」就七天都列）、count（一次做幾支 1–4）、motion（說「快」「推鏡」用 kenburns，說「AI 動態」「影片」用 i2v，說「Blender」「3D」用 blender）、
  seconds（片長）、publish（off＝只做片不上傳、private＝品管全過私人上傳、scheduled＝品管全過上傳並排程公開）、
  at（scheduled 的公開時間 HH:MM）、channel（頻道代號，使用者沒講就不要填）。
- schedule_on：啟用（恢復）主題清單排程。schedule_off：暫停主題清單排程。只在使用者說「排程」時用。
- channel_set：暫停或恢復某個頻道每晚自動做片，或改它每晚最多幾支。channel 填現況裡括號內的頻道代號，
  說「全部頻道」填 all；沒說是哪個頻道就不要填 channel。暫停 paused=true、恢復 paused=false；改支數 per_day 只能 1 或 2；
  沒講到的欄位不要填。長片頻道、或要改成 1、2 以外的支數，用 none 說明做不到。只是問頻道狀態用 none 照現況回答。
- doctor：問環境、哪裡壞了、能不能跑。
- help：問怎麼用。
- none：其他所有事情，包括要改程式、改品管規則、改設定、上傳既有的影片、刪影片、改影片設定。這些窗口不能做，
  reply 說明要回到電腦上的 Claude Code 處理；如果只是聊天或問問題（例如「為什麼昨晚的片都一樣」），
  照上面的現況回答，可以到 4–5 句；現況裡沒有的不要編，就說查不到、要回電腦上問 Claude Code。

reply 用繁體中文、一兩句話，說你理解要做什麼。使用者還要按確認才會做，所以不要說「已經」做了。不要承諾做不到的事。

使用者說：{text}"""


class Job:
    """等你按「開始」的動作，或要另外執行的查詢（review、quota、doctor）。做片本身交給引擎。"""
    def __init__(self, kind, topic=None, motion=None, seconds=None, days=None):
        self.kind, self.topic, self.motion, self.seconds, self.days = kind, topic, motion, seconds, days
        self.started = None
        self.rule = None  # schedule_set：按「開始」後要存的完整規則
        self.control = None  # channel_set：要改哪些頻道、改成什麼

    def label(self):
        if self.kind == "make":
            return f"「{self.topic}」" + ({"kenburns": "（推鏡）", "blender": "（Blender 動畫）"}.get(self.motion, ""))
        return self.kind

    def make_args(self):
        a = {"topic": self.topic}
        if self.motion:
            a["motion"] = self.motion
        if self.seconds:
            a["seconds"] = self.seconds
        return a

    def argv(self):
        if self.kind == "make":
            return jobs.argv({"kind": "make", "args": self.make_args()})
        if self.kind == "review":
            return ["review", "--days", str(self.days or 7)]
        return [self.kind]


class Server:
    def __init__(self, bot=None, chat_id=None, engine=True):
        self.bot = bot or Bot()
        cid = chat_id or secrets.get(CHAT_KEY)
        if not cid:
            raise TelegramError("鑰匙圈裡沒有你的聊天 ID：先執行 shorts-pilot auth telegram")
        self.chat = int(cid)
        self.pending = {}              # 等你按「開始」的動作
        self.offset = None
        self.with_engine = engine

    # ---------- 收訊息 ----------
    def run_forever(self):
        log("窗口啟動")
        if self.with_engine:
            started = Engine(log=lambda m: log("引擎：" + m)).start_thread()
            log("引擎在這個窗口裡執行" if started else "引擎已經在別的程式裡執行，窗口只負責收發")
        threading.Thread(target=self._watch, daemon=True).start()
        from ..engine import reload
        if not reload.just_reloaded():
            self.say("✅ shorts-pilot 窗口上線了。打 /help 看怎麼用。")
        rl = reload.Reloader(log=log)
        while True:
            try:
                ups = self.bot.updates(self.offset)
                if not ups:   # 沒有新訊息（上一則也已經跟 Telegram 確認過）、沒有等你按的按鈕，才換新版
                    rl.check(lambda: not (self.pending or jobs.queued() or jobs.running()))
                for u in ups:
                    self.offset = u["update_id"] + 1
                    try:
                        self.handle(u)
                    except Exception as e:  # 一則訊息出錯不能讓整個窗口停掉
                        log(f"處理訊息出錯：{type(e).__name__}: {e}")
                        self.say(f"⚠️ 處理這則訊息時出錯：{e}")
            except TelegramError as e:
                log(str(e))
                time.sleep(10)

    def say(self, text, buttons=None):
        try:
            return self.bot.send(self.chat, text, buttons)
        except TelegramError as e:
            self._lost = True       # sync 看到就不記成「已通知」，下一輪補發
            log(f"傳訊息失敗：{e}")

    def handle(self, u):
        if "callback_query" in u:
            q = u["callback_query"]
            if q.get("from", {}).get("id") != self.chat:
                return log(f"忽略陌生人的按鈕 {q.get('from', {}).get('id')}")
            self.bot.answer(q["id"])
            if q.get("message"):
                self.bot.clear_buttons(self.chat, q["message"]["message_id"])
            return self.on_button(q.get("data", ""))
        msg = u.get("message") or {}
        if msg.get("chat", {}).get("id") != self.chat:
            return log(f"忽略陌生聊天 {msg.get('chat', {}).get('id')}")
        text = msg.get("text")
        if not text:
            return self.say("目前只看得懂文字。")
        cmd, arg = parse_command(text)
        if cmd is None:
            return self.on_text(text)
        return self.on_command(cmd, arg)

    def on_command(self, cmd, arg):
        if cmd in ("start", "help"):
            return self.say(HELP)
        if cmd in ("make", "fast"):
            if len(arg) < 3:
                return self.say(f"要給主題，例如：/{cmd} 電梯的安全煞車怎麼運作")
            return self.enqueue(Job("make", arg, "kenburns" if cmd == "fast" else None))
        if cmd == "status":
            return self.say(self.status())
        if cmd == "cancel":
            return self.cancel()
        if cmd == "topic":
            return self.add_topic(arg)
        if cmd == "schedule" and arg.lower() in ("on", "off"):
            return self.toggle_schedule(arg.lower() == "on")
        if cmd in ("channels", "channel"):
            return self.show_channels()
        if cmd == "plan":
            return self.plan_topics()
        if cmd in ("topics", "schedule"):
            return self.say(self.schedule_text())
        if cmd == "stats":
            return self.say(stats_text())
        if cmd == "review":
            return self.run_side(Job("review", days=int(arg) if arg.isdigit() else 7))
        if cmd in ("quota", "doctor"):
            return self.run_side(Job(cmd))
        return self.say("沒有這個指令。打 /help 看可以用哪些。")

    def on_text(self, text):
        from ..providers.brain import BrainError, ask_json, load_schema
        try:
            it = ask_json(intent_prompt(text), load_schema("bot_intent.v1.json"), retries=1, timeout=120,
                          model="sonnet", purpose="bot-intent")
        except BrainError as e:
            return self.say(f"⚠️ Claude 沒有回應：{e}\n可以改用指令，打 /help 看。")
        act = it["action"]
        if act in ("make", "topic") and not it.get("topic"):
            act = "none"
        if act == "help":
            return self.say(HELP)
        if act == "status":
            return self.say(self.status())
        if act == "stats":
            return self.say(stats_text())
        if act == "schedule":
            return self.say(self.schedule_text())
        if act == "none":
            return self.say(it["reply"])
        if act in ("schedule_on", "schedule_off"):
            return self.toggle_schedule(act == "schedule_on")
        if act == "schedule_set":
            return self.propose_schedule(it)
        if act == "channel_set":
            return self.propose_channel(it)
        key = uuid.uuid4().hex[:8]
        self.pending[key] = Job(act, it.get("topic"), it.get("motion"), it.get("seconds"), it.get("days"))
        return self.say(it["reply"], buttons=[[("▶️ 開始", f"go:{key}"), ("取消", f"no:{key}")]])

    def on_button(self, data):
        op, _, key = data.partition(":")
        if op == "ch":
            return self.on_channel_button(key)
        job = self.pending.pop(key, None)
        if not job:
            return self.say("這個按鈕已經過期了。")
        if op != "go":
            return self.say("好，不做。")
        if job.kind == "make":
            return self.enqueue(job)
        if job.kind == "topic":
            return self.add_topic(job.topic)
        if job.kind == "channel_set":
            from ..engine import channels
            try:
                return self.show_channels("✅ " + channels.apply_control(job.control))
            except ValueError as e:
                return self.say(f"沒改成：{e}")
        if job.kind == "schedule_set":
            try:
                schedule.set_rule(job.rule)
            except ValueError as e:
                return self.say(f"沒存進去：{e}")
            nxt = schedule.next_run()
            return self.say("✅ 排程已存：\n" + schedule.describe(job.rule)
                            + (f"\n下次自動做片：{nxt:%m/%d %H:%M}（主題清單 {len(schedule.topics())} 個）" if nxt else ""))
        return self.run_side(job)

    # ---------- 工作 ----------
    def enqueue(self, job):
        ahead = len(jobs.queued()) + (1 if jobs.running() else 0)
        jobs.add("make", job.make_args(), source="telegram", notify=["telegram"])
        self.say(f"收到，排進佇列：{job.label()}" + (f"（前面還有 {ahead} 支）" if ahead else "，馬上開始。"))

    def add_topic(self, topic):
        try:
            n = schedule.add_topic(topic, source="telegram")
        except ValueError as e:
            return self.say(f"沒加進去：{e}")
        nxt = schedule.next_run()
        when = f"下次排程 {nxt:%m/%d %H:%M}" if nxt else "目前沒有啟用的排程，要做的話用 /make"
        self.say(f"已加進主題清單（第 {n} 個）：{topic}\n{when}")

    def propose_schedule(self, it):
        """把打字的內容套到目前的規則上（沒講的沿用），先給你看完整規則，按「開始」才存。"""
        rule, cur, err = schedule.rule_from_intent(it)
        if err:
            return self.say(f"⚠️ 這樣設不行：{err}")
        pub = rule["publish"]
        job = Job("schedule_set")
        job.rule = rule
        key = uuid.uuid4().hex[:8]
        self.pending[key] = job
        before = f"\n\n目前：{schedule.describe(cur)}" if cur else ""
        warn = ("\n⚠️ 這條規則會自動上傳到 YouTube（品管 16 項全過才傳）。" if pub["mode"] != "off" else "")
        return self.say(f"{it['reply']}\n\n要存成：{schedule.describe(rule)}{before}{warn}\n\n按「開始」才會存。",
                        buttons=[[("▶️ 開始", f"go:{key}"), ("取消", f"no:{key}")]])

    # ---------- 頻道開關（和控制台共用 engine/channels.py 的同一份設定） ----------
    def show_channels(self, head=""):
        """每個短片頻道的狀態＋按鈕。按鈕寫明要改成什麼，所以舊訊息的按鈕按到也不會變成相反的動作。"""
        from ..engine import channels
        codes = channels.shorts()
        if not codes:
            return self.say("還沒有每晚自動做短片的頻道（在 resources/channels.yaml 設定）。")
        try:
            from ..panel.overview import tonight
            plan, nxt = tonight()
        except Exception as e:  # 片庫讀不到時，開關照樣能用
            log(f"今晚的片讀不到：{type(e).__name__}: {e}")
            plan, nxt = None, None
        lines = ([head, ""] if head else []) + ["📺 頻道" + (f"（下次排片 {nxt:%m/%d %H:%M}）" if nxt else "")]
        rows = []
        for code in codes:
            c = channels.channel(code)
            name, n = c.get("name", code), c["per_day"]
            if c.get("paused"):
                lines.append(f"\n⏸ {name}：暫停中（恢復後每晚最多 {n} 支）")
                rows.append([(f"▶️ 恢復 {name}", f"ch:resume:{code}")])
                continue
            lines.append(f"\n▶️ {name}：每晚最多 {n} 支")
            if plan is not None:
                lines += [f"　下次做：{x['title']}" for x in plan.get(code, [])] or ["　片庫沒有可以做的場景"]
            other = 1 if n == 2 else 2
            rows.append([(f"⏸ 暫停 {name}", f"ch:pause:{code}"), (f"改成最多 {other} 支", f"ch:{other}:{code}")])
        long = [channels.channel(c).get("name", c) for c in channels.longform() if c not in codes]
        if long:
            lines.append(f"\n🎞 {'、'.join(long)}：長片，每週固定 2 支，要停在 Claude App 的排程任務停。")
        return self.say("\n".join(lines), buttons=rows)

    def on_channel_button(self, key):
        from ..engine import channels
        op, _, code = key.partition(":")
        change = {"pause": {"paused": True}, "resume": {"paused": False}, "1": {"per_day": 1}, "2": {"per_day": 2}}.get(op)
        if not change:
            return self.say("這個按鈕已經過期了。")
        try:
            msg = channels.apply_control({"codes": [code], "change": change})
        except ValueError as e:
            return self.say(f"沒改成：{e}")
        log(f"頻道開關：{code} {change}")
        return self.show_channels("✅ " + msg)

    def propose_channel(self, it):
        from ..engine import channels
        try:
            p = channels.control_from_intent(it)
        except ValueError as e:
            return self.show_channels(f"{e}。直接按下面的按鈕：")
        job = Job("channel_set")
        job.control = p
        key = uuid.uuid4().hex[:8]
        self.pending[key] = job
        return self.say(f"{it['reply']}\n\n要改成：{p['text']}\n從下一次排片開始，已經排好公開的照常公開。",
                        buttons=[[("▶️ 開始", f"go:{key}"), ("取消", f"no:{key}")]])

    def plan_topics(self):
        from ..engine import planner

        def go():
            try:
                added = planner.plan(schedule.planner()["count"], log=lambda m: log("選題：" + m))
            except Exception as e:
                return self.say(f"⚠️ 選題失敗：{e}")
            self.say((f"🧠 加進主題清單 {len(added)} 個：\n" + "\n".join(f"• {t}" for t in added)) if added
                     else "🧠 這次想的都跟做過的太像，沒有加新的。")
        self.say("🧠 請 Claude 想主題中…（約 1 分鐘）")
        threading.Thread(target=go, daemon=True).start()

    def toggle_schedule(self, on):
        rs = schedule.rules()
        if not rs:
            return self.say("還沒有排程規則。可以直接打字，例如「每天凌晨 1 點做一支推鏡的」。\n要停或恢復每晚自動做片的頻道，用 /channels。")
        for r in rs:
            schedule.enable(r["id"], on)
        lines = [schedule.describe(r) for r in schedule.rules()]
        nxt = schedule.next_run()
        tail = f"\n下次自動做片：{nxt:%m/%d %H:%M}" if nxt else "\n目前不會自動做片。"
        return self.say(("▶️ 已啟用排程：\n" if on else "⏸ 已暫停排程：\n") + "\n".join(lines) + tail)

    def status(self):
        lines = []
        cur = jobs.running()
        if cur:
            started = dt.datetime.fromisoformat(cur["started"])
            mins = (dt.datetime.now() - started).total_seconds() / 60
            lines.append(f"正在做：{jobs.label(cur)}，已經 {mins:.0f} 分鐘")
            last = _tail(cur.get("log"))
            if last:
                lines.append(f"最新進度：{last}")
        else:
            lines.append("現在沒有在做片。")
        waiting = [jobs.label(j) for j in jobs.queued()]
        if waiting:
            lines.append("排隊中：" + "、".join(waiting))
        nxt = schedule.next_run()
        if nxt:
            lines.append(f"下次排程：{nxt:%m/%d %H:%M}（主題清單還有 {len(schedule.topics())} 個）")
        return "\n".join(lines)

    def schedule_text(self):
        rs = schedule.rules()
        lines = ["⏰ 排程規則："] + ([schedule.describe(r) for r in rs] or ["（還沒有。可以直接打字，例如「每天凌晨 1 點做一支推鏡的」）"])
        ts = schedule.topics()
        lines.append(schedule.describe_planner())
        lines.append(f"\n📋 主題清單（{len(ts)} 個）：")
        lines += [f"{i}. {t['topic']}" for i, t in enumerate(ts, 1)] or ["（空的，用 /topic 主題 加）"]
        return "\n".join(lines)

    def cancel(self):
        cur = jobs.running()
        if not cur:
            return self.say("現在沒有在做片。")
        jobs.cancel(cur["id"])
        self.say(f"正在停 {jobs.label(cur)}…已經做好的步驟會保留，之後用同主題再做一次會接著做。")

    def _spawn(self, job):
        os.makedirs(os.path.join(DATA, "bot-jobs"), exist_ok=True)
        logpath = os.path.join(DATA, "bot-jobs", f"{dt.datetime.now():%Y%m%d-%H%M%S}-{job.kind}.log")
        job.started = time.time()
        with open(logpath, "w", encoding="utf-8") as out:
            code = subprocess.run(PY + job.argv(), stdout=out, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, text=True).returncode
        with open(logpath, encoding="utf-8") as f:
            return code, f.read()

    def run_side(self, job):
        """不用生成的工作（檢討、配額、環境檢查）不排隊，另開一條執行。"""
        def go():
            code, out = self._spawn(job)
            self.deliver(job, code, out)
        self.say(f"⏳ 執行 {job.kind}…")
        threading.Thread(target=go, daemon=True).start()

    # ---------- 回報 ----------
    def _watch(self):
        while True:
            try:
                self.sync()
            except Exception as e:
                log(f"回報出錯：{type(e).__name__}: {e}")
            time.sleep(10)

    def sync(self, now=None):
        """把工作清單裡要通知 Telegram 的開始、完成、通知傳出去（每件只傳一次）。"""
        now = now or dt.datetime.now()
        for j in jobs.all_jobs():
            if "telegram" not in j.get("notify", []):
                continue
            sent = j.get("delivered") or {}
            if j["state"] == "running" and not sent.get("telegram_start"):
                who = "" if j["source"] == "telegram" else f"（{_source_zh(j['source'])}）"
                self.say(f"🎬 開始做 {jobs.label(j)}{who}")
                jobs.update(j["id"], delivered={**sent, "telegram_start": True})
            elif j["state"] in jobs.FINISHED and not sent.get("telegram"):
                if now - dt.datetime.fromisoformat(j["finished"]) < FRESH:
                    self._lost = False
                    self.deliver_job(j)
                    if self._lost:          # 斷線沒傳出去：留著，10 秒後再傳（以前會直接漏掉）
                        return
                jobs.update(j["id"], delivered={**sent, "telegram": True, "telegram_start": True})

    def deliver_job(self, j):
        if j["kind"] == "notice":
            return self.say(j.get("text") or "")
        if j["state"] == "cancelled":
            return self.say(f"⏹ 已停止 {jobs.label(j)}。")
        r = j.get("result")
        if j["state"] != "done" or not r:
            return self.say(f"⚠️ {jobs.label(j)} 沒有做出成品（{j.get('error')}）。最後的紀錄：\n"
                            + _last_lines(_read(j.get("log")), 15))
        mins = (dt.datetime.fromisoformat(j["finished"]) - dt.datetime.fromisoformat(j["started"])).total_seconds() / 60
        self.deliver_make(jobs.label(j), r, mins, j.get("publish"), j.get("published"))

    def deliver(self, job, code, out):
        if job.kind == "make":  # 舊路徑：直接給 make 的輸出
            done = parse_done(out)
            if not done or not os.path.exists(done["path"]):
                return self.say(f"⚠️ {job.label()} 沒有做出成品（結束代碼 {code}）。最後的紀錄：\n" + _last_lines(out, 15))
            return self.deliver_make(job.label(), done, (time.time() - (job.started or time.time())) / 60)
        if job.kind == "review":
            path = _newest(os.path.join(SOCIAL_HOME, "週檢討", "*.md"))
            if code != 0 or not path:
                return self.say("⚠️ 週檢討沒做成：\n" + _last_lines(out, 15))
            with open(path, encoding="utf-8") as f:
                text = f.read()
            m = re.search(r"## 這週的結論\n(.*?)(\n## |\Z)", text, re.S)
            self.say("📊 這週的結論\n" + (m.group(1).strip() if m else _last_lines(text, 12)))
            try:
                self.bot.send_document(self.chat, path, "完整週檢討")
            except TelegramError as e:
                self.say(f"週檢討檔案傳不上來：{e}\n位置：{path}")
            return
        self.say(("" if code == 0 else "⚠️ ") + _last_lines(out, 40))

    def deliver_make(self, label, done, mins, publish=None, published=None):
        ep = os.path.dirname(done["path"])
        bad, total = qc_summary(ep)
        head = (f"✅ {label} 做好了，品管 {done['ok']}/{done['all']} 全過" if done["ok"] == done["all"]
                else f"⚠️ {label} 做好了，但品管 {done['ok']}/{done['all']}，沒過的不能上傳")
        caption = f"{head}（{mins:.0f} 分鐘）"
        try:
            self.bot.send_video(self.chat, done["path"], caption + "\n（手機預覽版 720p，原檔在 Mac mini）")
        except TelegramError as e:
            self.say(f"{caption}\n影片傳不上來：{e}\n位置：{done['path']}")
        if bad:
            self.say("沒過的項目：\n" + "\n".join(bad))
        copy = os.path.join(ep, "文案.md")
        if os.path.exists(copy):
            with open(copy, encoding="utf-8") as f:
                self.say("📝 文案\n\n" + f.read())
        if not publish:
            return self.say(f"成品在 Mac mini：{ep}\n這支沒有設定上傳，不會自動上傳。")
        if published and published.get("ok"):
            at = published.get("publish_at")
            when = (f"，{dt.datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone():%m/%d %H:%M} 公開"
                    if at else "，維持私人")
            return self.say(f"📤 已上傳到頻道 {published.get('channel')}{when}：{published.get('url')}")
        if not published:
            return self.say(f"📤 上傳結果還沒回來（還在上傳或排隊），之後到控制台「紀錄」看。\n成品在 Mac mini：{ep}")
        self.say(f"📤 沒有上傳：{published.get('error') or '沒有記錄原因（請看控制台「紀錄」這件工作的上傳段落）'}\n成品在 Mac mini：{ep}")


def _source_zh(src):
    if src.startswith("schedule:"):
        return f"排程 {src.split(':', 1)[1]}"
    return {"panel": "控制台", "cli": "命令列"}.get(src, src)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except (OSError, TypeError):
        return ""


def _tail(path):
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = [x.strip() for x in f.readlines() if x.strip()]
    return lines[-1][:200] if lines else ""


def _last_lines(text, n):
    lines = [x for x in (text or "").splitlines() if x.strip()]
    return "\n".join(lines[-n:]) or "（沒有輸出）"


def _newest(pattern):
    files = glob.glob(pattern)
    return max(files, key=os.path.getmtime) if files else None


def main():
    try:
        Server().run_forever()
    except TelegramError as e:
        print("❌", e)
        return 1
    except KeyboardInterrupt:
        return 0
