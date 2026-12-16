"""Read a topic graph and count the actual Markdown context, without calling a model."""
import argparse
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "rules"


def order(graph, targets):
    done, stack, result = set(), [], []

    def visit(name):
        if name in stack:
            raise ValueError("cycle: " + " -> ".join(stack + [name]))
        if name in done:
            return
        if name not in graph:
            raise ValueError("missing rule: " + name)
        stack.append(name)
        for previous in graph[name]:
            visit(previous)
        stack.pop()
        done.add(name)
        result.append(name)

    for target in targets:
        visit(target)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("topics", nargs="+")
    parser.add_argument("--tokens", action="store_true")
    options = parser.parse_args()
    common = [ROOT / "AGENTS.md", RULES / "index.md", RULES / "dependencies.yaml"]
    graph = yaml.safe_load(common[-1].read_text(encoding="utf-8"))
    for key, dependencies in graph.items():
        if not isinstance(key, str) or not key.isidentifier() or not isinstance(dependencies, list):
            parser.error("expected rule names and prerequisite lists")
    if options.tokens:
        import tiktoken
        encoding = tiktoken.get_encoding("o200k_base")
    for label, targets in [("selected", options.topics), ("all", graph)]:
        names = order(graph, targets)
        paths = common + [RULES / (name + ".md") for name in names]
        content = "\n".join(path.read_text(encoding="utf-8") for path in paths)
        size = f"{len(encoding.encode_ordinary(content))} tokens" if options.tokens else f"{len(content)} chars"
        print(f"{label}: {', '.join(names)} | {size}")


if __name__ == "__main__":
    main()
