"""Validate the complete receipt set and compute within-round deltas offline."""
import argparse
import csv
import hashlib
import json
import statistics
from pathlib import Path

from round3 import MARKERS, boundary_schedule, key, schedule, verify


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def require(condition, context):
    if not condition:
        raise ValueError(context)


def csv_out(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def audit(root, boundary=False):
    ids = set()
    environment = set()
    checks = []
    core_count = core_frames = extra_frames = 0
    require(not list(root.glob("*.pending")), "Resolve outstanding captures first")
    plans = [list(boundary_schedule())] if boundary else [list(schedule()), list(schedule(True))]
    expected = {f"R{c['round']}_{key(c)}.json" for plan in plans for c in plan}
    for folder in (root, root / "raw"):
        found = {file.name for file in folder.glob("R*.json")}
        require(expected == found, ("Unexpected capture set", folder, expected ^ found))
    for extra, plan in enumerate(plans):
        for case in plan:
            title = "R" + str(case["round"]) + "_" + key(case)
            receipt = read(root / (title + ".json"))
            d = read(root / "raw" / (title + ".json"))
            cid = receipt["captureId"]
            verify(d, cid)
            require(case == receipt["case"] and cid not in ids and d["title"] == title, title)
            ids.add(cid)
            a, b = receipt["before"], receipt["after"]
            require(a["builtRevision"] == b["builtRevision"], title)
            for state in (a, b):
                environment.add(state["environment"])
                require(state["workload"] == key(case).replace("_", "/"), title)
                require(state["foreground"] == state["fallback"] == "false", title)
                require(state["pose"] == "-1" and state["builtRevision"] == state["revision"], title)
                if case["drawing"] in ("Cached", "Auto", "Adaptive", "Whole"):
                    require(int(state["activeItems"]) == case["count"], title)

            def delta(k):
                return int(b[k]) - int(a[k])

            frames = d["samples"]
            require(set(MARKERS).issubset(d["selectedMarkers"]), title)
            require(int(a["observedFrame"]) <= frames[0]["frame"] <= frames[-1]["frame"]
                    <= int(b["observedFrame"]), title)
            require(delta("updates") == delta("observedFrame") >= len(frames), title)
            require(d["captureMode"] == "lowOverhead" and d["sampleEveryFrames"] == 1, title)
            if case["work"] == "Still":
                require(delta("rebuilds") == delta("submissions") == 0, title)
            if case["drawing"] in ("Adaptive", "Whole") and case["work"] == "One":
                expected = 4 if case["drawing"] == "Adaptive" else 800
                require(all(int(s["calculated"]) == 4 and int(s["written"]) == expected for s in (a, b)), title)
            if boundary:
                require(all(int(s["calculated"]) == int(s["written"]) == 4 and int(s["ranges"]) == 1
                            for s in (a, b)), title)
            if extra:
                extra_frames += len(frames)
            else:
                core_count += 1
                core_frames += len(frames)
            checks.append(dict(title=title, captureId=cid, frames=len(frames), seconds=d["elapsedSec"],
                               dropped=d["droppedSamples"], first=frames[0]["frame"], last=frames[-1]["frame"],
                               updates=delta("updates"), full=delta("rebuilds"), partial=delta("submissions"),
                               calculatedAtEnd=b["calculated"], positionsAtEnd=b["written"],
                               rangesAtEnd=b["ranges"], colorsAtEnd=b["colorWritten"]))
    require(len(environment) == 1, environment)
    csv_out(root / "checks.csv", checks)
    print("Core", core_count, core_frames, "extra", len(checks)-core_count, extra_frames, environment)

    with (root / "rounds.csv").open(encoding="utf-8-sig") as f:
        times = {(r["case"], r["marker"], int(r["round"])): float(r["mean"]) for r in csv.DictReader(f)}
    if boundary:
        pairs = []
        for marker in [MARKERS[1], "MI.UpdateGeometry", "MI.UpdateBounds", "MI.UploadPositions"]:
            for i in range(1, 6):
                edge = times["Adaptive_Custom_200_1_False", marker, i]
                inner = times["Adaptive_Custom_200_1_True", marker, i]
                pairs.append(dict(marker=marker, round=i, edge=edge, inner=inner, delta=edge-inner))
        csv_out(root / "paired.csv", pairs)
        return
    pairs = []
    for case_name in sorted({key(c) for x in (False, True) for c in schedule(x)}):
        mode, suffix = case_name.split("_", 1)
        for ref in ("Tutorial", "Images", "Whole", "Cached"):
            if mode == ref:
                continue
            for marker in [MARKERS[1], MARKERS[0], "Move+Canvas", "MI.UploadPositions"]:
                reference = ref + "_" + suffix
                if (reference, marker, 1) not in times or (case_name, marker, 1) not in times:
                    continue
                ds = [times[case_name, marker, i] - times[reference, marker, i] for i in range(1, 6)]
                pairs.append(dict(case=case_name, reference=reference, marker=marker,
                                  **{f"r{i+1}": dx for i, dx in enumerate(ds)},
                                  mean=statistics.fmean(ds), median=statistics.median(ds),
                                  min=min(ds), max=max(ds)))
    csv_out(root / "paired.csv", pairs)


def visual(root):
    from PIL import Image

    folder = root / "Visual"
    for m in ("Images", "Tutorial", "Cached", "Whole", "Adaptive"):
        event = read(folder / m / "frame.json")
        d = event["details"]
        require(d["detailsAvailable"] and event["stop"]["cleanup"] == "verified", m)
        require(event["config"]["drawing"] == m and event["config"]["pose"] == "30", m)
        require(event["afterStop"]["uStatus"] == "PlayModeIdle" and not event["afterStop"]["isPaused"], m)
        require((d["vertexCount"], d["indexCount"], d["drawCallCount"]) == (800, 1200, 1), m)
        for pose in (0, 30, 60, 90):
            file = folder / m / ("pose-" + str(pose))
            receipt = read(file.with_suffix(".json"))
            ar = receipt["status"]["artifacts"][0]
            require(ar["acceptedAsEvidence"] and (ar["width"], ar["height"]) == (1080, 1920), file)
            require(receipt["state"]["drawing"] == m and int(receipt["state"]["pose"]) == pose, file)
            require(hashlib.sha256(file.with_suffix(".png").read_bytes()).hexdigest() == ar["sha256"], file)
            with Image.open(file.with_suffix(".png")) as img, Image.open(folder / "Images" / file.with_suffix(".png").name) as ref:
                require(img.size == ref.size == (1080, 1920), file)
                require(img.convert("RGBA").tobytes() == ref.convert("RGBA").tobytes(), file)
    with (folder / "pixels.csv").open(encoding="utf-8-sig") as f:
        pixels = list(csv.DictReader(f))
    require(len(pixels) == 20 and all(int(r["changedPixels"]) == 0 for r in pixels), "Pixel mismatch")
    print("20 verified screenshots and 5 UI events")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--boundary", action="store_true")
    args = parser.parse_args()
    if not args.boundary:
        visual(args.output)
    audit(args.output, args.boundary)
