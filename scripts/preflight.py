"""Check the pinned local runtime; never print proxy URLs or credential values."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from staging import python_issue

issue = python_issue()
if issue:
    raise SystemExit("PREFLIGHT_FAILED: " + issue)

from importlib.metadata import version
from runtime import prepare_environment

if version("sirchmunk") != "0.1.0":
    raise SystemExit("PREFLIGHT_FAILED: Sirchmunk 0.1.0 is required by the compatibility adapter")
try:
    prepared = prepare_environment(os.environ)
except RuntimeError as error:
    raise SystemExit(str(error))
print(json.dumps({"python": sys.version.split()[0], "sirchmunk": version("sirchmunk"),
                  "rg": "resolved", "rga": "resolved",
                  "proxyNormalizationNeeded": any(prepared.get(key) != os.environ.get(key) for key in ("NO_PROXY", "no_proxy"))}))
