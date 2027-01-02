"""英文故事文法小卡：只能用查證過的卡，不洩漏兇手，新寫的英文要挑過錯，字不出界。"""
import copy

import pytest

from shorts_pilot.pipeline import storycards as s

CARDS = {h: {"k": "grammar", "head": h, "note": "n", "gse": 50} for h in "abcd"} | {"is → was": {"head": "is → *was*", "focus": True}}
FIRST = {"room": 1, "proof": 9}
SPEC = {"hook": "H", "sub": "S", "cover": {"shot": "room"}, "end": {"pair": [{"shot": "room"}], "line": "Who?"}, "caption": "Hi", "hashtags": ["#a"], "score": 80,
        "language": {"errors": []}, "items": [{"head": h, "shot": "room", "real": "r"} for h in "abcd"]}


def _bad(**kw):
    d = copy.deepcopy(SPEC) | kw
    return "；".join(s.problems(d, CARDS, FIRST, 5))


def test_good_spec_passes():
    assert _bad() == ""


@pytest.mark.parametrize("kw,why", [
    ({"items": SPEC["items"][:3] + [{"head": "is → was", "shot": "room", "real": "r"}]}, "洩漏"),
    ({"cover": {"shot": "proof"}}, "洩漏"), ({"caption": "It is → was"}, "線索"), ({"caption": "see @x"}, "帳號"),
    ({"items": SPEC["items"][:3] + [{"head": "zzz", "shot": "room", "real": "r"}]}, "不在這集"), ({"items": SPEC["items"][:3] + [{"head": "d", "shot": "room"}]}, "例句"),
    ({"language": {"errors": ["typo"]}}, "typo"), ({"language": {}}, "挑錯"), ({"score": 60}, "60"), ({"hashtags": ["#a"] * 6}, "標籤")])
def test_bad_specs_are_blocked(kw, why):
    assert why in _bad(**kw)


def test_stars_colour_and_punctuation_stays_attached():
    f = s._font(40)
    assert [[t for t, _ in w] for w in s._wrap(s._tokens("is *gone*.", 1, 2), f, 900)[0]] == [["is"], ["gone", "."]]


def test_text_that_cannot_fit_raises():
    from PIL import Image, ImageDraw
    with pytest.raises(RuntimeError, match="放不下"):
        s._text(ImageDraw.Draw(Image.new("RGB", (1080, 1350))), "word " * 80, 0, 0, 60)


def test_level_uses_the_gse_scale():
    assert [s.level(x) for x in (None, 41, 46, 58, 60)] == ["", "A2", "B1", "B1", "B2"]


def test_shots_after_the_reveal_are_known(tmp_path):
    (tmp_path / "short").mkdir()
    c = '{"head": "is → *was*", "focus": True}'
    (tmp_path / "story.py").write_text(f"SCREENS = {{'Q': {{'over': 'room'}}}}\nL = [('Q','N','','',1,None), ('ask','V','','',1,{c}), ('shock','F','','',1,None), ('proof','N','','',1,None)]")
    (tmp_path / "short" / "story.py").write_text("SCREENS = {'O': {'over': 'room', 'stack': ('shock',)}}\nL = [('O','N','','',1,None)]")
    cards, first, reveal = s.deck(str(tmp_path))
    assert "is → was" in cards and [k for k, v in first.items() if v >= reveal] == ["ask", "proof"]
