"""The LLM planner behind the same protocol as the recipes: a structure no recipe knows (a Zenodo-style CSV
with SourceID, SMILES, PIC50, USED_AS) is planned by a model, checked like a recipe plan, cached by structure,
and its value column's meaning comes from the semantic resolver at trust INFERRED. The model is scripted here;
the live run is tests/test_external_live.py and docs/research/16."""

import json
from pathlib import Path
from typing import Any

import pytest

from bojagi._types import SlotName
from bojagi.adp import open_adp
from bojagi.domains.bio import PACK
from bojagi.domains.bio._ids import SMILES
from bojagi.plan import Col, ColumnSlot, Ctx, Fn, Lit, Sem, Trust
from bojagi.planning import LlmPlanner, LlmSemanticResolver, Sink
from bojagi.planning._llm import Proposal, SemanticProposal, TargetMapping
from bojagi.sources import AccessClass, AiUse, License, Source
from bojagi.structure import NUMERIC, TEXT
from bojagi.workspace import Outcome, Workspace

ROWS = [
    ("CHEMBL1", "CC(=O)Oc1ccccc1C(=O)O", 4.5, "Dev-set"),
    ("CHEMBL2", "c1ccc2ccccc2c1", 5.0, "Dev-set"),
    ("CHEMBL3", "CN1C=NC2=C1C(=O)N(C(=O)N2C)C", 6.2, "Test-set"),
    ("131280017", "CC(C)Cc1ccc(cc1)C(C)C(=O)O", 7.1, "Dev-set"),
    ("Wombat 15", "C1CCC(CC1)N", 5.5, "Test-set"),
    ("CHEMBL6", "COc1ccc(cc1)CCN", 4.9, "Dev-set"),
    ("CHEMBL7", "c1ccc(cc1)C(=O)O", 6.8, "Test-set"),
    ("CHEMBL8", "CC(=O)Nc1ccc(O)cc1", 5.2, "Dev-set"),
]


def _csv(path: Path, rows=ROWS) -> Path:
    path.write_text(
        "SourceID,SMILES,PIC50,USED_AS\n"
        + "\n".join(f"{a},{b},{c},{d}" for a, b, c, d in rows)
        + "\n"
    )
    return path


def _source(access: AccessClass = AccessClass.PUBLIC) -> Source:
    return Source(
        id="zenodo_test",
        title="A repository",
        access=access,
        license=License(spdx="CC-BY-4.0", ai_use=AiUse.ALLOWED),
    )


def c(s: str) -> Col:
    return Col(slot=SlotName(s))


def fn(name: str, *args) -> Fn:
    return Fn(name=name, args=tuple(args))


def sem(s: str, attr: str) -> Sem:
    return Sem(slot=SlotName(s), attr=attr)  # type: ignore[arg-type]


def good_proposal() -> Proposal:
    key = fn("bio.compound_key", c("smi"))
    return Proposal(
        requires=(
            ColumnSlot(
                name=SlotName("sid"), kinds=(TEXT,), names=("sourceid",), name_required=True
            ),
            ColumnSlot(
                name=SlotName("smi"), kinds=(SMILES,), names=("smiles",), name_required=True
            ),
            ColumnSlot(
                name=SlotName("pic"),
                kinds=(NUMERIC,),
                names=("pic50",),
                name_required=True,
                needs_semantics=True,
            ),
        ),
        targets=(
            TargetMapping(
                target="bio.measurement@4",  # type: ignore[arg-type]
                exprs={
                    "compound_key": key,
                    "parent_inchikey": fn("bio.parent_inchikey", c("smi")),
                    "chembl_id": Lit(value=None),
                    "endpoint": sem("pic", "endpoint"),
                    "target_id": sem("pic", "target"),
                    "target_name": Lit(value=None),
                    "relation": Lit(value="="),
                    "activity_comment": Lit(value=None),
                    "value": fn("cast_double", c("pic")),
                    "unit": sem("pic", "unit"),
                    "value_nM": fn(
                        "convert_unit",
                        fn("cast_double", c("pic")),
                        sem("pic", "unit"),
                        Lit(value="nM"),
                    ),
                    "value_kind": sem("pic", "value_kind"),
                    "pchembl": Lit(value=None),
                    "assay_id": Lit(value=None),
                    "document_id": Lit(value=None),
                    "source_id": Ctx(attr="source_id"),
                    "dataset_id": Ctx(attr="dataset_id"),
                    "record_id": fn("to_text", c("sid")),
                },
                filters=(fn("is_not_null", key),),
            ),
            TargetMapping(
                target="bio.compound@2",  # type: ignore[arg-type]
                exprs={
                    "compound_key": key,
                    "parent_inchikey": fn("bio.parent_inchikey", c("smi")),
                    "smiles": fn("coalesce", fn("bio.canonical_smiles", c("smi")), c("smi")),
                    "scaffold": fn("bio.murcko_scaffold", c("smi")),
                    "name": fn("to_text", c("sid")),
                    "chembl_id": Lit(value=None),
                },
                filters=(fn("is_not_null", key),),
                distinct_on=("compound_key",),
            ),
        ),
        rationale="PIC50 is a p-scale potency; SourceID is unique per row.",
    )


