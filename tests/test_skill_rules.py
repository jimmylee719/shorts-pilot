"""技能規則（yt-script／yt-package／yt-seo／yt-retention）寫成的檢查。"""
from shorts_pilot.analytics.review import diagnose
from shorts_pilot.pipeline import variety


def _script(**yt):
    base = {"lang": "en", "topic": "Why cats knock things off tables",
            "hook": "Your cat isn't being rude when it swats your mug.",
            "beats": [{"narration": "Your cat isn't being rude when it swats your mug."},
                      {"narration": "What's the last thing your cat knocked over?"}],
            "youtube": {"title": "Why Your Cat Knocks Things Off Tables 🐈",
                        "description": "Why do cats knock things off tables? Three reasons.\nReason one: hunting.",
                        "tags": [], "search_queries": ["why do cats knock things off tables"]}}
    base["youtube"].update(yt)
    return base


def test_clean_script_has_no_warnings():
    assert variety.lint(_script()) == []


def test_query_not_covered_and_caps():
    w = variety.lint(_script(title="THE MOST INSANE CAT FACT EVER", search_queries=["cat knocking mug off desk"]))
    assert any("搜尋" in x for x in w)
    assert any("全大寫" in x for x in w)


def test_hook_that_answers_itself():
    s = _script()
    s["hook"] = "Cats knock things over because they hunt."
    assert any("自己先給了答案" in x for x in variety.lint(s))


def test_diagnose_picks_one_leak():
    r = {"keep_3s": 0.55, "keep_half": 0.4, "keep_end": 0.3, "multiple": 1, "title": "t", "format": "f"}
    out = diagnose([r])
    assert out[0].startswith("**最該改的一件事：開頭流失")
    assert diagnose([])[0].startswith("還沒有")
