    async def shop_summary(self, prefix: str, max_nodes: int = 500) -> ToolResponse:
        if not isinstance(prefix, str) or not prefix.strip() or len(prefix) > 48:
            return fail(new_id("req"), "LESSON_SHOP_PREFIX", "Expected a name prefix of 1–48 characters.")
        if type(max_nodes) is not int or not 1 <= max_nodes <= 5000:
            return fail(new_id("req"), "LESSON_SHOP_BUDGET", "Use maxNodes=1..5000.")
        return await self.dispatcher.call(new_id("req"), "lesson.shopSummary", {
            "prefix": prefix, "maxNodes": max_nodes,
        })
