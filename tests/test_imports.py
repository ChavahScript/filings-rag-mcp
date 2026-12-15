"""T10.11: the modules that run on the GPU host import only the standard library and each
other (SPEC 10.1, 23), checked on their syntax trees."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

STDLIB_ONLY = (
    "filings/__init__.py",
    "filings/hostrun.py",
    "filings/backoff.py",
    "filings/config.py",
)
# The same four modules, by name: they may import each other.
OWN = frozenset({"filings", "filings.hostrun", "filings.backoff", "filings.config"})


def imported_modules(path: Path, package_dir: Path) -> list[str]:
    """Every module that a file imports, anywhere in it, with relative imports resolved."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                module = node.module or ""
            elif node.level == 1:  # these files sit directly in the package
                module = "filings" + (f".{node.module}" if node.module else "")
            else:
                module = "." * node.level + (node.module or "")  # outside the package
            found.append(module)
            if module == "filings":
                for alias in node.names:
                    name = alias.name
                    if (package_dir / f"{name}.py").exists() or (package_dir / name).is_dir():
                        found.append(f"filings.{name}")
    return found


@pytest.mark.parametrize("relative", STDLIB_ONLY)
def test_t10_11_stdlib_only_imports(repo_root, relative):
    """T10.11: only modules in sys.stdlib_module_names, apart from each other."""
    path = repo_root / relative
    bad = []
    for module in imported_modules(path, repo_root / "filings"):
        top = module.split(".")[0]
        if top == "filings":
            if module not in OWN:
                bad.append(module)
        elif top not in sys.stdlib_module_names:
            bad.append(module)
    assert bad == []
