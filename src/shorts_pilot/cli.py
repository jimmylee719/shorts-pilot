"""shorts-pilot 命令列入口。"""
import argparse
import sys

from . import __version__


def main(argv=None):
    ap = argparse.ArgumentParser(prog="shorts-pilot", description="YouTube Shorts + IG Reels 自動經營")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="檢查這台 Mac 的環境（全部 ✅ 才能用）")
    sub.add_parser("fonts", help="下載字幕字型 Noto Sans TC（OFL，可商用）")
    a = sub.add_parser("auth", help="授權平台帳號（瀏覽器登入，token 存鑰匙圈）")
    a.add_argument("platform", choices=["youtube", "instagram", "telegram"])
    a.add_argument("--account", default="main", help="IG 帳號代號（預設 main）")
    a.add_argument("--client-file", help="Google Cloud 下載的 OAuth 用戶端 JSON（只有第一次要給）")
    a.add_argument("--channel", default="test", help="頻道代號（預設 test＝測試頻道）")
    a.add_argument("--no-browser", action="store_true", help="不自動開瀏覽器，只印出登入網址（遠端操作時用）")
    y = sub.add_parser("youtube", help="YouTube：查綁定頻道、上傳、查狀態")
    y.add_argument("--channel", default="test", help="頻道代號（預設 test＝測試頻道）")
    ysub = y.add_subparsers(dest="ycmd", required=True)
    ysub.add_parser("channels", help="列出已綁定的頻道代號")
    ysub.add_parser("whoami", help="目前授權的是哪個頻道")
    u = ysub.add_parser("upload", help="把一支作品以私人上傳（品管全過才會傳）")
    u.add_argument("folder", help="社群經營/日期/主題 資料夾")
    u.add_argument("--publish-at", help="排程公開時間（ISO 8601，例如 2026-12-15T10:00:00Z）")
    u.add_argument("--yes", action="store_true", help="已經確認過，不再詢問")
    v = ysub.add_parser("status", help="用 videos.list 查一支影片的實際狀態")
    v.add_argument("video_id")
    ig = sub.add_parser("instagram", help="Instagram：查綁定帳號、發佈額度")
    ig.add_argument("--account", default="main", help="IG 帳號代號（預設 main）")
    igsub = ig.add_subparsers(dest="icmd", required=True)
    igsub.add_parser("whoami", help="目前權杖對應的 IG 帳號")
    igsub.add_parser("limit", help="24 小時內還能發幾則（content_publishing_limit）")
    ysub.add_parser("list", help="列出這個頻道最近上傳的影片（含私人）")
    al = ysub.add_parser("ai-label", help="設定並確認 AI 標示（變造或合成內容＝是）；videos.list 讀不到，只能從寫入回應確認")
    al.add_argument("video_id", nargs="+")
    d = ysub.add_parser("delete", help="永久刪除一支影片（會顯示標題，要輸入影片 ID 確認）")
    d.add_argument("video_id")
    r = sub.add_parser("research", help="調查：同主題爆紅 Shorts（官方 API，倍數＝贏過自己頻道中位數幾倍）")
    r.add_argument("query", nargs="+", help="關鍵字，可以給多個")
    r.add_argument("--days", type=int, default=365, help="只看最近幾天發佈的，預設 365")
    r.add_argument("--region", default="US", help="地區代碼，預設 US（英文頻道）；中文頻道用 TW")
    r.add_argument("--lang", default="en", help="語言，預設 en；中文用 zh-Hant")
    rv = sub.add_parser("review", help="週檢討：倍數（贏過頻道中位數幾倍）、留存曲線、依格式／畫風分組（只讀）")
    rv.add_argument("--days", type=int, default=7)
    rv.add_argument("--channel", default="test")
    sub.add_parser("bot", help="啟動 Telegram 窗口（在手機上交辦、收成品；只回應登記過的你）")
    sub.add_parser("quota", help="今天用了多少 YouTube API 配額（每天 10,000，太平洋時間午夜重置）")
    p = sub.add_parser("make", help="P0：給一個主題，離線做出一支 9:16 成品（不發佈）")
    p.add_argument("topic", help="主題，例如「為什麼貓咪喜歡紙箱」")
    p.add_argument("--seconds", type=int, default=40, help="目標長度（秒），預設 40")
    p.add_argument("--lang", choices=["en", "zh"], help="語言（預設看 settings.yaml 的 content.lang，沒有就是 en）")
    p.add_argument("--motion", choices=["i2v", "kenburns"],
                   help="畫面動態：i2v＝AI 圖生影片（預設，慢）；kenburns＝圖片推鏡平移（快）")
    p.add_argument("--day", help="接著做某一天的同主題作品（YYYY-MM-DD），例如刪掉配音後重做；已存在的檔案會沿用")
    args = ap.parse_args(argv)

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
                ig.auth(args.account)
            elif args.icmd == "whoami":
                print(_json.dumps(ig.whoami(args.account), ensure_ascii=False, indent=2))
            elif args.icmd == "limit":
                print(_json.dumps(ig.publishing_limit(args.account), ensure_ascii=False, indent=2))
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
    if args.cmd == "review":
        from .analytics.review import review
        from .publish.youtube import YouTubeError
        try:
            review(args.days, args.channel)
        except YouTubeError as e:
            print("❌", e)
            return 1
        return 0
    if args.cmd == "quota":
        from .analytics import quota
        u = quota.used_today()
        print(f"今天已用 {u['units']} / {quota.DAILY} 單位，還能上傳約 {quota.remaining() // quota.upload_cost()} 支")
        for k, n in sorted(u["calls"].items()):
            print(f"  {k} × {n}")
        return 0
    if args.cmd == "make":
        from .pipeline.run import make
        return make(args.topic, seconds=args.seconds, day=args.day, lang=args.lang, motion=args.motion)
    return 2


if __name__ == "__main__":
    sys.exit(main())
