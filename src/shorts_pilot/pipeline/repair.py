"""品管沒過 → 自動修 → 回到排程（使用者 2026-12-21：系統核心是完全自動化，沒驗收通過就要改，改好一樣回到排程上傳，
Telegram 日報要說清楚改了什麼、上傳結果）。

第一層（程式內建，worker.auto_revoice）：只差配音聽寫比對 → 重配那句、同資料夾重做一次。
第二層（這個檔）：還是沒過、或是別的項目沒過 → 請 Claude Code 在 repo 裡找出原因、修片型或流程、跑測試、commit+push，
再排同一支重做（同樣的上傳設定）。這次沒修好就換做法接著修，每支片每天最多 MAX_REPAIRS 次；當天還是不過，
片留在片庫，隔天晚上再排、帶著以前試過的紀錄接著修（使用者 2026-12-24：不能沒過就結束）。每次都寫進日報。
每次修的紀錄寫在 DATA/repairs.jsonl（日報讀這份）。
"""
import datetime as dt
import json
import os
import shutil
import subprocess

from ..paths import DATA

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
LOG = os.path.join(DATA, "repairs.jsonl")
MAX_REPAIRS = 4      # 2026-12-22 使用者：品管沒過就繼續調整，要找到解法（原本 2）；都沒過由 channels.guard 換別支補
TIMEOUT = 40 * 60

# 只開修片需要的工具：讀寫檔、跑測試、檢查個資、git、做片指令（不能上傳：upload 不在清單裡）
ALLOWED = ["Read", "Edit", "Write", "Glob", "Grep",
           "Bash(.venv/bin/python -m pytest*)", "Bash(bash scripts/check-private.sh*)",
           "Bash(git status*)", "Bash(git diff*)", "Bash(git add*)", "Bash(git commit*)", "Bash(git push*)",
           "Bash(git pull --rebase*)", "Bash(.venv/bin/shorts-pilot scenes*)", "Bash(.venv/bin/shorts-pilot variants*)",
           "Bash(ffprobe*)", "Bash(ffmpeg*)", "Bash(cat *)", "Bash(ls *)", "Bash(grep *)", "Bash(tail *)", "Bash(head *)"]

SCHEMA = {"type": "object", "required": ["fixed", "summary"], "properties": {
    "fixed": {"type": "boolean", "description": "找到原因而且改好了（重做應該會過）"},
    "needs_user": {"type": "boolean", "description": "只有使用者能解決（金鑰、付費、下載新素材）才填 true；其他都填 false，系統會換做法再修"},
    "summary": {"type": "string", "description": "給使用者看的一句話：哪一項沒過、原因、改了什麼"},
    "files": {"type": "array", "items": {"type": "string"}},
    "commit": {"type": "string"}}}

PROMPT = """你是 shorts-pilot 的自動修片員。這支片品管沒過（或中途當掉、沒做出成品），請找出原因並修好，修好後系統會自動重做、品管全過就照原本的排程上傳。

片型：{scene}
主題：{topic}
成品資料夾：{ep}
這是第 {n} 次自動修（一天最多 {max} 次）。以前修過（含前幾天，不要重複沒用的做法）：{before}

沒過的品管項目：
{bad}

製作紀錄最後幾行：
{tail}

規則（一定要遵守）：
1. 先讀 repo 的 CLAUDE.md。只改這支片需要的地方：`resources/scenes.yaml` 這個片型（旁白、標籤、標題、時段）優先；
   是流程的 bug 才改 `src/`，而且要加或改測試。不要為了過品管放寬品管標準（`pipeline/qc.py` 的門檻不能改鬆）。
2. 文案只能寫量得到、真的有的事，不編數字。旁白每句要塞得進時段。
3. 改完跑 `.venv/bin/python -m pytest -q` 和 `bash scripts/check-private.sh`，都要過。
4. 只 `git add` 你改的檔案，commit 訊息開頭寫「自動修片：」，結尾加一行
   `Co-Authored-By: Claude <noreply@anthropic.com>`，然後 `git push`（被拒就 `git pull --rebase` 再 push）。
5. 不上傳影片、不重啟服務、不改系統設定、不碰金鑰；信箱、頻道 ID 不寫進 repo。
6. 第 3 次起不要再微調同一個地方：前面的方向錯了，換一種做法（例如整句旁白換寫法、換掉那個音效、重排時段、改流程的 bug），summary 寫明換了什麼。
7. 這次沒修好：fixed 填 false，summary 寫試了什麼、卡在哪、下一次該換什麼做法（系統會接著再修）。
   只有使用者才能解決的（金鑰、付費、下載新素材）才把 needs_user 填 true，summary 寫清楚需要什麼。

最後只輸出 JSON：fixed、needs_user、summary（繁體中文一句話）、files、commit。"""


def _bad_checks(ep):
    try:
        with open(os.path.join(ep, "工作檔", "qc.json"), encoding="utf-8") as f:
            return [c for c in json.load(f) if not c["ok"]]
    except (OSError, ValueError):
        return []


def _tail(path, n=40):
    try:
        with open(path, encoding="utf-8") as f:
            return "".join(f.readlines()[-n:])
    except (OSError, TypeError):
        return "（沒有紀錄）"


