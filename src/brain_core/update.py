"""Tell the user when a newer brain-core is on PyPI. Nothing is ever installed from here:
``brain update`` (self_update.py) installs, when a person runs it.

``brain daily`` asks PyPI once a day and keeps the answer in ``data/update.json``; so does
``brain update`` for the agent of the folder it runs in. The brief, ``brain doctor`` and
``brain_status`` read that file and never touch the network. Writing the memory page asks
PyPI first when the file was not checked today, so a release of this morning reaches the
page's button the same day (the page itself, opened from a file, sends no request).
``cron.update_check: false`` in ``brain.yaml`` stops both requests.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from datetime import date
from importlib import metadata
from pathlib import Path
from typing import Any

PYPI = "https://pypi.org/pypi/brain-core-mcp/json"
# the index uv installs from (PEP 691). PyPI's CDN caches its copy and the JSON API's apart
# (served with max-age=600 and 900), and on release days each lagged a new version for some
# minutes while the other had it; a query string or a no-cache header came back from the same
# cache (measured 2026-12-06)
SIMPLE = "https://pypi.org/simple/brain-core-mcp/"
_FILE = re.compile(r"^brain_core_mcp-(\d+(?:\.\d+)*)(?:-|\.tar\.gz$|\.zip$)")  # no pre-release
_FAILED = (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError, OSError)
UPGRADE = "brain update"
FILE = "update.json"


def _key(version: str) -> tuple[int, ...]:
    """'0.4.23' → (0, 4, 23). Anything that is not dotted numbers sorts lowest, so it never
    raises a notice."""
    try:
        return tuple(int(part) for part in version.strip().split("."))
    except ValueError:
        return ()


def latest(timeout: float = 5.0) -> str | None:
    """The newest version on PyPI, or None when PyPI cannot be asked (offline, blocked, slow):
    the newer of the JSON API's answer and the simple index's, so a copy that lags a release
    minutes old does not hide it."""
    return newest(*answers(timeout))


def answers(timeout: float = 5.0) -> tuple[str | None, str | None]:
    """The JSON API's newest version and the simple index's; None for one that cannot be asked."""
    return _summary(timeout), _index(timeout)


def newest(*versions: str | None) -> str | None:
    found = [v for v in versions if v and _key(v)]
    return max(found, key=_key) if found else None


def _get(url: str, timeout: float, accept: str = "application/json") -> Any:
    request = urllib.request.Request(url, headers={"Accept": accept})
    with urllib.request.urlopen(request, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _summary(timeout: float) -> str | None:
    try:
        return str(_get(PYPI, timeout)["info"]["version"])
    except _FAILED:
        return None


def _index(timeout: float) -> str | None:
    """The newest release the simple index lists a file for that is not yanked."""
    try:
        files = _get(SIMPLE, timeout, "application/vnd.pypi.simple.v1+json")["files"]
        versions = {
            m.group(1)
            for f in files
            if not f.get("yanked") and (m := _FILE.match(str(f.get("filename", ""))))
        }
    except (*_FAILED, AttributeError):
        return None
    return max(versions, key=_key) if versions else None


def check(data_dir: Path, today: date, timeout: float = 5.0) -> str | None:
    """Ask PyPI and remember the answer. A failed request leaves the last answer in place."""
    found = latest(timeout)
    if found:
        remember(data_dir, found, today)
    return found


def remember(data_dir: Path, found: str, today: date) -> None:
    """Keep ``found`` as the newest version PyPI had on ``today``."""
    body = {"checked": today.isoformat(), "latest": found}
    (data_dir / FILE).write_text(json.dumps(body) + "\n", encoding="utf-8")


def installed() -> str:
    """The brain-core version installed on disk now, '' when none is found. A process that
    `brain update` replaced the code under still runs its own ``__version__``: newer here means
    it needs a restart (the metadata is read afresh, so it sees the new install)."""
    try:
        return metadata.version("brain-core-mcp")
    except metadata.PackageNotFoundError:
        return ""


def remembered(data_dir: Path) -> tuple[str, str]:
    """The newest version ``check`` last saw on PyPI and the day it asked; ('', '') for none."""
    try:
        d = json.loads((data_dir / FILE).read_text(encoding="utf-8"))
        return str(d["latest"]), str(d.get("checked", ""))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return "", ""


def notice(data_dir: Path) -> str:
    """One line when the remembered version is newer than the one running, else ''."""
    found, _checked = remembered(data_dir)
    from brain_core import __version__  # here, not at the top: the package imports this module

    if _key(found) <= _key(__version__):
        return ""
    return (
        f"brain-core {found} is available (this is {__version__}). "
        f"Update: `{UPGRADE}` shows the command, `{UPGRADE} --apply` runs it."
    )
