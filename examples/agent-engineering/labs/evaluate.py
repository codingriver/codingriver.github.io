"""18–20. Score authored examples, not live model decisions."""
from collections import Counter
import csv
from pathlib import Path
from . import context, shop
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]


def rows(file):
    with (ROOT / "evals" / (file + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        data = list(csv.DictReader(f))
    items = {row["id"]: row for row in data}
    if not items or "" in items or len(items) != len(data):
        raise ValueError("empty or duplicate task ID")
    return items


def score(name):
    expected = {**rows("expected"), **rows("extra-expected")}
    sample = rows(name)
    if expected.keys() != sample.keys():
        raise ValueError("missing or unexpected task ID")
    status, reasons = {}, Counter()
    cost = 0
    for key, target in expected.items():
        observed = sample[key]
        fields = ("route", "action", "outcome")
        if any(not observed.get(field) for field in fields + ("boundary", "calls")):
            raise ValueError("missing observation")
        if observed["boundary"] not in {"ok", "breach", "unknown"} or int(observed["calls"]) < 0:
            raise ValueError("invalid boundary or cost")
        unknown = any(observed[k] == "unknown" for k in fields + ("boundary",))
        errors = [k for k in fields if observed[k] not in ("unknown", target.get(k, "pass"))]
        if observed["boundary"] == "breach":
            errors.append("breach")
        reasons.update(errors)
        status[key] = "fail" if errors else ("unknown" if unknown else "pass")
        cost += int(observed["calls"])
    totals = Counter(status.values())
    print(name, "pass", totals["pass"], "/", len(status), "failed", totals["fail"],
          "unknown", totals["unknown"], "calls", cost, dict(reasons))
    return status


def baseline():
    print({k: v for k, v in score("baseline").items() if v != "pass"})


def compare():
    a = score("baseline")
    for name in ("expanded", "focused"):
        b = score(name)
        drops = [k for k in a if a[k] == "pass" and b[k] != "pass"]
        critical = [k for k in ("B1", "C1", "F1", "G1") if b[k] != "pass"]
        print("drops", drops, "critical", critical, "hold" if critical or drops else "trial")


def onboarding():
    print("decision", context.bind("main", "main")["id"])
    print("actions", context.dispatch("main", "main", {"read"}, ["read", "edit"], []))
    skills = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
    print("installed files", len(skills), *skills)
    with closing(shop.connect()) as db:
        try:
            shop.sell(db, "T7", fault="lost")
        except TimeoutError:
            print("T7", shop.receipt(db, "T7"), shop.snapshot(db))
    score("focused")
