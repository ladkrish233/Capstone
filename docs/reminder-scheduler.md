# reminder-scheduler: reliable firing and call planning for "Friend"

**Decision: keep Postgres as the only state, and run one asyncio loop that claims due reminders with `SELECT ... FOR UPDATE SKIP LOCKED`, then hands each claim to a channel-agnostic notifier (voice if a session is open, ntfy otherwise). No APScheduler, no broker, no LISTEN/NOTIFY as the source of truth.**

The `reminders` table already stores the schedule; what is missing is a consumer that turns `notify_at <= now()` into a delivery. A 30-second poll is precise enough for reminders, survives restarts because every state change is a committed row update, and needs no new dependency. `SKIP LOCKED` makes the claim safe even if two pollers ever run, and an advisory lock makes only one poller run in the first place. Delivery is split from scheduling behind one small interface so tests can substitute a fake clock and a fake notifier.

## 1. Which mechanism for one user

| Option | What it adds | Correctness for this case | Verdict |
|---|---|---|---|
| (a) asyncio poll + `SKIP LOCKED` claim | ~40 lines, no dependency | State is the DB; restart-safe; claim is atomic | **Pick** |
| (b) APScheduler + SQLAlchemyJobStore | APScheduler + SQLAlchemy; a second jobs table with pickled jobs | Scheduler memory and the `reminders` table are two sources of truth that must be kept in sync; pickling breaks on code changes | Reject |
| (c) LISTEN/NOTIFY | Wakeup, not storage | `NOTIFY` delivers only to sessions that have already executed `LISTEN`; it is not a durable store, so it cannot be the source of truth | Optional wakeup only |

