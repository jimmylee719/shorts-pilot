"""封面工具：字夠大、不壓到片長標記；沒比過 3 個候選或評審沒過就擋。"""
import json

from PIL import Image

from shorts_pilot.pipeline import cover


def _ep(tmp_path, texts):
    w = tmp_path / "工作檔"
    w.mkdir()
    im = Image.new("RGB", (640, 360), (40, 40, 60))
    im.paste((240, 200, 90), (120, 60, 520, 330))
    im.save(w / "a.png")
    c = {"idea": "x", "panels": ["a.png", "a.png"], "texts": texts}
    (w / "cover-spec.json").write_text(json.dumps({"candidates": [c, c, {**c, "panels": ["a.png"], "texts": texts[:1]}]}))
    return w


def test_cover_passes_and_avoids_badge(tmp_path):
    w = _ep(tmp_path, [{"text": "95 years", "at": "tl"}, {"text": "0.13 sec", "at": "br"}])
    res = cover.build(str(tmp_path), pick=1)
    assert [r["problems"] for r in res] == [[], [], []]
    assert Image.open(tmp_path / "cover.jpg").size == (1280, 720) and (w / "封面" / "phone.jpg").exists()
    assert res[0]["boxes"][1]["box"][3] <= cover.BADGE[1]
    assert cover.gate(str(w), {"cover": 75}) == []
    assert cover.gate(str(w), {}) and cover.gate(str(w), {"cover": 60})


def test_cover_rules_reject():
    ok = {"text": "95 YEARS", "box": [40, 40, 500, 170], "cap": 120}
    assert cover.problems([ok]) == []
    assert cover.problems([{**ok, "box": [900, 560, 1240, 690]}])
    assert cover.problems([{**ok, "cap": 60}]) and cover.problems([{**ok, "text": "THIS IS WAY TOO LONG"}])
    assert cover.problems([ok, ok]) and cover.problems([])
    assert cover.problems([ok], Image.new("RGB", (1280, 720), (10, 10, 10)))
    assert cover.gate("/nonexistent", {"cover": 90})
