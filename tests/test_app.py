import json
from datetime import date

import pytest

import app as app_module

TODAY = date(2025, 11, 27)


@pytest.fixture
def client(tmp_path, monkeypatch):
    p = tmp_path / "journal.org"
    p.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.setattr(app_module, "JOURNAL_PATH", str(p))
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as c:
        yield c

JOURNAL = """#+TITLE: Example Journal
#+CATEGORY: example
#+TAGS: { Language : python typescript go rust }

* Focus
:PROPERTIES:
:Focus:    Example Focus Review
:Course:   [[https://example.com/course/example-bootcamp/][Example Course: The Complete Example Bootcamp]]
:END:

* Days
** 251120 Friday
*** Sorting drills :python:algorithms:
:LOGBOOK:
CLOCK: [2025-11-20 Fri 07:00]--[2025-11-20 Fri 07:30] =>  0:30
:END:
Bubble and insertion sort from memory.
** 251123 Monday
** 251124 Tuesday
*** Recursion practice :python:recursion:algorithms:
:LOGBOOK:
CLOCK: [2025-11-24 Tue 07:05]--[2025-11-24 Tue 07:25] =>  0:20
CLOCK: [2025-11-24 Tue 21:00]--[2025-11-24 Tue 21:15] =>  0:15
:END:
First paragraph of the note.

Second paragraph must not appear.
** 251125 Wednesday
*** Utility types :typescript:generics:
:LOGBOOK:
CLOCK: [2025-11-25 Wed 07:10]--[2025-11-25 Wed 07:55] =>  0:45
:END:
Mapped types.
** 251126 Thursday
*** Control flow kata :python:control_flow:
No clock line for this one.
*** Pointers intro :go:pointers:
:LOGBOOK:
CLOCK: [2025-11-26 Thu 21:00]--[2025-11-26 Thu 21:10] =>  0:10
:END:
** 251127 Friday
*** Async patterns :typescript:generics:async:
:LOGBOOK:
CLOCK: [2025-11-27 Fri 07:02]--[2025-11-27 Fri 07:27] =>  0:25
:END:
Promise combinators.
*** Reading session :python:
:LOGBOOK:
CLOCK: [2025-11-27 Fri 21:00]
:END:
Still in progress.
"""


def stats():
    return app_module.build_stats(JOURNAL, TODAY)


def test_parse_focus():
    parsed = app_module.parse_journal(JOURNAL)
    assert parsed["focus"]["name"] == "Example Focus Review"
    assert parsed["focus"]["course"] == (
        "Example Course: The Complete Example Bootcamp"
    )
    assert parsed["focus"]["course_url"] == (
        "https://example.com/course/example-bootcamp/"
    )
    assert "since" not in parsed["focus"]


def test_totals():
    s = stats()
    assert s["total_days"] == 5
    assert s["total_sessions"] == 7
    assert s["total_minutes"] == 145
    assert s["total_hours"] == 2.4


def test_clock_lines_sum_and_open_clock_ignored():
    parsed = app_module.parse_journal(JOURNAL)
    tue = parsed["days"][date(2025, 11, 24)]
    assert tue[0]["minutes"] == 35
    fri = parsed["days"][date(2025, 11, 27)]
    assert fri[1]["minutes"] == 0


def test_empty_day_does_not_count():
    s = stats()
    assert date(2025, 11, 23) not in s["practiced"]


def test_streaks():
    s = stats()
    assert s["longest_streak"] == 4
    assert s["current_streak"] == 4


def test_streak_grace_when_today_missing():
    s = app_module.build_stats(JOURNAL, date(2025, 11, 28))
    assert s["current_streak"] == 4
    s2 = app_module.build_stats(JOURNAL, date(2025, 11, 29))
    assert s2["current_streak"] == 0


def test_languages():
    s = stats()
    assert s["lang_minutes"] == {
        "python": 65,
        "typescript": 70,
        "go": 10,
        "rust": 0,
    }
    assert s["lang_sessions"]["python"] == 4
    assert s["lang_share"] == {
        "python": 45,
        "typescript": 48,
        "go": 7,
        "rust": 0,
    }


def test_concepts():
    s = stats()
    assert s["concept_counts"] == {
        "algorithms": 2,
        "recursion": 1,
        "generics": 2,
        "control_flow": 1,
        "pointers": 1,
        "async": 1,
    }


def test_note_is_first_paragraph():
    parsed = app_module.parse_journal(JOURNAL)
    tue = parsed["days"][date(2025, 11, 24)]
    assert tue[0]["note"] == "First paragraph of the note."


