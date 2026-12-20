import sys

import httpx

body = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-03-26", "capabilities": {},
               "clientInfo": {"name": "probe", "version": "0"}},
}
r = httpx.post(
    sys.argv[1], json=body, timeout=30,
    headers={"Accept": "application/json, text/event-stream"},
)
print("status:", r.status_code)
print("content-type:", r.headers.get("content-type"))
print(r.text[:600])