"""brain_distill reads only what the workspace allows (0.18.3): files below the workspace, the
vault or capture.allow, never a hidden one, and no local or private URL."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from brain_core import Agent
from brain_core import distill as d


def _agent(tmp_path: Path, extra: str = "") -> Agent:
    ws = tmp_path / "ws"
    (ws / "vault").mkdir(parents=True)
    (ws / "brain.yaml").write_text(f"name: T\nstores:\n  vault: ./vault\n{extra}")
    return Agent.from_config(ws / "brain.yaml")


def test_a_file_outside_the_workspace_is_refused(tmp_path: Path) -> None:
    secret = tmp_path / "elsewhere" / "notes.md"
    secret.parent.mkdir()
    secret.write_text("private")
    with _agent(tmp_path) as a, pytest.raises(ValueError, match="outside the workspace"):
        a.brain_distill(str(secret))


def test_a_hidden_file_inside_the_workspace_is_refused(tmp_path: Path) -> None:
    with _agent(tmp_path) as a:
        env = tmp_path / "ws" / ".env"
        env.write_text("A=1")
        with pytest.raises(ValueError, match="hidden"):
            a.brain_distill(str(env))
        nested = tmp_path / "ws" / ".ssh" / "config"
        nested.parent.mkdir()
        nested.write_text("Host x")
        with pytest.raises(ValueError, match="hidden"):
            a.brain_distill(str(nested))


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs developer mode on Windows")
def test_a_symlink_out_of_the_workspace_is_refused(tmp_path: Path) -> None:
    out = tmp_path / "outside.md"
    out.write_text("x " * 300)
    with _agent(tmp_path) as a:
        link = tmp_path / "ws" / "link.md"
        link.symlink_to(out)
        with pytest.raises(ValueError, match="outside the workspace"):
            a.brain_distill(str(link))


def test_a_folder_in_capture_allow_is_read(tmp_path: Path) -> None:
    papers = tmp_path / "papers"
    papers.mkdir()
    (papers / "p.md").write_text("word " * 250)
    with _agent(tmp_path, f"capture:\n  allow: [{papers}]\n") as a:
        assert a.brain_distill(str(papers / "p.md"))["status"] == "written"


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8888/v1/banks",
        "http://localhost:3000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "http://[::1]/",
        "http://printer.local/",
        "http://127.1:8888/",
        "http://2130706433/",
        "http://0x7f000001/",
        "http://0/",
        "http://0177.0.0.1/",
        "http://[::ffff:127.0.0.1]/",
        "http://100.100.100.200/",
        "http://127.0.0.1\\@example.com/",
        "http://loc%61lhost/",
    ],
)
def test_a_local_or_private_url_is_refused(
    tmp_path: Path, url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(d, "_http", lambda *a, **k: pytest.fail("fetched"))
    monkeypatch.setattr(d, "_defuddle", lambda *a, **k: pytest.fail("fetched"))
    with _agent(tmp_path) as a, pytest.raises(ValueError, match="local or private"):
        a.brain_distill(url)


def test_private_urls_can_be_allowed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(d, "_http", lambda url, timeout=30: "<html><p>x</p></html>")
    monkeypatch.setattr(d, "_defuddle", lambda page: ("word " * 250, {"title": "t"}))
    with _agent(tmp_path, "capture:\n  private_urls: true\n") as a:
        assert a.brain_distill("http://127.0.0.1:8080/doc")["status"] == "written"
    assert d.private_host("https://example.com/x") == ""


def test_a_redirect_to_a_private_address_is_refused() -> None:
    import urllib.error
    import urllib.request

    handler = d._CheckedRedirect()
    req = urllib.request.Request("https://example.com/r")
    with pytest.raises(urllib.error.URLError, match="redirect"):
        handler.redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8888/v1/banks")
    ok = handler.redirect_request(req, None, 302, "Found", {}, "https://example.org/page")
    assert ok is not None and ok.full_url == "https://example.org/page"


def test_defuddle_reads_the_fetched_page_not_the_url(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    monkeypatch.setattr(d, "_http", lambda url, timeout=30: "<html><p>hello</p></html>")

    def parse(source: str) -> tuple[str, dict[str, str]]:
        seen.append(source)
        return "word " * 250, {}

    monkeypatch.setattr(d, "_defuddle", parse)
    with _agent(tmp_path) as a:
        assert a.brain_distill("https://example.com/post")["status"] == "written"
    assert seen and seen[0].endswith("page.html") and not seen[0].startswith("http")


def test_a_path_outside_is_refused_before_the_disk_is_asked(tmp_path: Path) -> None:
    with _agent(tmp_path) as a, pytest.raises(ValueError, match="outside the workspace"):
        a.brain_distill(str(tmp_path / "nowhere" / "missing.md"))  # not "no such file"
