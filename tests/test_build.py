"""The static build and its habits hook."""

import json

import pytest

from code_journal_web import build as build_module
from conftest import JOURNAL, TODAY, ZERO_JOURNAL


@pytest.fixture
def journal_path(tmp_path, monkeypatch):
    p = tmp_path / "journal.org"
    monkeypatch.setenv("CODE_JOURNAL_PATH", str(p))
    monkeypatch.setenv("CODE_JOURNAL_TZ", "UTC")
    return p


def test_build_writes_static_files(journal_path, tmp_path):
    journal_path.write_text(JOURNAL, encoding="utf-8")
    out = tmp_path / "web"
    build_module.build(str(out), today=TODAY)
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "Example Focus Review" in html
    assert "Utility types" in html
    data = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert data["total_minutes"] == 145
    assert data["practiced"][0] == "2025-11-20"
    assert data["focus"]["course_url"].startswith("https://example.com/")


def test_build_requires_journal_path(monkeypatch, tmp_path):
    monkeypatch.delenv("CODE_JOURNAL_PATH", raising=False)
    with pytest.raises(RuntimeError, match="CODE_JOURNAL_PATH"):
        build_module.build(str(tmp_path / "web"), today=TODAY)


def test_main_requires_an_output_dir(monkeypatch):
    monkeypatch.delenv("CODE_JOURNAL_OUT_DIR", raising=False)
    with pytest.raises(SystemExit):
        build_module.main(["build"])


def _build_with_recorder(journal_path, tmp_path, monkeypatch, journal_text):
    journal_path.write_text(journal_text, encoding="utf-8")
    monkeypatch.setenv(
        "CODE_JOURNAL_HABITS_URL", "https://example.com/agent/check"
    )
    calls = []
    monkeypatch.setattr(
        build_module,
        "_post_habit_check",
        lambda key, d: calls.append((key, d)),
    )
    build_module.build(str(tmp_path / "web"), today=TODAY)
    return calls


def test_habit_hook_fires_when_today_has_minutes(
    journal_path, tmp_path, monkeypatch
):
    calls = _build_with_recorder(journal_path, tmp_path, monkeypatch, JOURNAL)
    assert calls == [("code-journal", "2025-11-27")]


def test_habit_hook_silent_when_today_zero_minutes(
    journal_path, tmp_path, monkeypatch
):
    calls = _build_with_recorder(
        journal_path, tmp_path, monkeypatch, ZERO_JOURNAL
    )
    assert calls == []


def test_habit_hook_off_without_url(journal_path, tmp_path, monkeypatch):
    journal_path.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.delenv("CODE_JOURNAL_HABITS_URL", raising=False)
    calls = []
    monkeypatch.setattr(
        build_module,
        "_post_habit_check",
        lambda key, d: calls.append((key, d)),
    )
    build_module.build(str(tmp_path / "web"), today=TODAY)
    assert calls == []


def test_habit_hook_failure_does_not_fail_build(
    journal_path, tmp_path, monkeypatch
):
    journal_path.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.setenv(
        "CODE_JOURNAL_HABITS_URL", "https://example.com/agent/check"
    )

    def boom(key, d):
        raise RuntimeError("api down")

    monkeypatch.setattr(build_module, "_post_habit_check", boom)
    out = tmp_path / "web"
    stats = build_module.build(str(out), today=TODAY)
    assert stats["total_sessions"] == 7
    assert (out / "index.html").exists()
