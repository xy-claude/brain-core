"""Live checks against the real local stores. Skipped when they are not present.

The graph is read-only here; writes are covered by the unit fakes.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from brain_core.stores.graph import GraphStore

GRAPH = Path(os.environ.get("BRAIN_LEGACY_GRAPH", "~/Agents/scripts/entity_graph.py")).expanduser()
PY = Path(os.environ.get("BRAIN_LEGACY_PYTHON", "~/Agents/venv/bin/python3")).expanduser()


@pytest.mark.skipif(
    not (GRAPH.exists() and PY.exists()),
    reason="legacy entity graph not on this machine",
)
def test_graph_import_from_legacy_kuzu_dump(tmp_path: Path) -> None:
    import subprocess

    from brain_core.storage.db import Database
    from brain_core.storage.migrator import migrate

    dump = subprocess.run([str(PY), str(GRAPH), "all"], capture_output=True, text=True, timeout=120)
    with Database.connect(tmp_path / "g.db") as db:
        migrate(db)
        g = GraphStore(db)
        counts = g.import_dump(dump.stdout)
        assert counts["written"] > 50 and counts["exists"] == 0
        assert g.read("relation"), "import produced readable relations"
        assert g.import_dump(dump.stdout)["written"] == 0, "second import is a no-op"
