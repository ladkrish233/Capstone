import logging
import os
from decimal import Decimal

from pydantic_ai.capabilities import ModelFallback
from pydantic_ai_harness import DetectLoops
from pydantic_ai_harness.compaction import (
    ClampOversizedMessages,
    SummarizingCompaction,
    WarnNearLimits,
)
from pydantic_ai_harness.conversation_search import (
    ConversationSearch,
    SnapshotHistorySource,
)
from pydantic_ai_harness.guardrails import InputGuardrail, OutputGuardrail
from pydantic_ai_harness.planning import Planning
from pydantic_ai_harness.prompt_injection_defender import PromptInjectionDefender
from pydantic_ai_harness.repair_tool_arguments import RepairToolArguments
from pydantic_ai_harness.spend import Budget, PostgresSpendStore, SpendLimits
from pydantic_ai_harness.step_persistence import StepPersistence
from pydantic_ai_harness.tool_output_limits import (
    Band,
    Spill,
    Summarize,
    ToolOutputLimits,
    Truncate,
)

from app.harness.guards import REDACT
from app.harness.spillstore import PostgresSpillStore
from app.mcp import mcp_caps

log=logging.getLogger(__name__)

def _model_caps():
    fb = os.environ.get("AGENT_FALLBACK_MODEL")
    return [ModelFallback(fb)] if fb else []

def _on_injection(ctx,call,verdict):
    log.warning("injection blocked in %s (risk=%s)", call.tool_name, verdict.risk_level)

def _memory_caps(store):
    return [
        StepPersistence(store,agent_name="friend"),
        ConversationSearch(SnapshotHistorySource(store),scope="all"),
        ClampOversizedMessages(max_part_chars=8000),
        SummarizingCompaction(max_messages=60,keep_messages=20)
    ]

def _tool_caps(pool):
    return [
        ToolOutputLimits(
                    bands=[
                        Band(over=100_000,action=Spill(then=Truncate())),
                        Band(over=20_000,action=Summarize(then=Truncate())),
                        Band(over=5000,action=Truncate(max_chars=5_000))
                        ],
                        store=PostgresSpillStore(pool)
                    ),
    ]


def _plan_caps():
    return [
        Planning(
            guidance=(
                "Use write_plan only when the user asks for 2 or more separate actions. "
                "For a single action, do it directly with no plan."
            ),
        ),
    ]


def _safety_caps(pool):
    return [
        WarnNearLimits(max_iterations=16),
        InputGuardrail(guard=REDACT),
        OutputGuardrail(guard=REDACT),
        PromptInjectionDefender(block_high_risk=True,on_detection=_on_injection),
        RepairToolArguments(),
        DetectLoops(repeated_call_threshold=3),
                SpendLimits(
                    budgets=[
                        Budget(usd=Decimal("1.00"),window="run",name="per_message"),
                        Budget(usd=Decimal("2.00"),window="day",tokens=900_000,warn_at=0.8),
        
                    ],
                    store  = PostgresSpendStore(pool,table="friend_spend"),
            ),
    ]

def _mcp_caps():
    return mcp_caps()

def build_capabilities(store,pool):
    return [*_memory_caps(store),*_safety_caps(pool),*_tool_caps(pool),*_plan_caps(),*_model_caps(),*_mcp_caps()]