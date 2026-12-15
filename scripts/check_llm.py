"""Smoke-test the LLM endpoint before wiring it into the app.

Usage:  python scripts/check_llm.py

Reads LLM_BASE_URL, LLM_API_KEY and AGENT_MODEL from .env (or the real environment).
Checks, in order: the key reaches the gateway, the model id exists, plain chat works,
and the model actually calls tools the way Brain needs it to.

Exit code 0 means everything passed.
"""

from __future__ import annotations

import os
import sys

import httpx
from dotenv import load_dotenv

TIMEOUT = 60.0


def fail(msg: str) -> None:
    print(f"\nFAIL  {msg}")
    sys.exit(1)


def main() -> None:
    load_dotenv()

    base = (os.environ.get("LLM_BASE_URL") or "").strip().rstrip("/")
    key = (os.environ.get("LLM_API_KEY") or "").strip()
    model = (os.environ.get("AGENT_MODEL") or "").strip()

    print(f"base  = {base!r}")
    print(f"model = {model}")
    print(f"key   = {'set (' + str(len(key)) + ' chars)' if key else 'MISSING'}")

    if not base.startswith(("http://", "https://")):
        fail("LLM_BASE_URL must start with http:// or https://")
    if not key:
        fail("LLM_API_KEY is empty")
    if not model:
        fail("AGENT_MODEL is empty")

    headers = {"Authorization": f"Bearer {key}"}

    # 1. Reachability, and which model ids this key can actually see.
    try:
        r = httpx.get(f"{base}/models", headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as exc:
        fail(f"could not reach {base}: {exc}")

    print(f"\nGET /models -> {r.status_code}")
    if r.status_code != 200:
        print(r.text[:500])
        fail("401 = bad key, 404 = wrong base url")

    try:
        ids = [m.get("id") for m in r.json().get("data", [])]
    except ValueError:
        ids = []

    if ids:
        print(f"  {len(ids)} models available, e.g. {', '.join(str(i) for i in ids[:5])}")
        if model not in ids:
            print(f"  WARN  {model!r} is not in that list - check spelling and case")

    # 2. Plain chat completion.
    body = {
        "model": model,
        "max_tokens": 64,
        "messages": [{"role": "user", "content": "Reply with exactly: ok"}],
    }
    r = httpx.post(f"{base}/chat/completions", headers=headers, json=body, timeout=TIMEOUT)
    print(f"\nPOST /chat/completions -> {r.status_code}")
    if r.status_code != 200:
        print(r.text[:800])
        if "max_tokens" in r.text:
            print("  hint: this gateway caps output tokens - lower max_tokens")
        fail("chat request failed")

    data = r.json()
    print("  reply:", repr(data["choices"][0]["message"].get("content")))
    print("  usage:", data.get("usage"))

    # 3. Tool calling. The agent is useless without it, and a naive curl test cannot tell.
    tools = [
        {
            "type": "function",
            "function": {
                "name": "add_reminder",
                "description": "Save a reminder for the user.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "what to remember"},
                        "due_at": {"type": "string", "description": "ISO 8601 timestamp"},
                    },
                    "required": ["text"],
                },
            },
        }
    ]
    body = {
        "model": model,
        "max_tokens": 128,
        "messages": [{"role": "user", "content": "remind me to stretch tomorrow at 9am"}],
        "tools": tools,
        "tool_choice": "auto",
    }
    r = httpx.post(f"{base}/chat/completions", headers=headers, json=body, timeout=TIMEOUT)
    print(f"\nPOST /chat/completions (tools) -> {r.status_code}")
    if r.status_code != 200:
        print(r.text[:800])
        fail("tool calling not accepted by this endpoint")

    msg = r.json()["choices"][0]["message"]
    calls = msg.get("tool_calls") or []
    if not calls:
        fail(
            "model answered in plain text instead of calling a tool.\n"
            f"  content = {msg.get('content')!r}\n"
            "  Brain relies on tools; pick a model with function-calling support."
        )

    print("  tool_calls:", [c["function"]["name"] for c in calls])
    print("  args:", calls[0]["function"].get("arguments"))
    print("\nOK - endpoint works and supports tool calling.")


if __name__ == "__main__":
    main()
