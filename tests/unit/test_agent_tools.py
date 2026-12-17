from app.agent import builder
from types import SimpleNamespace
import pytest
from pydantic_ai import ModelRetry
from app.agent.tools import remember_fact
from app.models import Turn

def test_agent_has_no_delete_tool(monkeypatch):
    # Rule: only the HTTP route may delete; the agent never can.
    monkeypatch.setattr(builder, "MODEL", "test")
    names = builder.build_agent().__dict__["_function_toolset"].tools.keys()
    assert not [n for n in names if "delete" in n or "remove" in n]
    assert "add_reminder" in names

def ctx(text="I live in Pune"):
    return SimpleNamespace(deps=Turn(text))

async def test_bad_category():
    with pytest.raises(ModelRetry):
        await remember_fact(ctx(), "pets", "dog_name", "Tom")

async def test_secret_refused():
    assert "won't" in await remember_fact(ctx(), "profile", "bank_pin", "my pin is 1234")

import asyncio
from types import SimpleNamespace

import pytest
from pydantic_ai import ModelRetry

from app.agent.tools import remember_fact
from app.models import Turn


def ctx(text="I live in Pune"):
    return SimpleNamespace(deps=Turn(text))


def test_bad_category():
    with pytest.raises(ModelRetry):
        asyncio.run(remember_fact(ctx(), "pets", "dog_name", "Tom"))