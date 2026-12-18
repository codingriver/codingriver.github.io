@mcp.tool(description="Read a bounded count of loaded Unity objects with the given name prefix.")
async def unity_shop_summary(
    prefix: Annotated[str, Field(strict=True, min_length=1, max_length=48)],
    maxNodes: Annotated[int, Field(strict=True, ge=1, le=5000)] = 500,
):
    args = {"prefix": prefix, "maxNodes": maxNodes}
    _log_tool_call("unity_shop_summary", args)
    result = await _get_facade().shop_summary(prefix=prefix, max_nodes=maxNodes)
    return _log_tool_result("unity_shop_summary", _payload(result))
