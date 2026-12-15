from shorts_pilot.pipeline.assemble import split_subs_en, SUB_MAX_EN
from shorts_pilot.pipeline.qc import _diffs, _norm_en


def test_split_subs_en_short_lines():
    out = split_subs_en("Your cat isn't being rude when it knocks your mug off the table. "
                        "It's actually running a tiny science experiment—on you!")
    assert all(len(x) <= SUB_MAX_EN + 4 for x in out)
    assert " ".join(out).startswith("Your cat isn't being rude")
    assert not any(len(x.split()) == 1 for x in out)


def test_norm_en_numbers_and_contractions():
    assert _diffs(_norm_en("It's three times faster."), _norm_en("Its 3 times faster")) == []
    assert _diffs(_norm_en("kittens knead their mom"), _norm_en("kittens need there mom")) == []
    assert _diffs(_norm_en("helps the milk flow"), _norm_en("P-huh. helps the milk flow")) != []
