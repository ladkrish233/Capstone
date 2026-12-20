from collections.abc import Callable
from typing import Any

AUTH : dict[str,Callable[[str],Any]] = {}