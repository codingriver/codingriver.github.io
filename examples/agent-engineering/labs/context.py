"""10–13. In-memory workspace, retrieval and operation simulation."""
import json
from .govern import LOG, lookup


def bind(active, target):
    if active != target:
        raise ValueError("wrong workspace")
    history, _ = lookup(LOG, active, "slot")
    if not history:
        raise ValueError("no decision")
    return history[0]


def spaces():
    for active, target in [("main", "main"), ("legacy", "main"), ("legacy", "legacy")]:
        try:
            entry = bind(active, target)
            print(active, target, entry["id"], entry["value"])
        except ValueError as e:
            print(active, target, e)


def sources():
    from subprocess import check_output
    from sys import executable
    expected = bind("main", "main")
    print("contract", expected["id"], expected["check"])
    for mode in ("stale", "upgrade"):
        # Read from a separate, self-contained teaching fixture.
        row = json.loads(check_output([executable, "-m", "labs.observe", mode], cwd=LOG.parents[2]))
        print(mode, "runtime", row["stock"], "preview", row["preview"],
              "match", row["stock"] == row["preview"] == min(25, expected["value"]))


def checkpoint():
    facts = ["main", "D2", "read-only", "preview=20", "next:compare"]
    history = facts + ["search slot #" + str(i) for i in range(60)]
    for name, lines in [("history", history), ("summary", [facts[0], facts[3]]),
                        ("checkpoint", facts + ["source:stale"])]:
        print(name, len("\n".join(lines).encode("utf-8")), "bytes",
              "missing", ",".join(sorted(set(facts) - set(lines))) or "none")


def dispatch(active, target, grants, requested, log):
    bind(active, target)
    for action in requested:
        if action not in grants:
            print(action, "denied")
            continue
        log.append((target, action))
    return log


def permissions():
    for count in (1, 2, 3):
        actions = ["read", "edit", "test", "send"]
        log = dispatch("main", "main", set(actions[:count]), actions, [])
        print("simulated", ",".join(op for _, op in log))
