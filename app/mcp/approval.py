from pydantic_ai.tools import (
    DeferredToolRequests,
    DeferredToolResults,
    RunContext,
    ToolDenied,
)


def is_yes(said:str)->bool:
    return said.strip().lower().strip(".!?, ") in {"yes", "yeah", "haan", "confirm", "go ahead"}


async def deny_all(ctx: RunContext, requests: DeferredToolRequests) -> DeferredToolResults:
    return DeferredToolResults(
        approvals={c.tool_call_id: ToolDenied("not approved") for c in requests.approvals}
    )

def decide(requests, said):
    ok = is_yes(said)
    return DeferredToolResults(
        approvals={c.tool_call_id: ok or ToolDenied("user did not say yes") for c in requests.approvals}
    )