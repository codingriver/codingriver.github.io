"""Round 3 controller. All live operations use the UPilot Streamable HTTP SDK."""
import argparse
import asyncio
import csv
import json
import math
import statistics
from pathlib import Path

MODES = ["Images", "Tutorial", "Cached", "Whole", "Adaptive"]
WORK = ["Still", "One", "Partial", "All"]
MARKERS = [
    "Arrows.Move",
    "PostLateUpdate.PlayerUpdateCanvases",
    "UGUI.Rendering.UpdateBatches",
    "Canvas.BuildBatch",
    "UGUI.Rendering.RenderOverlays",
    "Main Thread",
    "GC Allocated In Frame",
    "MI.TrackTargets",
    "MI.UpdateGeometry",
    "MI.ValidateTargets",
    "MI.BuildStructure",
    "MI.UpdatePositions",
    "MI.UpdateColors",
    "MI.UpdateUV",
    "MI.MergeDirtyRanges",
    "MI.UploadPositions",
    "MI.UploadColors",
    "MI.UpdateBounds",
    "MI.SetMesh"
]
DEFAULT_PROJECT = "F:/workspace/upilot/Tests~/UPilotTest2022"


def schedule(extra=False):
    cases = [(m, w, 200, 20, False) for w in WORK for m in MODES]
    if extra:
        cases = [("Auto", w, 200, 20, False) for w in ("Still", "One", "All")]
        cases += [(m, "Custom", 200, k, scatter) for scatter in (False, True)
                  for k in (2, 10, 20, 50, 100, 150, 200) for m in ("Whole", "Adaptive")]
        cases += [(m, "Turn", 200, 200, False) for m in ("Cached", "Adaptive")]
        cases += [(m, "Paint", 200, k, False) for k in (1, 20, 200) for m in ("Cached", "Adaptive")]
        cases += [(m, "All", n, 20, False) for n in (500, 1000)
                  for m in ("Images", "Tutorial", "Cached", "Adaptive")]
        cases += [(m, "Recycle", 200, 1, False) for m in ("Tutorial", "Cached", "Adaptive")]
    for r in range(5):
        offset = (r * 7) % len(cases)
        order = cases[offset:] + cases[:offset]
        for mode, work, n, k, scatter in (order[::-1] if r % 2 else order):
            yield dict(round=r + 1, drawing=mode, work=work, count=n, changes=k, scattered=scatter)


def boundary_schedule():
    # With the Unity 2022.3 System.Random implementation the first shuffled index is 97.
    for r in range(5):
        for scattered in (False, True) if r % 2 == 0 else (True, False):
            yield dict(round=r+1, drawing="Adaptive", work="Custom", count=200,
                       changes=1, scattered=scattered)


def key(c):
    return "{drawing}_{work}_{count}_{changes}_{scattered}".format(**c)


def verify(d, cid):
    if (d["captureId"] != cid or d["status"] != "Completed" or d["droppedSamples"] or
            d.get("telemetryErrorCount", 0) or d["durationSec"] != 10 or
            d["sampleCount"] != len(d["samples"]) or d["sampleCount"] < 100):
        raise ValueError("Invalid capture " + cid)
    frames = [r["frame"] for r in d["samples"]]
    if frames != list(range(frames[0], frames[0] + len(frames))):
        raise ValueError("Non-contiguous frame numbers " + cid)
    if not set(MARKERS[:3]).issubset(d["selectedMarkers"]):
        raise ValueError("Core markers missing " + cid)


