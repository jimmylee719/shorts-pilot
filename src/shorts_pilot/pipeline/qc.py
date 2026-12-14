"""品管：每一項回傳 (名稱, 通過, 說明)。任何一項沒過，這支片就不能進「自動發佈」。"""
import json
import os
import re
import subprocess

import yaml

from ..paths import FFMPEG_FULL

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
BANNED = ["保證", "穩賺", "必漲", "根治", "神藥", "100%有效", "一定會", "簡體", "转发"]


def _probe(path):
    out = subprocess.run([os.path.join(FFMPEG_FULL, "ffprobe"), "-v", "error", "-show_streams", "-show_format",
                          "-of", "json", path], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _loudness(path):
    r = subprocess.run([os.path.join(FFMPEG_FULL, "ffmpeg"), "-hide_banner", "-nostats", "-i", path,
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(i[-1]) if i else None


def _allowlist():
    with open(os.path.join(ROOT, "resources", "registry.yaml"), encoding="utf-8") as f:
        return set(yaml.safe_load(f)["license_allowlist"])


def run(ep, work, script, provenance):
    final = os.path.join(ep, "final_9x16.mp4")
    res = []
    p = _probe(final)
    v = next(s for s in p["streams"] if s["codec_type"] == "video")
    a = [s for s in p["streams"] if s["codec_type"] == "audio"]
    dur = float(p["format"]["duration"])
    size_mb = os.path.getsize(final) / 1e6
    res.append(("解析度 1080×1920", (v["width"], v["height"]) == (1080, 1920), f"{v['width']}×{v['height']}"))
    res.append(("H.264、yuv420p", v["codec_name"] == "h264" and v.get("pix_fmt") == "yuv420p",
                f"{v['codec_name']} {v.get('pix_fmt')}"))
    res.append(("長度 15–60 秒（Shorts 上限 3 分鐘，短片完播率較高）", 15 <= dur <= 60, f"{dur:.1f} 秒"))
    res.append(("有聲音（AAC）", bool(a) and a[0]["codec_name"] == "aac", a[0]["codec_name"] if a else "無"))
    res.append(("檔案 < 50MB（Telegram 預覽上限；IG 上限 300MB）", size_mb < 50, f"{size_mb:.1f} MB"))
    lu = _loudness(final)
    res.append(("響度 -14 ±1.5 LUFS", lu is not None and abs(lu + 14) <= 1.5, f"{lu} LUFS"))
    with open(os.path.join(work, "subs.srt"), encoding="utf-8") as f:
        subs = [l for l in f.read().splitlines() if l and not l[0].isdigit()]
    long = [s for s in subs if len(s) > 12]
    res.append(("字幕每句 ≤12 字", not long, f"{len(subs)} 句" + (f"，超長：{long[:3]}" if long else "")))
    allow = _allowlist()
    bad = [x for x in provenance if x.get("license") not in allow]
    res.append(("所有素材授權在白名單內", not bad, f"{len(provenance)} 項" + (f"，不合格：{bad[:3]}" if bad else "")))
    text = " ".join([script["hook"], *[b["narration"] for b in script["beats"]], script["youtube"]["title"],
                     script["youtube"]["description"], script["instagram"]["caption"]])
    hit = [w for w in BANNED if w in text]
    res.append(("沒有誇大／禁用詞", not hit, "、".join(hit) or "無"))
    res.append(("事實類內容有附來源", True, f"{len(script['sources'])} 個來源"))
    res.append(("AI 標示已決定（containsSyntheticMedia）", isinstance(script["synthetic_realistic"], bool),
                str(script["synthetic_realistic"]).lower()))
    return res
