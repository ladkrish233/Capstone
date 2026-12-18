# MCP with Pydantic AI 2.68 and Pydantic AI Harness 0.68

**Research checked:** 2026-12-17
**Target:** "Friend" personal voice assistant (FastAPI, Pipecat, Postgres, pydantic-ai `Agent` with capabilities in `app/harness/capabilities.py`, tools classified by `TOOL_EFFECTS` read/write, secret-redacting guardrails, free-only, no card).
**Scope:** How the installed versions talk to MCP servers, how harness capabilities interact with MCP tools, security, and a small shortlist of first-party servers. Reading note only; no project code is changed.
**Second pass:** section 9 re-checks every open item on 2026-12-17, several by running code. Where section 9 differs from sections 2-8, section 9 wins.
**Evidence rule:** Primary sources only: pydantic.dev/docs/ai, the pydantic-ai monorepo (harness lives under `src/pydantic_ai_harness`), PyPI release pages, modelcontextprotocol.io spec, the official servers repo. Tags used on each fact:
- **[installed]** verified 2026-12-17 by installing `pydantic-ai==2.68.0` and `pydantic-ai-harness==0.68.0` in a throwaway venv (`/home/claude/mcp_check`, Python 3.13, fastmcp-slim 4.2.10, mcp 2.3.0) and reading the installed source, README files and signatures; some also by running a tiny in-process or stdio FastMCP server against `TestModel`.
- **[doc, paraphrase]** the WebFetch tool returns a summary, not raw text, so these are paraphrases of the cited page.
Anything with no primary source is only in the last section. No keys appear here.

## 1. Executive summary

1. In 2.68 the old classes are gone. `MCPServerStdio`, `MCPServerSSE`, `MCPServerStreamableHTTP`, `MCPServerHTTP` and `load_mcp_servers` are listed as removed and raise a pointer to `MCPToolset` / `load_mcp_toolsets`. There is no `FastMCPToolset` class; `MCPToolset` is itself built on the FastMCP `Client`. [installed: `pydantic_ai/mcp.py`, bottom `_REMOVED_IN_V2`]
2. `MCPToolset(client, ...)` is one toolset class for every transport. It takes a URL, a script path, a FastMCP transport, a pre-built `fastmcp.Client`, or an in-process `FastMCP` server. [installed + doc, paraphrase]
3. Agents open MCP connections with `async with agent:` (or per run automatically). `agent.run_mcp_servers()` does not exist in 2.68; I grepped for it. [installed]
4. Harness 0.68 has no generic MCP capability. Core `pydantic_ai.capabilities.MCP` is the capability; harness only ships a few capabilities that wrap specific hosted MCP servers (e.g. `GoogleWorkspace`, `DayAI`) using shared helpers in `pydantic_ai_harness/_mcp.py`. [installed]
5. Pydantic AI has no `agent.to_mcp()`. The documented way to serve an agent over MCP is wrapping it in a FastMCP server tool. [installed grep + doc, paraphrase]
6. Safety for this project reduces to: prefix + filter the toolset, `approval_required` for every tool not annotated `readOnlyHint`, a `ToolGuardrail(result_guard=...)` over results, `include_instructions=False`, and only trusted servers.

## 2. Connecting to MCP servers in 2.68

