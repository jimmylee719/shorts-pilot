"""每段素材的指紋（beat cache）。

每個素材檔記一個指紋＝產生它的所有輸入（文字、模型、參數、上游檔案內容）的雜湊，存在 工作檔/beats.lock.json。
重跑時：
- 檔案不在 → 要做。
- 檔案在、指紋一樣 → 沿用。
- 檔案在、指紋不同（例如改了第 3 段旁白）→ 舊檔搬到 素材/_舊版/<時間>/，只重做那一段。
- 檔案在、沒有紀錄（這個功能出現前做的片）→ 當作沿用，補記指紋。
舊檔一律搬走不刪，萬一新版比較差還拿得回來。
"""
import datetime as dt
import hashlib
import json
import os
import shutil

LOCK = "beats.lock.json"


def fingerprint(*parts):
    raw = json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


class BeatCache:
    def __init__(self, ep, work, log=print):
        self.ep, self.path, self.log = ep, os.path.join(work, LOCK), log
        self.data = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        self.stamp = f"{dt.datetime.now():%Y%m%d-%H%M%S}"

    def _key(self, path):
        return os.path.relpath(path, self.ep)

    def need(self, path, fp):
        """True＝要（重新）產生。指紋變了會先把舊檔搬走。"""
        key = self._key(path)
        if not os.path.exists(path):
            return True
        old = self.data.get(key)
        if old is None:
            self.data[key] = fp  # 這個功能之前做的檔：沿用並補記
            return False
        if old == fp:
            return False
        dst = os.path.join(self.ep, "素材", "_舊版", self.stamp, key)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.move(path, dst)
        self.log(f"輸入改了，重做：{key}（舊檔在 素材/_舊版/{self.stamp}/）")
        return True

    def done(self, path, fp):
        if os.path.exists(path):
            self.data[self._key(path)] = fp

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2, sort_keys=True)