def good_semantics() -> SemanticProposal:
    return SemanticProposal(
        confident=True,
        endpoint="ic50",
        target="CHEMBL240",
        unit="-log10(M)",
        value_kind="continuous",
        evidence=("description: 'PIC50 potency values' for hERG",),
    )


class ScriptedAgent:
    """Stands in for a pydantic-ai Agent: answers from a queue, records every prompt it was given."""

    def __init__(
        self, answers: list[Any], prompts: list[tuple[str, str]], output_type: type
    ) -> None:
        self.answers, self.prompts, self.output_type = answers, prompts, output_type

    def run_sync(self, prompt: str):
        self.prompts.append((self.output_type.__name__, prompt))
        if not self.answers:
            raise RuntimeError("the script ran out of answers")
        out = self.answers.pop(0)
        if isinstance(out, Exception):
            raise out

        class R:
            output = out

            @staticmethod
            def usage():
                class U:
                    input_tokens, output_tokens = 1234, 321

                return U()

        return R()


def _workspace(
    tmp_path: Path,
    plans: list[Any],
    sems: list[Any],
    prompts: list,
    locality="external",
    votes: int = 1,
):
    sink = Sink(name=f"{locality}:scripted", locality=locality)  # type: ignore[arg-type]
    events = tmp_path / ".airt" / "events.jsonl"

    def factory(answers):
        return lambda model, output_type, system: ScriptedAgent(answers, prompts, output_type)

    planner = LlmPlanner("llm.plan", "m", sink, PACK, events=events, agent_factory=factory(plans))
    resolver = LlmSemanticResolver(
        "m", sink, PACK, events=events, agent_factory=factory(sems), votes=votes
    )
    return Workspace(
        tmp_path / ".airt", pack=PACK, extra_planners=[planner], extra_resolvers=[resolver]
    )


def test_a_recipe_less_structure_is_planned_checked_and_published_conformed(tmp_path: Path) -> None:
    prompts: list = []
    ws = _workspace(tmp_path, [good_proposal()], [good_semantics()], prompts)
    r = ws.onboard(_csv(tmp_path / "herg_like.csv"), source=_source())
    assert r.outcome is Outcome.BUILT and r.plan_from_cache is False
    adp = open_adp(ws.store.build_dir(r.build_id))
    m = next(t for t in adp.tables if t.name == "measurement")
    assert m.conforms_to == "bio.measurement@4" and m.rows == 8 and m.rows_in == 8
    assert {t.name for t in adp.tables} == {"measurement", "compound"}
    assert adp.provenance.plan_origin.planner == "llm.plan"
    sb = adp.semantics[SlotName("pic")]
    assert (sb.endpoint, sb.target, sb.unit, sb.trust) == (
        "ic50",
        "CHEMBL240",
        "-log10(M)",
        Trust.INFERRED,
    )
    assert int(adp.readiness.level) == 2, (
        "conformed and checked, but inferred meaning is not curated: L2"
    )
    rows = (
        ws.catalog()
        .query_sql(
            f'SELECT record_id, value, unit, value_nM FROM "{r.dataset_id}".measurement ORDER BY _src_row'
        )
        .rows
    )
    assert rows[0][:3] == ("CHEMBL1", 4.5, "-log10(M)") and abs(rows[0][3] - 10**-4.5 * 1e9) < 1e-3
    # two model calls: one plan (D2 view), one meaning (card + column names); none carried a data row
    events = [json.loads(line) for line in (ws.store.events_path).read_text().splitlines()]
    calls = [e for e in events if e["event"] == "llm_call"]
    assert [(e["planner"], e["tier"], e["ok"]) for e in calls] == [
        ("llm.plan", 2, True),
        ("llm.semantics", 1, True),
    ]
    assert all(e["input_tokens"] == 1234 and "Oc1ccccc1" not in json.dumps(e) for e in calls)
    assert [kind for kind, _ in prompts] == ["Proposal", "SemanticProposal"]
    assert "Sample rows" in prompts[0][1] and "Oc1ccccc1" in prompts[0][1], (
        "a public dataset shows the model D2"
    )
    assert "Oc1ccccc1" not in prompts[1][1], "the resolver sees the card and column names only"


