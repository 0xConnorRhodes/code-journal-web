"""The blueprint mounted through the real register() contract."""

import pytest
from flask import Flask

from code_journal_web import VERSION, register
from conftest import CHECKLIST_JOURNAL


def test_index_renders(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Coding Gym" in body
    assert "Example Focus Review" in body
    assert "Example Course: The Complete Example Bootcamp" in body
    assert "https://example.com/course/example-bootcamp/" in body
    assert "Utility types" in body


def test_api_stats(client):
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["total_minutes"] == 145
    assert data["day_minutes"]["2025-11-24"] == 35


def test_version_header(client):
    resp = client.get("/")
    assert resp.headers["X-Code-Journal-Web"] == VERSION


def test_checklist_renders_as_checkboxes(client, journal_file, monkeypatch):
    journal_file.write_text(CHECKLIST_JOURNAL, encoding="utf-8")
    body = client.get("/").get_data(as_text=True)
    assert "37 min" in body
    assert 'type="checkbox" disabled checked' in body
    assert "- [X] make example-project repo - [ ]" not in body


def test_register_refuses_without_journal_path(monkeypatch):
    monkeypatch.delenv("CODE_JOURNAL_PATH", raising=False)
    with pytest.raises(RuntimeError, match="CODE_JOURNAL_PATH"):
        register(Flask(__name__), "/")


def test_page_template_is_not_shadowable_by_siblings(
    tmp_path, journal_file, monkeypatch
):
    """The shared-host lesson (2026-12-14): Flask resolves a template
    name against every mounted blueprint's folder in registration
    order, so a first-registered sibling shipping its own index.html
    shadowed another package's page on the real host. The page
    template is named code_journal.html so no sibling can carry it;
    this test keeps the rule pinned with a decoy blueprint mounted
    first, exactly the shape the web-tools host has."""
    import flask

    journal_file.write_text(CHECKLIST_JOURNAL, encoding="utf-8")
    monkeypatch.setenv("CODE_JOURNAL_PATH", str(journal_file))
    monkeypatch.setenv("CODE_JOURNAL_TZ", "UTC")
    decoy_dir = tmp_path / "decoy"
    (decoy_dir / "templates").mkdir(parents=True)
    (decoy_dir / "templates" / "index.html").write_text("<html>decoy</html>")
    decoy = flask.Blueprint(
        "decoy", __name__, template_folder=str(decoy_dir / "templates")
    )
    app = flask.Flask(__name__)
    app.register_blueprint(decoy)  # first, like sibling packages on the host
    register(app, "/journal")
    with app.test_client() as c:
        body = c.get("/journal/").get_data(as_text=True)
    assert "Coding Gym" in body
    assert "decoy" not in body
