"""大腦：把提示送給 LLM，拿回符合 JSON Schema 的物件。

順位：Claude Code 無頭模式 → （之後加）免費雲端模型。格式不對就重試，全部失敗就丟例外，不會硬湊。
"""
import json
import os
import re
import shutil
import subprocess

import jsonschema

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


def _claude(prompt, schema, timeout):
    exe = shutil.which("claude")
    if not exe:
        raise BrainError("找不到 claude 指令")
    cli_schema = {k: v for k, v in schema.items() if k != "$schema"}  # claude 的驗證器不認 2020-12 的 $schema
    cmd = [exe, "-p", "--output-format", "json", "--json-schema", json.dumps(cli_schema, ensure_ascii=False),
           "--no-session-persistence", "--strict-mcp-config", "--disallowedTools", "Bash,Edit,Write,NotebookEdit"]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=timeout)
    try:
        env = json.loads(r.stdout)
    except json.JSONDecodeError:
        raise BrainError(f"claude 結束代碼 {r.returncode}：{(r.stderr or r.stdout).strip()[:300]}")
    if "Not logged in" in str(env.get("result")):
        raise BrainError("Claude Code 無頭模式還沒登入：在終端機執行 claude，輸入 /login")
    if env.get("is_error"):
        raise BrainError(f"claude 回報錯誤：{str(env.get('result'))[:300]}")
    # --json-schema 的結果放在 structured_output；舊版或失敗時退回解析文字
    if isinstance(env.get("structured_output"), dict):
        return env["structured_output"]
    return _extract_json(env.get("result") or "")


def ask_json(prompt, schema, *, retries=2, timeout=600, log=None):
    """回傳通過 schema 驗證的 dict。每次失敗把錯誤原因附在提示後面再試。"""
    last = None
    for attempt in range(retries + 1):
        p = prompt if last is None else (
            prompt + f"\n\n上一次的輸出不合格：{last}\n請修正後只輸出一個合格的 JSON 物件。")
        try:
            obj = _claude(p, schema, timeout)
            jsonschema.validate(obj, schema)
            if log:
                log(f"大腦（claude）第 {attempt + 1} 次就通過格式檢查")
            return obj
        except BrainError as e:
            if "還沒登入" in str(e):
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
