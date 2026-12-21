import json
import logging
import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from app.mcp.auth import AUTH

log=logging.getLogger(__name__)
PATH=Path(__file__).with_name("servers.json")
NAME = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
VAR = re.compile(r"\$\{([A-Z0-9_]+)\}")

class Server(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind : Literal["stdio","http","google"]
    enabled : bool = True
    command : str | None = None
    args : list[str] = []
    env : dict[str,str] = {}
    url : str | None = None
    headers : dict[str,str] = {}
    auth : str | None =None
    services : list[str] = []
    allow : list[str] = []
    ask : list[str] = []
    timeout_s : float = 30

    @model_validator(mode="after")
    def _check(self):
        if self.kind == "stdio" and not self.command:
            raise ValueError("stdio needs commands")
        if self.kind == "http" and not self.url:
            raise ValueError("http needs url")
        if self.kind == "google" and not self.services:
            raise ValueError("google needs services")
        if self.kind != "google" and not (self.allow or self.ask):
            raise ValueError("allow or ask list is mandatory")
        if self.auth and self.kind != "http":
            raise ValueError("auth only works with kind http") 
        if self.auth and self.auth not in AUTH:
            raise ValueError(f"unknown auth {self.auth!r}, known: {sorted(AUTH)}")
        both = set(self.allow) & set(self.ask)
        if both:
            raise ValueError(f"in both allow and ask:{sorted(both)}")
        return self


def load(path : Path = PATH)->dict[str,Server]:
    raw=json.loads(path.read_text(encoding="utf-8"))["mcpServers"]
    out={}
    for name,entry in raw.items():
        if not NAME.match(name):
            raise ValueError(f"bad server name: {name!r}")
        try:
            out[name]=Server(**entry)
        except ValueError as e:
            raise ValueError(f"{name} : {e}") from e 
    return out

def expand(value:dict[str,str])->dict[str,str] | None:
    """Replace ${VAR} from the environment. None if any var is missing."""
    out={}
    for k,v in value.items():
        missing = [n for n in VAR.findall(v) if not os.environ.get(n)]
        if missing:
            log.warning("mcp: env %s not set, skipping server", ",".join(missing))
            return None
        out[k] = VAR.sub(lambda m: os.environ[m.group(1)], v)
    return out


