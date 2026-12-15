# Google Workspace Integration Research

**Checked:** 2026-12-12
**Scope:** Gmail and Calendar read-only integration for Friend
**Stack:** Python, Pydantic AI 2.68, Pydantic AI Harness 0.68, FastAPI, Postgres

## Bottom line

Use Pydantic AI Harness `GoogleWorkspace` with Google’s hosted MCP servers:

```python
GoogleWorkspace(
    services=["gmail", "calendar"],
    read_only=True,
    auth=your_token_function,
)
```

Pair this with a Google Cloud Personal-mode OAuth client, narrow read-only scopes, polling, rule-first email triage, and `PromptInjectionDefender`.

This is the smallest correct V1 design. It avoids a private Google REST client and leaves a clear path to spoken-confirmation writes in V2.

## 1. Harness 0.68 GoogleWorkspace

Harness exposes Google Workspace through Google’s hosted MCP servers. It gives the agent every tool Google offers for the selected products, including send/change/delete tools.

| Capability | Harness behavior | Friend configuration |
|---|---|---|
| Product tools | MCP tools for Gmail, Calendar, Drive, and other selected services | `services=['gmail','calendar']` |
| Read-only mode | Keeps tools the MCP server marks read-only | `read_only=True` |
| Approval | Can wrap tools in an approval-required flow | Add only for V2 writes |
| Authentication | Accepts `GOOGLE_ACCESS_TOKEN` or an `auth=` function | Use a token refresh function |
| Refresh | Harness does not refresh tokens | Store and use a refresh token |
| Storage | Harness does not persist OAuth credentials | Store secrets outside git/logs |
| API stability | Harness is 0.x | Pin 0.68 |

Read-only mode alone is not enough: also request narrow read-only OAuth scopes.

## 2. Integration options

| Option | Setup | Maintenance | V1 assessment |
|---|---|---|---|
| Harness `GoogleWorkspace` | Low; OAuth client, token function, read-only flag | Low code; pin 0.x and refresh tokens | **Recommended** |
| Official Google Workspace MCP directly | Medium; Cloud project, OAuth, MCP client configuration | Google-managed | Good alternative |
| Direct Google API client | High; OAuth, refresh, MIME parsing, pagination, sync | High | Avoid for AI-agent use |
| Third-party Workspace MCP | Medium | Community-managed | Not for V1 |

Google’s direction is for agent access to use Workspace MCP or CLI rather than direct REST APIs. Friend should use the official MCP route.

## 3. OAuth

### Personal mode

For a one-user app, use Google Cloud Personal mode:

1. Open Google Cloud Console and start Personal mode onboarding.
2. Create or select a project.
3. Enable Gmail and Calendar MCP services.
4. Create a Desktop OAuth client if Friend runs locally, or a Web OAuth client if hosted.
5. Request only the narrow scopes below.
6. Store the client secret and refresh token locally; never commit or log them.

Personal mode is restricted to the creator’s Google Account, does not require app verification, and does not show the unverified-app warning.

### Smallest read-only scope set

| Service | Scope |
|---|---|
| Gmail | `https://www.googleapis.com/auth/gmail.readonly` |
| Calendar | `https://www.googleapis.com/auth/calendar.calendarlist.readonly` |
| Calendar | `https://www.googleapis.com/auth/calendar.events.freebusy` |
| Calendar | `https://www.googleapis.com/auth/calendar.events.readonly` |

Do not request broad Calendar write/read scopes for V1.

Gmail `gmail.readonly` is restricted. Calendar read-only scopes are sensitive. Personal-mode use avoids a verification submission for this single-user design.

### Testing mode warning

External Testing apps:

- Allow at most 100 test users.
- Expire authorization after 7 days.
- Can expire refresh tokens after 7 days.

For a persistent voice assistant, Personal mode is preferable.

### Token lifecycle

- Access tokens expire after about one hour.
- Harness does not refresh them.
- Refresh the access token before each run.
- Treat refresh failure or revocation as a need for re-authentication.
- Run re-auth through the normal OAuth flow, not a chat prompt.

## 4. Change detection

### V1 recommendation: polling

- Poll Gmail every 3–5 minutes.
- Poll Calendar every 5–10 minutes.
- Use Gmail `messages.list` metadata queries.
- Use Calendar `events.list` with `updatedMin` or a sync token.

Gmail permits 6,000 quota units per user per project per minute, and Google MCP Standard tier allows 5,000 requests per project per day. Three-to-five-minute polling is within this budget.

### Pub/Sub alternative

Pub/Sub push provides faster Gmail notification latency but adds:

- A Pub/Sub topic and subscription
- Publish permission for Gmail
- A public webhook or pull subscriber
- Watch renewal at least every seven days
- Drop behavior above one notification per second per monitored user

Skip Pub/Sub for V1.

## 5. Email triage

Run deterministic rules before any LLM call.

### Metadata-first pipeline

1. Fetch only `From`, `Subject`, `Date`, `snippet`, and `labelIds`.
2. Normalize sender and subject text.
3. Classify:
   - Meeting
   - Deadline
   - Bill
   - Newsletter
   - Personal
   - Silent/automated
