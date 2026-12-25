"""文案實驗室：樣本不夠不下結論、一次只試一個、標籤不蹭無關的字。"""
import datetime as dt

from shorts_pilot.analytics import copylab as cl


def _rows(q, s):
    return [{"title": f"Why does it break {'x' * i}?", "multiple": m} for i, m in enumerate(q)] + \
           [{"title": f"It breaks {'x' * i}", "multiple": m} for i, m in enumerate(s)]


def test_verdict_needs_enough_videos_and_a_real_gap():
    assert cl.compare(_rows([3, 3], [1, 1]))["question"]["verdict"] == "open"
    assert cl.compare(_rows([3, 3.1, 2.9, 3.2, 2.8, 3], [1, 1.1, .9, 1, .8, 1.2]))["question"]["verdict"] == "yes"
    assert cl.compare(_rows([1, .9, .8, 1, .9, 1.1], [3, 3.1, 2.9, 3.2, 2.8, 3]))["question"]["verdict"] == "no"
    mix = [.2, 3, 1, .5, 2, 1.1]
    assert cl.compare(_rows(mix, mix))["question"]["verdict"] == "open"
    assert cl.compare(_rows(mix * 2, mix * 2))["question"]["verdict"] == "same"
    assert cl.compare([])["emoji"]["verdict"] == "open"


def test_one_experiment_until_decided():
    r = cl.compare([])
    assert cl.pick_experiment(r) == "question" and cl.pick_experiment(r, "emoji") == "emoji"
    r["emoji"]["verdict"] = "same"
    assert cl.pick_experiment(r, "emoji") == "question"


def test_channels_test_different_things_and_sides_alternate(monkeypatch, tmp_path):
    r = cl.compare([])
    assert cl.pick_experiment(r, "question", taken={"question"}) == "short"      # 別的頻道在試的先讓開
    assert cl.pick_experiment(r, made={"digit": (5, 4)}) == "digit"              # 最快有結論的先試
    assert cl.pick_experiment({"question": {"verdict": "open"}}, taken={"question"}) == "question"   # 沒別的可選就一樣
    assert cl.wants("digit", {"digit": (2, 2)}) and not cl.wants("digit", {"digit": (3, 2)})
    monkeypatch.setattr(cl, "HINTS", str(tmp_path / "h.json"))
    monkeypatch.setattr(cl, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr("shorts_pilot.analytics.reach.update", lambda code: 0)
    monkeypatch.setattr(cl, "made", lambda code: ({}, {}))
    empty = {"rows": [], "traffic": {}, "search": []}
    cl._save({"channels": {k: {"experiment": "question", "content": {"experiment": "fewlabels"}} for k in ("impact", "howitworks")}})
    d = cl.run(["impact", "howitworks"], log=lambda m: None, collect=lambda c: empty, content=lambda c: [])["channels"]
    assert d["impact"]["experiment"] == "question" and d["howitworks"]["experiment"] != "question"   # 舊的撞題會自己分開
    assert d["impact"]["content"]["experiment"] != d["howitworks"]["content"]["experiment"]
    monkeypatch.setattr(cl, "made", lambda code: ({"question": (3, 1)}, {}))     # 還沒有數據，也照已做好的片輪流
    assert "statement" in cl.hint("impact") and "不要" in cl.summary()


def test_tags_stay_on_topic():
    out = cl.tune_tags(["4 stroke engine", "4 Stroke Engine", "#viral", "piston"], "How a 4 Stroke Engine Works",
                       ["4 stroke engine works", "pc fan", "jet engine", "christmas tree"])
    assert out == ["4 stroke engine", "piston", "4 stroke engine works"]
    assert len(cl.tune_tags([f"tag {i}" for i in range(40)], "x")) == 15


def test_hint_and_run_survive_one_bad_channel(monkeypatch, tmp_path):
    monkeypatch.setattr(cl, "HINTS", str(tmp_path / "h.json"))
    monkeypatch.setattr(cl, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr("shorts_pilot.analytics.reach.update", lambda code: 0)   # 測試不連 YouTube
    monkeypatch.setattr(cl, "made", lambda code: (cl.tally([cl.features("Can steel save this tower?")], cl.FEATURES), {}))
    assert cl.hint("impact") == "" and cl.due()
    good = {"rows": [{"title": "Can steel save this tower?", "tags": ["steel tower"], "day": "2026-12-20", "views": 100, "engaged": .4, "watched": 80, "long": False}],
            "traffic": {"SHORTS": 90, "YT_SEARCH": 10}, "search": ["steel tower", "milli", "حمام"]}

    def fake(code):
        if code == "howitworks":
            raise RuntimeError("no")
        return good
    d = cl.run(["impact", "howitworks"], log=lambda m: None, collect=fake, content=lambda code: [])
    c = d["channels"]["impact"]
    assert c["terms"] == ["steel tower"] and c["search_share"] == .1 and "howitworks" not in d["channels"]
    assert "statement" in cl.hint("impact")          # 已經有 1 支問句，下一支寫直述句
    assert not cl.due()                              # 剛試過，6 小時後再試
    assert cl.due(dt.datetime.now() + dt.timedelta(hours=7))
