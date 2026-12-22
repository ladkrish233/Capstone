# Gateway plan: reach the owner by any provider, and be reachable from any provider

**Written:** 2026-12-22. Companion to `topic-gateway-provider-adapter-apis.md` (what each provider's API accepts) and `topic-provider-agnostic-calling-and-messaging-layer.md` (Pipecat media, consent).

## Goal

A user installs Friend and brings whatever provider they already have (Telegram, WhatsApp, SMS, email, Twilio, an Indian provider). Adding one is a paste or one small file. The core never changes.

## Decisions

| Need | Use | Why |
|---|---|---|
| Messages (Telegram, SMS, WhatsApp, email) | Apprise | One library, one URL per provider. Already in `pyproject.toml`. |
| Phone call, reminder (notify) | Twilio REST via plain `httpx` | The create request can carry the text inline, so no webhook or flow is needed. No SDK. |
| Live conversation on a call | Pipecat runner + serializers | Same `parse_telephony_websocket` for Twilio, Telnyx, Plivo, Exotel. No media code of our own. |
| Other call providers | One adapter file each, added by PR | No universal Python library for calls exists. Projects like OpenClaw also ship 3 providers, one adapter each. |

Not used: Patter (brings its own voice stack, replaces Pipecat), LiveKit SIP (adds a server; revisit only if per-provider files become too many).

## How it works

- `app/channel/base.py`: `State`, `Result`, `Channel` (needs `name` and `async send(attempt_id, text)`).
- `app/channel/gateway.py`: `deliver(reminder, plan)` tries channels in plan order, saves each attempt before sending, times out at 15 s, stops at the first `accepted`.
  - Timeout = `unknown`: never retried blindly (it may have rung). If nothing accepted and one was unknown, return False without raising.
  - All failed for sure: raise `Undelivered`; the scheduler releases and retries. `notify` caps this at 6 attempts per reminder.
- `delivery_attempts` table: one row per try (state starts `pending`, so a crash leaves a trace).
- `channel_settings` table: one row per channel (kind, encrypted config, enabled, priority). The plan is the enabled rows ordered by priority. Nothing not in the plan is ever tried.
- Config is encrypted with a key from `FERNET_KEY` in `.env`. The key must be the same on every machine that uses the same database.

## Levels of adding a provider

1. Any messaging provider Apprise knows: paste one URL (hidden prompt).
2. An HTTP API Apprise does not know: Apprise's generic `json://` webhook; later, a generic HTTP channel with a body template only if people need it.
3. Calls, or an API with its own flow: one adapter file (about 25 lines), one line in the registry (`KINDS`), one page in `docs/providers/`.

## Phases

1. **Messages, any provider.** `apprise_channel.py`, `settings.py`, `add.py`, `notify` wired to `deliver()`. First real reminder on the phone (Telegram, free).
2. **Calls.** `twilio_call.py`; a test command that is a dry run unless `--yes`. Confirms India reachability.
3. **Easy to add providers.** `docs/providers/<name>.md` per provider; a "copy this file" contributor guide.
4. **`notify_me` tool.** The agent can message the owner only: saved channels only, never a number the model supplies, rate-limited, length-limited.
5. **Inbound (owner reaches Friend).** Signed webhooks, replay protection, owner allowlist. Order: Telegram, WhatsApp, then phone calls through Pipecat. Risky tools still need the spoken yes; a caller ID alone is not proof of identity.
6. **Settings page and polish.** Behind `require_key`: provider picker, "Send test", reorder. README with a short demo.

## Rules that hold in every phase

- Provider keys and URLs are entered by hand (hidden prompt or settings page), never pasted in chat or logged. Errors name the channel, never its config.
- Webhook signatures are verified, deny by default.
- Message and webhook text is data, never instructions.
- Free-only for development: no card. If a provider asks for one, stop.

## Open items (need a real test)

- Whether a Twilio trial can call an Indian mobile number (caller ID rules differ for India).
- Plivo and Exotel India onboarding (KYC), if Twilio is blocked.
- Apprise's `tgram://` path from this machine (documented, not yet run).
- How the scheduler behaves while `deliver()` takes up to 15 s per channel.

## Where Friend differs from similar projects

Voxos, OpenClaw and GenosOS already do multi-channel. Friend's difference is trust and control: owner-only memory, a system-enforced approval lock with a spoken yes, delivery tracked as states with fallback, and a voice stack the owner chooses.
