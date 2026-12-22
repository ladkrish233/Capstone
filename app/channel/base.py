from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class State(StrEnum):
    ACCEPTED="accepted"
    RETRYABLE="retryable_failure"
    PERMANENT="permanent_failure"
    UNKNOWN="unknown"

@dataclass(frozen=True)
class Result:
    state:State
    provider_id:str | None = None
    raw : str = ""

class Channel(Protocol):
    name: str

    async def send(self, attempt_id: str, text: str) -> Result: ...