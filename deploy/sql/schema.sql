create table if not exists reminders (
    id serial primary key,
    title text not null,
    due_at timestamptz not null,
    lead_minutes integer default 10 not null check (lead_minutes >= 0 and lead_minutes <= 240),
    status text default 'pending' not null check (status in ('pending', 'done', 'missed'))
);

create table if not exists checkins (
    id serial primary key,
    kind text not null check (kind in ('meal', 'gym', 'sleep', 'mood')),
    note text not null,
    at timestamp not null default now()
);

create table if not exists cost_events (
    id serial primary key,
    at timestamp not null default now(),
    model text not null,
    input_tokens integer not null,
    output_tokens integer not null,
    cost_usd numeric not null
);

CREATE EXTENSION IF NOT EXISTS vector;

create table if not exists friend_tool_spills (
    handle text primary key,
    data bytea not null,
    created_at timestamptz not null default now()
);

CREATE UNIQUE INDEX IF NOT EXISTS reminders_no_dupes
ON reminders (lower(title), due_at)
WHERE status = 'pending';

create table if not exists memory_facts(
    id serial primary key,
    category text not null,
    key text not null,
    value text not null,
    evidence text not null,
    status text not null default 'current',
    valid_from timestamptz not null default now(),
    valid_to timestamptz
);

create unique index if not exists memory_facts_one_current
on memory_facts (category, key) where status = 'current';

alter table reminders drop constraint if exists reminders_status_check;
alter table reminders add constraint reminders_status_check
    check (status in ('pending', 'fired', 'done', 'missed'));

create table if not exists delivery_attempts (
    attempt_id  text primary key,
    reminder_id integer not null references reminders(id) on delete cascade,
    channel     text not null,
    state       text not null,           -- pending until the provider answers
    provider_id text,
    raw         text not null default '',
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now()
);
create index if not exists delivery_attempts_provider on delivery_attempts (channel, provider_id);
create index if not exists delivery_attempts_reminder on delivery_attempts (reminder_id);

create table if not exists channel_settings (
    id       serial primary key,
    name     text not null unique,        -- your label, e.g. "telegram"
    kind     text not null,               -- which adapter: "apprise" for now
    config   text not null,               -- encrypted JSON, e.g. {"url": "tgram://..."}
    enabled  boolean not null default true,
    priority integer not null default 100 -- lower number is tried first
);