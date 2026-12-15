"""Generate the module inventory without loading settings or contacting providers."""
import ast
from collections import Counter, defaultdict
from graphlib import TopologicalSorter, CycleError
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend/app"
REPORT = ROOT / "docs/architecture-modernization/DEPENDENCY_MAP.md"


def inventory():
    edges = defaultdict(set)
    counts = defaultdict(Counter)
    for path in sorted(APP.rglob("*.py")):
        module = path.relative_to(APP).parts[0].removesuffix(".py")
        stats = counts[module]
        stats["files"] += 1
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
                if node.module == "app":
                    names = ["app." + alias.name for alias in node.names]
            elif isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            else:
                names = []
            for name in names:
                if name.startswith("app.") and name.split(".")[1] != module:
                    edges[module].add(name.split(".")[1])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                stats[node.func.attr] += 1
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        if dec.func.attr in {"post", "get", "put", "delete", "patch"}:
                            stats["routes"] += 1
    lines = ["# Backend dependency map", "",
             "Static absolute imports include function-local and type-only imports. "
             "Relative imports and dynamic loading are excluded. Route decorators and calls "
             "named commit are review indicators. Cycles below describe module groups, "
             "which can include valid lazy imports.", "",
             "| Module | Files | Routes | Commit calls | Imports |",
             "|---|---:|---:|---:|---|"]
    for name, stat in sorted(counts.items()):
        lines.append("| {} | {} | {} | {} | {} |".format(
            name, stat["files"], stat["routes"], stat["commit"], ", ".join(sorted(edges[name]))))
    lines.extend(["", "## Representative cycles", ""])
    while True:
        try:
            TopologicalSorter(edges).prepare()
            break
        except CycleError as exc:
            cycle = exc.args[1]
            lines.append("- " + " -> ".join(cycle))
            edges[cycle[1]].remove(cycle[0])
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")


if __name__ == "__main__":
    inventory()
