import os
from pathlib import Path

import logfire
from dotenv import load_dotenv
from pydantic_ai import Agent, Tool

from app.agent.tools import (
    add_checkin,
    add_reminder,
    current_time_line,
    get_time,
    list_checkins,
    list_reminders,
    profile_line,
    remember_fact,
    search_knowledge,
)
from app.models import Turn

load_dotenv()

MODEL=os.environ["AGENT_MODEL"]
prompt_path=Path(__file__).parent.parent / "prompts" / "friend_v4.md"
BASE_INSTRUCTION=prompt_path.read_text(encoding="utf-8").replace(
    "{time}","shown in Current time line"
)

logfire.configure(send_to_logfire="if-token-present")
logfire.instrument_pydantic_ai()

READ,WRITE="read","write"

TOOL_EFFECTS={
    get_time:READ,
    list_checkins:READ,
    list_reminders:READ,
    search_knowledge:READ,
    add_checkin:WRITE,
    add_reminder:WRITE,
    remember_fact:WRITE,
}

def build_tools():
    return [Tool(fn,metadata={"effect":effect}) for fn,effect in TOOL_EFFECTS.items()]

def build_agent(model : str | None = None,capabilities=None)->Agent:
    return Agent(
        model or MODEL,
        instructions=[BASE_INSTRUCTION,current_time_line,profile_line],
        tools=build_tools(),
        capabilities=capabilities or [],
        deps_type=Turn,
        model_settings={"timeout": 20},
    )