import asyncio
import json
import sys
from pathlib import Path

from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app.mcp import mcp_caps

FAKE = str(Path(__file__).with_name("mcp_fake_server.py"))


def servers_file(tmp_path, servers):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"mcpServers": servers}))
    return p


def run(caps, call, args):
    """One agent turn where a fake model calls `call` once. Returns what the model saw."""
    seen = {}

    def fn(messages, info: AgentInfo):
        returns = [p.content for m in messages for p in m.parts if p.part_kind == "tool-return"]
        if not returns:
            seen["tools"] = sorted(t.name for t in info.function_tools)
            return ModelResponse(parts=[ToolCallPart(call, args)])
        seen["result"] = [str(r) for r in returns]
        return ModelResponse(parts=[TextPart("done")])

    agent = Agent(FunctionModel(fn), capabilities=caps)

    async def go():
        async with agent:
            await agent.run("hi")

    asyncio.run(go())
    return seen


STDIO = {"kind": "stdio", "command": sys.executable, "args": [FAKE], "allow": ["add"]}


def test_only_allowed_tool_is_visible_prefixed_and_works(tmp_path):
    seen = run(mcp_caps(servers_file(tmp_path, {"fake": STDIO})), "fake_add", {"a": 2, "b": 3})
    assert seen["tools"] == ["fake_add"]
    assert "5" in str(seen["result"])


def test_missing_secret_skips_server(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_TOKEN", raising=False)
    web = {"kind": "http", "url": "https://x.test/mcp",
           "headers": {"Authorization": "Bearer ${NOPE_TOKEN}"}, "allow": ["a"]}
    assert mcp_caps(servers_file(tmp_path, {"web": web})) == []


def test_disabled_server_is_skipped(tmp_path):
    assert mcp_caps(servers_file(tmp_path, {"fake": {**STDIO, "enabled": False}})) == []


ASK = {"fake": {**STDIO, "ask": ["wipe"]}}


def test_ask_tool_is_denied_by_default(tmp_path):
    seen = run(mcp_caps(servers_file(tmp_path, ASK)), "fake_wipe", {})
    assert seen["tools"] == ["fake_add", "fake_wipe"]
    assert "wiped" not in str(seen["result"])


def test_ask_tool_runs_only_when_approved(tmp_path):
    async def yes(ctx, requests):
        return requests.build_results(approve_all=True)

    seen = run(mcp_caps(servers_file(tmp_path, ASK), approver=yes), "fake_wipe", {})
    assert "wiped" in str(seen["result"])


def test_registered_auth_provider_is_used(tmp_path):
    from app.mcp.auth import AUTH

    seen = []
    AUTH["fake"] = lambda name: (seen.append(name), (lambda ctx: "tok"))[1]
    try:
        web = {"kind": "http", "url": "https://x.test/mcp", "allow": ["a"], "auth": "fake"}
        assert len(mcp_caps(servers_file(tmp_path, {"web": web}))) == 1
        assert seen == ["web"]
    finally:
        del AUTH["fake"]