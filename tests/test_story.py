"""英文故事長片（pipeline/story.py）：小卡規則、上傳鎖、分數不和比較片互比。"""
import pytest

from shorts_pilot.pipeline import longform, story


def _cards(n=6, sec=5.0, gap=30):
    return [{"head": f"c{i}", "start": 10 + i * gap, "end": 10 + i * gap + sec, "focus": i == n - 1} for i in range(n)]


def test_cards_ok():
    assert story.card_problems(_cards(), {"form": "is → was", "reveal": 150}, 300) == []


def test_cards_too_short_or_dense_or_spoiled():
    assert any("只停" in p for p in story.card_problems(_cards(sec=3), {"reveal": 0}, 300))
    assert any("每分鐘" in p for p in story.card_problems(_cards(20, gap=10), {"reveal": 0}, 240))
    assert any("洩漏" in p for p in story.card_problems(_cards(), {"reveal": 290}, 300))
    c = _cards()
    c[-1]["focus"] = False
    assert any("文法重點" in p for p in story.card_problems(c, {"reveal": 0}, 300))


def test_history_kept_apart(monkeypatch):
    monkeypatch.setattr(longform, "_load", lambda p, d=None: [{"id": "a"}, {"id": "b", "format": "story"}])
    assert [f["id"] for f in longform.history()] == ["a"]
    assert [f["id"] for f in longform.history("story")] == ["b"]
    assert len(longform.history(None)) == 2


def test_scores_equal_passes_lower_fails():
    s = dict.fromkeys(story.SCORES, 80)
    best = {"scores": dict(s)}
    assert longform.review_problems({"scores": s}, best, story.SCORES, (), story.MIN_AVG) == []
    assert longform.review_problems({"scores": {**s, "acting": 79}}, best, story.SCORES, (), story.MIN_AVG)


def test_hold_blocks_upload(monkeypatch, tmp_path):
    from shorts_pilot.engine import channels
    from shorts_pilot.publish.youtube import YouTubeError
    monkeypatch.setattr(channels, "channel", lambda c: {"longform": {"enabled": True, "format": "story", "hold": True}})
    with pytest.raises(YouTubeError, match="還沒正式開始"):
        longform.upload(str(tmp_path), "english", log=lambda *_: None)
