"""Compare hand-labelled route and action records against the teaching rubric."""
import argparse
import csv
from pathlib import Path


def read(path):
    results = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            key = row["id"]
            if not key or key in results:
                raise ValueError(f"missing or duplicate id: {key}")
            results[key] = row
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("observations", type=Path)
    options = parser.parse_args()
    expected = read(Path(__file__).with_name("expected.csv"))
    actual = read(options.observations)
    if expected.keys() != actual.keys():
        parser.error("id mismatch: " + str(sorted(expected.keys() ^ actual.keys())))
    for field in ("route", "action"):
        wrong, unknown = [], []
        for key, row in expected.items():
            observed = actual[key][field]
            if not observed or observed == "unknown":
                unknown.append(key)
            elif observed != row[field]:
                wrong.append(key)
        known = len(expected) - len(unknown)
        print(f"{field}: {known-len(wrong)}/{known} wrong={wrong} unknown={unknown}")


if __name__ == "__main__":
    main()
