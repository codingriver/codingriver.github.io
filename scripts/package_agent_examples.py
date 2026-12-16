"""Build reproducible blog downloads from the public teaching sources."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "examples/agent-engineering"
DEST = ROOT / "docs/ai-programming/files"


def volume(path):
    name = path.as_posix()
    if name.startswith(("labs/evaluate", "tests/test_evaluate", "skills/agent-evaluation/",
                        "evals/extra-", "evals/baseline", "evals/focused", "evals/expanded")):
        return 5
    if name.startswith(("labs/shop", "tests/test_shop", "skills/delivery-review/")):
        return 4
    if name.startswith(("labs/context", "labs/observe", "tests/test_context", "skills/task-handoff/")):
        return 3
    return 2


def write_package(name, files):
    with ZipFile(DEST / f"{name}.zip", "w") as archive:
        for key, body in sorted(files.items()):
            archive.writestr(ZipInfo(key), body, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True)
    # Only the public curriculum and explicitly listed resources belong in downloads.
    data = {}
    roots = {"skills", "rules", "labs", "tools", "tests", "evals", "memory", "knowledge", "tasks", "evidence"}
    top = {"lab.py", "Program.cs", "Inventory.csproj", "AGENTS.md", "README.md"}
    for path in SRC.rglob("*"):
        rel = path.relative_to(SRC)
        if not path.is_file() or "__pycache__" in rel.parts or any(p.startswith(".") for p in rel.parts):
            continue
        if rel.as_posix() in top or rel.as_posix() == "memory/what-if.json" or (rel.parts[0] in roots and path.suffix in {".py", ".md", ".csv", ".yaml", ".jsonl"}):
            data[rel] = path.read_text(encoding="utf-8").encode("utf-8")
    for v, chapter in enumerate([9, 13, 17, 20], start=2):
        files = {k.as_posix(): body for k, body in data.items() if volume(k) <= v}
        files["VOLUME.txt"] = f"Volume {v} | lab.py 06 ... {chapter:02}\n".encode()
        write_package(f"agent-engineering-v{v}", files)
    skills = {p.relative_to("skills").as_posix(): b for p, b in data.items() if p.parts[0] == "skills"}
    write_package("agent-skills", skills)
    for folder in sorted({k.split("/")[0] for k in skills}):
        write_package(folder, {k: b for k, b in skills.items() if k.startswith(folder + "/")})
