"""Sets `POWERTOOLS_METRICS_NAMESPACE` before `handler` - and the
module-level `Metrics()` singleton it constructs at import time - is ever
imported.

Powertools reads this env var when `Metrics()` is constructed, not per
call, so a per-test `monkeypatch.setenv` in `test_handler.py` is too late:
`handler.py` (and its `metrics = Metrics()`) is already imported by the
time any test or fixture runs. pytest imports a directory's `conftest.py`
before its sibling test modules, so setting it here, at module scope,
lands early enough.
"""

from __future__ import annotations

import os

os.environ.setdefault("POWERTOOLS_METRICS_NAMESPACE", "crd-test")
