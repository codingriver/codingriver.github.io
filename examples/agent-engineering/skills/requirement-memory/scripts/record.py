"""Validate and export a new revision without overwriting the input."""
import json
from pathlib import Path
from lookup import build_index


def export(source, event, target):
    history = [json.loads(line) for line in Path(source).read_text(encoding="utf-8").splitlines()
               if line.strip()]
    ids, current, pending = build_index(history + [event])
    data = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in history + [event])
    out = Path(target)
    with out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(data)
    if out.read_text(encoding="utf-8") != data:
        raise OSError("export could not be verified")
    return current.get((event["workspace"], event["feature"]))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("event", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    try:
        key = export(args.source, json.loads(args.event.read_text(encoding="utf-8")), args.target)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))
    print("exported", args.target, "current", key)
