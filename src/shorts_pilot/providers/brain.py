"""大腦：把提示送給 LLM，拿回符合 JSON Schema 的物件。

只用 Claude Code 無頭模式（不接雲端備援模型：使用者規則是生成一律走本機 AI 工作室）。格式不對就重試，全部失敗就丟例外，不會硬湊。
"""
import json
import os
import re
import shutil
import subprocess

import datetime as dt
import sqlite3

import jsonschema

from ..paths import DATA

# 每日額度上限（token，含輸入與輸出）。超過就不再呼叫 Claude，改用備援或等隔天。
DAILY_TOKEN_BUDGET = int(os.environ.get("SHORTS_PILOT_CLAUDE_DAILY_TOKENS", "200000"))
SYSTEM = "你是短影音工作室的編劇與企劃。只依照使用者的指示輸出，不要多說話。"

HERE = os.path.dirname(os.path.dirname(__file__))
SCHEMAS = os.path.join(HERE, "schemas")


class BrainError(RuntimeError):
    pass


def load_schema(name):
    with open(os.path.join(SCHEMAS, name), encoding="utf-8") as f:
        return json.load(f)


def _extract_json(text):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise ValueError("回覆裡找不到 JSON 物件")
    return json.loads(text[start:end + 1])


def _db():
    os.makedirs(DATA, exist_ok=True)
    con = sqlite3.connect(os.path.join(DATA, "usage.sqlite"))
    con.execute("create table if not exists brain_usage(ts text, day text, provider text, model text, "
                "purpose text, input_tokens int, output_tokens int, ok int)")
    return con


def used_today():
    with _db() as con:
        row = con.execute("select coalesce(sum(input_tokens+output_tokens),0) from brain_usage where day=?",
                          (dt.date.today().isoformat(),)).fetchone()
    return row[0]


def _record(model, purpose, env, ok):
    u = env.get("usage") or {}
    tin = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
    with _db() as con:
        con.execute("insert into brain_usage values(?,?,?,?,?,?,?,?)",
                    (dt.datetime.now().isoformat(timespec="seconds"), dt.date.today().isoformat(), "claude-code",
                     model, purpose, tin, u.get("output_tokens", 0), int(ok)))
    return tin, u.get("output_tokens", 0)


def _claude(prompt, schema, timeout, model="opus", purpose=""):
    exe = shutil.which("claude")
    if not exe:
        raise BrainError("找不到 claude 指令")
    cli_schema = {k: v for k, v in schema.items() if k != "$schema"}  # claude 的驗證器不認 2020-12 的 $schema
    if used_today() >= DAILY_TOKEN_BUDGET:
        raise BrainError(f"今天的 Claude 額度上限 {DAILY_TOKEN_BUDGET:,} token 已用完")
    # 精簡模式：自訂系統提示＋關閉所有工具＋不載入 MCP，每次固定開銷約 1k token（預設模式約 37k）
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(cli_schema, ensure_ascii=False),
           "--no-session-persistence", "--strict-mcp-config", "--tools", "", "--system-prompt", SYSTEM,
           "--model", model]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout,
                       cwd=DATA if os.path.isdir(DATA) else None)
    try:
        env = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise BrainError(f"claude 結束代碼 {r.returncode}：{(r.stderr or r.stdout).strip()[:300]}")
    tin, tout = _record(model, purpose, env, not env.get("is_error"))
    if "Not logged in" in str(env.get("result")):
        raise BrainError("Claude Code 無頭模式還沒登入：在終端機執行 claude，輸入 /login")
    if env.get("is_error"):
        raise BrainError(f"claude 回報錯誤：{str(env.get('result'))[:300]}")
    # --json-schema 的結果放在 structured_output；舊版或失敗時退回解析文字
    if isinstance(env.get("structured_output"), dict):
        return env["structured_output"]
    return _extract_json(env.get("result") or "")


def ask_json(prompt, schema, *, retries=2, timeout=600, log=None, model="opus", purpose=""):
    """回傳通過 schema 驗證的 dict。每次失敗把錯誤原因附在提示後面再試。"""
    last = None
    for attempt in range(retries + 1):
        p = prompt if last is None else (
            prompt + f"\n\n上一次的輸出不合格：{last}\n請修正後只輸出一個合格的 JSON 物件。")
        try:
            obj = _claude(p, schema, timeout, model=model, purpose=purpose)
            jsonschema.validate(obj, schema)
            if log:
                log(f"大腦（claude）第 {attempt + 1} 次就通過格式檢查")
            return obj
        except BrainError as e:
            if "還沒登入" in str(e) or "額度上限" in str(e):
                raise
            last = str(e)[:400]
            if log:
                log(f"大腦第 {attempt + 1} 次失敗：{last}")
        except (ValueError, json.JSONDecodeError, jsonschema.ValidationError,
                subprocess.TimeoutExpired) as e:
            last = (e.message if isinstance(e, jsonschema.ValidationError) else str(e))[:400]
            if log:
                log(f"大腦第 {attempt + 1} 次失敗：{last}")
    raise BrainError(f"重試 {retries + 1} 次都不合格：{last}")
