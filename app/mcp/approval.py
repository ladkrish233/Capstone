from pydantic_ai.tools import (
    DeferredToolRequests,
    DeferredToolResults,
    RunContext,
    ToolDenied,
)


async def deny_all(ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
    return DeferredToolResults(
        approvals={c.tool_call_id: ToolDenied("not approved") for c in requests.approvals}
    )