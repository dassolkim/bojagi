"""Label the blind census items with one model. Used twice: as a reference labeller (gpt-6.1-sol, cross-checked
with an independent Claude labeller) and as the system's triage arm (gpt-6-luna). Same prompt, same items.

    .venv/bin/python scripts/census/llm_label.py --model openai:gpt-6.1-sol --out data/census/labels_sol.jsonl

Reads items.jsonl only, never items_key.jsonl. Idempotent: ids already in --out are skipped.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from pydantic_ai import Agent

from bojagi.planning import load_env, make_model

ROOT = Path(__file__).resolve().parents[2]

INSTRUCTIONS = """You review one suspect entry in an open research dataset. You see what a careful data curator
would see after opening the file: the dataset title, the file, the column, the suspect value or entries, statistics
of the other values and example rows. Answer the question with one of its labels and a one-sentence reason grounded
in what you see (column meaning, units, the other columns of the same rows, the dataset's subject). Say `unclear`
when the evidence does not decide it; do not guess."""


class Label(BaseModel):
    label: Literal[
        "placeholder",
        "real",
        "loses_value",
        "missing_marker",
        "embedded_header",
        "inconsistent",
        "equivalent",
        "unclear",
    ]
    reason: str


def _model(spec: str):
    """`openrouter:<vendor>/<model>` reaches other model families (the reference panel); the rest go to bojagi."""
    if spec.startswith("openrouter:"):
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        return OpenAIChatModel(
            spec.split(":", 1)[1],
            provider=OpenRouterProvider(api_key=os.environ["OPENROUTER_API_KEY"]),
        )
    return make_model(spec)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--items", type=Path, default=ROOT / "data/census/items.jsonl")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--concurrency", type=int, default=4)
    args = ap.parse_args()
    load_env(ROOT / ".env")
    agent = Agent(_model(args.model), output_type=Label, instructions=INSTRUCTIONS)
    items = [json.loads(x) for x in args.items.read_text().splitlines() if x.strip()]
    done = (
        {json.loads(x)["id"] for x in args.out.read_text().splitlines() if x.strip()}
        if args.out.exists()
        else set()
    )
    sem, lock = asyncio.Semaphore(args.concurrency), asyncio.Lock()
    usage = {"input_tokens": 0, "output_tokens": 0}

    async def one(item: dict) -> None:
        async with sem:
            prompt = json.dumps(
                {k: v for k, v in item.items() if k != "id"}, ensure_ascii=False, default=str
            )
            r = await agent.run(prompt)
            u = r.usage
            async with lock:
                usage["input_tokens"] += u.input_tokens or 0
                usage["output_tokens"] += u.output_tokens or 0
                with args.out.open("a") as f:
                    f.write(
                        json.dumps(
                            {"id": item["id"], "model": args.model, **r.output.model_dump()},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )

    await asyncio.gather(*(one(i) for i in items if i["id"] not in done))
    print(args.model, "labelled", len(items) - len(done), "usage", usage)


if __name__ == "__main__":
    asyncio.run(main())