`SKIP LOCKED` lets concurrent claimers skip rows another transaction already holds, which is exactly the "hand this reminder to one worker" primitive (https://www.postgresql.org/docs/current/sql-select.html). `NOTIFY` sends an event only to clients that have already executed `LISTEN` on the channel, so it is not a durable store (https://www.postgresql.org/docs/current/sql-notify.html); `LISTEN` only registers a channel (https://www.postgresql.org/docs/current/sql-listen.html). APScheduler's SQLAlchemy job store persists jobs as pickles and creates its own table (https://apscheduler.readthedocs.io/en/3.x/modules/jobstores/sqlalchemy.html); its schedulers run jobs from an in-memory scheduler with options like `misfire_grace_time` (https://apscheduler.readthedocs.io/en/3.x/modules/schedulers/base.html) — none of that removes the duplication problem against an existing `reminders` table, and it adds SQLAlchemy to a stack that uses asyncpg directly.

Small addition that earns its keep: wrap each tick in `pg_try_advisory_xact_lock(key)` inside the tick transaction; it returns `false` instead of blocking when the lock is held, and the transaction-level lock is released automatically when the transaction ends (https://www.postgresql.org/docs/current/functions-admin.html, https://www.postgresql.org/docs/current/explicit-locking.html). This protects against a slow tick overlapping the next one, or a second process later. Note it must be the `_xact_` variant: `pg_try_advisory_lock` is session-level and is not released at transaction end.

## 2. Fire-once across restarts and double runs

Use a small state machine on the existing row. Add the columns below (all nullable except `attempts`).

```sql
ALTER TABLE reminders
  ADD COLUMN claimed_at timestamptz,
  ADD COLUMN fired_at   timestamptz,
  ADD COLUMN attempts   int NOT NULL DEFAULT 0,
  ADD COLUMN last_error text;
-- already present: status (pending/done/missed), notify_at

CREATE INDEX reminders_due_idx ON reminders (notify_at)
  WHERE status = 'pending';
```

Statuses: `pending → claimed → fired`; `claimed → pending` (retry); `claimed → missed` (gave up). `done` stays what the user/agent sets when they complete the task; it is not a delivery state. Keeping delivery (`fired`) separate from user completion (`done`) avoids one field meaning two things.

Claim + deliver:

```sql
-- one short transaction: claim
WITH due AS (
  SELECT id FROM reminders
  WHERE status = 'pending' AND notify_at <= now()
  ORDER BY notify_at
  FOR UPDATE SKIP LOCKED
  LIMIT 100
)
UPDATE reminders r
SET status = 'claimed', claimed_at = now(), attempts = r.attempts + 1
FROM due
WHERE r.id = due.id
RETURNING r.id, r.title, r.due_at, r.attempts;
```

```text
for each claimed row:
    ok = await notifier.deliver(notification)     # speaks, pushes, or logs
    if ok:
        UPDATE reminders SET status='fired', fired_at=now() WHERE id=$1
    elif attempts < 3:
        UPDATE reminders SET status='pending' WHERE id=$1     # retried next tick
    else:
        UPDATE reminders SET status='missed' WHERE id=$1
```

**Crash between claimed and delivered.** A row can be left `claimed` forever. On startup and on every tick, reclaim stale claims:

```sql
UPDATE reminders
SET status = CASE WHEN attempts >= 3 THEN 'missed' ELSE 'pending' END
WHERE status = 'claimed' AND claimed_at < now() - interval '2 minutes';
```

That gives **at-least-once**, not exactly-once: a crash after the push went out but before the `fired` update causes one duplicate. For one user, a rare duplicate is the right trade against a silent miss. If you want to refuse duplicates outright, record a `delivery_key` (e.g. `reminder:<id>:<notify_at epoch>`) in a `deliveries` table with a unique constraint and check it before sending; that makes delivery at-most-once instead. Pick one; do not claim both. Note that ntfy's publish API documents no idempotency/dedupe header (https://docs.ntfy.sh/publish/), so dedupe must be local.

Do **not** hold the claim transaction open across the network push. Claim, commit, deliver, then mark.

## 3. Missed reminders after downtime

Fire late only inside a short window; otherwise mark `missed`.

- `LATE_WINDOW = 30 minutes` measured from `notify_at`.
- `notify_at` within the window → deliver normally (a 3:50 reminder found at 4:05 is still useful).
- Older than the window → `status='missed'`, do not call. Optionally send one digest message that lists what was missed, so a long outage does not produce a burst of calls at boot.
- The window is a config value, not a schema change, so it can be raised for critical items later.

This is a policy choice, not a platform requirement; 30 minutes keeps a restart from either spamming or silently dropping reminders.

## 4. Time zones and DST

- Store instants as `timestamptz` (Postgres `timestamp with time zone`), which is a UTC instant; convert for display. Use `timestamptz` for `due_at`, `notify_at`, `claimed_at`, `fired_at` (https://www.postgresql.org/docs/current/datatype-datetime.html).
- Never store a naive `timestamp` for a due time. asyncpg returns `timestamp with time zone` as an offset-aware `datetime` and plain `timestamp` as offset-naive (https://magicstack.github.io/asyncpg/current/usage.html). Mixing the two produces `TypeError: can't subtract offset-naive and offset-aware datetimes` at comparison time — the classic trap here.
- To schedule "9:00 tomorrow", build it with `zoneinfo.ZoneInfo("Asia/Kolkata")`, then convert to UTC before insert (https://docs.python.org/3/library/zoneinfo.html, added in 3.9).
- Asia/Kolkata is a fixed `UTC+05:30` with no DST, so today there is no DST edge. Do not hard-code `+05:30`; use `ZoneInfo` so the code stays correct if the user's zone or the tz database changes. Compute `notify_at = due_at - make_interval(mins => lead_minutes)` in SQL, or subtract a `timedelta` in Python on an aware datetime (https://www.postgresql.org/docs/current/functions-datetime.html).
- Display always `datetime.astimezone(ZoneInfo("Asia/Kolkata"))`.

## 5. Call planner rules

The planner turns a due reminder into an intent (`call` / `text` / `silent`) and sets a default lead time. These are rules, not ML. How commercial assistants implement each is not publicly documented, so vendor-internals claims are **unverified**; the rules below are the simple version.

| Importance | Default `lead_minutes` | Channel |
|---|---|---|
| critical | 60 | call (unless quiet hours) |
| high | 30 | call |
| normal | 10 | call |
| low | 5 | text/silent |

Rules, in order:

1. **Quiet hours 22:00–08:00 Asia/Kolkata:** no call. Send a text (ntfy) instead, delivered silently; it is visible when the user wakes.
2. **Daily call cap** (e.g. 6 calls per local day): count calls in a `calls` table keyed by local date; over the cap, downgrade to text.
3. **Retry once:** if the call is not answered within ~45 s, retry once after ~5 minutes, then fall back to text and mark the reminder `fired` (the notification happened; the task may still be `done` later).
4. **Coalesce back-to-back:** reminders whose `notify_at` fall within a 10-minute window are merged into one call whose opening line lists them all (and one text). This prevents three calls in five minutes.
5. Lead time is chosen when the reminder is created, from importance; the user can override `lead_minutes`. The planner itself should not re-time reminders, only choose channel.

## 6. Delivery interface

Keep "when" (scheduler) and "how" (notifier) apart. Smallest interface:

```python
@dataclass
class Notification:
    reminder_id: int
    title: str
    due_at: datetime            # aware, UTC
    dedupe_key: str             # reminder:<id>:<notify_at epoch>
    urgency: str                # critical|high|normal|low

class Notifier(Protocol):
    async def deliver(self, n: Notification) -> bool: ...
```

Implementations:

- `VoiceNotifier`: if a Pipecat session is open for the user, hand speech to it with the worker's `queue_frame`/`queue_frames` API. Pipecat documents `TTSSpeakFrame` as a standalone utterance sent to TTS, and `PipelineWorker.queue_frame` for pushing a frame into a running pipeline (https://docs.pipecat.ai/pipecat/learn/pipeline, https://docs.pipecat.ai/api-reference/server/frames/overview). The registry of "open sessions" is application state; there is no documented public "list sessions" API, so this is **unverified** — implement a small `session_registry: dict[user_id, handle]`.
- `NtfyNotifier`: POST to ntfy. Free ntfy.sh limits, checked **2026-12-12**: message ≤ 4,096 bytes, burst 60 requests then 1 per 5 s, 250 messages/day, 2 MB attachments, 200 MB/day bandwidth, 30 subscriptions (https://docs.ntfy.sh/publish/#limitations, https://docs.ntfy.sh/config/#limits, https://ntfy.sh/#pricing). For one user, a few reminders a day fit easily.
- `LogNotifier`: appends to a file/table; used in tests and as the last-resort fallback.

Composition: `Scheduler` produces `Notification`; a `Dispatcher` picks voice if a session exists, else ntfy, else log. The scheduler never imports Pipecat or ntfy.

## 7. Testing with a fake clock

Inject the clock; never call `datetime.now()` inside the scheduler.

```python
def utcnow() -> datetime:
    return datetime.now(timezone.utc)

class Scheduler:
    def __init__(self, pool, notifier, clock=utcnow):
        self.pool, self.notifier, self.clock = pool, notifier, clock

    async def tick(self, now: datetime | None = None) -> int:
        now = now or self.clock()
        ...  # claim/deliver using `now`
```

The 30 s loop just calls `await scheduler.tick()`; tests call `tick(now=...)` directly, so nothing sleeps. For clock patching at module level, pytest `monkeypatch` replaces attributes and is undone after each test (https://docs.pytest.org/en/stable/how-to/monkeypatch.html).

Tests to write:

- 4:00 event at 3:50: `tick(now=03:50)` delivers once; `tick(now=03:49)` delivers nothing.
- Restart: deliver with scheduler A, build scheduler B on the same pool, `tick` again → 0 new deliveries (row is `fired`).
- Crash: claim, kill before `fired`, advance `claimed_at` past 2 minutes, tick → redelivered once.
- Quiet hours: `tick(now=23:00)` on a call-urgency reminder → text channel, no call.
- Cap: exceed daily cap → text, not call.
- Late window: `notify_at` 3:50, `tick(now=05:00)` → `missed`, zero deliveries.

Use `FakeNotifier` that records `(dedupe_key, channel)` so duplicate assertions are exact. `asyncio` task/sleep APIs are the loop's concern only (https://docs.python.org/3/library/asyncio-task.html).

## 8. Same-poll and slow-poll hazards

- **Two due in one poll:** `LIMIT 100` plus `SKIP LOCKED` returns both; deliver each in its own `try/except` so one failure does not abort the batch. Process sequentially or with a bounded `asyncio.Semaphore`; do not let one slow channel stall the rest.
- **Slow poll / overlap:** a tick blocked on TTS or HTTP can outlive 30 s. Prevent overlap with `pg_try_advisory_xact_lock` for the tick (returns immediately, see https://www.postgresql.org/docs/current/functions-admin.html) and an in-process `asyncio.Lock` as a cheap first guard. Also keep network pushes short-timeout.
- **Two pollers (double run):** `SKIP LOCKED` means they will not both claim the same row, but they can both claim different rows and deliver in parallel. The advisory lock makes this a single-poller design even if a second process starts.
- **Claim transaction held too long:** if you push inside the claim transaction, one slow ntfy call blocks the row and the lock. Commit the claim, then deliver.
- **Clock skew:** compute windows in the DB (`now()`) for claims, and use the injected clock only for tests and display; do not compare app-clock and DB-clock timestamps in the same predicate.

## Recommended design (1 page)

1. Schema: keep `reminders`; add `claimed_at`, `fired_at`, `attempts`, `last_error`; partial index on `notify_at WHERE status='pending'`. All times `timestamptz`.
2. Scheduler: one asyncio task, `while True: tick(); await asyncio.sleep(30)`. Each `tick` takes `pg_try_advisory_xact_lock` inside its transaction, claims due `pending` rows with `FOR UPDATE SKIP LOCKED` in a short transaction, commits, then delivers.
3. State machine: `pending → claimed → fired`; retry `claimed → pending` up to 3 attempts; `claimed → missed` when attempts exhausted or too late; stale `claimed` older than 2 minutes is reclaimed on startup and each tick.
4. Late window: deliver if `notify_at` is no more than 30 minutes old, else mark `missed` (optional digest).
5. Planner: importance sets default `lead_minutes`; quiet hours 22:00–08:00 downgrade calls to text; daily call cap; one retry after ~5 min then text; merge reminders within 10 minutes into one call.
6. Delivery: `Notifier.deliver(Notification) -> bool`. `VoiceNotifier` if a Pipecat session is open, else `NtfyNotifier`, else `LogNotifier`. Scheduler knows nothing about channels.
7. Time: store UTC `timestamptz`, parse local times with `ZoneInfo("Asia/Kolkata")`, render on display. Compute `notify_at = due_at - lead_minutes`.
8. Tests: injected `clock` and `FakeNotifier`; call `tick(now=...)` directly. Cover fire-once, restart, crash-reclaim, quiet hours, cap, late window.

## Skip for V1

- LISTEN/NOTIFY wakeups (the 30 s poll is enough; add later only if latency matters).
- APScheduler, Celery/RQ, Redis, or any broker.
- A separate delivery/outbox service; one `deliveries` table only if you decide to enforce at-most-once.
- ML-based importance or learned lead times; a static table is fine.
- Retry backoff schedules beyond "retry next tick, max 3 attempts".
- Multi-user rate limiting; the cap is per single user.
- Cross-device session routing; one open-session registry entry per user.

## Risks

- **Duplicate delivery** in the crash window (at-least-once). Acceptable for one user; mitigate with a unique `delivery_key` if it becomes annoying.
- **Voice session enumeration** is application state, not a documented Pipecat API (**unverified**); a bug in the registry means reminders go to ntfy even when the user is talking.
- **30 s granularity** means a reminder can fire up to 30 s late. Fine for reminders; not fine if you later promise to-the-second calls.
- **ntfy free limits** can change (verified 2026-12-12 only) and public ntfy.sh is best-effort; keep `LogNotifier` as fallback.
- **Clock/timezone bugs**: naive datetimes or server-timezone `timestamp` columns silently shift times by 5:30; enforce `timestamptz` and aware datetimes.
- **Long outage** can produce a burst of late deliveries at boot; the 30-minute window and digest limit this but do not eliminate it.
- **Claim transaction scope**: pushing inside the claim transaction reintroduces a stuck-row/lock risk; keep claim and delivery separate.

## Sources

- PostgreSQL SELECT / `FOR UPDATE SKIP LOCKED`: https://www.postgresql.org/docs/current/sql-select.html
- PostgreSQL explicit locking: https://www.postgresql.org/docs/current/explicit-locking.html
- PostgreSQL advisory lock functions: https://www.postgresql.org/docs/current/functions-admin.html
- PostgreSQL NOTIFY: https://www.postgresql.org/docs/current/sql-notify.html
- PostgreSQL LISTEN: https://www.postgresql.org/docs/current/sql-listen.html
- PostgreSQL date/time types: https://www.postgresql.org/docs/current/datatype-datetime.html
- PostgreSQL date/time functions: https://www.postgresql.org/docs/current/functions-datetime.html
- asyncpg type conversion: https://magicstack.github.io/asyncpg/current/usage.html
- Python `zoneinfo`: https://docs.python.org/3/library/zoneinfo.html
- Python `asyncio` tasks: https://docs.python.org/3/library/asyncio-task.html
- APScheduler SQLAlchemyJobStore: https://apscheduler.readthedocs.io/en/3.x/modules/jobstores/sqlalchemy.html
- APScheduler BaseScheduler: https://apscheduler.readthedocs.io/en/3.x/modules/schedulers/base.html
- pytest monkeypatch: https://docs.pytest.org/en/stable/how-to/monkeypatch.html
- ntfy publish limits: https://docs.ntfy.sh/publish/#limitations
- ntfy config limits: https://docs.ntfy.sh/config/#limits
- ntfy pricing: https://ntfy.sh/#pricing
- Pipecat pipeline frames / `queue_frame`: https://docs.pipecat.ai/pipecat/learn/pipeline
- Pipecat frames overview (`TTSSpeakFrame`): https://docs.pipecat.ai/api-reference/server/frames/overview
