from shorts_pilot.pipeline.assemble import build_srt, split_subs, SUB_MAX


def test_split_drops_punctuation_and_respects_max():
    for text in ["你家的貓是不是一看到紙箱，就整隻跳進去？", "這是一句非常非常非常非常長而且完全沒有標點符號的旁白句子"]:
        parts = split_subs(text)
        assert parts
        assert all(len(p) <= SUB_MAX for p in parts)
        assert all("，" not in p and "？" not in p for p in parts)
        assert "".join(parts) == text.replace("，", "").replace("？", "")


def test_srt_timing_is_monotonic(tmp_path):
    path = tmp_path / "a.srt"
    n = build_srt([(0.0, 3.0, "第一句，第二句。"), (3.25, 2.0, "第三句")], path)
    assert n == 3
    text = path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,500" in text
    assert "00:00:03,250 --> 00:00:05,250" in text
