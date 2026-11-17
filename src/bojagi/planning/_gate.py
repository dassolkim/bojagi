"""ADR-003 as a type. The only way to hand a profile to a planner or resolver is through `Gate.disclose`,
which lowers the requested tier to what the policy allows for (access class, sink locality), masks samples,
and writes an audit line. `Disclosed` cannot be constructed anywhere else, so a planner cannot receive more
than the gate granted, whichever model sits behind it."""

import re
from datetime import UTC, datetime
from enum import IntEnum
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from bojagi._types import Frozen
from bojagi.sources import AccessClass, DatasetCard
from bojagi.store import append_jsonl
from bojagi.structure import Profile, Sample, Structure


class Tier(IntEnum):
    D0_META = 0
    D1_STRUCTURE = 1
    D2_SAMPLE = 2
    D3_RAW = 3  # no code path produces it in the first slice


class Sink(Frozen):
    name: str  # "rules", "ollama:qwen3", "anthropic:claude-sonnet-5-5"
    locality: Literal["local", "external"]


class DisclosurePolicy(Frozen):
    """ADR-003 table. restricted+external is capped at D1; D2 for restricted needs a local sink."""

    external_public: Tier = Tier.D2_SAMPLE
    external_restricted: Tier = Tier.D1_STRUCTURE
    local: Tier = Tier.D2_SAMPLE

    def cap(self, access: AccessClass, sink: Sink) -> Tier:
        if sink.locality == "local":
            return self.local
        return self.external_public if access is AccessClass.PUBLIC else self.external_restricted


_MINT = object()


class Disclosed(Frozen):
    """What a planner may see. Fields above the granted tier are None, not empty."""

    tier: Tier
    card: DatasetCard
    structure: Structure | None = None
    sample: Sample | None = None
    mint: object  # must be the gate's private token

    @model_validator(mode="after")
    def _only_the_gate(self) -> "Disclosed":
        if self.mint is not _MINT:
            raise ValueError("Disclosed can only be created by Gate.disclose")
        if (self.structure is None) != (self.tier < Tier.D1_STRUCTURE) or (self.sample is None) != (
            self.tier < Tier.D2_SAMPLE
        ):
            raise ValueError("fields do not match tier")
        return self


_PII = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?<!\d)\d{6}-?[1-4]\d{6}(?!\d)"), "<rrn>"),  # Korean resident registration number
    (re.compile(r"(?<!\d)0\d{1,2}-?\d{3,4}-?\d{4}(?!\d)"), "<phone>"),
)


def mask_text(value: str) -> str:
    for pattern, token in _PII:
        value = pattern.sub(token, value)
    return value


class Gate:
    def __init__(self, policy: DisclosurePolicy, audit_path: Path) -> None:
        self.policy, self.audit_path = policy, audit_path

    def disclose(self, card: DatasetCard, profile: Profile, sink: Sink, want: Tier) -> Disclosed:
        """The only constructor of `Disclosed`. Grants min(wanted, policy cap) and records the decision."""
        tier = min(want, self.policy.cap(card.access, sink))
        out = Disclosed(
            tier=tier,
            card=card,
            mint=_MINT,
            structure=self._structure(profile.structure, tier)
            if tier >= Tier.D1_STRUCTURE
            else None,
            sample=self._mask(profile.sample) if tier >= Tier.D2_SAMPLE else None,
        )
        append_jsonl(  # append-only; metrics and audits are derived from this file
            self.audit_path,
            {
                "t": datetime.now(UTC).isoformat(),
                "event": "disclose",
                "dataset": card.id,
                "sink": sink.name,
                "wanted": int(want),
                "granted": int(tier),
            },
        )
        return out

    @staticmethod
    def _structure(structure: Structure, tier: Tier) -> Structure:
        """D1 is names, kinds and statistics. `top_values` are cell values, so they appear from D2 on only, and
        masked. A restricted dataset sent to an external sink stops at D1 and never carries a cell value."""
        cols = tuple(
            c.model_copy(
                update={
                    "top_values": tuple((mask_text(v), n) for v, n in c.top_values)
                    if tier >= Tier.D2_SAMPLE
                    else ()
                }
            )
            for c in structure.columns
        )
        return structure.model_copy(update={"columns": cols})

    def _mask(self, sample: Sample) -> Sample:
        """Deterministic PII masking before anything leaves: e-mail, Korean resident registration number, phone."""
        rows = tuple(tuple(None if v is None else mask_text(v) for v in row) for row in sample.rows)
        return sample.model_copy(update={"rows": rows})
