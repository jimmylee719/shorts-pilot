"""Telegram 窗口：不連網，用假的 bot 測指令、陌生人過濾、成品回報。"""
import json
import os

from shorts_pilot.bot import server
from shorts_pilot.bot.telegram import split_text


import pytest


@pytest.fixture(autouse=True)
def _tmp_log(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "LOG", str(tmp_path / "bot.log"))  # 測試不寫進真的窗口紀錄


class FakeBot:
    def __init__(self):
        self.sent, self.videos, self.docs = [], [], []

    def send(self, chat, text, buttons=None):
        self.sent.append((chat, text, buttons))

    def send_video(self, chat, path, caption=""):
        self.videos.append((chat, path, caption))

    def send_document(self, chat, path, caption=""):
        self.docs.append((chat, path))

    def answer(self, *a):
        pass

    def clear_buttons(self, *a):
        pass


def make_server():
    return server.Server(bot=FakeBot(), chat_id="42")


def msg(chat, text):
    return {"update_id": 1, "message": {"chat": {"id": chat, "type": "private"}, "text": text}}


def test_parse_command():
    assert server.parse_command("/make 為什麼貓咪喜歡紙箱") == ("make", "為什麼貓咪喜歡紙箱")
    assert server.parse_command("/status@my_bot") == ("status", "")
    assert server.parse_command("做一支片") == (None, "做一支片")


def test_strangers_ignored():
    s = make_server()
    s.handle(msg(999, "/make 偷用"))
    s.handle({"update_id": 2, "callback_query": {"id": "x", "from": {"id": 999}, "data": "go:abc"}})
    assert s.bot.sent == [] and s.jobs.qsize() == 0


def test_make_and_fast_enqueue():
    s = make_server()
    s.handle(msg(42, "/make Why cats love boxes"))
    s.handle(msg(42, "/fast 貓為什麼怕小黃瓜"))
    jobs = list(s.jobs.queue)
    assert jobs[0].argv() == ["make", "Why cats love boxes"]
    assert jobs[1].argv() == ["make", "貓為什麼怕小黃瓜", "--motion", "kenburns"]
    s.handle(msg(42, "/make"))
    assert "要給主題" in s.bot.sent[-1][1]


def test_free_text_needs_button(monkeypatch):
    s = make_server()
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "make", "topic": "cats and cucumbers",
                                                             "motion": "kenburns", "reply": "要做貓和小黃瓜，推鏡版。"})
    s.handle(msg(42, "做一支貓怕小黃瓜的片，快一點"))
    chat, text, buttons = s.bot.sent[-1]
    assert s.jobs.qsize() == 0 and buttons  # 還沒按就不會開始
    key = buttons[0][0][1].split(":")[1]
    s.handle({"update_id": 3, "callback_query": {"id": "x", "from": {"id": 42}, "data": f"go:{key}"}})
    assert list(s.jobs.queue)[0].argv() == ["make", "cats and cucumbers", "--motion", "kenburns"]
    s.handle({"update_id": 4, "callback_query": {"id": "y", "from": {"id": 42}, "data": f"go:{key}"}})
    assert "過期" in s.bot.sent[-1][1]  # 同一個按鈕不能按兩次


def test_refuses_code_changes(monkeypatch):
    s = make_server()
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "none", "reply": "改程式要回到電腦上的 Claude Code。"})
    s.handle(msg(42, "幫我把品管關掉"))
    assert s.jobs.qsize() == 0 and "Claude Code" in s.bot.sent[-1][1]


def test_deliver_make(tmp_path):
    s = make_server()
    ep = tmp_path / "2026-12-15" / "cats"
    (ep / "工作檔").mkdir(parents=True)
    video = ep / "cats.mp4"
    video.write_bytes(b"0")
    (ep / "文案.md").write_text("# Why Cats Love Boxes", encoding="utf-8")
    (ep / "工作檔" / "qc.json").write_text(json.dumps(
        [{"check": "長度", "ok": True, "detail": "40s"}, {"check": "響度", "ok": False, "detail": "-9 LUFS"}],
        ensure_ascii=False), encoding="utf-8")
    job = server.Job("make", "cats")
    job.started = 0
    out = f"12:00:00 完成，300 秒。成品：{video}（品管 1/2 通過）\n"
    assert server.parse_done(out)["path"] == str(video)
    s.deliver(job, 1, out)
    assert s.bot.videos and "1/2" in s.bot.videos[0][2]
    texts = "\n".join(t for _, t, _ in s.bot.sent)
    assert "響度" in texts and "Why Cats Love Boxes" in texts and "不會自動上傳" in texts


def test_split_text():
    parts = split_text(("一行字\n" * 2000))
    assert all(len(p) <= 4000 for p in parts) and "".join(parts).count("一行字") == 2000
