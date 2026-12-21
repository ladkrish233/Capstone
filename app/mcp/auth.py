import os
from collections.abc import Callable
from typing import Any

from fastmcp.client.auth import OAuth
from key_value.aio.stores.postgresql import PostgreSQLStore
from key_value.aio.wrappers.encryption.fernet import FernetEncryptionWrapper

G = "https://www.googleapis.com/auth/"
# Read-only scopes first: a write tool then fails at Google even if it slips past our ask list.
GOOGLE_SCOPES = {
    "calendar": [G + "calendar.calendarlist.readonly", G + "calendar.events.freebusy", G + "calendar.events.readonly"],
    "gmail": [G + "gmail.readonly"],
    "drive": [G + "drive.readonly"],
}

def _store():
    return FernetEncryptionWrapper(
        PostgreSQLStore(url=os.environ["DATABASE_URL"],
                        table_name="mcp_oauth"),
                        source_material=os.environ["FERNET_KEY"],
                        salt="friend-mcp",
                        raise_on_decryption_error=False,
                )


def _oauth(name : str)->OAuth:
    """Browser sign-in once; tokens are saved in Postgres (table mcp_oauth) and reused."""
    return OAuth(token_storage=_store())

def _google(name:str)->OAuth:
    return OAuth(
        scopes=[*GOOGLE_SCOPES[name], "offline_access"],
        client_id=os.environ["GOOGLE_CLIENT_ID"],
        client_secret=os.environ["GOOGLE_CLIENT_SECRET"],
        issuer="https://accounts.google.com",
        callback_port=8765,
        token_storage=_store()
)

AUTH: dict[str, Callable[[str], Any]] = {"oauth": _oauth, "google": _google}