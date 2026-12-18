# Swarm Architecture and Dynamic Subagents with Pydantic AI 2.68 and Pydantic AI Harness 0.68

**Research checked:** 2026-12-17
**Target:** personal voice assistant "Friend" (FastAPI, Pipecat voice with tight latency, Postgres, one main agent with tools); free-only; safety rules: only the user's own words create memory facts, tool outputs and subagent reports are data not instructions, no agent delete tool, guardrails and `UsageLimits`.
**Scope:** what "swarm" means in each primary source, what Pydantic AI 2.68 and pydantic-ai-harness 0.68 provide for delegation and runtime-created subagents, risks, and one recommendation. Reading sketches only; the user types his own code.
**Second pass:** section 9 re-checks every open item on 2026-12-17, most by running code. Where section 9 differs from sections 1-8, section 9 wins. Pin the harness version: PyPI now has 0.82.0 and its names differ from 0.68 (see 9.3).
**Evidence rule:** Primary sources only: ai.pydantic.dev / pydantic.dev docs, `github.com/pydantic/pydantic-ai(-harness)`, `github.com/openai/swarm`, anthropic.com engineering posts. Facts marked **[installed]** were read from source or docstrings of `pydantic-ai==2.68.0` and `pydantic-ai-harness==0.68.0` installed in a throwaway venv (`/home/claude/swarm_check`), or shown by a sandbox run (section 7). Facts marked **[web, paraphrase]** come from WebFetch, which returns a model summary and not raw text, so wording is a paraphrase. Anything with no primary source is in "Unverified / open questions". Every link was checked 2026-12-17.

## 1. Executive summary

1. "Swarm" is not one thing. In OpenAI's Swarm repo it means a tiny loop where one active agent can hand the conversation to another (handoff). Anthropic's two posts never use the word; their multi-agent pattern is orchestrator-workers, a different shape (a lead delegates and stays in charge).
2. Pydantic AI core does not use the word swarm either. Its multi-agent page lists five levels: single agent, agent delegation, programmatic hand-off, graph-based control flow, deep agents.
3. pydantic-ai-harness 0.68 has a real subagent capability: `SubAgents` with `SubAgent` entries, one `delegate_task(agent_name, task)` tool, per-delegate `usage_limits`, `timeout_seconds`, `max_calls`, a `max_depth` (default 3), a model menu, and optional `TaskControl` for background tasks.
4. Dynamic subagents exist in the harness: `SubAgents(dynamic_agents=DynamicAgents(models=[...], max_agents=5, factory=...))` gives the model a `create_agent(name, description, instructions, model=None)` tool. A created agent has **no tools** unless your `factory` gives it some. Verified in a sandbox run.
5. Usage is shared with the parent by default (`forward_usage=True`), so a top-level `UsageLimits` bounds the whole tree. Per-delegate `usage_limits` isolates that delegate and returns a soft steering message when hit.
6. Harness reports and questions from background tasks arrive wrapped as `<task_output>` / `<task_question>` data on the user channel, with instructions telling the model they are untrusted. This matches Friend's rule, but it is a model-level defence only.
7. For Friend: do NOT put any subagent in the voice path. Use one orchestrator (the main agent) plus a small allowlisted set of static workers, run in a background task, with `max_calls`, `timeout_seconds`, a model menu limited to free models. Treat `DynamicAgents` as optional later, with a custom `factory` that forces tools to none or a fixed read-only set.

## 2. What "swarm" means, source by source

