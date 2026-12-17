"""控制台「系統」分頁的健康檢查：跑 shorts-pilot doctor，把每一行整理成 {ok, warn, label, fix, optional}。只讀。"""
import re
import subprocess
import sys


def parse(text):
    items, summary = [], None
    for line in text.splitlines():
        m = re.match(r"^(✅|❌) (.+)$", line)
        if m:
            label, fix = m.group(2), None
            if "→" in label:  # 選用項目把修法寫在同一行
                label, fix = (x.strip() for x in label.split("→", 1))
            items.append({"ok": m.group(1) == "✅", "label": label.strip(), "fix": fix,
                          "optional": "選用" in label,
                          "warn": m.group(1) == "✅" and bool(fix or "只剩" in label or "還沒" in label or "沒在跑" in label or "沒開" in label
                                                                  or "沒有啟用" in label or "不能用" in label)})
        elif line.strip().startswith("→") and items:
            items[-1]["fix"] = line.strip()[1:].strip()
        elif re.match(r"^\d+/\d+ 項通過$", line.strip()):
            summary = line.strip()
    return {"items": items, "summary": summary, "bad": sum(1 for i in items if not i["ok"]),
            "warn": sum(1 for i in items if i["warn"])}


def run():
    try:
        p = subprocess.run([sys.executable, "-m", "shorts_pilot.cli", "doctor"], capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return {"items": [], "summary": None, "bad": 1, "warn": 0, "error": "健康檢查超過 60 秒沒跑完"}
    out = parse(p.stdout)
    if not out["items"]:
        out["error"] = (p.stderr or "健康檢查沒有輸出")[-300:]
    return out
