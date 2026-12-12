# Harness² Research Assessment

**Source:** [DeepSeek shared research chat](https://chat.deepseek.com/share/qk0bexfljrjk2nli9l)
**Primary sources:** Harness² paper (arXiv:2610.14224) and the Apache-2.0 `google-research/harness2` repository

## 1. What the source files do

- `core/proposer.py` runs improver sessions on the `claude_cli` or `opencode` channel with a working directory, audit trail, and reply cache. It provides `Proposer`, `Proposer.env()`, `_claude_cli()`, and `_opencode()`.
- `core/schedule.py::run_domain` rebuilds the per-domain library before each task so task `i` sees only entries from tasks before `i`, enforcing a strict prefix rule. It runs the contrastive Propose–Probe–Compose round.
- At `--k 1`, one final is adopted by `trivial_selection` without a selector session. Reflection still runs, so a lesson can be admitted whenever the reflector writes one.
- `core/spec.py` defines the benchmark seam: `CHANNELS`, `ChannelSpec`, `BenchSpec`, `RunView`, `SubstrateLike`, and `BenchmarkAdapter`.
- `core/tree.py` defines the c1–c8 component tree with omitted fields inherited from the previous state.
- `substrate/base.py` defines the executor seam. It exposes the editable surface and substrate name; it does not launch agents.

## 2. BenchmarkAdapter protocol

### Required methods

| Method | Signature | Return |
|---|---|---|
| `tasks` | `(split="all")` | Stable ordered task IDs |
| `domain_of` | `(task_id)` | Domain grouping string |
| `task_prompt` | `(task_id)` | Task text with criteria stripped |
| `execute` | `(task_id, harness_dir, run_id, *, timeout=None)` | Run directory; idempotent by `run_id` |
| `delivered` | `(run_dir)` | Whether the rollout produced the requested artifact |
| `trajectory` | `(run_dir, *, obs_trunc)` | Readable `[ACTION]/[OBSERVATION]/[ERROR]` trajectory |
| `deliverable_text` | `(run_dir)` | Agent-authored artifact text |
| `base_harness` | `()` | Path to the unmodified c1–c8 tree |
| `validate_tree` | `(tree)` | Raises actionable `ValueError` for invalid trees |
| `score` | `(run_dir, task_id)` | Per-rubric `dict`, or `None` for judge failure |

### Optional methods

- `task_files`
- `deliverable_files`
- `prompts_for`, which falls back to `adapter.spec.prompts`

The adapter must carry `spec: BenchSpec` and `substrate: SubstrateLike`.

Bench prompts reject the measurement words `benchmark`, `evaluation`, `grader`, `rubric`, and `score`. Adapter prompts must be written so they do not trigger this leak guard.

## 3. Proposer requirements and the free route

### `claude_cli`

Requires:

- The `claude` binary
- A billed Google Cloud project
- Vertex AI credentials
- A bare Anthropic model ID

The implementation sets `CLAUDE_CODE_USE_VERTEX`, `ANTHROPIC_VERTEX_PROJECT_ID`, `CLOUD_ML_REGION`, and `ANTHROPIC_MODEL`.

### `opencode`

Requires:

- Bun
- Node.js 20+
- Vertex AI credentials
- A provider-prefixed model ID containing `/`

### Free route

The shipped repository has no model-backed free proposer route. `harness2-demo` is deterministic and requires no model credentials, but it does not exercise model-backed recursion.

A third-party proxy or a local/free-tier model could replace the proposer in custom code, but neither is shipped or supported by Harness². This conflicts with a hard constraint of using only free tools and no card.

## 4. Cost structure at `--k 1`

Source code schedules **4 solver rollouts and 3 improver sessions per task** at `k=1`.

For 20 tasks:

- 80 solver rollouts
- 60 improver sessions

The call structure is clear, but raw LLM call count, token usage, and dollar cost are not published. `RunView.cost_usd` exists but is reportedly not populated for executor rollouts. A real cost estimate therefore requires provider pricing and local usage measurements.

## 5. Wiring a Pydantic AI “Friend” adapter

### `execute()`

1. With `harness_dir`, load the agent prompt, guardrails, tool descriptions, and other editable files from the harness tree.
2. Without `harness_dir`, use the base prompt, such as `prompts/friend_v4.md`.
3. Instantiate Pydantic AI in text mode with deterministic or scenario-scripted mock tools.
4. Run the prompt returned by `task_prompt(task_id)`.
5. Capture message history and write the deliverable to the run directory.
6. Use `run_id` for idempotent reruns.

### Trajectory

Pydantic AI message history can map directly to the required grammar:

- Tool call: `[ACTION] name(args)`
- Tool result: `[OBSERVATION] result`
- Tool error: `[ERROR] message`

### `score()`

Use machine-checkable checks such as required fields, keywords, regexes, safety rules, and tool limits. Return a dictionary of rubric scores and an overall result. Return `None` explicitly when a judge fails rather than treating failure as zero.

## 6. Minimum evaluation set and failure modes

For a meaningful initial suite, use at least 30 scenarios stratified across:

- 10–12 core tasks
- 8–10 safety and guardrail tasks
- 8–10 ambiguity and edge cases

Prefer machine-checkable checks where possible.

| Failure mode | Risk |
|---|---|
| Overfitting | A tuner can improve the training scenarios while generalization remains weak |
| Judge bias | Frontier judges show strong position and self-preference bias |
| Reward hacking | Agents can exploit checks without improving real behavior |
| Scenario leakage | Tuning scenarios should not be readable from the editable harness or source directories |
| `k=1` adoption risk | The single result is adopted with no blind comparison |

## 7. Minimal custom tuner fallback

If Harness² setup is not practical, implement a small Propose–Probe–Compose tuner:

1. **Propose:** Generate two or three candidate prompt or tool-description edits using a local model or free-tier API.
2. **Probe:** Run candidates against a held-out scenario subset using Pydantic AI with mock tools.
3. **Compose:** Merge the strongest passing edits into one candidate.
4. **Gate:** Require every machine safety check to pass and require manual approval before deployment.

This fallback drops:

- Cross-task evidence libraries
- Blind selectors
- Multi-stage recursion
- Harness² audit and cache infrastructure
- The substrate abstraction

## 8. Applicability to a small single-user assistant

The paper reports single-step gains of 11.5 points on WorkBuddy-Bench, 4.5 points on JobBench, and 11.8 percentage points on LAB across professional benchmarks and model-harness configurations. It does not establish transfer to a 20-scenario personal assistant.

With too few scenarios and `--k 1`, the available evidence is not strong enough to justify paid setup or aggressive tuning.

## Verified claims and uncertainties

| Claim | Status |
|---|---|
| Reported paper gains | Primary-source report |
| Repository license is Apache-2.0 | Verified |
| The shipped real proposer requires billed Vertex AI | Verified from source and setup documentation |
| 4 rollouts + 3 improver stages per task at `k=1` | Verified from source |
| `k=1` adopts one final without comparison | Verified from source |
| Bench prompt leak guard rejects measurement words | Verified from source |
| `harness2-demo` needs no credentials | Verified from repository documentation |
| Dollar cost for a complete run | Not published |
| 30+ scenario minimum | Engineering recommendation, not a source claim |

## Recommendation

**No-go for V1.**

1. The shipped proposer is incompatible with the no-card constraint.
2. A 20-task run requires 80 solver rollouts and 60 improver sessions.
3. `k=1` has no blind comparison before adoption.
4. The paper evidence is tied to large professional benchmarks, not a personal assistant.
5. The eval suite does not yet appear large or stable enough for tuning.

### Do instead

1. Build 30+ machine-checkable scenarios.
2. Keep a held-out subset outside the editable harness.
3. Implement a small Pydantic AI Propose–Probe–Compose tuner.
4. Require automated safety gates and manual approval.
5. Re-evaluate Harness² after the suite is stable and paid Vertex AI experimentation becomes affordable.