Source: [MCP client docs](https://pydantic.dev/docs/ai/mcp/client/) (checked 2026-12-17, paraphrase) and [API reference](https://pydantic.dev/docs/ai/api/pydantic-ai/mcp/) (not read), plus installed source `pydantic_ai/mcp.py` [installed].

**Constructor [installed].** `MCPToolset(client, *, id, max_retries, tool_error_behavior='retry', process_tool_call, prefer_tasks=True, cache_tools=True, cache_resources=True, cache_prompts=True, include_instructions=False, include_return_schema, sampling_model, sampling_handler, elicitation_handler, log_handler, log_level, progress_handler, message_handler, client_info, init_timeout, read_timeout, roots, auth, verify, headers, http_client)`.

**Transport choice [doc, paraphrase].** A URL means Streamable HTTP, or SSE if the path ends in `/sse` (source confirms the SSE switch via `infer_transport_type_from_url`). A script path means stdio. For a precise stdio command, pass a FastMCP `StdioTransport(command, args, env=, cwd=)`. [installed]

**Attach to an Agent [installed, ran].** `Agent(model, toolsets=[toolset])`. Also possible through the core capability `pydantic_ai.capabilities.MCP(url=..., local=..., id=, authorization_token=, headers=, allowed_tools=[...], tool_prefix=, include_instructions=True, defer_loading=False)`. Note the capability defaults `include_instructions=True`, the toolset defaults to `False`.

**Config file [installed].** `load_mcp_toolsets(path)` reads Claude-Desktop-shaped `mcpServers` JSON (`command/args/env/cwd` or `url/headers`), expands `${VAR}` and `${VAR:-default}`, and returns toolsets each already `.prefixed(<server name>)`. Unknown keys such as `disabled` are ignored, not honoured.

**Lifecycle [installed].** `Agent.__aenter__` starts every registered `MCPToolset` and enters the model; it is a no-op if already entered. The docs say connections otherwise open at the start of each run, and `async with toolset:` also works. A stdio subprocess stays alive between runs by default and `keep_alive=False` on the transport stops it on close [doc, paraphrase]. For a FastAPI app the natural shape is one `async with agent:` in the lifespan, so the stdio server is started once, not per request.

**Name prefixing [installed, ran].** `toolset.prefixed('demo')` gives `demo_<tool>`; with a one-tool filter the model saw only `demo_now`. `MCP(tool_prefix=...)` does the same; `tool_prefix=True` needs an explicit `id`.

**Timeouts [installed].** Defaults resolve to `init_timeout=5` seconds and `read_timeout=5*60` seconds. The docs page has no timeouts section [doc, paraphrase]. Second pass (ran): `read_timeout` also bounds a single tool call (a 5 s tool with `read_timeout=2` returned the text "Request 'tools/call' timed out" to the model as a tool result), while `Agent(tool_timeout=...)` did NOT bound the MCP tool. Use `read_timeout` for MCP; the server-side work keeps running.

**Tool errors [installed].** `tool_error_behavior`: `'retry'` (default, raises `ModelRetry`), `'failed'` (`ToolFailed`, model sees the error), `'error'` (propagates `ToolError`). `max_retries=None` inherits the agent's.

**Caching [installed].** Tool, resource and prompt lists are cached and invalidated on the server's `list_changed` notifications.

Minimal patterns (read-only examples):

```python
# stdio (a local server you trust)
from fastmcp.client.transports import StdioTransport
from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset
fs = MCPToolset(StdioTransport("uvx", ["mcp-server-fetch"]), id="fetch").prefixed("fetch")
agent = Agent("openai:gpt-5", toolsets=[fs])
async with agent:            # start once, e.g. in FastAPI lifespan
    await agent.run("fetch example.com")
```

```python
# remote Streamable HTTP with a bearer token read from env, not hard-coded
import os
ts = MCPToolset("https://example.test/mcp", id="remote", auth=os.environ["REMOTE_MCP_TOKEN"])
```

## 3. Harness 0.68 and MCP

Source: PyPI [pydantic-ai-harness 0.68.0](https://pypi.org/project/pydantic-ai-harness/0.68.0/), harness docs [pydantic.dev/docs/ai/harness](https://pydantic.dev/docs/ai/harness/) (not fetched; the package READMEs I read are the same text) and source under [github.com/pydantic/pydantic-ai `src/pydantic_ai_harness`](https://github.com/pydantic/pydantic-ai/tree/main/src/pydantic_ai_harness/pydantic_ai_harness/) (checked 2026-12-17).

- **No `MCP` capability in harness.** `pydantic_ai_harness/__init__.py` exports only deprecation/warning names at top level; the MCP piece is `_mcp.py`, "shared helpers for capabilities that connect to hosted MCP servers": `credential`, `per_run_connection`, `hosted_toolset`, `prefixed_toolset`, `is_read_only`, `read_only_toolset`. [installed]
- **Wrapping capabilities that exist:** `GoogleWorkspace` (hosted Gmail, Drive, Docs, Sheets, Slides, Calendar, Chat, People endpoints under `*.googleapis.com/mcp/v1`; OAuth token via env or `auth=`; its README says it exposes every tool including send/change/delete, limited only by the token's OAuth scopes) and `DayAI` (paid tier, so unsuitable). [installed README]
  **Decision for Friend (owner, 2026-12-17):** Google is already covered by this harness capability, so do not wire a separate Google MCP server by hand. Not adopted yet; see section 10.
- **Read-only filter.** `is_read_only` keeps a tool only if its MCP `annotations` contain `readOnlyHint: True`, and warns with `MCPReadOnlyNoToolsWarning` if that removes every tool. This is the project-native way to classify MCP tools as "read". [installed]
- **`ToolApproval` does not exist** as a name in 0.68 or core 2.68 (grep). The real mechanisms are: `toolset.approval_required(func)` (core, ran), `ApprovalRequired` exception, `DeferredToolRequests` output, and the `HandleDeferredToolCalls` capability. [installed]
- **`Permissions` (harness) does not gate MCP tools.** Its README says it checks `FileSystem` writes and `Shell` commands; "every other tool runs in every mode" and should be gated with `requires_approval=True`, `ToolGuardrail` or `ToolCallJudge`. [installed README]
- **`ToolGuardrail`** (`guard` on arguments, `result_guard` on return, optional `tools=[names]` filter) works on any tool including MCP tools: its docstring lists "MCP server responses" as untrusted content it can screen. Outcomes: allow, block (`SkipToolExecution`), replace/redact, retry (`ModelRetry`), approve (`ApprovalRequired`). A helper `for_tool_result_text(redact_secrets)` exists for text results. This is the right hook for the project's redacting guardrails. [installed]
- **Other relevant capabilities in 0.68 [installed names]:** `PromptInjectionDefender` (pattern checks on returned local tool results, optional ML extra; passes through unless `block_high_risk=True`), `ToolCallJudge`, `ApprovalReviewer`, `ToolOutputLimits`, `CodeMode` (its README says MCP tool definitions are trusted operator config; connect only trusted servers).
- **ModelFallback** is core (`pydantic_ai.capabilities.ModelFallback`), not harness. I found nothing tying it to MCP; it switches models, MCP tools stay on the agent's toolsets. Whether a fallback model re-sees partial tool results is not checked. [installed name only]
- **Project `TOOL_EFFECTS`.** `app/agent/builder.py` marks tools with `Tool(fn, metadata={"effect": ...})`. MCP tools carry `metadata['annotations']` from the server (ran: `readOnlyHint` was visible in `ToolDefinition.metadata`), so one filter function can classify both kinds. [installed, ran]

## 4. Pydantic AI as an MCP server

- `Agent.to_mcp` and `to_fastmcp` do not exist in 2.68 (grep of `pydantic_ai` found only `to_web`). [installed]
- Documented pattern: a `FastMCP` server with a `@server.tool()` that awaits `agent.run(...)`, served with `server.run()` over stdio. [doc, paraphrase] [MCP server page](https://pydantic.dev/docs/ai/mcp/server/) (checked 2026-12-17)
- A variant uses `MCPSamplingModel(session=ctx.session)` so the agent's LLM calls route back through the connected client; the page says that fails with `NoBackChannelError` on the 2026-07-28 protocol. `MCPSamplingModel` exists in `pydantic_ai/models/mcp_sampling.py`. [doc, paraphrase + installed]
- For Friend this is optional; nothing requires exposing the assistant as an MCP server.

## 5. Sampling, elicitation, resources, prompts

Source: [MCP client docs](https://pydantic.dev/docs/ai/mcp/client/) (paraphrase) and installed `mcp.py`; spec pages [sampling](https://modelcontextprotocol.io/specification/2025-06-18/client/sampling) and [elicitation](https://modelcontextprotocol.io/specification/2025-06-18/client/elicitation) were not fetched (checked only the tools page).

| Feature | Support in `MCPToolset` | Notes |
|---|---|---|
| Sampling | Yes: `sampling_model=` or `sampling_handler=` (mutually exclusive), or `agent.set_mcp_sampling_model(model)` | Counts toward run usage [doc, paraphrase]. Docs warn mid-call sampling fails with `NoBackChannelError` on FastMCP 4's default protocol; legacy-mode client is the workaround. |
| Elicitation | Yes: `elicitation_handler=` | Responses accept/decline/cancel; flat schemas only [doc, paraphrase]. |
| Resources | Yes: `list_resources()`, `list_resource_templates()`, `read_resource(uri)` | Not sent to the model automatically [doc, paraphrase]. |
| Prompts | Yes in source: `list_prompts()`, `get_prompt(name, arguments)` | The docs page does not document them [doc, paraphrase]; ran `list_prompts()` on a server with none: returned `[]`. |
| Roots, logging, progress | `roots=`, `log_handler`, `log_level`, `progress_handler` | [installed] |
| Tasks (SEP-1686) | `prefer_tasks=True` default | No effect on FastMCP 4 servers [installed docstring]. |

Voice relevance: sampling lets an untrusted server spend the user's model quota; leave it unset (default) unless a server needs it.

## 6. Security

1. **Tool-result prompt injection.** The spec says clients SHOULD validate tool results before passing them to the LLM and show tool inputs to the user; servers MUST sanitize outputs. [Tools spec 2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) (checked 2026-12-17, paraphrase). In Pydantic AI, screen results with `ToolGuardrail(result_guard=...)` and optionally `PromptInjectionDefender`. The defender is detection by pattern or ML, not a guarantee. [installed README]
2. **Annotations are untrusted.** The spec says clients MUST treat tool annotations as untrusted unless the server is trusted. So `readOnlyHint` is a convenience filter for trusted servers only, never a security boundary. [spec, paraphrase]
3. **Allow/deny per tool.** `toolset.filtered(lambda ctx, td: td.name in ALLOW)` or `MCP(allowed_tools=[...])` (matches the server's own names, applied before prefix). Ran: a filter removed `demo_add`, the model saw only `demo_now`. Combine with `.prefixed()` so a server cannot shadow a native tool. [installed, ran]
4. **Approval for side-effecting tools.** `toolset.approval_required(func)` with a function of `(ctx, tool_def, args)`; ran with stdio: a tool without `readOnlyHint` produced `DeferredToolRequests` and did not execute. Handle the request with `HandleDeferredToolCalls`, or return it to the user (for voice: read back the action and wait for a spoken yes). [installed, ran]
5. **Server instructions.** `include_instructions` is off by default on the toolset because the server's text reaches the model "with the same authority" as your own instructions; the `MCP` capability defaults it to `True`, so set it to `False` explicitly. [installed docstrings]
6. **Secrets for stdio.** Pass credentials only through `StdioTransport(env={...})` built from the process environment; the child process otherwise does not need your other secrets. `load_mcp_toolsets` expands `${VAR}` from any environment variable, so only load config files you control (docs say the same). [installed + doc, paraphrase] Second pass (ran): a stdio child does NOT inherit parent env vars by default (an unset variable came back `<unset>`); pass what it needs through `env=`. The exact safe-variable list was not enumerated.
7. **Per-user auth.** Passing `auth`/`headers` as a function of the run context gives each run its own session; a shared toolset otherwise connects with one identity. For a single-owner assistant this matters little. [installed docstring]
8. **Trust.** The official servers repo calls its servers "reference implementations" and "educational examples", not production-ready; evaluate your own threat model. [servers repo](https://github.com/modelcontextprotocol/servers) (checked 2026-12-17, paraphrase)
9. **Project guardrails already redact secrets.** Put them as `ToolGuardrail(result_guard=...)` so MCP results are redacted before the model sees them, and as `guard` so arguments to MCP tools cannot carry secrets out.

Pattern (approval + prefix + allow-list, <=15 lines):

```python
READ_TOOLS = {"fetch", "get_current_time"}          # names as the server defines them
def needs_ok(ctx, td, args):                         # ask for anything not annotated read-only
    return not ((td.metadata or {}).get("annotations") or {}).get("readOnlyHint")
ts = (MCPToolset(StdioTransport("uvx", ["mcp-server-fetch"]), id="fetch",
                 include_instructions=False)
      .filtered(lambda ctx, td: td.name in READ_TOOLS)
      .prefixed("mcp")
      .approval_required(needs_ok))
agent = Agent(model, toolsets=[ts], capabilities=[ToolGuardrail(result_guard=redact)],
              output_type=[str, DeferredToolRequests])
```

## 7. Free, first-party MCP servers worth considering

Source for the list and commands: [modelcontextprotocol/servers README](https://github.com/modelcontextprotocol/servers) (checked 2026-12-17, paraphrase; fetched copy was dated 2026-11-11). All are stdio-only except Everything. The page calls them reference implementations.

| Server | Command (from the page) | Usefulness | Risk |
|---|---|---|---|
| Fetch | `uvx mcp-server-fetch` | Read a URL as text | Server-side fetch of any URL the model picks (SSRF, injected page text). Keep read-only, redact results. |
| Filesystem | `npx -y @modelcontextprotocol/server-filesystem /allowed/dir` | Notes folder access | Includes write tools; give one narrow directory and approve writes. |
| Git | `uvx mcp-server-git` | Repo inspection | Write tools (commit etc.) need approval; commit messages are untrusted text. |
| Memory | `npx -y @modelcontextprotocol/server-memory` | Knowledge-graph memory | Overlaps the project's Postgres memory; two sources of truth. |
| Time | page gives no package or command | Time/timezone | Unverified; Python `zoneinfo` makes it unnecessary. |
| Google Calendar | not in the reference list (archived list names Google Drive, Slack, GitHub etc., not Calendar) | | Google serves hosted `calendarmcp.googleapis.com/mcp/v1` (URL seen in harness `GoogleWorkspace` source); pricing and free-tier terms not read. See project note `google-workspace-integration.md`. |

`npx` needs Node; `uvx` needs uv. Neither was run here.

## 8. Minimal wiring sketch for Friend

```python
caps = [ToolGuardrail(guard=no_secret_args, result_guard=redact_result)]   # existing guardrails
ts = [t.prefixed(n).approval_required(needs_ok) for n, t in servers.items()]  # servers: your trusted dict
agent = Agent(model, toolsets=ts, capabilities=caps, output_type=[str, DeferredToolRequests])
```

Open design point: `DeferredToolRequests` ends the run; the voice layer must ask the user, then resume with approvals. See `handle-deferred-tool-calls` capability docs.

## 9. Second pass: open items re-checked (2026-12-17)

Method: run in the same throwaway venv (pydantic-ai 2.68.0, pydantic-ai-harness 0.68.0, fastmcp-slim 4.2.10, mcp 2.3.0) with FunctionModel/TestModel and a local FastMCP stdio server; no keys, no network model calls. `stackone-defender` was installed in the venv only for item 9. WebFetch returns summaries, so doc quotes are paraphrases and some pages came from stored copies dated Oct 2026.

### 9.1 Verified by running code

| Item | Result |
|---|---|
| Stdio env | Default `keep_alive` is True (source). The child did not see a parent env var; it saw it only when passed via `env=` |
| Timeouts | `read_timeout=2` cut a 5 s MCP tool call (error text returned to the model). `Agent(tool_timeout=1)` did not stop it. Not tested over HTTP transport |
| `ModelFallback` + MCP | Primary raised `ModelAPIError` after a tool call; the run finished on the fallback model with the MCP tools still listed. Single stdio server, one session only |
| Approval and resume | `approval_required` MCP tool gave `DeferredToolRequests` without running. Resume with `message_history` plus `DeferredToolResults(approvals={id: True})` ran it; `ToolDenied` did not. Same process only |
| `PromptInjectionDefender` | MCP results do pass through it. Defaults: result passed unchanged but flagged "critical". `block_high_risk=True`: result withheld. Needs the `prompt-injection-defender` extra (else ImportError). Only the pattern tier was run |
| `defer_loading` | With True the model sees only a `load_capability` tool until it loads the capability |

### 9.2 Verified from docs or source (paraphrase where noted)

- Deferred tools doc (paraphrase): resume is a new run with `message_history` (or a conversation) plus `deferred_tool_results`; store the conversation; approved calls may re-run if state is not saved, so use idempotency keys. [Deferred tools](https://pydantic.dev/docs/ai/tools-toolsets/deferred-tools/)
- MCP overview (paraphrase): the `MCP` capability is the recommended entry; `native=True` opts into provider-side MCP with a local fallback. [MCP overview](https://pydantic.dev/docs/ai/mcp/overview/)
- MCP spec 2025-11-25 (paraphrase): sampling needs a declared capability and should have a human able to deny; elicitation form mode must not request passwords or keys; authorization is optional, applies to HTTP transports, and stdio takes credentials from the environment. [Sampling](https://modelcontextprotocol.io/specification/2025-11-25/client/sampling) · [Elicitation](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation) · [Authorization](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)
- `set_mcp_sampling_model(model=None)` sets the sampling model on every `MCPToolset` of the agent (source only; not run).
- `MCP(native=True)` needs `url=`, advertises the URL to the model provider (which then connects to it, with any token), and falls back to local if the model lacks support (source only; `TestModel` rejects it).
- Reference server versions (page text): `mcp-server-fetch` and `mcp-server-git` 2026.12.11 on PyPI; `@modelcontextprotocol/server-filesystem` 2.4.3 on the npm registry; `@modelcontextprotocol/server-memory` shows 2025.4.25 with no deprecation notice.
- Google hosted Calendar MCP (paraphrase): endpoint `calendarmcp.googleapis.com/mcp/v1`, scopes include `calendar.events.readonly`; needs a Google Cloud project, OAuth consent screen and web OAuth client. [Google MCP setup](https://developers.google.com/workspace/guides/configure-mcp-servers)

### 9.3 Corrections to earlier sections

- The claim that sampling fails with `NoBackChannelError` on FastMCP 4's default protocol is **not confirmed**: that name appears only in a FastMCP server ping middleware, not in Pydantic AI, and sampling end to end was not run. Treat the claim as unverified.
- The guardrails docs page does not describe `PromptInjectionDefender`; its behaviour here comes from running the package.

### 9.4 Still not documented or not settled

- Harness `capabilities/mcp` docs page (fetch failed), harness index and toolsets pages, the Prompt Injection Defender docs page.
- MCP spec pages for resources, prompts and transports.
- Time server: no first-party install command found. Google Calendar: no pricing or free-only statement on the page; its listed redirect URIs name only two other clients, so OAuth from a custom client is open.
- The `npmjs.com` pages did not load; the `server-memory` version looks stale next to filesystem's 2.x scheme.
- Semantic-tier injection detection quality; provider-native MCP against a real provider; HTTP-transport timeouts.

### 9.5 Needs a real test

| # | Test | What it settles |
|---|---|---|
| 1 | Save the conversation, restart the process and the stdio server, then resume with approvals | Whether approval resume survives a restart or long idle gap (voice session case) |
| 2 | Server tool that calls sampling, against `MCPToolset` | Whether sampling works end to end and whether `NoBackChannelError` occurs |
| 3 | `npm view @modelcontextprotocol/server-memory version` | The real current memory-server version |
| 4 | Google OAuth from a non-claude.ai client, then check billing and quota | Whether hosted Calendar MCP fits the free-only rule |
| 5 | `MCP(native=True)` with a real provider model | What actually leaves your machine |

## 10. Decision: Google Workspace for Friend (2026-12-17)

- **Use the harness `GoogleWorkspace` capability, not a hand-built Google MCP setup.** Source: installed README, section 3.
- **Status: deferred.** Calendar is a later item. Nothing is adopted or wired yet.
- **If adopted:** grant only `calendar.events.readonly`; add approval for any tool not marked `readOnlyHint` (section 6, item 4); wrap results with the project's `ToolGuardrail(result_guard=...)` because mail and calendar text is untrusted (section 6, item 1); remember the capability exposes every tool, limited only by the OAuth scopes.
- **Open before adopting** (section 9.4 and 9.5): free-only fit (no pricing on Google's setup page), and whether OAuth works from a custom client (the page's redirect URIs name only two other clients).
- **Single test that settles it:** one OAuth login with the read-only Calendar scope from your own app, then one `list events` call, then check billing and quota in the Google Cloud console.
