"""Reminders and check-ins: the one place that owns their SQL and rules.

Everything runs on the shared asyncpg pool (set once at startup with
set_pool). Callers (HTTP routes, agent tools) get plain dicts and see
DB_ERRORS if the database fails. Formatting and error messages belong to
the callers.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import asyncpg

from app.models import CheckIn, Reminder

TZ = ZoneInfo("Asia/Kolkata")

_AT="due_at - make_interval(mins => lead_minutes)"

# What callers should catch when the database is unavailable or a query fails.
DB_ERRORS = (asyncpg.PostgresError, asyncpg.InterfaceError, OSError)

_pool: asyncpg.Pool | None = None


def set_pool(pool: asyncpg.Pool | None) -> None:
    global _pool
    _pool = pool


def _get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("tracker pool not set: call tracker.set_pool() at startup")
    return _pool


def to_ist(dt: datetime) -> datetime:
    """Attach IST to a naive datetime, or convert an aware one to IST."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def _naive_ist(dt: datetime) -> datetime:
    """checkins.at is `timestamp` (no zone): asyncpg wants a naive value."""
    return dt if dt.tzinfo is None else to_ist(dt).replace(tzinfo=None)


def _row(record: asyncpg.Record | None) -> dict | None:
    return None if record is None else dict(record)


async def add_reminder(reminder: Reminder) -> dict | None:
    return _row(
        await _get_pool().fetchrow(
            "insert into reminders (title, due_at, lead_minutes, status) "
            "values ($1, $2, $3, $4) ON CONFLICT DO NOTHING returning *",
            reminder.title,
            to_ist(reminder.due_at),
            reminder.lead_minutes,
            reminder.status,
        )
    )


async def list_reminders(limit: int | None = None) -> list[dict]:
    rows = await _get_pool().fetch(
        "select * from reminders order by due_at, id limit $1", limit
    )
    return [dict(r) for r in rows]


async def delete_reminder(reminder_id: int) -> dict | None:
    return _row(
        await _get_pool().fetchrow(
            "delete from reminders where id = $1 returning id", reminder_id
        )
    )


async def add_checkin(checkin: CheckIn) -> dict:
    return _row(
        await _get_pool().fetchrow(
            "insert into checkins (kind, note, at) values ($1, $2, $3) returning *",
            checkin.kind,
            checkin.note,
            _naive_ist(checkin.at),
        )
    )


async def list_checkins(limit: int | None = None) -> list[dict]:
    rows = await _get_pool().fetch(
        "select * from checkins order by at desc, id desc limit $1", limit
    )
    return [dict(r) for r in rows]


async def set_fact(category:str,key:str,value:str,evidence:str)->None:
    async with _get_pool().acquire() as c , c.transaction():
        await c.execute(
            "update memory_facts set status='superseded' , valid_to=now() "
            "where category=$1 and key=$2 and status='current'",category,key
        )
        await c.execute(
            "insert into memory_facts (category,key,value,evidence) values ($1,$2,$3,$4)",
            category,key,value,evidence
        )

async def current_facts()->list[dict]:
    rows= await _get_pool().fetch(
        "select id,category,key,value from memory_facts "
        "where status='current' order by valid_from desc limit 30")
    return [dict(r) for r in rows] 

async def retract_facts(fact_id:int)->bool:
    r=await _get_pool().execute(
        "update memory_facts set status='retracted',valid_to=now() "
        "where id=$1 and status='current'",fact_id
    )
    return r=="UPDATE 1"


async def tick(now:datetime)->list[dict]:
    rows = await _get_pool().fetch(
        f"update reminders set status = case "
        f"when {_AT} <= $1 - interval '30 minutes' then 'missed' else 'fired' end "
        f"where status='pending' and {_AT} <= $1 "
        f"returning id, title, due_at, status", now)
    return [dict(r) for r in rows if r['status']=='fired']

async def release(reminder_id:int)->None:
    await _get_pool().execute(
        "update reminders set status='pending' where id=$1",reminder_id
    )

async def start_attempt(attempt_id: str, reminder_id: int, channel: str) -> None:
    await _get_pool().execute(
        "insert into delivery_attempts (attempt_id, reminder_id, channel, state) "
        "values ($1, $2, $3, 'pending')", attempt_id, reminder_id, channel)

async def finish_attempt(attempt_id: str, state: str, provider_id: str | None, raw: str) -> None:
    await _get_pool().execute(
        "update delivery_attempts set state=$2, provider_id=$3, raw=$4, updated_at=now() "
        "where attempt_id=$1", attempt_id, state, provider_id, raw)

async def enabled_channels() -> list[dict]:
    rows = await _get_pool().fetch(
        "select name, kind, config from channel_settings "
        "where enabled order by priority, id")
    return [dict(r) for r in rows]


async def attempt_count(reminder_id: int) -> int:
    return await _get_pool().fetchval(
        "select count(*) from delivery_attempts where reminder_id=$1", reminder_id)