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
    p = sub.add_parser("make", help="P0：給一個主題，離線做出一支 9:16 成品（不發佈）")
    p.add_argument("topic", help="主題，例如「為什麼貓咪喜歡紙箱」")
    p.add_argument("--seconds", type=int, default=40, help="目標長度（秒），預設 40")
    args = ap.parse_args(argv)

    if args.cmd == "doctor":
        from .doctor import run
        return run()
    if args.cmd == "fonts":
        from .fonts import install
        install()
        return 0
    if args.cmd == "make":
        from .pipeline.run import make
        return make(args.topic, seconds=args.seconds)
    return 2


if __name__ == "__main__":
    sys.exit(main())
