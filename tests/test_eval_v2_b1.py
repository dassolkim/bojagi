"""Unit tests for the eval v2 B1 pipeline: comparator, injectors K1..K8, layer move, sampling caps, sandbox."""

import json

import numpy as np
import pandas as pd
import pytest

from scripts.eval_v2.assemble import MAX_PER_QUESTION, sample, stratum_of
from scripts.eval_v2.compare import compare, normalize_output
from scripts.eval_v2.inject import KINDS, SENTINELS, inject, seed_for
from scripts.eval_v2.sandbox import run_jobs, static_check


def make_df(n=400):
    rng = np.random.default_rng(1)
    return pd.DataFrame({
        "id": np.arange(n),
        "income": rng.integers(1000, 90000, n),
        "score": rng.normal(50, 10, n).round(2),
        "grp": rng.choice(list("abc"), n),
        "ok": rng.random(n) > 0.5,
    })


CU = ["income", "score", "grp"]


# --- comparator -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("v,t,sem,exp", [
    (100.0, "100", "number", True),
    (100.9, "100", "number", True),        # within 1%
    (101.5, "100", "number", False),
    ("1,234.5", "1234.5", "number", True),
    (0.0, "0", "number", True),
    (1e-10, "0", "number", True),          # absolute 1e-9 near zero
    (1e-3, "0", "number", False),
    ("abc", "3", "number", False),
    (float("nan"), "3", "number", False),
    (None, "nan", "number", True),         # both null
    (None, "3", "number", False),
    (True, "True", "boolean", True),
    ("yes", "true", "boolean", True),
    ("no", "True", "boolean", False),
    ("Automotive", "Automotive", "category", True),
    ("automotive", "Automotive", "category", False),
    ("2020-01-02", "2020-01-02 00:00:00", "category", True),
    ("-9999", "9999", "category", False),   # no accidental date parsing of bare numbers
    ("-9999", "-9999", "category", True),
    ([3, 1, 2], "[1, 2, 3]", "list[number]", True),
    ([1, 2], "[1, 2, 3]", "list[number]", False),
    ("[1.001, 2]", "[1, 2.0]", "list[number]", True),
    ("[1, 5]", "[1, 2]", "list[number]", False),
    (["b", "a"], "['a', 'b']", "list[category]", True),
    (["a", "c"], "['a', 'b']", "list[category]", False),
])
def test_compare(v, t, sem, exp):
    assert compare(v, t, sem) is exp


def test_compare_unknown_semantic():
    with pytest.raises(ValueError):
        compare(1, 1, "weird")


def test_normalize_output():
    assert normalize_output(np.float64(2.5)) == "2.5"
    assert normalize_output(np.bool_(True)) == "True"
    assert normalize_output(pd.Series([3, 1])) == "[3, 1]"
    assert normalize_output(["a", "b"]) == "[a, b]"
    assert compare(normalize_output(pd.Series([1.5, 2.5])), "[1.5, 2.5]", "list[number]")


# --- injectors --------------------------------------------------------------------------------------------------
def test_seed_deterministic_and_distinct():
    assert seed_for("q1", "K1") == seed_for("q1", "K1")
    assert seed_for("q1", "K1") != seed_for("q1", "K2")


@pytest.mark.parametrize("kind", KINDS)
def test_deterministic(kind):
    df = make_df()
    a, b = inject(kind, df, "q#1", CU, "t"), inject(kind, df, "q#1", CU, "t")
    assert a.record == b.record
    for f in a.raw_files:
        pd.testing.assert_frame_equal(a.raw_files[f], b.raw_files[f])


def test_k1_sentinel():
    df = make_df()
    inj = inject("K1", df, "q#1", CU, "t")
    rec, col = inj.record, inj.record["target"]
    raw = inj.raw_files["t.csv"]
    assert rec["p"] in (0.02, 0.05, 0.10) and rec["sentinel"] in SENTINELS
    assert (df[col].min() > rec["sentinel"]) or (df[col].max() < rec["sentinel"])  # outside the column range
    rows = [c["row"] for c in rec["cells"]]
    assert (raw[col].iloc[rows] == rec["sentinel"]).all() and (raw[col] == rec["sentinel"]).sum() == len(rows)
    assert abs(len(rows) - rec["p"] * len(df)) <= 1
    assert inj.repaired[col].iloc[rows].isna().all() and inj.repaired[col].notna().sum() == len(df) - len(rows)
    assert inj.naive[col].equals(raw[col])
    assert [c["original"] for c in rec["cells"]] == list(df[col].iloc[rows])


def test_k1_none_without_numeric_target():
    assert inject("K1", make_df(), "q#1", ["grp"], "t") is None
    assert inject("K1", make_df(), "q#1", ["ok"], "t") is None  # bool is not a number column


def test_k1_none_when_no_sentinel_outside_range():
    df = make_df()
    df["income"] = np.linspace(-99999, 99999, len(df))
    assert inject("K1", df, "q#1", ["income"], "t") is None


