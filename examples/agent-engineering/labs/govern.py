"""06–09. Fixtures are synthetic. All outputs are in memory."""
import difflib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/requirement-memory/scripts"))
from lookup import lookup, build_index

LOG = ROOT / "memory/requirements/decisions.jsonl"


def classify(required, allowed, blocks):
    if required and allowed:
        return "fix"
    return "blocked" if blocks else "todo"


def scope():
    before = ["toast(requested)", "preview(20)"]
    after = ["toast(accepted)", before[1]]
    print("\n".join(difflib.unified_diff(before, after, "old", "new", lineterm="")))
    print("toast", classify(True, True, True))
    print("preview", classify(False, False, False), "B7 | 20+5 | expected=25 seen=20")
    print("preview in upgrade", classify(True, False, True))


def memory():
    history, pending = lookup(LOG, "main", "slot")
    for label, row in [("current", history[0]), ("previous", history[1]), ("pending", pending[0])]:
        print(label, row["id"], row["value"], row["source"])
    # A second writer worked from D1 after D2 was already adopted.
    stale = dict(history[0], id="D4", value=40)
    try:
        build_index([*reversed(history), stale])
    except ValueError as error:
        print(error)
    else:
        raise AssertionError("conflict missed")


def review(events, terminal=True, enabled=True, origin="task"):
    if not terminal or not enabled or origin == "review":
        return []
    groups = {}
    for e in events:
        if not e.get("evidence") or not e.get("gap"):
            continue
        key = (e["type"], e["gap"])
        groups.setdefault(key, set()).add(e["evidence"])
    return [(kind, gap, sorted(refs)) for (kind, gap), refs in groups.items()]


def feedback():
    events = [
        dict(type="rule", gap="scope", evidence="diff-7"),
        dict(type="rule", gap="scope", evidence="diff-7"),
        dict(type="skill", gap="partial", evidence="case-18"),
        dict(type="bug", evidence="B7"),
    ]
    for kind, gap, refs in review(events):
        print("candidate", kind, gap, *refs)
    print("recursive", len(review(events, origin="review")), "saved=0")


def audit():
    # Explicit intent labels, not language-model predictions.
    old = {"trace": {"read"}, "fix": {"repair"}}
    bad = {**old, "inspect": {"read", "repair", "audit"}}
    good = {**old, "inspect": {"audit"}}
    expected = {"read": ["trace"], "repair": ["fix"], "audit": ["inspect"], "copy": []}
    for version, registry in [("v1", old), ("v2", bad), ("v3", good)]:
        errors = []
        for intent, wanted in expected.items():
            actual = [k for k, intents in registry.items() if intent in intents]
            if actual != wanted:
                errors.append(intent)
        print(version, "mismatch", ",".join(errors) or "none")
