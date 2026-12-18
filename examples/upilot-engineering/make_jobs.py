"""Generate CI envelopes from the same teaching suite used by Flow Runner."""
import argparse
import json
from copy import deepcopy
from pathlib import Path

SUITE = Path(__file__).parent / "Assets/UPilotLessons/Flow/shop-regression.flow.json"


def job(source, *, fault):
    plan = deepcopy(source)
    plan["suite"]["items"] = [
        item for item in plan["suite"]["items"]
        if (item["selectionId"] == "shop/missing-credit") == fault
    ]
    return {
        "displayName": "Shop missing credit" if fault else "Shop regression",
        "pollIntervalSec": 1,
        "consoleCapture": {"enabled": False},
        "cleanup": {"requireEditMode": False, "timeoutSec": 30},
        "flowPlan": plan,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = json.loads(SUITE.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True, exist_ok=True)
    for name, fault in (("shop-regression", False), ("shop-fault", True)):
        path = args.output / (name + ".job.json")
        path.write_text(json.dumps(job(source, fault=fault), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
