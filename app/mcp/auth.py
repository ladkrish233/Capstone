import os 

from collections.abc import Callable
from typing import Any

from fastmcp.client.auth import OAuth
from key_value.aio.stores.postgresql import PostgreSQLStore

def _oauth(name : str)->OAuth:
    """Browser sign-in once; tokens are saved in Postgres (table mcp_oauth) and reused."""
    return OAuth(token_storage=PostgreSQLStore(url=os.environ["DATABASE_URL"],table_name="mcp_oauth"))



AUTH: dict[str, Callable[[str], Any]] = {"oauth": _oauth}