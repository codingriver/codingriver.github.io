"""Index a JSON Lines decision history. No writes to the source."""
import json
from pathlib import Path


def build_index(events):
    ids, current, pending = {}, {}, []
    for event in events:
        if not isinstance(event, dict) or any(not isinstance(event.get(k), str) or not event[k].strip()
                for k in ("workspace", "feature", "id", "source", "state")) or "value" not in event:
            raise ValueError("expected workspace, feature, id, source, state and value")
        key = event["workspace"], event["feature"]
        uid = event["id"]
        if uid in ids or not event.get("source"):
            raise ValueError(f"duplicate id or missing source: {uid}")
        if event["state"] == "proposed":
            if "adopts" in event or "replaces" in event:
                raise ValueError("a proposal cannot replace a decision")
            pending.append(uid)
        elif event["state"] == "confirmed":
            if event.get("replaces") != current.get(key):
                raise ValueError(f"stale or conflicting decision: {uid}")
            if not event.get("check"):
                raise ValueError(f"missing acceptance check: {uid}")
            if "adopts" in event:
                proposal = event["adopts"]
                if proposal not in pending or any(ids[proposal][k] != event[k]
                                                  for k in ("workspace", "feature", "value")):
                    raise ValueError(f"not a matching open proposal: {proposal}")
                pending.remove(proposal)
            current[key] = uid
        else:
            raise ValueError(f"unknown decision state: {uid}")
        ids[uid] = event
    return ids, current, pending


def lookup(path, workspace, feature):
    events = [json.loads(s) for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    records, current, pending = build_index(events)
    key = workspace, feature
    history = []
    uid = current.get(key)
    while uid:
        history.append(records[uid])
        uid = records[uid].get("replaces")
    proposed = [records[i] for i in pending
                if (records[i]["workspace"], records[i]["feature"]) == key]
    return history, proposed


if __name__ == "__main__":
    import sys
    history, pending = lookup(*sys.argv[1:])
    print(json.dumps(dict(current_first=history, pending=pending), ensure_ascii=False, indent=2))
    sys.exit(0 if history else 1)
