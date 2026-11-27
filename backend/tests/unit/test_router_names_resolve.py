# ============================================================
# OPSYN — tests/unit/test_router_names_resolve.py
# U45 (system audit, 2026-11-26): `PATCH /network/splices/{id}` used `fibre_paths` without importing it, so every
# splice edit answered 500 (NameError). The neighbouring routes import their module inside the function. This guard
# checks every route module: a module-name used as `name.attr` inside a function must be imported in that function
# or at module level, or be a parameter. It's a static check, so it catches the slip before any request is made.
# ============================================================

import ast
from pathlib import Path

ROUTERS = sorted((Path(__file__).resolve().parents[2] / "app" / "modules").rglob("router.py"))
# Module names routes commonly import lazily; the check covers any of these used without an import
LAZY = {"fibre_paths", "capacity", "containment", "change_sets", "timeline", "submissions", "abbreviation",
        "auto_design", "outbox", "classification", "connection_work", "live_metrics", "retirement"}


def _imported(node) -> set[str]:
    names = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Import):
            names |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            names |= {a.asname or a.name for a in n.names}
    return names


def test_every_lazily_imported_module_is_imported_where_it_is_used():
    assert ROUTERS
    problems = []
    for path in ROUTERS:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_level = set()
        for n in tree.body:
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                module_level |= _imported(n)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            local = _imported(fn) | {a.arg for a in fn.args.args + fn.args.kwonlyargs}
            for n in ast.walk(fn):
                if (isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in LAZY
                        and n.value.id not in local and n.value.id not in module_level):
                    problems.append(f"{path.relative_to(path.parents[3])}:{n.lineno} {fn.name} uses {n.value.id} unimported")
    assert not problems, "\n".join(sorted(set(problems)))
