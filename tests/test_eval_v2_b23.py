# ruff: noqa: RUF001
"""Unit tests for eval v2 B3 (AnTBench sampler, detection metric) and B2 (code sentences, gold/naive templates)."""

import numpy as np
import pandas as pd
import pytest
from scripts.eval_v2 import b2_docs, b2_tasks
from scripts.eval_v2.b2_zenodo import OK_LICENSE, pick, shuffled
from scripts.eval_v2.b3_antbench import detection_scores, pairs, sample_pairs, twin_key


# ---- B3 ------------------------------------------------------------------------------------------------------------
def fake_all(n_per_type=30):
    recs, i = [], 1
    types = ["Calculation", "Statistics", "Row/Col Duplicate"]
    for t in types:
        for k in range(n_per_type):
            base = f"{t[:3]}-{k}"
            recs.append(
                {
                    "id": i,
                    "FileName": f"{base}-1",
                    "Question": f"q {t} {k}",
                    "ErrorType": t,
                    "ErrorLocation": "1,1",
                    "Label": "Wrong",
                }
            )
            i += 1
    for r in list(recs):
        recs.append(
            {
                "id": i,
                "FileName": r["FileName"].rsplit("-", 1)[0],
                "Question": r["Question"],
                "ErrorType": "",
                "ErrorLocation": "",
                "Label": "Correct",
            }
        )
        i += 1
    # two Wrong records on the same base + question (shared twin)
    recs.append(
        {
            "id": i,
            "FileName": "Cal-0-2",
            "Question": "q Calculation 0",
            "ErrorType": "Calculation",
            "ErrorLocation": "2,2",
            "Label": "Wrong",
        }
    )
    # a Wrong record whose file is also a Correct file (label-ambiguous)
    recs.append(
        {
            "id": i + 1,
            "FileName": "Sta-0",
            "Question": "q Statistics 0",
            "ErrorType": "Statistics",
            "ErrorLocation": "2,2",
            "Label": "Wrong",
        }
    )
    return recs


def test_pairs_and_ambiguous_skipped():
    recs = fake_all()
    prs = pairs(recs)
    assert len(prs) == 91  # 90 + the shared-twin extra; the ambiguous record is skipped
    assert all(w["Question"] == c["Question"] and c["Label"] == "Correct" for w, c in prs)
    assert not any(w["FileName"] == "Sta-0" for w, _ in prs)


def test_sampler_deterministic_stratified_distinct_twins():
    prs = pairs(fake_all())
    pt = {"Calculation": 10, "Statistics": 5, "Row/Col Duplicate": 5}
    a, b = sample_pairs(prs, 7, pt), sample_pairs(prs, 7, pt)
    assert [w["id"] for w, _ in a] == [w["id"] for w, _ in b]
    assert sorted(w["ErrorType"] for w, _ in a).count("Calculation") == 10
    assert len({twin_key(c) for _, c in a}) == len(a)  # every Correct twin is a distinct task
    assert [w["id"] for w, _ in sample_pairs(prs, 8, pt)] != [w["id"] for w, _ in a]


def test_sampler_raises_when_short():
    with pytest.raises(ValueError):
        sample_pairs(pairs(fake_all(3)), 1, {"Calculation": 50})


def rows(spec):
    return [{"gold": g, "pred": p, "error_type": e} for g, p, e in spec]


def test_detection_scores_perfect_and_invalid_counts_as_error():
    s = detection_scores(
        rows([("Wrong", "Wrong", "Calculation"), ("Correct", "Correct", "Calculation")])
    )
    assert s["macro_f1"] == 100 and s["wrong_recall"] == 100
    s = detection_scores(
        rows([("Wrong", "banana", "Calculation"), ("Correct", None, "Calculation")])
    )
    assert s["macro_f1"] == 0 and s["wrong_recall"] == 0 and s["false_alarm_rate"] == 100


def test_detection_scores_hand_computed():
    # 4 Wrong (3 caught), 4 Correct (1 false alarm): Wrong P=3/4 R=3/4 F1=.75 ; Correct P=3/4 R=3/4 F1=.75
    spec = [("Wrong", "Wrong", "Statistics")] * 2 + [
        ("Wrong", "Wrong", "Calculation"),
        ("Wrong", "Correct", "Calculation"),
    ]
    spec += [("Correct", "Correct", "Calculation")] * 3 + [("Correct", "Wrong", "Calculation")]
    s = detection_scores(rows(spec))
    assert s["wrong_recall"] == pytest.approx(75) and s["macro_f1"] == pytest.approx(75)
    assert s["false_alarm_rate"] == pytest.approx(25)
    # Statistics merged into Calculation for the per-type scores
    assert set(s["type_specific_f1"]) == {"Calculation"}
    assert s["wrong_recall_by_type"]["Calculation"] == pytest.approx(75)


def test_detection_scores_accepts_answer_keys_and_case():
    s = detection_scores(
        [
            {"label": "Wrong", "answer": "wrong.", "kind": "x"},
            {"label": "Correct", "answer": "CORRECT"},
        ]
    )
    assert s["macro_f1"] == 100


# ---- B2 docs -------------------------------------------------------------------------------------------------------
def test_code_sentences_finds_code_and_skips_ambiguous():
    txt = (
        "<p>Missing values were coded as -9999 in the column Temp_C.</p><p>We sampled n = 999 sites.</p>"
        "<p>Missing is -999 or -9999 depending on year.</p><p>No data are marked with −9999 here.</p>"
    )
    got = b2_docs.code_sentences(txt)
    assert [c for _, c in got] == [
        -9999.0,
        -9999.0,
    ]  # n = 999 has no missing word; two codes in one sentence skipped
    assert b2_docs.scope_of(got[0][0], ["Temp_C", "Year", "site"]) == [
        "Temp_C"
    ]  # generic words are not columns
    assert b2_docs.scope_of("Value -999 = missing", ["Value"]) == []