def summarize(dest, boundary=False):
    groups = {}
    rounds = {}
    identities = set()
    for receipt in dest.glob("R*.json"):
        record = json.loads(receipt.read_text(encoding="utf-8"))
        case = record["case"]
        name = key(case)
        d = json.loads((dest / "raw" / receipt.name).read_text(encoding="utf-8-sig"))
        verify(d, record["captureId"])
        identity = name, case["round"]
        if identity in rounds or d["captureId"] in identities:
            raise ValueError("Duplicate window")
        identities.add(d["captureId"])
        series = {}
        for sample in d["samples"]:
            row = {m["name"]: m["value"] for m in sample["markers"] if not m["unavailable"]}
            row["Move+Canvas"] = row[MARKERS[0]] + row[MARKERS[1]]
            for marker, val in row.items():
                series.setdefault(marker, []).append(val)
                groups.setdefault((name, marker), []).append(val)
        rounds[identity] = {m: statistics.fmean(v) for m, v in series.items()}
    if not rounds:
        raise ValueError("No verified captures")
    with (dest / "pooled.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["case", "marker", "frames", "mean", "P50", "P95", "P99"])
        for (name, marker), values in sorted(groups.items()):
            values.sort()
            writer.writerow([name, marker, len(values), statistics.fmean(values),
                             statistics.median(values), values[math.ceil(len(values)*.95)-1],
                             values[math.ceil(len(values)*.99)-1]])
    with (dest / "rounds.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["case", "round", "marker", "mean", "delta_vs_tutorial"])
        for (name, r), markers in sorted(rounds.items()):
            base = rounds.get(("Tutorial_" + name.split("_", 1)[1], r), {})
            for m, val in markers.items():
                writer.writerow([name, r, m, val, val - base[m] if m in base else ""])
    expected = {(key(c), c["round"]) for extra in (False, True) for c in schedule(extra)}
    if boundary:
        expected = {(key(c), c["round"]) for c in boundary_schedule()}
    missing = sorted(expected - set(rounds))
    print(len(rounds), "windows verified,", len(missing), "remaining")


async def run(args):
    from upilot_mcp.client_probe import ClientSession, DiscoveryProxyClient, streamable_http_client

    async with streamable_http_client(args.url) as (r, w, *_):
        async with ClientSession(r, w) as s:
            await s.initialize()
            client = DiscoveryProxyClient(s)

            async def call(tool, **kw):
                res = await client.call("unity_tool_call", {"toolName": tool, "args": kw})
                if not res.get("ok"):
                    raise RuntimeError((tool, str(res.get("error"))[:400]))
                return res["data"]

            async def ready():
                v = await call("unity_mcp_status", forceFresh=True, includeCapabilities=False)
                if not (v["connected"] and v["serverReady"] and
                        v["paths"]["unityProjectAbsolute"].replace(chr(92), "/") == args.project and
                        v["executionState"]["uStatus"] == "PlayModeIdle" and
                        not v["executionState"]["isPaused"]):
                    raise RuntimeError("Expected project in live PlayMode")
                return v["bootstrapReceipt"]["serverLifecycleId"]

            lifetime = await ready()
            target = dict(gameObjectId=args.object, componentType="MultiImageExample.Samples.ArrowBenchmark")

            async def read():
                data = await call("unity_component_get", **target)
                return {p["name"]: p["value"] for p in data["properties"] if p["name"] != "arrow"}

            dest = args.output
            if args.command == "visual":
                from visual import capture
                await capture(call, read, target, ready, lifetime, MODES, dest / "Visual")
                return
            (dest / "raw").mkdir(parents=True, exist_ok=True)
            plan = list(boundary_schedule() if args.boundary else schedule(args.extra))
            expected = {f"R{c['round']}_{key(c)}.json" for c in plan}
            if list(dest.glob("*.pending")):
                raise RuntimeError("Inspect original pending capture before resuming")
            if args.boundary and any(path.name not in expected for path in dest.glob("R*.json")):
                raise ValueError("Use a separate output folder for boundary checks")
            if not args.boundary and any(dest.glob("R*_Adaptive_Custom_200_1_*.json")):
                raise ValueError("Boundary checks must be in a separate output folder")
            for c in plan:
                title = f"R{c['round']}_{key(c)}"
                receipt = dest / (title + ".json")
                pending = dest / (title + ".pending")
                if receipt.exists():
                    continue
                if pending.exists():
                    raise RuntimeError("Inspect original capture before resuming: " + str(pending))
                if await ready() != lifetime:
                    raise RuntimeError("Service changed")
                initial = await read()
                rev = int(initial["revision"]) + 1
                props = {k: val for k, val in c.items() if k != "round"}
                res = await call("unity_component_modify", **target, properties=dict(props, pose=-1, revision=rev))
                if not res["runtimeOnly"] or res["persisted"] or not res["readbackVerified"]:
                    raise RuntimeError("Unverified runtime edit")
                await asyncio.sleep(3.05)
                a = await read()
                if (a["workload"] != key(c).replace("_", "/") or int(a["builtRevision"]) != rev or
                        int(a["updates"]) < 30 or a["foreground"] != "false" or a["fallback"] != "false"):
                    raise RuntimeError(("Workload not ready", a))
                pending.write_text(title, encoding="utf-8")
                start = await call("unity_profiler_capture_start", durationSec=10, sampleEveryFrames=1,
                                   maxSamples=16384, title=title, markerNames=MARKERS, maxMarkers=32,
                                   includeDefaultAiMarkers=False, captureMode="lowOverhead")
                cid = start["captureId"]
                pending.write_text(cid, encoding="utf-8")
                print(title, cid, flush=True)
                await asyncio.sleep(10.1)
                for _ in range(30):
                    status = await call("unity_profiler_capture_status", captureId=cid)
                    if status["status"] == "Completed" and not status["reportWorkerPending"]:
                        break
                    await asyncio.sleep(.5)
                else:
                    raise RuntimeError("Observe original session " + cid)
                b = await read()
                if (b["builtRevision"] != a["builtRevision"] or b["workload"] != a["workload"] or
                        b["foreground"] != "false" or b["fallback"] != "false" or
                        int(b["updates"]) - int(a["updates"]) < status["sampleCount"] - 3):
                    raise RuntimeError(("Window interrupted", b))
                data = Path(status["jsonPath"]).read_bytes()
                report = json.loads(data.decode("utf-8-sig"))
                verify(report, cid)
                (dest / "raw" / receipt.name).write_bytes(data)
                record = dict(case=c, captureId=cid, before=a, after=b)
                receipt.write_text(json.dumps(record, indent=2), encoding="utf-8")
                pending.unlink()
            summarize(dest, args.boundary)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["plan", "record", "summary", "visual"])
    p.add_argument("--url", default="http://127.0.0.1:8014/mcp")
    p.add_argument("--object", help="UPilot instance ID of runtime benchmark root")
    p.add_argument("--project", default=DEFAULT_PROJECT)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--extra", action="store_true")
    group.add_argument("--boundary", action="store_true", help="Use a separate output folder for boundary checks")
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    if args.command == "plan":
        for c in boundary_schedule() if args.boundary else schedule(args.extra):
            print(c["round"], key(c))
    elif not args.output:
        p.error("--output required")
    elif args.command == "summary":
        summarize(args.output, args.boundary)
    elif not args.object:
        p.error("--object required")
    else:
        asyncio.run(run(args))