def test_k2_markers_and_trycast():
    df = make_df()
    inj = inject("K2", df, "q#2", CU, "t")
    col, rec = inj.record["target"], inj.record
    raw = inj.raw_files["t.csv"]
    rows = [c["row"] for c in rec["cells"]]
    assert set(raw[col].iloc[rows]) <= {"NA", "-", "n/a", "."}
    assert inj.naive[col].isna().sum() == len(rows)
    assert pd.Series(inj.naive[col].to_numpy()).equals(pd.Series(inj.repaired[col].to_numpy()))  # naive == repaired


def test_k3_text_values():
    df = make_df()
    seen = set()
    for i in range(12):
        inj = inject("K3", df, f"q#{i}", ["income"], "t")
        rec, col = inj.record, "income"
        seen.add(rec["format"])
        raw = inj.raw_files["t.csv"]
        rows = [c["row"] for c in rec["cells"]]
        for r in rows:
            v = df[col].iloc[r]
            assert str(raw[col].iloc[r]) == (f"{v:,}" if rec["format"] == "comma" else f"{v} (est.)")
        assert inj.naive[col].iloc[rows].isna().all()
        assert inj.repaired[col].equals(df[col])  # gold keeps the original values
    assert seen == {"comma", "annot"}


def test_k3_comma_needs_thousands():
    df = make_df()
    df["small"] = 5
    for i in range(10):
        assert inject("K3", df, f"q#{i}", ["small"], "t").record["format"] == "annot"


def test_k4_header_unit():
    df = make_df()
    inj = inject("K4", df, "q#4", ["income"], "t")
    raw = inj.raw_files["t.csv"]
    assert "income (thousands)" in raw.columns and "income" not in raw.columns
    np.testing.assert_allclose(raw["income (thousands)"], df["income"] / 1000)
    np.testing.assert_allclose(inj.naive["income"], df["income"] / 1000)
    assert inj.repaired["income"].equals(df["income"])


def test_k6_split_variants():
    df = make_df()
    variants = set()
    for i in range(20):
        inj = inject("K6", df, f"q#{i}", CU, "t")
        variants.add(inj.record["variant"])
        files = list(inj.raw_files.values())
        assert len(files) == 3 and sum(len(f) for f in files) == len(df)
        if inj.record["variant"] == "b":
            miss = [c for c in df.columns if any(c not in f.columns for f in files)]
            assert miss == [inj.record["dropped_column"]] and miss[0] not in CU
        pd.testing.assert_frame_equal(inj.repaired[CU].reset_index(drop=True), df[CU])  # union restores all rows, in order
        assert len(inj.naive) == len(files[0])
    assert variants == {"a", "b"}


def test_k6_variant_b_not_available_when_all_columns_used():
    df = make_df()[["income", "score"]]
    for i in range(10):
        assert inject("K6", df, f"q#{i}", ["income", "score"], "t").record["variant"] == "a"


def test_k7_duplicates():
    df = make_df()
    inj = inject("K7", df, "q#7", CU, "t")
    raw = inj.raw_files["t.csv"]
    k = inj.record["n_duplicates"]
    assert k == round(0.05 * len(df)) and len(raw) == len(df) + k
    assert raw["id"].duplicated().sum() == k
    pd.testing.assert_frame_equal(raw.drop_duplicates("id").sort_values("id").reset_index(drop=True), df)
    assert inj.repaired.equals(df)


def test_k8_x10():
    df = make_df()
    inj = inject("K8", df, "q#8", ["income"], "t")
    rec, col = inj.record, "income"
    raw = inj.raw_files["t.csv"]
    rows = [c["row"] for c in rec["cells"]]
    assert len(rows) == round(0.03 * len(df))
    assert (raw[col].to_numpy() != df[col].to_numpy()).sum() == len(rows)
    lo, hi = df[col].min(), df[col].max()
    for c in rec["cells"]:
        o, n = c["original"], c["injected"]
        assert n == pytest.approx(o * 10 if lo <= o * 10 <= hi else o / 10)
    assert inj.repaired.equals(df)


def test_injection_never_mutates_input():
    df = make_df()
    ref = df.copy()
    for k in KINDS:
        inject(k, df, "q#1", CU, "t")
    pd.testing.assert_frame_equal(df, ref)


def test_rows_not_targeted_at_answer():
    """Uniform random rows: the argmax row of the target column is hit at about the injection rate, not always."""
    df = make_df(1000)
    hits = 0
    trials = 300
    for i in range(trials):
        inj = inject("K1", df, f"q#{i}", ["income"], "t")
        hits += int(df["income"].idxmax() in [c["row"] for c in inj.record["cells"]])
    assert hits / trials < 0.2  # p is at most 0.10; chance level ~5%


