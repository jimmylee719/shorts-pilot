"""控制台的「做片流程」：從工作紀錄判斷做到第幾步，並找出最新生出來的畫面給介面即時預覽。

只讀檔案，不碰流水線。紀錄的字樣來自 pipeline/run.py、blender.py、qc.py 的 log()。"""
import glob
import os
import re

from ..paths import OUTPUT, SOCIAL_HOME, STAGING

# 每一步：介面上的名字、一句白話說明
STEPS = [
    ("構思", "Claude 想角度、寫旁白和每段畫面"),
    ("畫面", "AI 工作室畫每一段的圖（Blender 模式是規劃 3D 鏡頭）"),
    ("聲音", "配樂和英文配音"),
    ("動起來", "把畫面做成會動的影片"),
    ("剪輯", "接起畫面、配音、配樂，加上字幕"),
    ("品管", "最多 19 項自動檢查：畫質、響度、授權、唸錯字…"),
    ("完成", "成品放進素材庫"),
]

# (第幾步開始, 紀錄裡出現就算進到這一步)
MARKS = [
    (1, re.compile(r"腳本：|Blender 鏡頭：|ComfyUI 已啟動")),
    (2, re.compile(r"生圖 完成|Blender 鏡頭：|配樂 完成")),
    (3, re.compile(r"動態畫面：|Blender 動畫：|配音 完成")),
    (4, re.compile(r"畫面完成：|^字幕 ")),
    (5, re.compile(r"^[✅❌] ")),
    (6, re.compile(r"^完成，")),
]
EXT = (".png", ".jpg", ".jpeg", ".webp", ".mp4")


def _lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [re.sub(r"^\d\d:\d\d:\d\d ", "", x.rstrip()) for x in f if x.strip()]
    except (OSError, TypeError):
        return []


def episode_dir(lines):
    for x in lines[:5]:
        m = re.search(r"→ (.+)$", x)
        if m and m.group(1).startswith(SOCIAL_HOME):
            return m.group(1)
    return None


def _segments(lines):
    """「動起來」這一步做了幾段／共幾段。"""
    total = done = 0
    for x in lines:
        m = re.search(r"(\d+) 段要(做|渲染)", x)
        if m:
            total = int(m.group(1))
        if re.match(r"b\d\d：(完成|已去掉開頭跳色)", x):
            done += 1
    return done, total


def state(job):
    """回傳 {"step": 0–6, "steps": [...], "detail": 白話句子, "seg": [做了, 共]}。"""
    lines = _lines(job.get("log"))
    step = 0
    for i, rx in MARKS:
        if any(rx.search(x) for x in lines):
            step = max(step, i)
    if job.get("state") == "done":
        step = 6
    done, total = _segments(lines)
    if step == 3 and total and not done:  # i2v 在做完前不印每段，改數暫存區的檔案
        ep = episode_dir(lines)
        if ep:
            done = len(_clip_files(ep))
    last = next((x for x in reversed(lines) if not x.startswith("  ")), "")
    return {"step": step, "steps": [{"name": n, "help": h} for n, h in STEPS],
            "detail": _human(last), "seg": [min(done, total), total] if total else None}


def _human(line):
    """把最後一行紀錄改成給人看的一句話。"""
    rules = [
        (r"^開始：", "收到主題，準備開工"),
        (r"^輪替：", "挑這支的格式和畫風"),
        (r"^大腦", "Claude 在寫腳本"),
        (r"^腳本：", "腳本寫好了，準備畫面"),
        (r"ComfyUI 正在跑別的工作", "AI 工作室正在忙別的，排隊等它"),
        (r"ComfyUI 已啟動", "AI 工作室開機中"),
        (r"ComfyUI 空出來", "輪到我們了，AI 工作室開始畫"),
        (r"^Blender 鏡頭", "3D 鏡頭規劃好了"),
        (r"Blender 渲染", "Blender 正在渲染 3D 動畫"),
        (r"^動態畫面", "AI 正在把圖變成影片（每段 10–14 分鐘）"),
        (r"^生圖 完成", "圖畫好了"),
        (r"^配樂 完成", "配樂好了"),
        (r"^配音 完成", "配音好了"),
        (r"漂移", "檢查 AI 影片有沒有走樣"),
        (r"^畫面完成", "畫面都好了，開始剪輯"),
        (r"字幕", "上字幕"),
        (r"^[✅❌]", "品管檢查中"),
        (r"^完成，", "做好了"),
    ]
    for rx, text in rules:
        if re.search(rx, line):
            return text
    return line[:60]


def _clip_files(ep):
    day, slug = os.path.basename(os.path.dirname(ep)), os.path.basename(ep)
    return glob.glob(os.path.join(OUTPUT, "videos", "_shorts-pilot暫存", f"{day}_{slug}", "clips", "b*.mp4"))


def preview(job):
    """這件工作最新生出來的圖或影片的完整路徑（只找這支片自己的資料夾和暫存區）。"""
    ep = episode_dir(_lines(job.get("log")))
    if not ep:
        return None
    day, slug = os.path.basename(os.path.dirname(ep)), os.path.basename(ep)
    roots = [os.path.join(ep, "素材"), os.path.join(STAGING, f"{day}_{slug}"),
             os.path.join(OUTPUT, "videos", "_shorts-pilot暫存", f"{day}_{slug}")]
    files = [p for r in roots for p in glob.glob(os.path.join(r, "**", "*"), recursive=True)
             if p.lower().endswith(EXT) and os.path.getsize(p) > 2048]
    vis = [p for p in files if "/music/" not in p and "/vo/" not in p]
    return max(vis, key=os.path.getmtime) if vis else None
