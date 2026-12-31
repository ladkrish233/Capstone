import logging

from fastmcp.client.transports import StdioTransport
from pydantic_ai.capabilities import MCP
from pydantic_ai.mcp import MCPToolset

from app.mcp.auth import AUTH
from app.mcp.config import Server, expand
from app.mcp.optional import Optional

log=logging.getLogger(__name__)

def launch(s:Server) -> tuple[str,list[str]]:
    """The one place the stdio command is decided. A sandbox (docker) will wrap it here later."""
    return s.command , s.args

def build(name : str , s : Server):
    """One servers.json entry -> one capability, or None if it cannot be built."""
    if s.kind == "stdio":
        env = expand(s.env)
        if env is None:
            return None
        toolset =  MCPToolset(
            StdioTransport(*launch(s) , env=env),
            id=name,
            read_timeout=s.timeout_s,
            include_instructions=False,
        )
    elif s.kind == "http":
        headers = expand(s.headers)
        if headers is None:
            return None
        toolset = MCPToolset(
            s.url,
            id=name,
            headers=headers,
            auth=AUTH[s.auth](name) if s.auth else None,
            read_timeout=s.timeout_s,
            include_instructions=False,
        )
    else:
        log.warning("mcp: kind %s not built yet, skipping %s", s.kind, name)
        return None
    toolset = Optional(toolset)
    if s.ask:
        toolset=toolset.approval_required(lambda ctx , td , args:  td.name in s.ask)
    return MCP(
        local=toolset,
        id=name,
        allowed_tools=[*s.allow,*s.ask],
        tool_prefix=name,
        include_instructions=False
    )

