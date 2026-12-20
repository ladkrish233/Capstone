import json

import pytest

from app.mcp.config import expand, load


def write(tmp_path, servers):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"mcpServers": servers}))
    return p


GOOD = {"kind": "stdio", "command": "uvx", "args": ["mcp-server-fetch"], "allow": ["fetch"]}


def test_good_entry_loads(tmp_path):
    assert load(write(tmp_path, {"fetch": GOOD}))["fetch"].allow == ["fetch"]


def test_allow_list_is_mandatory(tmp_path):
    with pytest.raises(ValueError, match="allow or ask list"):
        load(write(tmp_path, {"fetch": {**GOOD, "allow": []}}))


def test_tool_cannot_be_in_allow_and_ask(tmp_path):
    with pytest.raises(ValueError, match="both"):
        load(write(tmp_path, {"fetch": {**GOOD, "ask": ["fetch"]}}))


def test_bad_name_and_unknown_key(tmp_path):
    with pytest.raises(ValueError, match="bad server name"):
        load(write(tmp_path, {"Bad-Name": GOOD}))
    with pytest.raises(ValueError):
        load(write(tmp_path, {"fetch": {**GOOD, "oops": 1}}))


def test_google_needs_services_but_no_allow(tmp_path):
    ok = load(write(tmp_path, {"google": {"kind": "google", "services": ["calendar"]}}))
    assert ok["google"].allow == []
    with pytest.raises(ValueError, match="services"):
        load(write(tmp_path, {"google": {"kind": "google"}}))


def test_expand(monkeypatch):
    monkeypatch.setenv("TOK", "abc")
    monkeypatch.delenv("NOPE", raising=False)
    assert expand({"A": "Bearer ${TOK}"}) == {"A": "Bearer abc"}
    assert expand({"A": "${NOPE}"}) is None