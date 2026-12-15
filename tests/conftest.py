"""Shared fixtures for the Code Journal web tests.

The journal texts are synthetic: invented sessions, an example
course, example.com links. The client fixture mounts the blueprint
through the real register() contract on a fresh Flask app, with the
journal path and timezone provided through the environment exactly
as a host provides them. No test touches a real journal file, holds
a production value, or names one (run-checks enforces that).
"""

from datetime import date

import pytest
from flask import Flask

from code_journal_web import register

TODAY = date(2025, 11, 27)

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


@pytest.fixture
def journal_file(tmp_path):
    return tmp_path / "journal.org"


@pytest.fixture
def client(journal_file, monkeypatch):
    journal_file.write_text(JOURNAL, encoding="utf-8")
    monkeypatch.setenv("CODE_JOURNAL_PATH", str(journal_file))
    monkeypatch.setenv("CODE_JOURNAL_TZ", "UTC")
    app = Flask(__name__)
    register(app, "/")
    return app.test_client()
