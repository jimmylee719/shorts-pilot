"""Telegram Bot API 的薄包裝（官方 HTTPS API，long polling，不用 webhook、不開對外連接埠）。
權杖只從鑰匙圈讀，任何錯誤訊息都不帶權杖。"""
import json
import os
import shutil
import subprocess
import tempfile

import requests

from .. import secrets

TOKEN_KEY = "telegram_bot_token"
CHAT_KEY = "telegram_chat_id"
VIDEO_LIMIT = 49 * 1024 * 1024  # bot 傳檔上限 50MB，留一點餘裕
TEXT_LIMIT = 4000                 # 單則訊息上限 4096 字
CAPTION_LIMIT = 1000              # 影片說明上限 1024 字
PREVIEW_MB = 4.8                  # 傳到手機的預覽版大小上限（使用者 2026-12-21：每支約 5MB，原檔留在 Mac mini）
PREVIEW_HEIGHT = 1280             # 720×1280，手機看夠清楚


def _ffmpeg(name):
    for d in ("/opt/homebrew/opt/ffmpeg-full/bin", "/opt/homebrew/bin"):
        if os.access(os.path.join(d, name), os.X_OK):
            return os.path.join(d, name)
    return shutil.which(name) or name


def make_preview(path, mb=PREVIEW_MB):
    """把成品壓成約 mb MB 的 720p 預覽版（暫存檔，傳完要刪）。做不出來回傳 None，呼叫端改傳原檔。"""
    try:
        dur = float(subprocess.run([_ffmpeg("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                   capture_output=True, text=True, timeout=30).stdout.strip())
    except (ValueError, OSError, subprocess.SubprocessError):
        return None
    audio_k = 64
    video_k = max(300, int(mb * 8 * 1000 * 0.92 / max(dur, 1)) - audio_k)  # 留 8% 給容器
    fd, out = tempfile.mkstemp(suffix="_preview.mp4")
    os.close(fd)
    cmd = [_ffmpeg("ffmpeg"), "-loglevel", "error", "-y", "-i", path, "-vf", f"scale=-2:{PREVIEW_HEIGHT}",
           "-c:v", "libx264", "-preset", "medium", "-b:v", f"{video_k}k", "-maxrate", f"{int(video_k * 1.3)}k",
           "-bufsize", f"{video_k * 2}k", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{audio_k}k",
           "-movflags", "+faststart", out]
    try:
        subprocess.run(cmd, check=True, timeout=600, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        os.remove(out)
        return None
    if not os.path.getsize(out) or os.path.getsize(out) >= os.path.getsize(path):
        os.remove(out)
        return None
    return out


class TelegramError(RuntimeError):
    pass


def split_text(text, limit=TEXT_LIMIT):
    """長文字切成多則：盡量在換行處切。"""
    out, text = [], text or ""
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut if cut > limit // 2 else limit
        out.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text.strip():
        out.append(text)
    return out


class Bot:
    def __init__(self, token=None):
        self.token = token or secrets.get(TOKEN_KEY)
        if not self.token:
            raise TelegramError("鑰匙圈裡沒有 Telegram 權杖：先執行 shorts-pilot auth telegram")
        self.base = f"https://api.telegram.org/bot{self.token}/"

    def call(self, method, timeout=30, files=None, **params):
        data = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
                for k, v in params.items() if v is not None}
        try:
            r = requests.post(self.base + method, data=data, files=files, timeout=timeout)
            body = r.json()
        except (requests.RequestException, ValueError) as e:
            raise TelegramError(f"{method} 連線失敗：{type(e).__name__}") from None  # 不帶網址（網址裡有權杖）
        if not body.get("ok"):
            raise TelegramError(f"{method} 失敗：{body.get('description', r.status_code)}")
        return body["result"]

    def me(self):
        return self.call("getMe")

    def updates(self, offset=None, wait=50):
        """long polling：最多等 wait 秒。這裡的 timeout 是 Telegram 的參數，跟 HTTP 逾時分開設。"""
        data = {"timeout": wait, "allowed_updates": json.dumps(["message", "callback_query"])}
        if offset is not None:
            data["offset"] = offset
        try:
            r = requests.post(self.base + "getUpdates", data=data, timeout=wait + 10)
            body = r.json()
        except (requests.RequestException, ValueError) as e:
            raise TelegramError(f"getUpdates 連線失敗：{type(e).__name__}") from None
        if not body.get("ok"):
            raise TelegramError(f"getUpdates 失敗：{body.get('description', r.status_code)}")
        return body["result"]

    def send(self, chat_id, text, buttons=None):
        """buttons：[[(文字, callback_data), ...], ...]，只放在最後一則。"""
        parts = split_text(text) or ["（空白）"]
        last = None
        for i, p in enumerate(parts):
            markup = None
            if buttons and i == len(parts) - 1:
                markup = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}
            last = self.call("sendMessage", chat_id=chat_id, text=p, reply_markup=markup,
                             link_preview_options={"is_disabled": True})
        return last

    def send_video(self, chat_id, path, caption="", preview=True):
        """預設傳約 5MB 的 720p 預覽版（省手機容量）；壓不出來才傳原檔。"""
        small = make_preview(path) if preview else None
        try:
            return self._send_video_file(chat_id, small or path, caption)
        finally:
            if small:
                os.remove(small)

    def _send_video_file(self, chat_id, path, caption=""):
        if os.path.getsize(path) > VIDEO_LIMIT:
            raise TelegramError(f"影片 {os.path.getsize(path) / 1e6:.0f}MB，超過 Telegram 機器人 50MB 上限")
        with open(path, "rb") as f:
            return self.call("sendVideo", timeout=300, files={"video": (os.path.basename(path), f, "video/mp4")},
                             chat_id=chat_id, caption=caption[:CAPTION_LIMIT], supports_streaming="true")

    def send_document(self, chat_id, path, caption=""):
        with open(path, "rb") as f:
            return self.call("sendDocument", timeout=120, files={"document": (os.path.basename(path), f)},
                             chat_id=chat_id, caption=caption[:CAPTION_LIMIT])

    def answer(self, callback_id, text=""):
        try:
            self.call("answerCallbackQuery", callback_query_id=callback_id, text=text[:190])
        except TelegramError:
            pass  # 按鈕的小提示失敗不影響工作

    def clear_buttons(self, chat_id, message_id):
        try:
            self.call("editMessageReplyMarkup", chat_id=chat_id, message_id=message_id,
                      reply_markup={"inline_keyboard": []})
        except TelegramError:
            pass
