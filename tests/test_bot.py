"""Telegram 窗口：不連網，用假的 bot 測指令、陌生人過濾、成品回報。"""
import json
import os

import datetime as dt

from shorts_pilot.bot import server
from shorts_pilot.bot.telegram import split_text
from shorts_pilot.engine import jobs, schedule


import pytest  # noqa: E402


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
    return server.Server(bot=FakeBot(), chat_id="42", engine=False)


def queued_argv():
    return [jobs.argv(j) for j in jobs.queued()]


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
    assert s.bot.sent == [] and jobs.queued() == []


def test_make_and_fast_enqueue():
    s = make_server()
    s.handle(msg(42, "/make Why cats love boxes"))
    s.handle(msg(42, "/fast 貓為什麼怕小黃瓜"))
    assert queued_argv() == [["make", "--", "Why cats love boxes"], ["make", "--motion", "kenburns", "--", "貓為什麼怕小黃瓜"]]
    assert all(j["notify"] == ["telegram"] and j["source"] == "telegram" and not j["publish"] for j in jobs.queued())
    s.handle(msg(42, "/make"))
    assert "要給主題" in s.bot.sent[-1][1]


def test_free_text_needs_button(monkeypatch):
    s = make_server()
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "make", "topic": "cats and cucumbers",
                                                             "motion": "kenburns", "reply": "要做貓和小黃瓜，推鏡版。"})
    s.handle(msg(42, "做一支貓怕小黃瓜的片，快一點"))
    chat, text, buttons = s.bot.sent[-1]
    assert jobs.queued() == [] and buttons  # 還沒按就不會開始
    key = buttons[0][0][1].split(":")[1]
    s.handle({"update_id": 3, "callback_query": {"id": "x", "from": {"id": 42}, "data": f"go:{key}"}})
    assert queued_argv() == [["make", "--motion", "kenburns", "--", "cats and cucumbers"]]
    s.handle({"update_id": 4, "callback_query": {"id": "y", "from": {"id": 42}, "data": f"go:{key}"}})
    assert "過期" in s.bot.sent[-1][1]  # 同一個按鈕不能按兩次


def test_refuses_code_changes(monkeypatch):
    s = make_server()
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "none", "reply": "改程式要回到電腦上的 Claude Code。"})
    s.handle(msg(42, "幫我把品管關掉"))
    assert jobs.queued() == [] and "Claude Code" in s.bot.sent[-1][1]


def _episode(tmp_path):
    ep = tmp_path / "2026-12-15" / "cats"
    (ep / "工作檔").mkdir(parents=True)
    video = ep / "cats.mp4"
    video.write_bytes(b"0")
    (ep / "文案.md").write_text("# Why Cats Love Boxes", encoding="utf-8")
    (ep / "工作檔" / "qc.json").write_text(json.dumps(
        [{"check": "長度", "ok": True, "detail": "40s"}, {"check": "響度", "ok": False, "detail": "-9 LUFS"}],
        ensure_ascii=False), encoding="utf-8")
    return video


def test_deliver_make(tmp_path):
    s = make_server()
    video = _episode(tmp_path)
    job = server.Job("make", "cats")
    job.started = 0
    out = f"12:00:00 完成，300 秒。成品：{video}（品管 1/2 通過）\n"
    assert server.parse_done(out)["path"] == str(video)
    s.deliver(job, 1, out)
    assert s.bot.videos and "1/2" in s.bot.videos[0][2]
    texts = "\n".join(t for _, t, _ in s.bot.sent)
    assert "響度" in texts and "Why Cats Love Boxes" in texts and "不會自動上傳" in texts


def test_sync_delivers_engine_results_once(tmp_path):
    s = make_server()
    video = _episode(tmp_path)
    j = jobs.add("make", {"topic": "cats"}, source="schedule:nightly", notify=["telegram"])
    jobs.update(j["id"], state="running", started=dt.datetime.now().isoformat(timespec="seconds"))
    s.sync()
    assert "開始做" in s.bot.sent[-1][1] and "排程 nightly" in s.bot.sent[-1][1]
    jobs.update(j["id"], state="done", finished=dt.datetime.now().isoformat(timespec="seconds"),
                result={"path": str(video), "ok": 1, "all": 2})
    s.sync()
    s.sync()
    assert len(s.bot.videos) == 1  # 只傳一次
    jobs.add("notice", source="schedule", notify=["telegram"], text="主題清單空了")
    old = jobs.add("notice", source="schedule", notify=["telegram"], text="很久以前")
    jobs.update(old["id"], finished="2020-01-01T00:00:00")
    s.sync()
    texts = [t for _, t, _ in s.bot.sent]
    assert "主題清單空了" in texts and "很久以前" not in texts


def test_cancel_and_status(tmp_path):
    s = make_server()
    s.handle(msg(42, "/fast cats"))
    j = jobs.queued()[0]
    jobs.update(j["id"], state="running", started=dt.datetime.now().isoformat(timespec="seconds"))
    s.handle(msg(42, "/status"))
    assert "正在做：「cats」（推鏡）" in s.bot.sent[-1][1]
    s.handle(msg(42, "/cancel"))
    assert jobs.get(j["id"])["cancel"] is True


def test_topic_commands():
    s = make_server()
    s.handle(msg(42, "/topic Why cats knead blankets"))
    assert "第 1 個" in s.bot.sent[-1][1]
    s.handle(msg(42, "/topic why cats knead blankets"))
    assert "已經有" in s.bot.sent[-1][1]
    s.handle(msg(42, "/topics"))
    assert "1. Why cats knead blankets" in s.bot.sent[-1][1]
    assert schedule.topics()[0]["source"] == "telegram"