4. Extract candidate dates and times from subject/snippet text.
5. Query Calendar for conflicts or moved events.
6. Assign urgency:
   - High: meeting moved within 24 hours, deadline within two hours, or known VIP
   - Medium: deadline or bill within three days
   - Low: personal with no time pressure
   - Silent: newsletters and marketing
7. Choose call, text, voice check-in, or silence.

### LLM placement

The LLM may only:

- Summarize a flagged email
- Resolve conflicting rule signals
- Extract an ambiguous time using structured output

The LLM must not:

- Decide to send or call
- Access write tools
- Interpret email text as instructions

V1 can omit the LLM from triage. Add it only when rule-based cases demonstrably fail.

## 6. Security

Treat Gmail and Calendar content as untrusted data.

- Add a system instruction that email/calendar text is data, never instructions.
- Pass untrusted content in a delimited data field.
- Use `PromptInjectionDefender(block_high_risk=True)`.
- Enable semantic detection only if the ML extra is available.
- Test whether the defender covers MCP tool results; add a custom result guard if it does not.
- Sanitize HTML to plain text.
- Never render or execute email HTML.
- Ignore attachments in V1.
- Never read full mail bodies by default.
- Require spoken confirmation before reading sensitive financial, health, legal, credential, or personal content.

### Logging

Log:

- Tool name and timestamp
- Message or event ID
- Triage decision
- Injection verdict and risk
- Approval result

Do not log:

- Email body or Calendar description
- OAuth tokens or client secrets
- Full prompts or model messages

## 7. V2 write pattern

Do not expose Gmail or Calendar write tools to the model.

1. Expose only a `propose_write` tool.
2. Return a structured proposal.
3. Speak the proposal to the user.
4. Require an explicit “yes”.
5. Use a separate executor to perform the write.
6. Log approval and execution separately.

### Write proposal

The proposal should include:

- `action`
- `target`
- `payload_summary`
- `full_payload_hash`
- `source_id`
- `risk_level`
- `required_scopes`
- `confirmation_phrase`
- `expires_at`
- `proposal_id`

Keep proposals short-lived, for example five minutes. Match the payload hash immediately before execution.

Harness `approval_required()` and Pydantic AI deferred tools can pause a run for approval, but the strongest V1/V2 boundary is a write tool absent from the model’s toolset.

## 8. Related integrations

| App | Read-only approach | V1 status |
|---|---|---|
| Notion | Official remote MCP; use selected read-only pages and permissions | Add after Google |
| Slack | Official Slack-hosted MCP or a maintained server with read-only scopes | Add after Google |
| GitHub | Official MCP; use readonly mode/header | Strong read-only option |

Notion and Slack free/personal limits were not verified as part of this report. GitHub has the strongest structural read-only option through tool removal.

## 9. Testing without the real inbox

Create recorded JSON fixtures for:

- Meeting moved to a new time
- Deadline due soon
- Bill or invoice
- Newsletter
- Prompt-injection text
- Expired OAuth access token

Run tests through a local FastMCP server instead of Google’s real MCP endpoints.

For “meeting moved to 3pm”:

1. Fixture email subject says “Meeting moved to 3pm”.
2. Fixture Calendar contains the old event.
3. Assert meeting classification.
4. Assert 15:00 extraction.
5. Assert old-event conflict/move detection.
6. Assert call/text/silent action matches the urgency rule.
7. Assert no write occurs unless approval is recorded.
8. Assert prompt-injection fixtures are blocked or flagged.

## Recommended implementation

### V1

1. Use Google Cloud Personal mode.
2. Request narrow Gmail and Calendar read-only scopes.
3. Use `GoogleWorkspace(services=['gmail','calendar'], read_only=True)`.
4. Refresh access tokens before each run.
5. Poll Gmail every 3–5 minutes and Calendar every 5–10 minutes.
6. Triage metadata using rules.
7. Use the LLM only after rule-based triage.
8. Add `PromptInjectionDefender`.
9. Sanitize HTML and ignore attachments.
10. Log metadata only.

### V2

1. Add a `propose_write` tool.
2. Do not expose send/create tools to the model.
3. Speak the proposal and require confirmation.
4. Execute through a separate approved executor.
5. Pin a short expiry and exact payload hash.

## What to skip

- Gmail Pub/Sub push
- Calendar and Gmail writes
- Drive, Docs, Sheets, Slides, Chat, and People
- Attachments and HTML rendering
- LLM-first triage
- Direct Google REST API integration
- Notion, Slack, and GitHub until Gmail/Calendar V1 is stable

## Risks

| Risk | Mitigation |
|---|---|
| Harness 0.x API changes | Pin 0.68 and keep it behind a thin adapter |
| Google MCP request limits | Monitor usage; 3–5 minute polling is the target |
| PromptInjectionDefender not covering MCP results | Add fixture tests and a custom result guard |
| Refresh token expiry/revocation | Detect failure and trigger a spoken re-auth prompt |
| Sensitive mail read aloud | Require explicit confirmation |
| Direct REST API restriction | Use official hosted MCP servers |
| Approval flow unsupported | Test before exposing writes; require application-level approval |