# -- checklist notes ---------------------------------------------------------
# Regression for 2025-03-14: the session note was an org checkbox
# list, which the dashboard flattened into one line of "- [X] ..."
# text. (The day's LOGBOOK had also been misplaced under the day
# heading; moved it under the session, where it belongs, so
# the parser counts session LOGBOOKs only.)

CHECKLIST_JOURNAL = """#+TITLE: Example Journal

* Focus
:PROPERTIES:
:Focus:    Example Focus Review
:END:

* Days
** [2025-03-14 Fri]
*** sql joins :sql:
:LOGBOOK:
CLOCK: [2025-03-14 Fri 19:30]--[2025-03-14 Fri 20:07] =>  0:37
:END:
- [X] make example-project repo
- [ ] write initial example script
- plain list item
"""


def test_language_list_comes_from_tags_line():
    # added sql to the note's #+TAGS Language group on
    # 2025-03-14 and the graph ignored it, because LANGUAGES in the
    # app was the only list that counted. The note's list now wins.
    text = CHECKLIST_JOURNAL.replace(
        "#+TITLE: Example Journal\n",
        "#+TITLE: Example Journal\n#+TAGS: { Language : python sql }\n",
    )
    s = app_module.build_stats(text, date(2025, 3, 14))
    assert s["languages"] == ["python", "sql"]
    assert s["lang_minutes"]["sql"] == 37
    assert s["lang_sessions"]["sql"] == 1
    assert "sql" not in s["concept_counts"]
    assert s["recent"][0]["language"] == "sql"
    assert s["recent"][0]["concepts"] == []


def test_sql_is_a_language_by_default():
    # No #+TAGS line: the fallback list includes sql.
    s = app_module.build_stats(CHECKLIST_JOURNAL, date(2025, 3, 14))
    assert s["lang_sessions"]["sql"] == 1
    assert "sql" not in s["concept_counts"]


def test_checklist_session_minutes():
    parsed = app_module.parse_journal(CHECKLIST_JOURNAL)
    day = parsed["days"][date(2025, 3, 14)]
    assert day[0]["minutes"] == 37
    s = app_module.build_stats(CHECKLIST_JOURNAL, date(2025, 3, 14))
    assert s["day_minutes"][date(2025, 3, 14)] == 37
    assert s["total_minutes"] == 37
    assert s["recent"][0]["minutes"] == 37


def test_checklist_note_keeps_items_separate():
    parsed = app_module.parse_journal(CHECKLIST_JOURNAL)
    day = parsed["days"][date(2025, 3, 14)]
    assert day[0]["note"] == (
        "- [X] make example-project repo\n"
        "- [ ] write initial example script\n"
        "- plain list item"
    )
    note_html = day[0]["note_html"]
    assert '<ul class="checklist">' in note_html
    assert '<input type="checkbox" disabled checked> make example-project repo' in note_html
    assert '<input type="checkbox" disabled> write initial example script' in note_html
    assert "<li>plain list item</li>" in note_html


def test_checklist_renders_as_checkboxes(client, tmp_path, monkeypatch):
    p = tmp_path / "journal.org"
    p.write_text(CHECKLIST_JOURNAL, encoding="utf-8")
    monkeypatch.setattr(app_module, "JOURNAL_PATH", str(p))
    body = client.get("/").get_data(as_text=True)
    assert "37 min" in body
    assert 'type="checkbox" disabled checked' in body
    assert "- [X] make example-project repo - [ ]" not in body


def test_recent_order():
    s = stats()
    assert s["recent"][0]["title"] == "Reading session"
    assert s["recent"][0]["date"] == date(2025, 11, 27)
    assert s["recent"][-1]["title"] == "Sorting drills"


def test_heatmap_levels():
    s = stats()
    cells = {
        cell["date"]: cell
        for wk in s["heatmap"]
        for cell in wk
        if cell is not None
    }
    assert cells[date(2025, 11, 25)]["level"] == 3
    assert cells[date(2025, 11, 26)]["level"] == 1
    assert cells[date(2025, 11, 27)]["level"] == 2
    assert cells[date(2025, 11, 21)]["level"] == 0
    last_col = s["heatmap"][-1]
    assert last_col[-1] is None  # Saturday Nov 28 is in the future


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


def test_build_writes_static_files(tmp_path, monkeypatch):
    import build as build_module

    journal = tmp_path / "journal.org"
    journal.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.setattr(app_module, "JOURNAL_PATH", str(journal))
    out = tmp_path / "web"
    build_module.build(str(out))
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "Example Focus Review" in html
    assert "Utility types" in html
    data = json.loads((out / "stats.json").read_text(encoding="utf-8"))
    assert data["total_minutes"] == 145
    assert data["practiced"][0] == "2025-11-20"
    assert data["focus"]["course_url"].startswith("https://example.com/")


