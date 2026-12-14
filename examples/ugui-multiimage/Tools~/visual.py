"""Helpers used by round3.py visual. Requires a live, idle UPilot PlayMode."""
import asyncio
import csv
import hashlib
import json
from pathlib import Path
import uuid


async def frame(call, lifetime, folder, config):
    request_id = str(uuid.uuid4())
    receipt = {"requestId": request_id, "config": config}
    file = folder / "frame.json"
    file.write_text(json.dumps(receipt), encoding="utf-8")

    async def command(action, **kw):
        return await call("unity_frame_debugger_" + action,
                          request=dict(requestId=request_id, **kw))

    async def ready():
        for _ in range(30):
            await asyncio.sleep(.35)
            s = await command("status")
            if s["status"] == "ready":
                return s
            if s.get("terminal"):
                break
        raise RuntimeError("Frame not ready: " + request_id)

    try:
        receipt["start"] = await command("start", expectedServerLifecycleId=lifetime)
        receipt["status"] = s = await ready()
        sid = s["snapshotId"]
        page = await command("events", limit=100)
        rows = list(page["events"])
        while page["nextOffset"] >= 0:
            page = await command("events", limit=100, offset=page["nextOffset"],
                                 expectedSnapshotId=sid, queryKey=page["queryKey"])
            rows.extend(page["events"])
        receipt["events"] = rows
        ui = [x for x in rows if x["eventType"] == "Mesh" and "renderoverlays" in x["eventPath"].lower()]
        if len(ui) != 1:
            raise RuntimeError(("Unexpected overlay count", len(ui)))
        index = ui[0]["eventIndex"]
        sel = dict(eventIndex=index, expectedSnapshotId=sid)
        await command("select", **sel)
        selected = await ready()
        if selected["selectedEventIndex"] != index or selected["snapshotId"] != sid:
            raise RuntimeError("Selection changed")
        receipt["details"] = details = await command("details", **sel)
        if not details["detailsAvailable"] or (details["vertexCount"], details["indexCount"],
                                               details["drawCallCount"]) != (800, 1200, 1):
            raise RuntimeError(details)
    finally:
        try:
            receipt["stop"] = stop = await command("stop")
            status = await call("unity_mcp_status", forceFresh=True, includeCapabilities=False)
            receipt["afterStop"] = after = status["executionState"]
            if stop["cleanup"] != "verified" or after["isPaused"] or after["uStatus"] != "PlayModeIdle":
                raise RuntimeError("Inspect original frame cleanup " + request_id)
        finally:
            file.write_text(json.dumps(receipt, indent=2), encoding="utf-8")


async def snapshot(call, folder, pose, state):
    name = folder / ("pose-" + str(pose))
    cap = await call("unity_snapshot_capture",
                     targets=[dict(kind="gameView", width=1080, height=1920,
                                   targetId="game", channels=["color"])], waitMs=5000)
    sid = cap["snapshotId"]
    name.with_suffix(".json").write_text(json.dumps(cap), encoding="utf-8")
    for _ in range(20):
        s = await call("unity_snapshot_status", snapshotId=sid, detailLevel="full")
        if s.get("artifacts") or s.get("terminal"):
            break
        await asyncio.sleep(.5)
    name.with_suffix(".json").write_text(json.dumps(dict(state=state, status=s), indent=2), encoding="utf-8")
    if s.get("status") != "completed" or not s.get("artifacts"):
        raise RuntimeError("Inspect original snapshot " + sid)
    ar = s["artifacts"][0]
    if not ar["acceptedAsEvidence"] or (ar["width"], ar["height"]) != (1080, 1920):
        raise RuntimeError("No native verified pixels " + sid)
    data = Path(ar["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != ar["sha256"].lower():
        raise ValueError("Snapshot SHA-256 mismatch")
    name.with_suffix(".png").write_bytes(data)


async def capture(call, read, target, ready, lifetime, modes, dest):
    from PIL import Image, ImageChops
    cap = await call("unity_rendering_capabilities")
    if not cap["enabled"] or not cap["frameDebugger"]["supported"] or cap["frameDebugger"]["enabled"]:
        raise RuntimeError("Expected available frame debugger with no active session")
    dest.mkdir(parents=True, exist_ok=False)
    with (dest / "pixels.csv").open("w", encoding="utf-8-sig", newline="") as out:
        table = csv.writer(out)
        table.writerow(["mode", "pose", "changedPixels", "maxChannelDelta"])
        for mode in modes:
            folder = dest / mode
            folder.mkdir()
            for phase in [0, 30, 60, 90]:
                if await ready() != lifetime:
                    raise RuntimeError("Server lifetime changed")
                rev = int((await read())["revision"]) + 1
                props = dict(drawing=mode, work="All", count=200, changes=20, scattered=False,
                             revision=rev, pose=phase)
                ack = await call("unity_component_modify", **target, properties=props)
                if not ack["runtimeOnly"] or ack["persisted"] or not ack["readbackVerified"]:
                    raise RuntimeError("Unexpected write receipt")
                await asyncio.sleep(1)
                state = await read()
                if (state["workload"] != mode + "/All/200/20/False" or int(state["updates"]) < 10 or
                        int(state["pose"]) != phase or int(state["builtRevision"]) != rev or
                        state["fallback"] != "false"):
                    raise RuntimeError(state)
                await snapshot(call, folder, phase, state)
                filename = "pose-" + str(phase) + ".png"
                with Image.open(folder / filename) as a, Image.open(dest / modes[0] / filename) as b:
                    diff = ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).split()
                    largest = ImageChops.lighter(ImageChops.lighter(diff[0], diff[1]),
                                                 ImageChops.lighter(diff[2], diff[3]))
                    changed = sum(largest.histogram()[1:])
                    table.writerow([mode, phase, changed, largest.getextrema()[1]])
                    out.flush()
                if phase == 30:
                    await frame(call, lifetime, folder, state)
                print(mode, phase, changed, flush=True)