def test_the_same_structure_hits_the_cached_llm_plan_and_only_asks_for_meaning(
    tmp_path: Path,
) -> None:
    prompts: list = []
    ws = _workspace(tmp_path, [good_proposal()], [good_semantics(), good_semantics()], prompts)
    ws.onboard(_csv(tmp_path / "a.csv"), source=_source())
    other = [(f"X{i}", s, v + 0.1, u) for i, (_, s, v, u) in enumerate(ROWS)]
    r = ws.onboard(_csv(tmp_path / "b.csv", other), source=_source())
    assert r.outcome is Outcome.BUILT and r.plan_from_cache is True
    assert [kind for kind, _ in prompts] == ["Proposal", "SemanticProposal", "SemanticProposal"]


def test_a_rejected_proposal_comes_back_with_diagnostics_and_a_bad_model_falls_to_generic(
    tmp_path: Path,
) -> None:
    prompts: list = []
    missing = good_proposal()
    m0 = missing.targets[0]
    exprs = dict(m0.exprs)
    del exprs["record_id"]
    missing = missing.model_copy(update={"targets": (m0.model_copy(update={"exprs": exprs}),)})
    bad_fn = good_proposal()
    t0 = bad_fn.targets[0]
    bad_fn = bad_fn.model_copy(
        update={
            "targets": (
                t0.model_copy(update={"exprs": {**t0.exprs, "value": fn("no_such_fn", c("pic"))}}),
                bad_fn.targets[1],
            )
        }
    )
    ws = _workspace(tmp_path, [missing, bad_fn, good_proposal()], [good_semantics()], prompts)
    r = ws.onboard(_csv(tmp_path / "a.csv"), source=_source())
    assert r.outcome is Outcome.BUILT
    assert open_adp(ws.store.build_dir(r.build_id)).provenance.plan_origin.planner == "llm.plan"
    kinds = [k for k, _ in prompts]
    assert kinds == ["Proposal", "Proposal", "Proposal", "SemanticProposal"]
    assert "proposal rejected" in prompts[1][1] and "missing=['record_id']" in prompts[1][1]
    assert "no_such_fn" in prompts[2][1] and "Prior proposal" in prompts[2][1]

    # a model that never produces a usable plan: the generic planner publishes the data at L1
    prompts2: list = []
    ws2 = _workspace(tmp_path / "two", [RuntimeError("refused")], [], prompts2)
    r2 = ws2.onboard(_csv(tmp_path / "two.csv"), source=_source())
    adp = open_adp(ws2.store.build_dir(r2.build_id))
    assert adp.provenance.plan_origin.planner == "generic" and int(adp.readiness.level) == 1
    events = [json.loads(line) for line in ws2.store.events_path.read_text().splitlines()]
    assert [e["ok"] for e in events if e["event"] == "llm_call"] == [False]


def test_an_unconfident_or_unknown_meaning_is_never_bound(tmp_path: Path) -> None:
    prompts: list = []
    shy = SemanticProposal(confident=False)
    alien = good_semantics().model_copy(update={"endpoint": "vibes"})
    ws = _workspace(tmp_path, [good_proposal(), good_proposal()], [shy, alien], prompts)
    r = ws.onboard(_csv(tmp_path / "a.csv"), source=_source())
    adp = open_adp(ws.store.build_dir(r.build_id))
    assert adp.provenance.plan_origin.planner == "generic", (
        "no meaning, no conformed plan: L1 passthrough"
    )
    events = [json.loads(line) for line in ws.store.events_path.read_text().splitlines()]
    votes = [e for e in events if e["event"] == "semantic_vote"]
    assert [e.get("rejected") for e in votes] == ["not confident"]


def test_an_external_model_sees_a_restricted_dataset_at_d1_only(tmp_path: Path) -> None:
    prompts: list = []
    ws = _workspace(tmp_path, [good_proposal()], [good_semantics()], prompts, locality="external")
    ws.onboard(_csv(tmp_path / "a.csv"), source=_source(AccessClass.RESTRICTED))
    assert prompts[0][0] == "Proposal"
    assert "Sample rows" not in prompts[0][1] and "Oc1ccccc1" not in prompts[0][1]
    assert "| SourceID | text |" in prompts[0][1] or "SourceID" in prompts[0][1], (
        "the structure is shown"
    )


