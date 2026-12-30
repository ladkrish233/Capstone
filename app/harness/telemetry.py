import os
import subprocess
import sys

import openlogfire


def setup_telemetry()->subprocess.Popen:
    # The library's background viewer keeps dying on Windows, so the app owns it instead.
    os.environ["OPENLOGFIRE_LOCAL_VIEWER"]="0"
    viewer=subprocess.Popen([sys.executable,"-m","openlogfire.cli","serve"])
    openlogfire.configure()
    openlogfire.instrument_pydantic_ai()
    openlogfire.instrument_asyncpg()  # shows time spent in the database
    return viewer