def _last_error(j):
    """當掉的原因：紀錄裡最後一行「某某Error: …」，沒有就用引擎記的。"""
    for ln in reversed(_tail(j.get("log")).splitlines()):
        if ln[:1].strip() and "Error" in ln.split(":")[0]:
            return ln.strip()[:300]
    return j.get("error") or "原因不明"


def history(scene, days=1):
    """這支片型今天（台灣時間）修過的紀錄；days 大於 1 就連前幾天一起。"""
    if not os.path.exists(LOG):
        return []
    since = (dt.date.today() - dt.timedelta(days=days - 1)).isoformat()
    with open(LOG, encoding="utf-8") as f:
        rows = [json.loads(x) for x in f if x.strip()]
    return [r for r in rows if r.get("scene") == scene and r.get("at", "") >= since]


def record(row):
    os.makedirs(DATA, exist_ok=True)
    row = dict(row, at=dt.datetime.now().isoformat(timespec="seconds"))
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def recent(hours=24):
    if not os.path.exists(LOG):
        return []
    since = (dt.datetime.now() - dt.timedelta(hours=hours)).isoformat(timespec="seconds")
    with open(LOG, encoding="utf-8") as f:
        rows = [json.loads(x) for x in f if x.strip()]
    return [r for r in rows if r.get("at", "") >= since]


def ask_claude(prompt, log=print):
    exe = shutil.which("claude")
    if not exe:
        return {"fixed": False, "needs_user": True, "summary": "找不到 claude 指令，沒辦法自動修"}
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(SCHEMA, ensure_ascii=False),
           "--no-session-persistence", "--strict-mcp-config", "--model", "opus", "--permission-mode", "acceptEdits",
           "--allowedTools", ",".join(ALLOWED)]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=TIMEOUT, cwd=REPO)
    except subprocess.TimeoutExpired:
        return {"fixed": False, "summary": f"Claude 修了 {TIMEOUT // 60} 分鐘還沒好，停止"}
    try:
        env = json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"fixed": False, "summary": f"Claude 沒有正常結束（代碼 {r.returncode}）：{(r.stderr or r.stdout).strip()[:200]}"}
    if "Not logged in" in str(env.get("result")):
        return {"fixed": False, "needs_user": True, "summary": "Claude Code 還沒登入：在終端機執行 claude，輸入 /login"}
    out = env.get("structured_output")
    if not isinstance(out, dict):
        return {"fixed": False, "summary": f"Claude 沒有回報結果：{str(env.get('result'))[:200]}"}
    return out


def run(job_id, log=print, ask=ask_claude):
    """修一支品管沒過的片；修好就排重做（同樣的上傳設定）。回傳紀錄。"""
    from ..engine import jobs
    j = jobs.get(job_id)
    if not j:
        raise SystemExit(f"找不到要修的工作：{job_id}")
    a, r = j.get("args") or {}, j.get("result") or {}
    ep = os.path.dirname(r["path"]) if r.get("path") else ""   # 空的＝中途當掉，沒有成品
    scene = a.get("scene") or a.get("topic")
    before = history(scene)
    bad = _bad_checks(ep) if ep else [{"check": "沒做出成品", "detail": _last_error(j)}]
    base = {"scene": scene, "topic": a.get("topic"), "job": job_id, "channel": (j.get("publish") or {}).get("channel"),
            "failed": [f"{c['check']}：{c.get('detail', '')}" for c in bad]}
    if not bad:
        return record(dict(base, fixed=False, summary="品管紀錄裡找不到沒過的項目，沒有修"))
    if len(before) >= MAX_REPAIRS:
        return record(dict(base, fixed=False, summary=f"今天已經自動修 {len(before)} 次還是沒過；片留在片庫，明晚換做法接著修"))
    prompt = PROMPT.format(scene=scene, topic=a.get("topic"), ep=ep or "（沒有成品，原因看下面的紀錄）", n=len(before) + 1, max=MAX_REPAIRS,
                           before="；".join(x.get("summary", "") for x in history(scene, days=14)[-8:]) or "沒有",
                           bad="\n".join(f"- {x}" for x in base["failed"]), tail=_tail(j.get("log")))
    log(f"請 Claude 修「{scene}」：{'；'.join(base['failed'])}")
    out = ask(prompt, log=log)
    row = record(dict(base, fixed=bool(out.get("fixed")), summary=out.get("summary", ""),
                      files=out.get("files") or [], commit=out.get("commit") or ""))
    if row["fixed"]:
        args = {k: v for k, v in a.items() if k not in ("day", "revoiced", "resumed")}
        args.update(attempt=int(a.get("attempt") or 0) + 1, repair_of=job_id, note=f"自動修：{row['summary'][:60]}")
        nj = jobs.add("make", args, source=j.get("source", "cli"), notify=j.get("notify") or [], publish=j.get("publish"))
        row["remake"] = nj["id"]
        log(f"修好了，重做 → {nj['id']}")
    else:
        log(f"沒修好：{row['summary']}")
        if not out.get("needs_user") and len(before) + 1 < MAX_REPAIRS:   # 沒修好不能就停：帶著這次的紀錄換做法再修
            nj = jobs.add("repair", {"job": job_id, "scene": a.get("scene"), "topic": a.get("topic")}, source=j.get("source", "cli"))
            row["retry"] = nj["id"]
            log(f"換做法再修 → {nj['id']}")
    print(json.dumps({"repair": row}, ensure_ascii=False))
    return row
