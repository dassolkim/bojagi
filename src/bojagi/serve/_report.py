"""Operator metrics, derived from files only: events.jsonl (what the compiler did) and the current manifests
(what exists). Nothing is counted at runtime, so a report can be rebuilt at any time."""

import json
from collections import Counter

from bojagi._types import Frozen
from bojagi.adp import open_adp
from bojagi.store import Store


class Report(Frozen):
    datasets: int
    plans_new: int
    plan_hits: int
    plan_reuse_ratio: (
        float | None
    )  # plan_hit / (plan_hit + plan_new): how often a cached plan served a dataset
    distinct_plans: int
    llm_calls_total: int
    llm_calls_per_dataset: dict[str, int]
    arl_histogram: dict[int, int]  # ARL level -> number of current datasets


def build_report(store: Store) -> Report:
    events = (
        [json.loads(x) for x in store.events_path.read_text().splitlines() if x.strip()]
        if store.events_path.exists()
        else []
    )
    kinds = Counter(e.get("event") for e in events)
    adps = {ds: open_adp(store.build_dir(b)) for ds, b in store.current_builds()}
    llm = Counter(e.get("dataset") for e in events if e.get("event") == "llm_call")
    new, hit = kinds["plan_new"], kinds["plan_hit"]
    return Report(
        datasets=len(adps),
        plans_new=new,
        plan_hits=hit,
        plan_reuse_ratio=hit / (hit + new) if hit + new else None,
        distinct_plans=len({a.provenance.plan_hash for a in adps.values()}),
        llm_calls_total=sum(llm.values()),
        llm_calls_per_dataset={ds: llm.get(ds, 0) for ds in sorted(adps)},
        arl_histogram=dict(sorted(Counter(int(a.readiness.level) for a in adps.values()).items())),
    )