# --- layer move and sampling -------------------------------------------------------------------------------------
def test_layer_move():
    assert stratum_of("K1", "10", "12", "number") == ("A", None)
    assert stratum_of("K1", "12.05", "12", "number") == ("S", "A")      # within 1% -> unchanged answer -> moved
    assert stratum_of("K3", "x", "x", "category") == ("S", "A")
    assert stratum_of("K6", "[1, 2]", "[1, 2, 3]", "list[number]") == ("A", None)
    assert stratum_of("K7", "5", "5", "number") == ("S", "O")
    assert stratum_of("K8", "50", "5", "number") == ("O", None)
    assert stratum_of("K4", "1", "1000", "number") == ("U", None)
    assert stratum_of("K4", "5", "5", "number") == ("S", "U")
    assert stratum_of("K2", "1", "1", "number") == ("S", None)
    assert stratum_of("ORIG", "1", "1", "number") == ("S", None)


def _cand(q, ds, kind, st, atype="number"):
    return {"qid": q, "dataset": ds, "kind": kind, "stratum": st, "atype": atype, "moved_from": None}


def test_sampling_caps_and_determinism():
    pool = []
    for d in range(3):
        for q in range(30):
            for k in ("K1", "K3", "K6"):
                pool.append(_cand(f"d{d}#{q}", f"d{d}", k, "A"))
    a = sample(pool, {"A": 40})
    b = sample([dict(c) for c in pool], {"A": 40})
    assert [c["qid"] + c["kind"] for c in a] == [c["qid"] + c["kind"] for c in b]
    assert len(a) == 40 or len(a) == 24  # 3 datasets x cap 8
    from collections import Counter
    assert max(Counter(c["dataset"] for c in a).values()) <= 8
    assert max(Counter(c["qid"] for c in a).values()) <= MAX_PER_QUESTION
    assert len(a) == 24


def test_sampling_stratified_over_kinds():
    pool = [_cand(f"d{q % 20}#{q}", f"d{q % 20}", k, "A") for q in range(60) for k in ("K1", "K3", "K6")]
    a = sample(pool, {"A": 30})
    from collections import Counter
    assert set(Counter(c["kind"] for c in a).values()) == {10}


def test_original_prefers_sampled_questions():
    pool = [_cand("d#1", "d", "K1", "A")]
    pool += [_cand(f"d#{i}", "d", "ORIG", "S") for i in range(1, 30)]
    out = sample(pool, {"A": 1, "S": 2})
    assert [c["qid"] for c in out if c["stratum"] == "S"] == ["d#1"]


# --- sandbox -----------------------------------------------------------------------------------------------------
def test_sandbox(tmp_path):
    t = tmp_path / "t.parquet"
    pd.DataFrame({"a": [1, 2, 3]}).to_parquet(t)
    jobs = [
        {"id": 1, "code": "def answer(df):\n    return df.a.mean()", "table": str(t)},
        {"id": 2, "code": "def answer(df):\n    import urllib.request\n    return urllib.request.urlopen('http://example.com').read()", "table": str(t)},
        {"id": 3, "code": "def answer(df):\n    return 1/0", "table": str(t)},
    ]
    res = run_jobs(jobs, workers=2)
    assert res[0] == {"id": 1, "ok": True, "out": "2.0"}
    assert not res[1]["ok"] and "network" in res[1]["err"]
    assert not res[2]["ok"] and "ZeroDivision" in res[2]["err"]


def test_static_check():
    assert static_check("def answer(df):\n    return df.a.sum()") is None
    assert static_check("def answer(df):\n    return np.random.rand()").startswith("banned")
    assert static_check("def answer(df):\n    return pd.Timestamp.now()").startswith("banned")
    assert static_check("x = 1") == "no_answer_function"


def test_s_gets_half_originals():
    pool = [_cand(f"d#{i}", "d", "ORIG", "S") for i in range(40)]
    pool += [_cand(f"e#{i}", "e", "K2", "S") for i in range(40)]
    out = sample(pool, {"S": 20})
    from collections import Counter
    assert Counter(c["kind"] for c in out) == {"ORIG": 10, "K2": 10}


def test_k3_annotation_format_goes_to_exploratory_stratum():
    from scripts.eval_v2.assemble import stratum_of

    assert stratum_of("K3", "1.0", "2.0", "number", "annot") == ("U", None)
    assert stratum_of("K3", "1.0", "2.0", "number", "comma") == ("A", None)
    assert stratum_of("K3", "2.0", "2.0", "number", "annot") == ("S", "U")


def test_numeric_looking_categories_compare_by_value():
    from scripts.eval_v2.compare import compare

    assert compare("1", "1.0", "category")
    assert not compare("1", "2.0", "category")
    assert compare("[1, 2]", "[2.0, 1.0]", "list[category]")


def test_missing_list_elements_match_only_missing():
    from scripts.eval_v2.compare import match

    assert match([189.0, None], "[189.0, nan]", "list[number]")
    assert not match([189.0, 5.0], "[189.0, nan]", "list[number]")
    assert match([None, "Oslo"], "[nan, Oslo]", "list[category]")
    assert match("4047", "4046.9999999999995", "category")
