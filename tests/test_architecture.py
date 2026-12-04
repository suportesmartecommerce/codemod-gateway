"""Import rules that keep the layers honest.

- guardrails/ must not know about models, prompts or the service.
- nothing in this repo may import the private internal package.
"""

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "codemod_gateway"


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_guardrails_are_independent_of_model_layer():
    banned = ("codemod_gateway.providers", "codemod_gateway.core", "codemod_gateway.api",
              "httpx")
    for f in (PKG / "guardrails").glob("*.py"):
        bad = [m for m in imports_of(f) if m.startswith(banned)]
        assert not bad, f"{f.name} imports {bad}"


def test_no_internal_package_imports():
    for f in PKG.rglob("*.py"):
        assert not any(m.startswith("codemod_gateway_internal") for m in imports_of(f)), f


def test_api_does_not_touch_prompt_provider_directly():
    for f in (PKG / "api").glob("*.py"):
        assert "codemod_gateway.providers.reference" not in imports_of(f)
