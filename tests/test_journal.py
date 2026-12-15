"""The journal parser and aggregator: pure-function tests."""

from datetime import date

from code_journal_web import journal
from conftest import CHECKLIST_JOURNAL, JOURNAL, TODAY





def stats():
    return journal.build_stats(JOURNAL, TODAY)


def test_parse_focus():
    parsed = journal.parse_journal(JOURNAL)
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
    parsed = journal.parse_journal(JOURNAL)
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
    s = journal.build_stats(JOURNAL, date(2025, 11, 28))
    assert s["current_streak"] == 4
    s2 = journal.build_stats(JOURNAL, date(2025, 11, 29))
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
    parsed = journal.parse_journal(JOURNAL)
    tue = parsed["days"][date(2025, 11, 24)]
    assert tue[0]["note"] == "First paragraph of the note."


# -- checklist notes ---------------------------------------------------------
# Regression for 2025-03-14: the session note was an org checkbox
# list, which the dashboard flattened into one line of "- [X] ..."
# text. (The day's LOGBOOK had also been misplaced under the day
# heading; moved it under the session, where it belongs, so
# the parser counts session LOGBOOKs only.)



def test_language_list_comes_from_tags_line():
    # added sql to the note's #+TAGS Language group on
    # 2025-03-14 and the graph ignored it, because LANGUAGES in the
    # app was the only list that counted. The note's list now wins.
    text = CHECKLIST_JOURNAL.replace(
        "#+TITLE: Example Journal\n",
        "#+TITLE: Example Journal\n#+TAGS: { Language : python sql }\n",
    )
    s = journal.build_stats(text, date(2025, 3, 14))
    assert s["languages"] == ["python", "sql"]
    assert s["lang_minutes"]["sql"] == 37
    assert s["lang_sessions"]["sql"] == 1
    assert "sql" not in s["concept_counts"]
    assert s["recent"][0]["language"] == "sql"
    assert s["recent"][0]["concepts"] == []


def test_sql_is_a_language_by_default():
    # No #+TAGS line: the fallback list includes sql.
    s = journal.build_stats(CHECKLIST_JOURNAL, date(2025, 3, 14))
    assert s["lang_sessions"]["sql"] == 1
    assert "sql" not in s["concept_counts"]


def test_checklist_session_minutes():
    parsed = journal.parse_journal(CHECKLIST_JOURNAL)
    day = parsed["days"][date(2025, 3, 14)]
    assert day[0]["minutes"] == 37
    s = journal.build_stats(CHECKLIST_JOURNAL, date(2025, 3, 14))
    assert s["day_minutes"][date(2025, 3, 14)] == 37
    assert s["total_minutes"] == 37
    assert s["recent"][0]["minutes"] == 37


def test_checklist_note_keeps_items_separate():
    parsed = journal.parse_journal(CHECKLIST_JOURNAL)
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





def test_timestamp_day_heading():
    text = JOURNAL.replace("** 251120 Friday", "** [2025-11-20 Fri]")
    s = journal.build_stats(text, TODAY)
    assert s["day_minutes"][date(2025, 11, 20)] == 30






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
    parsed = journal.parse_journal(FUTURE_JOURNAL)
    assert FUTURE_DAY in parsed["days"]
    assert parsed["days"][FUTURE_DAY][0]["title"] == "Planning ahead"


def test_future_day_absent_from_recent():
    s = journal.build_stats(FUTURE_JOURNAL, TODAY)
    assert all(e["date"] <= TODAY for e in s["recent"])
    assert "Planning ahead" not in [e["title"] for e in s["recent"]]
    assert s["recent"][0]["title"] == "Reading session"


def test_future_day_not_counted_in_totals():
    s = journal.build_stats(FUTURE_JOURNAL, TODAY)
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
    s = journal.build_stats(FUTURE_JOURNAL, TODAY)
    assert s["current_streak"] == 4
    assert s["longest_streak"] == 4


def test_future_day_appears_when_today_reaches_it():
    s = journal.build_stats(FUTURE_JOURNAL, FUTURE_DAY)
    assert s["recent"][0]["title"] == "Planning ahead"
    assert s["recent"][0]["date"] == FUTURE_DAY
    assert s["total_days"] == 6
    assert s["total_sessions"] == 8
    assert s["total_minutes"] == 185
    assert FUTURE_DAY in s["practiced"]
    assert s["day_minutes"][FUTURE_DAY] == 40
    assert s["current_streak"] == 5
