"""Validate or apply the tutorial edits to a dedicated UPilot checkout."""
import argparse
from pathlib import Path

HERE = Path(__file__).parent


def insert(text, anchor, addition):
    if text.count(anchor) != 1 or addition.strip() in text:
        raise ValueError(f"Expected one unmodified anchor: {anchor!r}")
    return text.replace(anchor, addition + anchor, 1)


def changes(root):
    resource = root / "Editor/Core/UPilotResourceService.cs"
    tools = root / "upilotserver~/src/upilot_mcp/mcp_tools/resource_tools.py"
    domain = root / "upilotserver~/src/upilot_mcp/domain/resource_service.py"
    resource_text = resource.read_text(encoding="utf-8-sig")
    resource_text = insert(resource_text, '            _bridge.Router.Register("resource.sceneSummary"',
                           '            _bridge.Router.Register("lesson.shopSummary", HandleLessonShopSummaryAsync);\n')
    resource_text = insert(resource_text, "        private async Task HandleSceneSummaryAsync(",
                           (HERE / "ShopSummary.cs.inc").read_text(encoding="utf-8"))
    tools_text = insert(tools.read_text(encoding="utf-8-sig"), "_DESTRUCTIVE_TOOLS = {",
                        (HERE / "shop_tool.py.inc").read_text(encoding="utf-8") + "\n")
    domain_text = insert(domain.read_text(encoding="utf-8-sig"), "    async def scene_summary(",
                         (HERE / "shop_domain.py.inc").read_text(encoding="utf-8") + "\n")
    compile(tools_text, str(tools), "exec")
    compile(domain_text, str(domain), "exec")
    return {resource: resource_text, tools: tools_text, domain: domain_text}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if not (root / "package.json").is_file():
        parser.error("Select the root of a dedicated UPilot source checkout.")
    for path, text in changes(root).items():
        print(path.relative_to(root))
        if args.apply:
            path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