def test_pydantic_ai_can_carry_the_proposal_schema(tmp_path: Path) -> None:
    """The real path builds a pydantic-ai Agent with output_type=Proposal; the recursive Expr union must survive
    its schema generation and the tool-call round trip."""
    from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    from bojagi.planning._llm import _agent

    seen: list[str] = []

    def model(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen.append(info.output_tools[0].name)
        return ModelResponse(
            parts=[ToolCallPart(info.output_tools[0].name, good_proposal().model_dump(mode="json"))]
        )

    agent = _agent(FunctionModel(model), Proposal, "sys")
    out = agent.run_sync("plan it").output
    assert isinstance(out, Proposal) and out == good_proposal() and seen == ["final_result"]


@pytest.mark.parametrize("spec", ["openai:gpt-6-luna"])
def test_workspace_builds_the_llm_chain_from_a_model_string(tmp_path: Path, spec: str) -> None:
    ws = Workspace(tmp_path / ".airt", pack=PACK, planner_model=None)
    assert [p.id for p in ws.compiler.planners] == ["rules", "generic"]
    ws = (
        Workspace(tmp_path / ".airt2", pack=PACK, planner_model=spec)
        if __import__("os").environ.get("OPENAI_API_KEY")
        else None
    )
    if ws is not None:
        assert [p.id for p in ws.compiler.planners] == ["rules", "llm.plan", "generic"]
        assert ws.compiler.resolvers[-1].id == "llm.semantics"


def test_a_generic_plan_cached_before_the_model_existed_does_not_hide_the_model_plan(
    tmp_path: Path,
) -> None:
    plain = Workspace(tmp_path / ".airt", pack=PACK)
    first = plain.onboard(_csv(tmp_path / "a.csv"), source=_source())
    assert (
        open_adp(plain.store.build_dir(first.build_id)).provenance.plan_origin.planner == "generic"
    )
    prompts: list = []
    ws = _workspace(
        tmp_path, [good_proposal()], [good_semantics()], prompts
    )  # same root, now with a model
    second = ws.onboard(_csv(tmp_path / "a.csv"), source=_source())
    assert second.outcome is Outcome.BUILT and second.build_id != first.build_id
    assert (
        open_adp(ws.store.build_dir(second.build_id)).provenance.plan_origin.planner == "llm.plan"
    )
    events = [json.loads(line) for line in ws.store.events_path.read_text().splitlines()]
    assert [e["event"] for e in events if e["event"].startswith("plan_")][-2:] == [
        "plan_skip_generic",
        "plan_new",
    ]


def test_meaning_is_bound_only_when_the_votes_agree_and_name_known_things(tmp_path: Path) -> None:
    prompts: list = []
    molar = good_semantics().model_copy(
        update={"unit": "M"}
    )  # the wrong reading seen live (research/16)
    ws = _workspace(
        tmp_path, [good_proposal()], [good_semantics(), molar, good_semantics()], prompts, votes=3
    )
    r = ws.onboard(_csv(tmp_path / "a.csv"), source=_source())
    adp = open_adp(ws.store.build_dir(r.build_id))
    assert adp.provenance.plan_origin.planner == "generic", (
        "2 of 3 said -log10(M), one said M: no binding"
    )
    events = [json.loads(line) for line in ws.store.events_path.read_text().splitlines()]
    vote = next(e for e in events if e["event"] == "semantic_vote")
    assert vote["rejected"].startswith("answers disagree") and len(vote["votes"]) == 3

    prompts2: list = []
    alien_target = good_semantics().model_copy(update={"target": "herg"})
    ws2 = _workspace(tmp_path / "two", [good_proposal()], [alien_target] * 3, prompts2, votes=3)
    r2 = ws2.onboard(_csv(tmp_path / "two.csv"), source=_source())
    assert open_adp(ws2.store.build_dir(r2.build_id)).provenance.plan_origin.planner == "generic"
    events = [json.loads(line) for line in ws2.store.events_path.read_text().splitlines()]
    assert (
        next(e for e in events if e["event"] == "semantic_vote")["rejected"]
        == "unknown target 'herg'"
    )

    prompts3: list = []
    ws3 = _workspace(
        tmp_path / "three", [good_proposal()], [good_semantics()] * 3, prompts3, votes=3
    )
    r3 = ws3.onboard(_csv(tmp_path / "three.csv"), source=_source())
    adp3 = open_adp(ws3.store.build_dir(r3.build_id))
    assert adp3.provenance.plan_origin.planner == "llm.plan"
    assert adp3.semantics[SlotName("pic")].evidence[0] == "llm:external:scripted x3"
    assert "min 4.5, max 7.1" in prompts3[1][1], (
        "the resolver sees the column's range (D1), not its values"
    )