def test_codes_not_inside_longer_numbers():
    assert b2_docs.codes_in("ids 19999 and 99990 and 999.5") == set()
    assert b2_docs.codes_in("code -999.0 and 99") == {-999.0, 99.0}


# ---- B2 gold / naive -----------------------------------------------------------------------------------------------
def make_df():
    rng = np.random.default_rng(3)
    v = rng.integers(10, 30, 60).astype(float)
    v[:6] = -9999
    return pd.DataFrame(
        {"x": [str(int(a)) for a in v], "g": ["a"] * 20 + ["b"] * 40, "t": ["NA"] * 60}
    )


def test_numeric_parsing_and_columns():
    df = make_df()
    assert b2_tasks.is_numeric_column(df["x"]) and not b2_tasks.is_numeric_column(df["g"])
    assert b2_tasks.numeric(pd.Series(["−5", " 3.5", "NA", ""])).tolist()[:2] == [-5.0, 3.5]


def test_gold_vs_naive_templates():
    df = make_df()
    x = b2_tasks.numeric(df["x"])
    g, n = b2_tasks.stat("mean", x, -9999)
    assert g == pytest.approx(x[x != -9999].mean()) and n == pytest.approx(x.mean()) and g != n
    assert b2_tasks.stat("extreme", x, -9999) == (
        x[x != -9999].min(),
        -9999.0,
    )  # negative code -> min
    assert b2_tasks.stat("count", x, -9999, 20)[0] == (x[x != -9999] < 20).sum()
    assert b2_tasks.stat("count", x, -9999, 20)[1] == (x < 20).sum()
    xp = x.where(x != -9999, 9999)  # positive code -> max and "above"
    assert b2_tasks.stat("extreme", xp, 9999) == (xp[xp != 9999].max(), 9999.0)
    assert b2_tasks.stat("count", xp, 9999, 20) == ((xp[xp != 9999] > 20).sum(), (xp > 20).sum())


def test_make_tasks_filters_unchanged_and_groups():
    df = make_df()
    ts = {t["template"]: t for t in b2_tasks.make_tasks(df, "f.csv", "x", -9999)}
    assert {"mean", "median", "extreme", "count"} <= set(ts)
    assert all(b2_tasks.answer_changing(float(t["naive"]), float(t["gold"])) for t in ts.values())
    if "grouped_mean" in ts:
        assert "`g`" in ts["grouped_mean"]["question"]
    # code absent -> no tasks; negligible change -> filtered
    assert b2_tasks.make_tasks(df, "f.csv", "x", -999) == []
    big = pd.DataFrame(
        {"x": [str(i) for i in range(1, 2001)] + ["-1"]}
    )  # one -1 among 2000 values: mean moves <1%
    assert "mean" not in {t["template"] for t in b2_tasks.make_tasks(big, "f.csv", "x", -1)}


def test_rel_diff_and_fmt():
    assert not b2_tasks.answer_changing(100.0, 100.5) and b2_tasks.answer_changing(100.0, 102.0)
    assert b2_tasks.answer_changing(1.0, 0.0) and not b2_tasks.answer_changing(0.0, 0.0)
    assert b2_tasks.fmt(5.0) == "5" and b2_tasks.fmt(0.1 + 0.2) == "0.3"


def test_license_filter_and_shuffle_seed():
    assert OK_LICENSE.match("cc-by-4.0") and OK_LICENSE.match("cc0-1.0") and OK_LICENSE.match("cc-zero")
    assert (
        not OK_LICENSE.match("cc-by-nc-4.0")
        and not OK_LICENSE.match("cc-by-sa-4.0")
        and not OK_LICENSE.match("")
    )
    recs = [{"id": str(i)} for i in range(30)]
    assert [r["id"] for r in shuffled(recs, 1)] == [
        r["id"] for r in shuffled(list(reversed(recs)), 1)
    ]
    assert [r["id"] for r in shuffled(recs, 1)] != [r["id"] for r in shuffled(recs, 2)]


def test_pick_limits_per_record_distinct_columns():
    c = [
        {"file": "a.csv", "column": col, "template": t}
        for col in ("x", "y", "z")
        for t in ("mean", "median")
    ]
    got = pick(c, "123", 2)
    assert len(got) == 2 and len({(g["file"], g["column"]) for g in got}) == 2
    assert [g["column"] for g in got] == [g["column"] for g in pick(c, "123", 2)]


def test_read_table_sniffs_separator_preamble_and_decimal_comma(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("Stationname=x;;\nnodata=-9999;;\nunit;degC;m\ndate;temp;depth\n2000-01-01;5,5;-9999\n2000-01-02;6,0;3\n")
    df = b2_tasks.read_table(p)
    assert list(df.columns) == ["date", "temp", "depth"] and len(df) == 2
    assert b2_tasks.numeric(df["temp"]).tolist() == [5.5, 6.0]
    assert (b2_tasks.numeric(df["depth"]) == -9999).sum() == 1
    q = tmp_path / "b.tsv"
    q.write_text("a\tb\n1\t2\n3\t4\n")
    assert list(b2_tasks.read_table(q).columns) == ["a", "b"]
    r = tmp_path / "c.txt"
    r.write_text("id value flag\n1 2.5 x\n2 3.5 y\n")
    assert len(b2_tasks.read_table(r)) == 2
