import asyncio
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pydantic_ai import Agent  # noqa: E402

from app.agent.builder import BASE_INSTRUCTION, MODEL  # noqa: E402
from app.agent.tools import add_reminder as real_add, current_time_line  # noqa: E402
from app.models import Reminder  # noqa: E402
from app.tracker import TZ, to_ist  # noqa: E402

got: list[Reminder] = []


async def add_reminder(reminder: Reminder) -> str:
    got.append(reminder)
    return "Saved."


add_reminder.__doc__ = real_add.__doc__  # same tool description as the real agent


def at(day_offset: int, hour: int, minute: int = 0):
    return lambda now: (now + timedelta(days=day_offset)).replace(
        hour=hour, minute=minute, second=0, microsecond=0)


def after(**delta):
    return lambda now: now + timedelta(**delta)


def next_monday(hour):
    def f(now):
        days = (7 - now.weekday()) % 7 or 7
        return (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return f


CASES = [
    ("kal subah 7 baje meeting hai, 15 minute pehle yaad dilana", at(1, 7), 1),
    ("kal dopahar 2 baje doctor ko call karna yaad dilao", at(1, 14), 1),
    ("kal raat 9 baje dawai leni hai, remind me", at(1, 21), 1),
    ("parso subah 8 baje gym ka reminder", at(2, 8), 1),
    ("kal shaam saade paanch baje chai pe jaana hai, yaad dilana", at(1, 17, 30), 1),
    ("30 minute baad paani peena yaad dilao", after(minutes=30), 3),
    ("2 ghante baad bijli ka bill bharna hai, remind me", after(hours=2), 3),
    ("10 minute mein oven band karna yaad dilao", after(minutes=10), 3),
    ("agle somvar subah 10 baje standup ka reminder", next_monday(10), 1),
    ("remind me tomorrow at 6 pm to call mom", at(1, 18), 1),
]


async def main():
    ok = 0
    for phrase, expect, tol in CASES:
        got.clear()
        now = datetime.now(TZ)
        agent = Agent(MODEL, instructions=[BASE_INSTRUCTION, current_time_line],
                      tools=[add_reminder], model_settings={"timeout": 30})
        try:
            await agent.run(phrase)
        except Exception as e:
            print(f"ERROR  {phrase!r}: {type(e).__name__}: {e}")
            continue
        if not got:
            print(f"FAIL   {phrase!r}: no reminder saved")
            continue
        due, want = to_ist(got[0].due_at), expect(now)
        good = abs((due - want).total_seconds()) <= tol * 60
        ok += good
        print(f"{'PASS' if good else 'FAIL'}   {phrase!r}\n         got {due:%a %d %b %H:%M}  want {want:%a %d %b %H:%M}  lead {got[0].lead_minutes}")
        await asyncio.sleep(2)  # be gentle with free-model rate limits
    print(f"\n{ok}/{len(CASES)} passed")


asyncio.run(main())