def test_timestamp_day_heading():
    text = JOURNAL.replace("** 251120 Friday", "** [2025-11-20 Fri]")
    s = app_module.build_stats(text, TODAY)
    assert s["day_minutes"][date(2025, 11, 20)] == 30


# -- habits hook ---------------------------------------------------------------

ZERO_JOURNAL = """#+TITLE: Example Journal

* Focus
:PROPERTIES:
:Focus:    Example Focus
:END:

* Days
** 251127 Friday
*** Reading session :python:
:LOGBOOK:
CLOCK: [2025-11-27 Fri 21:00]
:END:
Still in progress.
"""


def _build_with_recorder(tmp_path, monkeypatch, journal_text, today=TODAY):
    import build as build_module
    journal = tmp_path / "journal.org"
    journal.write_text(journal_text, encoding="utf-8")
    monkeypatch.setattr(app_module, "JOURNAL_PATH", str(journal))
    calls = []
    monkeypatch.setattr(build_module, "_post_habit_check",
                        lambda key, d: calls.append((key, d)))
    build_module.build(str(tmp_path / "web"), today=today)
    return calls


def test_habit_hook_fires_when_today_has_minutes(tmp_path, monkeypatch):
    calls = _build_with_recorder(tmp_path, monkeypatch, JOURNAL)
    assert calls == [("code-journal", "2025-11-27")]


def test_habit_hook_silent_when_today_zero_minutes(tmp_path, monkeypatch):
    s = app_module.build_stats(ZERO_JOURNAL, TODAY)
    assert s["day_minutes"].get(TODAY, 0) == 0
    calls = _build_with_recorder(tmp_path, monkeypatch, ZERO_JOURNAL)
    assert calls == []


def test_habit_hook_failure_does_not_fail_build(tmp_path, monkeypatch):
    import build as build_module
    journal = tmp_path / "journal.org"
    journal.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.setattr(app_module, "JOURNAL_PATH", str(journal))
    def boom(key, d):
        raise RuntimeError("api down")
    monkeypatch.setattr(build_module, "_post_habit_check", boom)
    out = tmp_path / "web"
    stats = build_module.build(str(out), today=TODAY)
    assert stats["total_sessions"] == 7
    assert (out / "index.html").exists()


# -- future-dated days ---------------------------------------------------------
# writes planning entries under future day headings. They are
# plans, not practice: the dashboard shows today and the past only.

FUTURE_JOURNAL = JOURNAL + """** 251128 Saturday
*** Planning ahead :python:planning:
:LOGBOOK:
CLOCK: [2025-11-28 Sat 07:00]--[2025-11-28 Sat 07:40] =>  0:40
:END:
Plans for tomorrow.
"""

FUTURE_DAY = date(2025, 11, 28)


def test_parse_journal_keeps_future_days():
    # The filter lives in build_stats, not the parser.
    parsed = app_module.parse_journal(FUTURE_JOURNAL)
    assert FUTURE_DAY in parsed["days"]
    assert parsed["days"][FUTURE_DAY][0]["title"] == "Planning ahead"


def test_future_day_absent_from_recent():
    s = app_module.build_stats(FUTURE_JOURNAL, TODAY)
    assert all(e["date"] <= TODAY for e in s["recent"])
    assert "Planning ahead" not in [e["title"] for e in s["recent"]]
    assert s["recent"][0]["title"] == "Reading session"


def test_future_day_not_counted_in_totals():
    s = app_module.build_stats(FUTURE_JOURNAL, TODAY)
    assert s["total_days"] == 5
    assert s["total_sessions"] == 7
    assert s["total_minutes"] == 145
    assert FUTURE_DAY not in s["practiced"]
    assert FUTURE_DAY not in s["day_minutes"]
    assert "planning" not in s["concept_counts"]
    assert s["lang_sessions"]["python"] == 4


def test_future_day_does_not_break_current_streak():
    # Regression: with the future day in `practiced`, practiced[-1] was
    # the future date, the streak anchor missed today/yesterday, and
    # the current streak collapsed to 0.
    s = app_module.build_stats(FUTURE_JOURNAL, TODAY)
    assert s["current_streak"] == 4
    assert s["longest_streak"] == 4


def test_future_day_appears_when_today_reaches_it():
    s = app_module.build_stats(FUTURE_JOURNAL, FUTURE_DAY)
    assert s["recent"][0]["title"] == "Planning ahead"
    assert s["recent"][0]["date"] == FUTURE_DAY
    assert s["total_days"] == 6
    assert s["total_sessions"] == 8
    assert s["total_minutes"] == 185
    assert FUTURE_DAY in s["practiced"]
    assert s["day_minutes"][FUTURE_DAY] == 40
    assert s["current_streak"] == 5
