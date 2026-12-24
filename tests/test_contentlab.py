"""內容分析：找得到哪裡走掉人、對得到當時的畫面、樣本不夠不下結論。"""
from shorts_pilot.analytics import contentlab as cl

T = {"seconds": 20, "labels": [{"at": 0, "until": 3, "big": "A"}, {"at": 5, "until": 9, "big": "B"}],
     "narration": [{"at": 0, "text": "one"}, {"at": 5, "text": "two"}], "music": {"bpm": 94}, "sfx": [{"at": [1, 2]}, {"at": 3}]}


def test_drop_points_at_the_right_beat():
    curve = [(i / 100, 1.4 if i < 30 else .8) for i in range(1, 101)]     # 6 秒附近一次掉光
    d = cl.biggest_drop(curve, 20)
    assert 3.9 <= d["at"] < 6 <= d["until"] <= 8 and d["lost"] > .4
    assert cl.on_screen(T, d["at"], d["until"]) == {"label": "B", "line": "two"}
    assert cl.biggest_drop([], 20) is None and cl.biggest_drop([(i / 100, 1) for i in range(1, 101)], 20) is None


def _row(i, few, watched):
    return {"scene": f"s{i}", "title": f"T{i}", "views": 100 + i, "stay": .4, "watched": watched, "keep_3s": .9, "keep_end": .3,
            "drop": {"at": 4, "until": 6, "lost": .2, "label": "B", "line": "two"}, "features": dict(cl.features(T), fewlabels=few)}


def test_verdict_and_hint():
    assert cl.features(T) == dict(early=True, voice=True, fewlabels=True, fastmusic=False, densesfx=False, tight=True)
    c = cl.analyse([_row(0, True, 80)])
    assert c["features"]["fewlabels"]["verdict"] == "open" and "4-6 s" in cl.hint(c) and "Proven" not in cl.hint(c)
    c = cl.analyse([_row(i, i < 6, (90 if i < 6 else 60) + i % 6) for i in range(12)])
    assert c["features"]["fewlabels"]["verdict"] == "yes" and "Proven" in cl.hint(c)
    assert cl.report(c) and cl.report(cl.analyse([])) and cl.hint(None) == "" and cl.report(None) == []
    f = cl.analyse([dict(_row(1, True, 40), features={})], keys={})       # 長片：只看哪裡走掉人
    assert f["experiment"] is None and "這週試" not in "\n".join(cl.report(f))