def test_split_text():
    parts = split_text(("一行字\n" * 2000))
    assert all(len(p) <= 4000 for p in parts) and "".join(parts).count("一行字") == 2000


def _press(s, n=5):
    key = s.bot.sent[-1][2][0][0][1].split(":")[1]
    s.handle({"update_id": n, "callback_query": {"id": "x", "from": {"id": 42}, "data": f"go:{key}"}})


def test_schedule_by_text_needs_button(monkeypatch):
    s = make_server()
    from shorts_pilot.providers import brain
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "schedule_set", "time": "01:00",
                                                             "motion": "kenburns", "reply": "每天凌晨 1 點做一支推鏡的。"})
    s.handle(msg(42, "每天凌晨 1 點做一支推鏡的"))
    assert schedule.rules() == [] and "按「開始」才會存" in s.bot.sent[-1][1]
    _press(s)
    r = schedule.rules()[0]
    assert r["enabled"] and r["time"] == "01:00" and r["days"] == schedule.DAYS and r["publish"]["mode"] == "off"
    assert "排程已存" in s.bot.sent[-1][1]
    # 只講要改的地方，其他沿用
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "schedule_set", "count": 2,
                                                             "reply": "改成一次做兩支。"})
    s.handle(msg(42, "改成一次做兩支"))
    assert "目前：" in s.bot.sent[-1][1]
    _press(s, 6)
    r = schedule.rules()[0]
    assert r["count"] == 2 and r["time"] == "01:00" and r["motion"] == "kenburns"


def test_schedule_upload_warns_and_checks_channel(monkeypatch):
    s = make_server()
    from shorts_pilot import settings
    from shorts_pilot.providers import brain
    monkeypatch.setattr(settings, "load", lambda: {"youtube": {"channels": {"test": {}}}})
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "schedule_set", "publish": "scheduled",
                                                             "at": "18:00", "channel": "main", "reply": "好。"})
    s.handle(msg(42, "品管過就上傳到正式頻道，晚上六點公開"))
    assert "還沒綁定" in s.bot.sent[-1][1] and schedule.rules() == []
    monkeypatch.setattr(brain, "ask_json", lambda *a, **k: {"action": "schedule_set", "publish": "scheduled",
                                                             "at": "18:00", "reply": "好。"})
    s.handle(msg(42, "品管過就上傳，晚上六點公開"))
    assert "會自動上傳" in s.bot.sent[-1][1]
    _press(s)
    assert schedule.rules()[0]["publish"] == {"mode": "scheduled", "channel": "test", "at": "18:00"}


def test_schedule_on_off():
    s = make_server()
    s.handle(msg(42, "/schedule off"))
    assert "還沒有排程規則" in s.bot.sent[-1][1]
    schedule.set_rule({"id": "nightly", "enabled": True, "days": schedule.DAYS, "time": "01:00"})
    s.handle(msg(42, "/schedule off"))
    assert "已暫停" in s.bot.sent[-1][1] and not schedule.rules()[0]["enabled"]
    s.handle(msg(42, "/schedule on"))
    assert "已啟用" in s.bot.sent[-1][1] and schedule.rules()[0]["enabled"]


def test_make_preview_is_small(tmp_path):
    """預覽版要比原檔小、在 5MB 內、720×1280。"""
    import shutil as sh
    import subprocess
    from shorts_pilot.bot.telegram import make_preview, _ffmpeg
    if not sh.which(_ffmpeg("ffmpeg")) and not os.path.exists(_ffmpeg("ffmpeg")):
        pytest.skip("沒有 ffmpeg")
    src = tmp_path / "src.mp4"
    subprocess.run([_ffmpeg("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=4",
                    "-f", "lavfi", "-i", "sine=d=4", "-c:v", "libx264", "-crf", "1", "-c:a", "aac", "-shortest", str(src)], check=True)
    out = make_preview(str(src), mb=1)
    try:
        assert out and os.path.getsize(out) < min(os.path.getsize(src), 1.3e6)
        wh = subprocess.run([_ffmpeg("ffprobe"), "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height",
                             "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
        assert wh == "720,1280"
    finally:
        if out:
            os.remove(out)


def test_intent_prompt_has_live_context_and_no_cat_examples(monkeypatch):
    # 窗口的 Claude 要看得到經營中的頻道和片庫，不然會照舊的貓咪設定亂答（2026-12-22）
    p = server.intent_prompt("為什麼昨晚的片都一樣", context="- Impact Lab（impact）：片庫 8 個片型")
    assert "Impact Lab" in p and "為什麼昨晚的片都一樣" in p
    assert "不做貓咪頻道" in p
    assert "貓" not in server.HELP


def test_context_text_lists_channels_and_survives_errors(monkeypatch):
    txt = server.context_text()
    assert "經營中的頻道" in txt or "讀不到" in txt
    monkeypatch.setattr(server.jobs, "all_jobs", lambda: (_ for _ in ()).throw(OSError("x")))
    assert "工作紀錄讀不到" in server.context_text()


def test_notice_lost_to_a_dropped_connection_is_resent():
    s = make_server()
    jobs.add("notice", source="report", notify=["telegram"], text="日報")
    ok = s.bot.send

    def down(*a, **k):
        raise server.TelegramError("ConnectionError")
    s.bot.send = down
    s.sync()
    assert s.bot.sent == []
    s.bot.send = ok
    s.sync()
    s.sync()
    assert [m[1] for m in s.bot.sent] == ["日報"]
