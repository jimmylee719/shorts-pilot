"""shorts-pilot 命令列入口。"""
import argparse
import json
import signal
import sys
import threading

from . import __version__


def _restore_sigint():
    """shell 用 & 放到背景跑時會讓程式忽略 Ctrl-C，子程式也會繼承；引擎靠 Ctrl-C 停片，所以要恢復。"""
    if signal.getsignal(signal.SIGINT) == signal.SIG_IGN and threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, signal.default_int_handler)


def main(argv=None):
    _restore_sigint()
    ap = argparse.ArgumentParser(prog="shorts-pilot", description="YouTube Shorts + IG Reels 自動經營")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="檢查這台 Mac 的環境（全部 ✅ 才能用）")
    sub.add_parser("fonts", help="下載字幕字型 Noto Sans TC（OFL，可商用）")
    a = sub.add_parser("auth", help="授權平台帳號（瀏覽器登入，token 存鑰匙圈）")
    a.add_argument("platform", choices=["youtube", "instagram", "telegram"])
    a.add_argument("--client-file", help="Google Cloud 下載的 OAuth 用戶端 JSON（只有第一次要給）")
    a.add_argument("--channel", default=None, help="頻道代號（不填＝預設頻道，見控制台「系統」分頁）")
    a.add_argument("--no-browser", action="store_true", help="不自動開瀏覽器，只印出登入網址（遠端操作時用）")
    y = sub.add_parser("youtube", help="YouTube：查綁定頻道、上傳、查狀態")
    y.add_argument("--channel", default=None, help="頻道代號（不填＝預設頻道，見控制台「系統」分頁）")
    ysub = y.add_subparsers(dest="ycmd", required=True)
    ysub.add_parser("channels", help="列出已綁定的頻道代號")
    ysub.add_parser("whoami", help="目前授權的是哪個頻道")
    u = ysub.add_parser("upload", help="把一支作品以私人上傳（品管全過才會傳）")
    u.add_argument("folder", help="社群經營/日期/主題 資料夾")
    u.add_argument("--publish-at", help="排程公開時間（ISO 8601，例如 2026-12-15T10:00:00Z）")
    u.add_argument("--yes", action="store_true", help="已經確認過，不再詢問")
    v = ysub.add_parser("status", help="用 videos.list 查一支影片的實際狀態")
    v.add_argument("video_id")
    ig = sub.add_parser("instagram", help="Instagram Reels（透過 Buffer）：查綁定帳號、排一支、查狀態")
    igsub = ig.add_subparsers(dest="icmd", required=True)
    igsub.add_parser("whoami", help="每個頻道綁定的 IG 帳號還連著嗎")
    ib = igsub.add_parser("bind", help="哪個頻道用哪個 IG 帳號（要先在 Buffer 連好）")
    ib.add_argument("channel", help="頻道代號（例如 howitworks）")
    ib.add_argument("username", help="IG 帳號")
    igsub.add_parser("weekly", help="每週 IG 分析：哪種寫法觸及比較多（引擎每週一和文案分析一起自動跑）")
    iw = igsub.add_parser("followers", help="記下這個帳號現在的追蹤人數（API 沒有，每週檢討看個人頁後記）")
    iw.add_argument("channel")
    iw.add_argument("count", type=int)
    igsub.add_parser("plan", help="每個帳號接下來會排哪幾支、什麼時候（只看，不會排）")
    ip = igsub.add_parser("schedule", help="把一支作品排到 IG（品管全過、沒排過才會排）")
    ip.add_argument("folder", help="社群經營/日期/主題 資料夾")
    ip.add_argument("--at", required=True, help="公開時間，要帶時區（例如 2027-01-02T08:00:00+08:00）")
    ip.add_argument("--channel", required=True, help="頻道代號：發到這個頻道綁定的 IG 帳號")
    ip.add_argument("--cover-ms", type=int, help="封面用影片的第幾毫秒")
    ip.add_argument("--yes", action="store_true", help="已經確認過，不再詢問")
    iq = igsub.add_parser("status", help="查這支在 IG 的實際狀態")
    iq.add_argument("folder")
    ysub.add_parser("list", help="列出這個頻道最近上傳的影片（含私人）")
    al = ysub.add_parser("ai-label", help="設定並確認 AI 標示（變造或合成內容＝是）；videos.list 讀不到，只能從寫入回應確認")
    al.add_argument("video_id", nargs="+")
    pv = ysub.add_parser("private", help="把影片改成私人並取消排程公開（讀回確認）")
    pv.add_argument("video_id", nargs="+")
    d = ysub.add_parser("delete", help="永久刪除一支影片（會顯示標題，要輸入影片 ID 確認）")
    d.add_argument("video_id")
    tr = sub.add_parser("trends", help="爆款趨勢：各頻道同類 Shorts 現在什麼紅、什麼在起來，幫我們的標題打熱門度分數")
    tr.add_argument("--only", action="append", help="只掃這個頻道代號（可重複）；不寫就掃全部在經營的頻道")
    au = sub.add_parser("audience", help="留言題材：讀同類爆紅 Shorts 的熱門留言，挑觀眾在問、做得成 3D 的題目（引擎每週自動跑）")
    au.add_argument("--only", action="append", help="只做這個頻道代號（可重複）")
    r = sub.add_parser("research", help="調查：同主題爆紅 Shorts（官方 API，倍數＝贏過自己頻道中位數幾倍）")
    r.add_argument("query", nargs="+", help="關鍵字，可以給多個")
    r.add_argument("--days", type=int, default=365, help="只看最近幾天發佈的，預設 365")
    r.add_argument("--region", default="US", help="地區代碼，預設 US（英文頻道）；中文頻道用 TW")
    r.add_argument("--lang", default="en", help="語言，預設 en；中文用 zh-Hant")
    rv = sub.add_parser("review", help="週檢討：倍數（贏過頻道中位數幾倍）、留存曲線、依格式／畫風分組（只讀）")
    rv.add_argument("--days", type=int, default=7)
    rv.add_argument("--channel", default=None)
    sub.add_parser("bot", help="啟動 Telegram 窗口（在手機上交辦、收成品；只回應登記過的你）")
    pn = sub.add_parser("panel", help="本機控制台 http://127.0.0.1:8791（做片、素材庫、排程；也會帶起引擎）")
    pn.add_argument("--open", action="store_true", help="啟動後用瀏覽器打開")
    sub.add_parser("engine", help="單獨執行做片引擎與排程（有開 Telegram 窗口的話不用，窗口裡已經有）")
    sc = sub.add_parser("schedule", help="排程：每天幾點自動做片、要不要上傳（不帶參數＝看目前設定）")
    scsub = sc.add_subparsers(dest="scmd")
    ss = scsub.add_parser("set", help="新增或修改一條規則（預設先不啟用，用 schedule on 開）")
    ss.add_argument("--id", default="nightly", help="規則名稱，預設 nightly")
    ss.add_argument("--time", default="01:00", help="幾點開始做，HH:MM，預設 01:00")
    ss.add_argument("--days", default="daily", help="daily 或 mon,wed,fri 這種寫法")
    ss.add_argument("--count", type=int, default=1, help="一次做幾支（1–4）")
    ss.add_argument("--motion", choices=["i2v", "kenburns", "blender"], default="kenburns",
                    help="預設 kenburns（推鏡，一支約 15 分鐘）；blender＝Blender 3D 動畫")
    ss.add_argument("--seconds", type=int, default=40)
    ss.add_argument("--publish", choices=["off", "private", "scheduled"], default="off",
                    help="off＝只做片；private＝品管全過就私人上傳；scheduled＝再加排程公開")
    ss.add_argument("--at", help="scheduled 的公開時間 HH:MM（本地時間）")
    ss.add_argument("--channel", default=None, help="上傳到哪個頻道代號，不填＝預設頻道")
    ss.add_argument("--on", action="store_true", help="設定完直接啟用")
    sp = scsub.add_parser("planner", help="每週自動選題：哪天幾點請 Claude 想幾個主題")
    sp.add_argument("--day", choices=["mon", "tue", "wed", "thu", "fri", "sat", "sun"])
    sp.add_argument("--time", help="HH:MM")
    sp.add_argument("--count", type=int, help="一次想幾個（1–14），預設 7")
    g = sp.add_mutually_exclusive_group()
    g.add_argument("--on", action="store_true", help="啟用")
    g.add_argument("--off", action="store_true", help="暫停")
    for name, h in (("on", "啟用"), ("off", "暫停")):
        x = scsub.add_parser(name, help=f"{h}一條規則")
        x.add_argument("id", nargs="?", default="nightly")
    tp = sub.add_parser("topics", help="主題清單：排程從最上面一個拿來做（不帶參數＝列出）")
    tpsub = tp.add_subparsers(dest="tcmd")
    ta = tpsub.add_parser("add", help="加主題")
    ta.add_argument("topic", nargs="+")
    tpl = tpsub.add_parser("plan", help="現在就請 Claude 想幾個新主題加進清單（約 1 分鐘）")
    tpl.add_argument("--count", type=int, default=7)
    tr = tpsub.add_parser("rm", help="刪掉第幾個")
    tr.add_argument("index", type=int)
    sub.add_parser("scenes", help="列出 Blender 程式場景片型（做片 --motion scene --scene 代號）")
    vp = sub.add_parser("variants", help="場景片變化版：列出每支能不能用（模擬結果和文案一致才進片庫）")
    vp.add_argument("--simulate", metavar="片型:變化版", help="只跑這個變化版的物理模擬（不渲染，約 3 分鐘），量完再列一次")
    sub.add_parser("quota", help="今天用了多少 YouTube API 配額（每天 10,000，太平洋時間午夜重置）")
    tr = sub.add_parser("taskrun", help="Claude App 排程任務跑完時記一筆（控制台「運作圖」用來判斷有沒有真的跑）")
    tr.add_argument("task", help="排程任務代號，例如 shorts-daily-new-scene")
    tr.add_argument("--note", default="", help="這次做了什麼（一句話）")
    tr.add_argument("--ok", choices=["yes", "no"], default="yes", help="有沒有做成")
    tu = sub.add_parser("turn", help="Claude App 排程開工前領號碼牌：一次只准一個在做（重開機後一起補跑也不會撞）；taskrun 會還掉")
    tu.add_argument("task", help="排程任務代號")
    tu.add_argument("--wait", type=float, default=0, help="別人在做時最多等幾分鐘")
    tu.add_argument("--extend", action="store_true", help="自己做超過 3 小時：再延 3 小時")
    lf = sub.add_parser("longform", help="長片（16:9）：品管、上傳到下一個公開時段")
    lf.add_argument("lcmd", choices=["cover", "qc", "upload", "teaser", "cards"],
                    help="cover＝照 工作檔/cover-spec.json 做封面候選；teaser＝照 teaser/spec.json 做直式預告（上傳由引擎接手）；cards＝照 cards/spec.json 做英文故事的 IG 文法小卡")
    lf.add_argument("--pick", type=int, help="cover 用：把第幾個候選定為 cover.jpg")
    lf.add_argument("folder", help="社群經營/日期/主題 資料夾（要有 final_16x9.mp4、cover.jpg、工作檔/longform.json、review.json）")
    lf.add_argument("--channel", default="aibuilds", help="頻道代號（預設 aibuilds＝Colossal Versus）")
    rl = sub.add_parser("related", help="長片公開了、預告還沒設「相關影片」的清單（排程 shorts-teaser-related 用瀏覽器去設）")
    rl.add_argument("--done", metavar="影片ID", help="已在 YouTube 工作室設好並重新載入確認過")
    cl = sub.add_parser("copylab", help="每週文案與內容分析：標題寫法、題材、畫面、聲音照真實數據怎麼改（只讀；引擎每週一 17:30 自動跑）")
    cl.add_argument("--only", action="append", help="只做這個頻道代號（可重複）")
    cl.add_argument("--show", action="store_true", help="不重抓，只印出現在給寫文案用的指示")
    bd = sub.add_parser("brand", help="頻道形象：看各頻道的介紹和頻道關鍵字還缺哪些觀眾在搜的字；每週檢討用它改（每頻道 28 天最多一次、可還原）")
    bd.add_argument("code", nargs="?", help="頻道代號；不寫就列出全部（只讀）")
    bd.add_argument("--set", metavar="JSON", help='要改成的內容：{"description", "keywords", "reason"}')
    bd.add_argument("--undo", action="store_true", help="還原成上一版")
    sb = sub.add_parser("scene-bar", help="新場景的評審門檻：這個頻道以前最高幾分、哪一支（給評審當同一把尺）")
    sb.add_argument("channel", help="頻道代號，例如 impact")
    sub.add_parser("series", help="每週固定系列（例如「AI 學會一件事」）：手上幾集、這一場該不該做下一集、下一集是什麼")
    sub.add_parser("stock", help="短片庫存：每個頻道手上幾個場景、每天要幾支、還缺幾支（最缺的排第一）")
    fr = sub.add_parser("fresh", help="不重複題材：列出做過的主角；加英文主角名稱就查做過沒有")
    fr.add_argument("subject", nargs="?", help='例如 "hydraulic press"')
    dr = sub.add_parser("direction", help="題材方向：哪種片最多人看、路線圖接下來先做什麼")
    dr.add_argument("--only", nargs="*", help="只看這些頻道代號")
    rp = sub.add_parser("repair", help="品管沒過的片：請 Claude 找原因修好，修好自動重做、照原排程上傳（引擎自動呼叫）")
    rp.add_argument("job", help="品管沒過的那件工作編號")
    p = sub.add_parser("make", help="P0：給一個主題，離線做出一支 9:16 成品（不發佈）")
    p.add_argument("topic", help="主題，例如「馬桶沖水怎麼運作」")
    p.add_argument("--seconds", type=int, default=40, help="目標長度（秒），預設 40")
    p.add_argument("--lang", choices=["en", "zh"], help="語言（預設看 settings.yaml 的 content.lang，沒有就是 en）")
    p.add_argument("--motion", choices=["i2v", "kenburns", "blender", "scene"],
                   help="畫面動態：i2v＝AI 圖生影片（預設，慢）；kenburns＝圖片推鏡平移（快）；"
                        "blender＝用 AI 工作室的 Blender 把核准的 3D 模型做成動畫（resources/blender_models.yaml）；"
                        "scene＝Blender 程式場景片型（--scene，見 shorts-pilot scenes）")
    p.add_argument("--scene", help="--motion scene 用哪個場景（resources/scenes.yaml 的代號；變化版寫「片型:變化版」，見 shorts-pilot variants）")
    p.add_argument("--lines-json", help="--motion scene 的旁白（JSON 字串陣列，句數要和範本一樣；不給＝範本預設）")
    p.add_argument("--day", help="接著做某一天的同主題作品（YYYY-MM-DD），例如刪掉配音後重做；已存在的檔案會沿用")
    args = ap.parse_args(argv)
    if getattr(args, "channel", "") is None:  # 沒指定頻道＝預設頻道（控制台「系統」分頁可改）
        from . import settings
        args.channel = settings.default_channel()

    if args.cmd == "turn":
        from .engine import turn
        busy = turn.wait(args.task, args.wait, args.extend)
        print(f"還沒輪到：{busy['task']} 從 {busy['at'][11:16]} 開始在做" if busy else
              "輪到你了，開工。這一場做到 {} 為止（下一場：{}）：提早 10 分鐘存好進度、跑 taskrun 還號碼牌".format(
                  turn.deadline()[0].strftime("%H:%M"), turn.deadline()[1]))
        return 3 if busy else 0
    if args.cmd == "taskrun":
        from .engine import turn
        from .panel import automap
        turn.give_back(args.task)
        r = automap.record_task(args.task, args.note, args.ok == "yes")
        from .engine import jobs            # 排程做了什麼也要到 Telegram（使用者 2026-12-24）
        jobs.add("notice", source="task", notify=["telegram"],
                 text=f"{'🤖' if r['ok'] else '⚠️'} {automap.TASK_ZH.get(args.task, args.task)}{'' if r['ok'] else '沒做成'}：{r['note'] or '沒有寫說明'}")
        return 0
    if args.cmd == "related":
        from .pipeline import teaser
        if args.done:
            ok = teaser.related_done(args.done)
            print("✅ 記好了" if ok else "❌ 清單裡沒有這支")
            return 0 if ok else 1
        rows = teaser.related()
        for r in rows:
            print(f"預告：{r['title']}\n  編輯頁：https://studio.youtube.com/video/{r['id']}/edit\n  要選的長片：{r['film_title']}\n  設好後：shorts-pilot related --done {r['id']}")
        print(f"共 {len(rows)} 支要設")
        return 0
    if args.cmd == "longform":
        from .pipeline import longform
        from .publish.youtube import YouTubeError
        if args.lcmd == "cover":
            from .pipeline import cover
            res = cover.build(args.folder, args.pick)
            for r in res:
                print("✅" if not r["problems"] else "❌", r["n"], r["idea"], "；".join(r["problems"]))
            print("比較圖：", args.folder + "/工作檔/封面/phone.jpg")
            return 0 if all(not r["problems"] for r in res if args.pick in (None, r["n"])) else 1
        if args.lcmd == "teaser":
            from .pipeline import teaser
            res = teaser.build(args.folder)
            for ep, rows in res:
                print(ep)
                for r in rows:
                    print("✅" if r["ok"] else "❌", r["check"], r["detail"])
            return 0 if all(r["ok"] for _, rows in res for r in rows) else 1
        if args.lcmd == "cards":
            from .pipeline import storycards
            ep, rows = storycards.build(args.folder)
            print(ep)
            for r in rows:
                print("✅" if r["ok"] else "❌", r["check"], r["detail"])
            return 0 if all(r["ok"] for r in rows) else 1
        if args.lcmd == "qc":
            rows = longform.qc(args.folder)
            for r in rows:
                print("✅" if r["ok"] else "❌", r["check"], r["detail"])
            return 0 if all(r["ok"] for r in rows) else 1
        try:
            print(longform.upload(args.folder, args.channel))
        except YouTubeError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd == "repair":
        from .pipeline import repair
        row = repair.run(args.job)
        return 0  # 修好沒修好都記在 repairs.jsonl，日報會寫
    if args.cmd == "doctor":
        from .doctor import run
        return run()
    if args.cmd == "fonts":
        from .fonts import install
        install()
        return 0
    if args.cmd == "auth" and args.platform == "telegram":
        from .bot.setup import auth as tg_auth
        return tg_auth()
    if args.cmd == "bot":
        from .bot.server import main as bot_main
        return bot_main()
    if args.cmd == "instagram" or (args.cmd == "auth" and args.platform == "instagram"):
        import json as _json
        from .publish import instagram as ig
        try:
            if args.cmd == "auth":
                ig.auth()
            elif args.icmd == "whoami":
                if not ig.accounts():
                    raise ig.InstagramError("還沒綁定任何 IG 帳號：shorts-pilot instagram bind <頻道代號> <IG 帳號>")
                for code in ig.accounts():
                    print(f"{code}：@{ig.whoami(code)['name']} 已連線")
            elif args.icmd == "bind":
                print(f"✅ {args.channel} → @{ig.bind(args.channel, args.username)['name']}")
            elif args.icmd == "weekly":
                from .analytics import iglab
                print(iglab.report(iglab.run()))
            elif args.icmd == "followers":
                from .analytics import iglab
                if args.channel not in ig.accounts():
                    raise ig.InstagramError(f"{args.channel} 還沒綁定 IG 帳號")
                iglab.note_followers(args.channel, args.count)
                print(iglab.followers_text(args.channel))
            elif args.icmd == "plan":
                from .engine import reels
                print(reels.plan_text())
            elif args.icmd == "status":
                print(_json.dumps(ig.refresh(args.folder), ensure_ascii=False, indent=2))
            else:
                import datetime as _dt
                due = _dt.datetime.fromisoformat(args.at)
                from .engine import channels
                name = channels.channel(args.channel).get("name", args.channel)
                print(ig.load_episode(args.folder, name, args.channel)[1], f"\n\n發到：{args.channel}\n公開時間：{due}")
                if not args.yes and input("排到 Instagram？輸入 yes：").strip() != "yes":
                    print("沒有排")
                    return 1
                print(_json.dumps(ig.schedule(args.folder, due, args.channel, args.cover_ms, name), ensure_ascii=False, indent=2))
        except ig.InstagramError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd in ("auth", "youtube"):
        import json as _json
        from .publish import youtube as yt
        try:
            if args.cmd == "auth":
                yt.auth(args.channel, args.client_file, args.no_browser)
            elif args.ycmd == "channels":
                from . import settings as _st
                chans = _st.load().get("youtube", {}).get("channels", {})
                print(_json.dumps(chans, ensure_ascii=False, indent=2) if chans else "還沒有綁定任何頻道")
            elif args.ycmd == "whoami":
                print(yt.whoami(args.channel))
            elif args.ycmd == "status":
                print(_json.dumps(yt.verify(args.video_id, channel=args.channel), ensure_ascii=False, indent=2))
            elif args.ycmd == "list":
                for v in yt.list_videos(args.channel):
                    print(f"{v['id']}  {v['privacyStatus']:<8} {v['publishAt'] or v['publishedAt'][:10]}  {v['title']}")
            elif args.ycmd == "ai-label":
                for vid in args.video_id:
                    print(f"{vid}  AI 標示：{'是' if yt.set_ai_label(vid, True, channel=args.channel) else '否'}（YouTube 回應確認）")
            elif args.ycmd == "private":
                for vid in args.video_id:
                    print(f"{vid}  {yt.make_private(vid, channel=args.channel)}（YouTube 回應確認）")
            elif args.ycmd == "delete":
                return 0 if yt.delete(args.video_id, args.channel) else 1
            elif args.ycmd == "upload":
                if not args.yes and input(f"確定要上傳到代號「{args.channel}」的頻道嗎？輸入 yes：").strip() != "yes":
                    print("已取消")
                    return 1
                print(_json.dumps(yt.upload(args.folder, args.publish_at, args.channel), ensure_ascii=False, indent=2))
        except yt.YouTubeError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd == "trends":
        from .research import trends
        ok = True
        for code in args.only or trends.codes():
            try:
                print(trends.telegram_text(trends.scan(code)))
            except Exception as e:
                ok = False
                print(f"❌ {code}：{type(e).__name__}: {e}")
        return 0 if ok else 1
    if args.cmd == "audience":
        from .research import audience
        ok = True
        for code in args.only or audience.codes():
            try:
                print(audience.report_md(code, audience.scan(code)))
            except Exception as e:
                ok = False
                print(f"❌ {code}：{type(e).__name__}: {e}")
        return 0 if ok else 1
    if args.cmd == "research":
        from .publish.youtube import YouTubeError
        from .research.viral import search
        try:
            for q in args.query:
                search(q, days=args.days, region=args.region, lang=args.lang)
        except YouTubeError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd == "brand":
        import json
        from .analytics import brand
        from .engine import channels as _chs
        ok = True
        for code in [args.code] if args.code else _chs.managed():
            try:
                if args.code and (args.set or args.undo):
                    new = None
                    if args.set:
                        with open(args.set, encoding="utf-8") as f:
                            new = json.load(f)
                    brand.apply(code, new, undo=args.undo)
                print(brand.report(code, brand.snapshot(code)) + "\n")
            except Exception as e:
                ok = False
                print(f"❌ {code}：{type(e).__name__}: {e}")
        return 0 if ok else 1
    if args.cmd == "copylab":
        from .analytics import copylab
        from .engine import channels as _chs
        if not args.show:
            copylab.run(args.only)
        for code in args.only or _chs.managed():
            print(f"[{code}]\n{copylab.hint(code) or '（還沒有數據）'}")
            if copylab.content_hint(code):
                print("內容（題材、畫面、節奏、聲音）：\n" + copylab.content_hint(code))
        return 0
    if args.cmd == "series":
        from .engine import series
        for s in series.status():
            last = "還沒上架過" if s["days_since"] is None else f"上一集 {s['days_since']} 天前上傳"
            print(f"{s['name']}（{s['id']}，{s['channel']}）：{'這一場做下一集' if s['make'] else '這一場不用做'}（{s['why']}）；"
                  f"已上架 {s['done']} 集、{last}；手上 {len(s['ready'])} 集、題庫剩 {s['left']} 題")
            if s["next"]:
                print(f"下一集：{s['next']['id']}：{s['next']['idea']}")
        return 0
    if args.cmd == "stock":
        from .engine import channels
        rows = channels.stock()
        for r in rows:
            print(f"{'🔴' if r['urgent'] else '🟡' if r['need'] else '🟢'} {r['name']}（{r['channel']}）：手上 {r['have']} 個場景，每天 {r['per_day']} 支，還缺 {r['need']} 支")
        print("🔴 快斷片：這一場先做新場景（13:00 的長片場也讓出來）" if any(r["urgent"] for r in rows) else
              "還沒到安全量：照排程繼續補" if any(r["need"] for r in rows) else "庫存夠")
        return 0
    if args.cmd == "fresh":
        from .panel.overview import _yaml
        from .pipeline import fresh, scene
        out = fresh.text(scene.load_yaml(), _yaml("long_topics.yaml").get("topics") or [], args.subject)
        print(out)
        return 1 if out.startswith("❌") else 0
    if args.cmd == "direction":
        from .engine import channels as _chs, direction
        for code in args.only or _chs.active():
            print(direction.text(code))
        return 0
    if args.cmd == "scene-bar":
        from .pipeline import quality, scene
        need, who = quality.bar(args.channel, scene.load_yaml())
        print(f"{args.channel}：新場景評審要 {need:g} 分以上（只能更高或相等；到 {quality.CAP} 分以後維持就好）")
        print(f"最高分的是 {who}，成片：{quality.reference(who) or '找不到，改渲它的關鍵格'}" if who else "還沒有打過分的場景")
        return 0
    if args.cmd == "review":
        from .analytics.review import review
        from .publish.youtube import YouTubeError
        try:
            review(args.days, args.channel)
        except YouTubeError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd == "panel":
        from .panel.server import main as panel_main
        return panel_main(open_browser=args.open)
    if args.cmd == "engine":
        from .engine.worker import main as engine_main
        return engine_main()
    if args.cmd == "schedule":
        from .engine import schedule as sch
        try:
            if args.scmd == "set":
                days = sch.DAYS if args.days == "daily" else [d.strip() for d in args.days.split(",")]
                rule = {"id": args.id, "enabled": args.on, "days": days, "time": args.time, "count": args.count,
                        "motion": args.motion, "seconds": args.seconds,
                        "publish": {"mode": args.publish, "channel": args.channel, "at": args.at}}
                sch.set_rule(rule)
            elif args.scmd == "planner":
                on = True if args.on else False if args.off else None
                sch.set_planner(day=args.day, time=args.time, count=args.count, enabled=on)
            elif args.scmd in ("on", "off"):
                if not sch.enable(args.id, args.scmd == "on"):
                    print(f"❌ 沒有叫 {args.id} 的規則")
                    return 1
        except ValueError as e:
            print("❌", e)
            return 1
        rs = sch.rules()
        print("\n".join(sch.describe(r) for r in rs) if rs else "還沒有排程規則（shorts-pilot schedule set --help）")
        nxt = sch.next_run()
        print(f"下次自動做片：{nxt:%Y-%m-%d %H:%M}" if nxt else "目前不會自動做片")
        print(sch.describe_planner())
        print(f"主題清單：{len(sch.topics())} 個（shorts-pilot topics）")
        return 0
    if args.cmd == "topics":
        from .engine import schedule as sch
        try:
            if args.tcmd == "add":
                n = sch.add_topic(" ".join(args.topic))
                print(f"✅ 已加入，第 {n} 個")
            elif args.tcmd == "plan":
                from .engine import planner
                planner.plan(args.count)
            elif args.tcmd == "rm":
                print(f"✅ 已刪掉：{sch.remove_topic(args.index)}")
        except ValueError as e:
            print("❌", e)
            return 1
        ts = sch.topics()
        print("\n".join(f"{i}. {t['topic']}" for i, t in enumerate(ts, 1)) if ts else "主題清單是空的")
        return 0
    if args.cmd == "quota":
        from .analytics import quota
        from . import settings as _st
        seen = set()
        for ch in _st.channels() or [_st.default_channel()]:
            u = quota.used_today(ch)
            if u["project"] in seen:
                continue
            seen.add(u["project"])
            print(f"Cloud 專案 {u['project']}：今天已用 {u['units']} / {quota.DAILY} 單位，"
                  f"還能上傳約 {quota.remaining(ch) // quota.upload_cost()} 支")
            for k, n in sorted(u["calls"].items()):
                print(f"  {k} × {n}")
        return 0
    if args.cmd == "scenes":
        from .pipeline import scene
        for k, t in scene.templates().items():
            print(f"{k}\t{t['menu']}\t{t['seconds']:.0f} 秒\t旁白 {len(t['narration'])} 句\t渲染約 {t.get('est_min')} 分鐘")
        return 0
    if args.cmd == "variants":
        from .pipeline import scene, variants
        if args.simulate:
            t = scene.templates().get(args.simulate)
            if not t or not t.get("variant"):
                print(f"沒有這個變化版：{args.simulate}（shorts-pilot variants 看有哪些）")
                return 1
            scene.simulate(t["base"], t["params"])
        bad = []
        for k, t in scene.templates(with_bad=bad).items():
            if t.get("variant"):
                print(f"{'✅' if t['ready'] else '⏳'} {k}\t{t['channel']}\t{json.dumps(t['params'])}\t{t['check']}")
        for k, why in bad:
            print(f"❌ {k}\t" + "；".join(why))
        return 0
    if args.cmd == "make":
        from .pipeline.run import make
        if args.motion == "scene" and not args.scene:
            ap.error("--motion scene 要加 --scene 代號（shorts-pilot scenes 看有哪些）")
        import json as _js
        lines = _js.loads(args.lines_json) if args.lines_json else None
        return make(args.topic, seconds=args.seconds, day=args.day, lang=args.lang, motion=args.motion,
                    scene_id=args.scene, lines=lines)
    return 2


if __name__ == "__main__":
    sys.exit(main())