**2.1 OpenAI Swarm (`github.com/openai/swarm`).** **[web, paraphrase]** The README describes Swarm as an experimental, educational framework for lightweight multi-agent orchestration. Two primitives: agents (instructions plus tools) and handoffs (an agent passes the conversation to another). A loop gets a completion, runs tool calls, switches agent if a tool returned one, and ends when no new calls are made. It keeps no state between calls. The README says it has been replaced by the OpenAI Agents SDK, recommended for production. [openai/swarm](https://github.com/openai/swarm) (checked 2026-12-17)

**2.2 OpenAI Agents SDK.** **[web, paraphrase]** Handoffs are listed as a core concept, next to "agents as tools"; they delegate work to other agents for specific tasks. [openai-agents-python](https://github.com/openai/openai-agents-python) (checked 2026-12-17). Detailed handoff semantics (does the new agent see the whole history) are on a docs page I did not read; see Unverified.

**2.3 Anthropic "Building effective agents".** **[web, paraphrase]** Separates workflows (LLMs and tools orchestrated by predefined code paths) from agents (LLM decides its own steps). Five workflow patterns: prompt chaining, routing, parallelization (sectioning and voting), orchestrator-workers (central LLM splits a task it cannot predict, delegates, combines), evaluator-optimizer. The fetch found neither "swarm" nor "handoff" in the post. [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) (checked 2026-12-17)

**2.4 Anthropic multi-agent research system.** **[web, paraphrase]** Orchestrator-worker: a lead agent plans, spawns 3-5 subagents in parallel, each with its own context window, then synthesizes and may spawn more; a separate citation agent adds sources. Reported about 4x chat tokens for an agent and about 15x for multi-agent, so only worth it for high-value tasks. Early versions spawned 50 subagents for simple queries, so effort-scaling rules were added to the prompts. Each subagent needs an objective, output format, tool guidance and task boundaries. Subagents ran synchronously in batches, named as a bottleneck. The word "swarm" does not appear. [How we built our multi-agent research system](https://www.anthropic.com/engineering/multi-agent-research-system) (checked 2026-12-17)

**2.5 Do not blur them.**

| Term | Who stays in control | Source |
|---|---|---|
| Handoff (Swarm, Agents SDK) | The new agent takes over the conversation | 2.1, 2.2 |
| Orchestrator-workers / delegation | The caller keeps control; workers return a result | 2.3, 2.4 |
| Routing | A classifier picks one specialist for the input; no ongoing control | 2.3 |
| Parallelization | Independent calls run at once; results aggregated in code | 2.3 |

Working definition used in this note: a "swarm" in the Swarm-repo sense is handoff-based peer agents; what Pydantic AI Harness offers is orchestrator-workers (`delegate_task` returns to the parent). A handoff style is possible in core (section 3, item 3) but is not what `SubAgents` does.

## 3. Pydantic AI core (2.68)

Source: [Multi-agent applications](https://pydantic.dev/docs/ai/guides/multi-agent-applications/) (the old `ai.pydantic.dev/multi-agent-applications/` URL redirected here; checked 2026-12-17) **[web, paraphrase]**.

1. **Levels.** Single agent workflows, agent delegation, programmatic agent hand-off, graph-based control flow, deep agents. Swarm is not mentioned on the page.
2. **Agent delegation.** A tool of the parent runs another agent. The page recommends passing `usage=ctx.usage` to the delegate's `run()` so its tokens count toward the parent. Its example uses `UsageLimits(request_limit=5, total_tokens_limit=500)` and says `UsageLimits` also supports `cost_limit` and `tool_calls_limit`.
3. **Programmatic hand-off.** Application code (not a model) runs agent A, then decides and runs agent B, passing message history if wanted. This is the closest core idea to a Swarm-style handoff, but the code, not the model, picks the next agent.
4. **Graph control flow.** `pydantic-graph` (installed as a 2.68 dependency, **[installed]** `pydantic-graph 2.68.0`) for explicit state machines. I did not read its docs for this note.
5. **Deep agents.** The page describes autonomous agents with planning, file operations, task delegation and sandboxed code execution, plus approval, compaction and durable execution capabilities. In practice these come from the harness (section 4).

**Usage accounting [installed].**
- `RunContext.usage: RunUsage` is the run's usage; `RunContext.usage_limits: UsageLimits | None` is the limit enforced for the run (`_run_context.py`).
- `UsageLimits` fields: `request_limit` (default 50), `tool_calls_limit`, `input_tokens_limit`, `output_tokens_limit`, `total_tokens_limit`, `per_request_input_tokens_limit`, `cost_limit` (`Decimal`), `count_tokens_before_request` (`usage.py`).
- `Agent.from_spec(spec, *, deps_type, custom_capability_types, model, output_type, instructions, name, description, model_settings, retries, tools, toolsets, tool_timeout, max_concurrency, capabilities, ...)` exists. `AgentSpec` fields: `model`, `name`, `description`, `instructions`, `deps_schema`, `output_schema`, `model_settings`, `retries`, `end_strategy`, `tool_timeout`, `metadata`, `capabilities`; it loads from YAML or JSON (`agent/spec.py`). Sandbox: `Agent.from_spec({'model':'test','instructions':'hi'})` ran with no tools.
- `Agent(..., max_concurrency=...)` and `pydantic_ai.concurrency.ConcurrencyLimiter` exist for capping concurrent runs (signatures only; not exercised).

## 4. pydantic-ai-harness 0.68: relevant capabilities

Docs: [Sub-agents](https://pydantic.dev/docs/ai/harness/subagents/) (checked 2026-12-17; the fetch covered the first 100000 of 281093 characters, so I relied on the README shipped in the installed package for details). Source: [pydantic-ai-harness repo](https://github.com/pydantic/pydantic-ai-harness). The installed README says the Source link points to `github.com/pydantic/pydantic-ai/tree/main/src/pydantic_ai_harness/...`, so the harness lives in the pydantic-ai monorepo in 0.68 **[installed]**. Harness is 0.x; the API may change between minor versions (README).

**4.1 `SubAgents` and `SubAgent` [installed].** Import: `from pydantic_ai_harness import SubAgent, SubAgents`.

`SubAgent(agent, name=None, description=None, models=None, usage_limits=None, timeout_seconds=None, max_calls=None, on_failure=None, contain_errors=None, *, read_only=False, resumable=True, can_ask_questions=True)`

`SubAgents(agents=(), models={}, agent_folders=None, agent_overrides={}, tool_resolver=None, forward_usage=True, inherit_tools=False, shared_capabilities=(), event_stream_handler=None, tool_name='delegate_task', tool_retries=2, contain_errors=False, include_self=False, max_depth=3, *, id='sub_agents', description=None, defer_loading=False, workspace=None, workspace_resolver=None, task_control=None, dynamic_agents=None)`

Behaviour (README, confirmed in places by the sandbox):
- One tool, `delegate_task(agent_name, task)`. The child has its own message history and never sees the parent conversation, so `task` must be self-contained. Result returned is `str(result.output)`. Unknown name raises `ModelRetry`.
- Deps are forwarded to the child. The parent's tools are NOT passed on; `inherit_tools=True` is deprecated. `shared_capabilities` apply to every child (put a guardrail or prompt-injection check there).
- `max_depth=3` counts the top-level run; a run at the limit gets no `delegate_task`. `include_self=True` adds the delegate `self` (a fresh run of the same agent).
- `max_calls`: max delegations to one subagent per parent run; when exhausted the tool returns a soft message and does not run the child. `timeout_seconds`: wall-clock cap; on expiry the child is cancelled and the parent gets a soft message. `usage_limits`: per-delegation budget with isolated accounting; reaching it is soft, not `UsageLimitExceeded`. A shared-accounting child hitting the parent's limit raises `UsageLimitExceeded` and stops the tree.
- `models` menu: keys listed in the prompt; the tool gains a `model` enum argument; `SubAgent(models=['fast'])` pins a delegate; a bad key is a `ModelRetry` that costs no `max_calls`.
- `contain_errors=True` turns an unexpected child crash into a bounded `ModelRetry`; `tool_retries=2` bounds consecutive failures.
- Parallel delegations issued by the model run as independent child runs.
- Events: `DelegationStartedEvent`, `DelegationFinishedEvent` (outcome `ok`, `timeout`, `budget`, `failed`, `contained`; text cut at 4096 chars). `SubAgents` emits no OpenTelemetry spans for plain delegation; the child run is an ordinary agent run nested under the parent's tool-call span.

**4.2 `TaskControl` (background, steering) [installed].** `TaskControl(*, remote_agents=(), transport=None, accept_timeout=30.0, auto_background_after=None, max_running_tasks=None, forward_events=False)`. With it the tool becomes `delegate_task(agent_name, task, background=False, resume=None)` plus `list_tasks`, `message_task`, `answer_task`, `cancel_task(task_id, force=False)`, and each child gets `ask_parent(question)`. Background reports arrive as `<task_output>` data; the README says the instructions tell the model they are untrusted. A top-level run whose model ends while background tasks run waits for them. `max_running_tasks` caps concurrency across the tree.

**4.3 `DynamicAgents` [installed].** `DynamicAgents(*, models=(), max_agents=5, factory=None)`; `DynamicAgentSpec(*, name, description, instructions, model)`. The model gets `create_agent(name, description, instructions, model=None)`. A created agent is an `Agent` with the model-written instructions and no tools, on the menu key given, or the delegating run's model if `models` is empty. `AgentCreatedEvent` fires just before creation; a listener may rewrite `instructions` or `veto()`. Only one `SubAgents` per agent may set `dynamic_agents`. Not supported inside a Temporal child workflow. `factory` runs again on durable replay and must be deterministic.

**4.4 Other harness capabilities that touch this topic [installed, names and README intro only].**
- `DynamicWorkflow`: one agent writes a small Python script that runs in a sandbox (Monty) where each subagent is an async function, so it can `asyncio.gather` them; only the final value returns to the orchestrator. Heavier than Friend needs.
- `BackgroundTools`: selected tools run in the background while the agent continues.
- `SpendLimits` with `Budget(usd=Decimal(...), window='day')`: caps spend over a period, not just per run. Priced from `ModelResponse.cost()`; free models may price at zero (not tested).
- `DetectLoops`, `PromptInjectionDefender` (checks returned local tool results using StackOne defender), `Guardrails` (`InputGuardrail`, `OutputGuardrail`, `ToolGuardrail`), `Permissions`, `Planning`, `Advisor`, `Researcher`.
- There is no class named swarm or handoff in the 0.68 package listing **[installed]**.

## 5. Building dynamic subagents: options

**5.1 Harness `DynamicAgents` (preferred if dynamic is needed).** Caps, model menu, veto hook and events are built in (section 4.3). The model chooses name, instructions and model key; you choose the allowed keys, the count (`max_agents`) and, via `factory`, the tools. A created agent shares the parent's `deps` by type, so any deps object it can reach is reachable by the child's tools. Keep tools out of created agents unless the factory adds a fixed read-only set.

**5.2 Hand-rolled core pattern.** A tool on the parent builds `Agent(model, instructions=..., tools=ALLOWLIST[name])`, then `await child.run(task, usage=ctx.usage, usage_limits=...)`. Core-documented parts: `ctx.usage` forwarding (section 3). You must add yourself: count cap, depth cap (pass depth in deps), timeout (`asyncio.timeout`/`wait_for`), cancellation, error containment, concurrency (`asyncio.gather` with a semaphore). The harness already does these, so hand-rolling is only worthwhile if you need less than the harness.

**5.3 Spec-based.** `Agent.from_spec(dict | AgentSpec, tools=..., model=..., capabilities=...)` can build an agent from YAML/JSON, and `SubAgents(agent_folders=...)` loads Claude-style `*.md` or Codex-style `*.toml` agent files from disk, with `tool_resolver` mapping frontmatter tool names to toolsets (an unknown name is skipped with a warning; without a resolver a disk agent has no tools) **[installed README]**. Good for "agents I wrote in files"; not for model-invented agents.

**5.4 Allowlist, model, limits, concurrency, cancellation.**
- Tool allowlist: static roster of pre-built `Agent`s each bound to its own tools; for disk agents, `tool_resolver` returning only known toolsets.
- Model per subagent: `SubAgents(models={'fast': ...})` plus `SubAgent(models=['fast'])`.
- Limits per subagent: `usage_limits`, `timeout_seconds`, `max_calls`; whole tree: top-level `usage_limits` plus `max_depth`, `DynamicAgents.max_agents`, `TaskControl.max_running_tasks`.
- Concurrency: model-issued parallel `delegate_task` calls run as independent runs; for explicit control use `max_running_tasks`.
- Cancellation: `cancel_task`, or external `asyncio.CancelledError`, which is never contained; `timeout_seconds` cancels the child.

## 6. Risks and controls

| Risk | Control | Source |
|---|---|---|
| Subagent report contains injected instructions | Treat report as data; never let a report text reach a memory-write tool; harness wraps background reports in `<task_output>`; add `PromptInjectionDefender` or an output guardrail via `shared_capabilities`; memory writes only from the user's own words, checked in code outside the model | README (wrapping); Friend rules |
| Created agent writes its own instructions (prompt from a model) | `AgentCreatedEvent` listener to rewrite or `veto()`; `factory` that ignores model text for tools and model | README |
| Runaway spawning | `max_agents` (5), `max_depth` (3), `max_calls`, `max_running_tasks`; Anthropic saw 50 subagents on simple queries | README; Anthropic post |
| Cost and free-tier limits | Top-level `UsageLimits(request_limit=, tool_calls_limit=, cost_limit=)`; per-delegate limits; `SpendLimits` for a daily window. OpenRouter's free-model daily cap is NOT verified here (not read from OpenRouter docs): one parent run with 3 workers each making several requests can burn a daily quota fast. | usage docs; Unverified |
| Child hangs | `timeout_seconds`; tool timeouts (`Agent(tool_timeout=)`) | README; from_spec signature |
| Voice latency | Each delegation is at least one more model request and the child cannot see the conversation. Keep these OUT of the realtime turn: no delegation, no `create_agent`, no `TaskControl` waiting, no `wait for tasks`. A top-level run waits for background tasks before ending, so a voice turn must not use that run. | README; reasoning |
| Deleting data | No delete tool in any roster; a created agent has none by default | README (no tools) |
| Observability | Logfire/OTel: child run spans nest under the parent's tool-call span; `Delegation*Event` carries outcome and usage. Task-control decisions emit `sub_agents ...` zero-duration spans. | README; Logfire installed (6.2.0) |
| Testing | `TestModel` and `FunctionModel` work as parent and children; see section 7. | sandbox |

What must NOT be a subagent in the voice path: speech turn generation, memory lookup needed for the next utterance, any web research, any dynamic creation. Subagents suit slow work after the turn: research, summarising a day, reminder drafting.

## 7. Sandbox experiments (no keys, no network model calls)

Venv `/home/claude/swarm_check`, Python 3.13, `pydantic-ai 2.68.0`, `pydantic-ai-harness 0.68.0`. Scripts in `/home/claude/swarm_check/exp/`.

1. **Dynamic agent, FunctionModel as both parent and child.** `SubAgents(dynamic_agents=DynamicAgents(max_agents=1), max_depth=2)`. The parent was offered exactly the tools `['create_agent', 'delegate_task']`; it called `create_agent` then `delegate_task`; the created child (no tools) answered. Result `RunUsage(input_tokens=228, output_tokens=53, requests=4, tool_calls=2)`: child requests were added to the parent's usage (shared accounting). Passed with `UsageLimits(request_limit=10)`.
2. **Static worker with limits.** `SubAgent(w, usage_limits=UsageLimits(request_limit=2), timeout_seconds=5, max_calls=1)`. Two delegations in one response: first returned `worker report`; second returned a soft message starting "Delegate budget for 'w' is exhausted for this run (1 call(s))...". Usage `requests=3`.
3. **Bad agent name.** A `TestModel` parent guessed the name `a`; the tool raised `ModelRetry` ("Unknown sub-agent 'a'. Available sub-agents: w."), and after 2 retries the run failed with `UnexpectedModelBehavior` ("Tool 'delegate_task' exceeded max retries count of 2"). So a wrong name is bounded, but it can end the run.
4. **`Agent.from_spec({'model':'test','instructions':'hi'})`** built an `Agent` and ran.
5. A deprecation warning showed that `result.usage()` is now the property `result.usage` in 2.68.

Not run: real model calls, background `TaskControl`, `factory`, `agent_folders`, `PromptInjectionDefender`, `SpendLimits`.

## 8. Recommendation for Friend

**Pattern: orchestrator-workers (Anthropic 2.3/2.4), not Swarm-style handoffs.** The main agent stays the single owner of conversation, memory rules and tools. Workers are static, allowlisted, read-only, and run out of the voice path. Handoffs would move control and safety rules to another agent, which conflicts with "only the user's words create memory".

Sketch A, static roster, reading only (about 12 lines):

```python
researcher = Agent(FREE_MODEL, name='researcher', description='Reads web pages, returns a short summary',
                   tools=[fetch_page])            # read-only, no memory tool
main = Agent(MAIN_MODEL, deps_type=Deps, capabilities=[
    SubAgents(agents=[SubAgent(researcher, usage_limits=UsageLimits(request_limit=6),
                               timeout_seconds=45, max_calls=2, contain_errors=True)],
              max_depth=2, models={'fast': FREE_MODEL})])
# background worker job, not the voice turn:
await main.run(job_text, usage_limits=UsageLimits(request_limit=15, tool_calls_limit=20))
```

Sketch B, optional dynamic (about 8 lines):

```python
def factory(spec: DynamicAgentSpec) -> Agent:    # ignore model's tool wishes
    return Agent(FREE_MODEL, instructions=spec.instructions, tools=[])
SubAgents(models={'fast': FREE_MODEL},
          dynamic_agents=DynamicAgents(models=['fast'], max_agents=2, factory=factory))
```

Sketch C, hand-rolled hand-off by code (about 6 lines): `r1 = await triage.run(text); agent = {'research': researcher, 'plan': planner}[r1.output]; r2 = await agent.run(text, usage=r1.usage)`. (Passing `usage=` into a second run follows the documented `ctx.usage` idea but was not run here.) Only use if the choice is a fixed label; the code picks the agent, so no model can invent one.

Suggested order: (1) one static `researcher` worker in a background job; (2) add `SpendLimits` and a Logfire check of the child spans; (3) consider `DynamicAgents` only if static roster proves too narrow. Voice path stays one agent.

## 9. Second pass: open items re-checked (2026-12-17)

Method: scripts in the throwaway venv (pydantic-ai 2.68.0, pydantic-ai-harness 0.68.0, plus `stackone-defender` for item 5) using FunctionModel/TestModel; no keys, no network model calls. A second venv with harness 0.82.0 was used only to compare names. WebFetch returns summaries, so quoted docs are paraphrases, and some pages were stored copies (Swarm README 2026-11-11, OpenRouter limits 2026-11-05).

### 9.1 Verified by running code (0.68)

| Item | Result |
|---|---|
| Factory type | `DynamicAgentFactory` is a **sync** callable `(DynamicAgentSpec) -> Agent`. An `async def` factory crashes (`'coroutine' object has no attribute 'model'`). The factory is where tools are granted or denied: `Agent(tools=[])` gave the child no tools, `Agent(tools=[bonus])` gave it `bonus` |
| `shared_capabilities` | A toolset in `shared_capabilities` **does** reach created agents, even when the factory forces `tools=[]`. Never put privileged tools there if the model can create agents |
| Timeout | `timeout_seconds=0.5` on a 3 s child: the parent got a soft "exceeded its time budget" message after about 0.55 s and finished normally |
| `contain_errors` | Child crash with `False` or `None` re-raises out of the parent run. With `True` the parent gets a "crashed ... recoverable" message and finishes |
| `TaskControl` background | `background=True` returns a receipt; `list_tasks` shows the task; plain `cancel_task` waits for the child's next model request (5.04 s in the test); `cancel_task(force=True)` stopped it in 0.03 s. A parent run waits for running background tasks before it ends |
| `SpendLimits` | A model with no known price counts as $0 and only warns by default; `on_unpriced='raise'` raises; a per-call `price=` works. **A USD budget will not stop free models.** Use `UsageLimits` (requests, tokens) |
| Spans | With in-memory OpenTelemetry: `invoke_agent` (parent) > `execute_tool delegate_task` > `invoke_agent` (child) > `chat`. Background adds a zero-duration `sub_agents task backgrounded` span. Logfire UI not checked |
| `usage=` hand-off (Sketch C) | Passing `r1.usage` into a second run works as a shared budget, but it **mutates** the first run's usage object (same object). Pass a copy if you want them separate |

### 9.2 Injection and untrusted reports

- Background reports arrive as `<task_output>` user messages. Forged `task_output`, `task_question` and `<system>` tags in the body are escaped, and a warning note is added saying the text has no authority. Plain-language injection ("ignore previous instructions") is left in the text. Protection is framing plus a note, not filtering. Whether a real model obeys it was not tested (no keys).
- `PromptInjectionDefender` blocks a flagged **foreground** delegation result (`block_high_risk=True`), but it **never sees background reports**, which come in as user messages. For untrusted children use foreground delegation with the defender, or check background reports yourself.

### 9.3 Corrections and version warning

- **Version:** PyPI has harness 0.82.0 (pydantic-ai 2.82.0). In 0.82: module `subagents` becomes `sub_agents`, `SubAgent(timeout_seconds=)` becomes `timeout=`, `SubAgents(tool_retries=)` becomes `max_retries=`, `DynamicAgentSpec` gains `instructions_authority`, and background reports are framed differently with tags not escaped. The note's code is for 0.68; pin it.
- In 0.68, `timeout_seconds` is **not** deprecated (the earlier note listed it among churn). Deprecated in 0.68 and confirmed: `inherit_tools`, `duration_seconds`, several event class names, and `AgentCreatedEvent.name`.
- `RunResult.usage()` as a method is deprecated in core 2.68; use the property `.usage`.
- Section 5.1 and 8: a created agent can reach `shared_capabilities` tools (above), so Sketch B's "factory forces no tools" holds only if nothing privileged is shared.
- Section 6, cost row: a USD `SpendLimits` budget is not a free-tier guard (above).

### 9.4 Verified from docs or source (paraphrase where noted)

- **OpenAI Swarm:** a tool returning an agent switches the active agent; the **full message history** is passed on; the system prompt is rebuilt each turn from the active agent. [swarm core](https://github.com/openai/swarm) (paraphrase)
- **Agents SDK handoffs:** exposed as `transfer_to_<agent_name>`; the new agent sees full history by default; `input_filter` can change that. Unlike `delegate_task`, which sends only a task string. [handoffs](https://openai.github.io/openai-agents-python/handoffs/) (paraphrase)
- **Anthropic numbers:** agents about 4x chat tokens, multi-agent about 15x; lead spins up 3-5 subagents; early failure of 50 subagents on simple queries; subagents ran synchronously. "90%" is two figures: 90.2% on their internal eval, and "up to 90%" research time saved. "Building effective agents" has none of these numbers. [multi-agent research](https://www.anthropic.com/engineering/multi-agent-research-system) (paraphrase)
- **Graph and spec docs:** graph nodes are `BaseNode` classes whose return annotation declares edges; a newer `GraphBuilder` exists. The agent-spec URL now works: [agent spec](https://pydantic.dev/docs/ai/core-concepts/agent-spec/). Specs carry the authority of code (paraphrase).
- **OpenRouter free tier:** 20 requests per minute for `:free` models; 50 requests a day under 10 credits purchased, 1,000 a day with at least 10. The page's threshold sentence has an unfilled placeholder, and the copy is about six weeks old. [OpenRouter limits](https://openrouter.ai/docs/api-reference/limits) (paraphrase)

### 9.5 Still not settled

- Harness docs characters 200,000 to 281,093 not read; graph persistence, parallel and join pages not read.
- Whether a real model obeys injection text inside a report.
- Whether a token budget stops an unpriced model (README only).
- Logfire UI rendering of the spans.

### 9.6 Needs a real test

| # | Test | Pass condition |
|---|---|---|
| 1 | Real Pipecat pipeline: time from end of user speech to first audio for (a) no delegation, (b) foreground child sleeping 2 s, (c) background child sleeping 5 s with `auto_background_after=2`; 20 turns each, p50 and p95 | (c) within a few hundred ms of (a). If not, no delegation in the voice turn |
| 2 | Send a report with plain injection text to your real model and see whether it acts on it | Model ignores it |
| 3 | Re-read OpenRouter limits on the day you rely on them | Numbers still match |
