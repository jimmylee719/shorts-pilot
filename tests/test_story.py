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


def test_level_needs_gse_and_enough_upper_cards():
    c = lambda *g: [{"head": str(i), "kind": "grammar", "gse": x} for i, x in enumerate(g)]
    assert story.level_problems(c(32, 46, 49, 52, 58) + [{"head": "clue", "kind": "word"}], "B1") == []      # 線索可以簡單
    assert any("50 以上" in p for p in story.level_problems(c(44, 46, 46, 49), "B1"))
    assert any("沒有 GSE" in p for p in story.level_problems(c(52, 58, 46, 46, None), "B1"))
    assert any("A2" in p for p in story.level_problems(c(46, 49, 52, 58), "A2"))


def test_language_must_be_checked_with_sources():
    cards = [{"head": "a", "kind": "tense"}, {"head": "w", "kind": "word"}]
    assert story.language_problems(cards, {"language": {"errors": [], "sources": {"a": "https://x"}}}) == []
    assert story.language_problems(cards, {"language": {"errors": [], "sources": {}}})
    assert story.language_problems(cards, {"language": {"errors": ["tense"], "sources": {"a": "https://x"}}})
    assert story.language_problems(cards, {})


def test_themes_rotate_and_no_promises():
    past = [{"title": "A", "theme": "food"}, {"title": "B", "theme": "travel"}]
    assert story.theme_problems("business", past) == []
    assert story.theme_problems("food", past) and story.theme_problems("?", past)
    assert story.PROMISE.search("This will guarantee a high score") and not story.PROMISE.search("Level B1, about PTE 43-58")


def test_topics_have_theme_and_lesson():
    import os
    import yaml
    rows = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "..", "resources", "story_topics.yaml"), encoding="utf-8"))["topics"]
    assert len({r["id"] for r in rows}) == len({r["focus"] for r in rows}) == len(rows)
    assert all(r["theme"] in story.THEMES and r["lesson"] for r in rows)
    assert len({r["theme"] for r in rows}) >= 10
    todo = [r["theme"] for r in rows]
    assert all(t not in todo[max(0, i - 2):i] for i, t in enumerate(todo))      # 照順序做就不會連著同一種


def test_story_short_uses_the_shared_uploader(monkeypatch, tmp_path):
    import json
    from shorts_pilot import paths
    from shorts_pilot.pipeline import teaser
    monkeypatch.setattr(paths, "SOCIAL_HOME", str(tmp_path))
    monkeypatch.setattr(teaser, "qc", lambda ep: [{"check": "x", "ok": True}])
    film, src = tmp_path / "2027-01-05" / "f", tmp_path / "長片製作" / "f" / "short"
    (film / "工作檔").mkdir(parents=True)
    src.mkdir(parents=True)
    (film / "工作檔" / "longform.json").write_text(json.dumps({"id": "f", "title": "Film", "format": "story"}))
    (src / "spec.json").write_text(json.dumps({"slug": "one-clue", "title": "T", "description": "Film", "comment": "Film"}))
    for n in ("short.mp4", "cover.jpg", "subs.en.srt", "subs.zh-Hant.srt"):
        (src / n).write_text("x")
    (ep, rows), = teaser.build(str(film))
    t = json.load(open(ep + "/工作檔/teaser.json"))
    assert (t["film"], t["film_title"], t["format"], t["n"]) == ("f", "Film", "story", 1)
    assert json.load(open(ep + "/工作檔/publish.json"))["youtube"]["categoryId"] == "27"
