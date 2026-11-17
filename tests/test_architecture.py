"""Fails the build when the structure rots. Two rules, both derived from one table.

1. Outside a package you may import only `bojagi.<pkg>` (its __init__), never a submodule. Internals are `_x.py`
   or deeper, so an agent copying the nearest import cannot reach them.
2. Imports go downward through LAYERS only. A new package must be added to LAYERS or this test fails.
   `from bojagi import X` where X is not a subpackage or module (e.g. `__version__`) is an import of the
   `__init__` layer. That layer is the package facade: it sits above `workspace` and below `intake` and `cli`.
"""

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "bojagi"
LAYERS = [
    "_types",
    "_arrow",
    "store",
    "sources",
    "formats",
    "structure",
    "plan",
    "domains",
    "planning",
    "adp",
    "serve",
    "workspace",
    "__init__",
    "intake",
    "cli",
]


def _imports(py: Path):
    for node in ast.walk(ast.parse(py.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module == "bojagi":
            yield from (f"bojagi.{a.name}" for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("bojagi"):
            yield node.module
        elif isinstance(node, ast.Import):
            yield from (a.name for a in node.names if a.name.startswith("bojagi"))


def _pkg(path: Path) -> str:
    return path.relative_to(SRC).parts[0].removesuffix(".py")


def _top_level_names() -> set[str]:
    return {p.name.removesuffix(".py") for p in SRC.iterdir() if p.name != "__pycache__"}


def _target(mod: str) -> str:
    """Layer an import lands in: its first path segment, or `__init__` for names defined by `bojagi/__init__.py`."""
    parts = mod.split(".")
    return parts[1] if len(parts) > 1 and parts[1] in _top_level_names() else "__init__"


def test_layers_cover_every_package() -> None:
    found = {_pkg(p) for p in SRC.rglob("*.py")}
    assert found <= set(LAYERS), found - set(LAYERS)


def test_init_layer_imports_resolve_to_init() -> None:
    assert _target("bojagi.__version__") == "__init__"
    assert _target("bojagi.Workspace") == "__init__"
    assert _target("bojagi.plan") == "plan"
    assert _target("bojagi.plan._ir") == "plan"


def test_no_submodule_imports_and_no_upward_imports() -> None:
    bad = []
    for py in SRC.rglob("*.py"):
        me = _pkg(py)
        for mod in _imports(py):
            parts = mod.split(".")
            target = _target(mod)
            if target == me:
                continue
            if len(parts) > 2 and not (
                target == "serve" and parts[2] in ("mcp", "http", "chat", "models")
            ):
                bad.append(f"{py.name}: {mod} reaches into another package's internals")
            if LAYERS.index(target) > LAYERS.index(me):
                bad.append(f"{py.name}: {me} -> {target} is upward")
    assert not bad, "\n".join(bad)


DOMAIN_WORDS = (
    "measurement",
    "compound",
    "tdc/herg",
    "value_nM",
    "hERG",
    "blocker",
    "CHEMBL",
    "smiles",
)


def test_agent_facing_text_is_domain_neutral() -> None:
    """What an agent reads before and while it works (tool instructions, tool docstrings, chat rules, attention
    messages, the SKILL.md renderer) comes from the generic layers and must not name one domain's tables or
    values; the pack supplies those through `DomainPack.agent_guidance`."""
    from bojagi.serve import Catalog

    sources = {
        p: (SRC / p).read_text()
        for p in ("serve/mcp.py", "serve/chat.py", "adp/_attention.py", "adp/_skill.py")
    }
    for name, fn in vars(Catalog).items():
        if getattr(fn, "__bojagi_tool__", False):
            sources[f"Catalog.{name}.__doc__"] = fn.__doc__ or ""
    sources["Catalog.instructions"] = (
        ast.get_source_segment(
            (SRC / "serve/_catalog.py").read_text(),
            next(
                n
                for n in ast.walk(ast.parse((SRC / "serve/_catalog.py").read_text()))
                if isinstance(n, ast.FunctionDef) and n.name in ("instructions", "_ref_hint")
            ),
        )
        or ""
    )
    leaks = {
        where: [w for w in DOMAIN_WORDS if w.lower() in text.lower()]
        for where, text in sources.items()
    }
    assert not {k: v for k, v in leaks.items() if v}, leaks
