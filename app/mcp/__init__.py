import logging

from pydantic_ai.capabilities import HandleDeferredToolCalls

from app.mcp.approval import deny_all
from app.mcp.build import build
from app.mcp.config import load

log=logging.getLogger(__name__)

def mcp_caps(path=None,approver=deny_all):
    """Capabilities for every enabled, buildable server, plus one approval handler if any tool needs it."""
    servers = load(path) if path else load()
    caps=[]
    ask=False
    for name , s in servers.items():
        if not s.enabled:
            continue
        cap = build(name,s)
        if cap is not None:
            caps.append(cap)
            ask=ask or bool(s.ask)
    if ask and approver:
        caps.append(HandleDeferredToolCalls(handler=approver))
    return caps