# Code Journal web

A dashboard for a hand-coding practice journal, kept as an org-mode file.

The journal holds one heading per practice session under datetree
day headings, with Org CLOCK lines in LOGBOOK drawers for the time
spent and headline tags for the language and the concepts practiced.
This tool parses it and renders the profile: current and longest
streaks, a GitHub-style contribution heatmap for the last 26 weeks,
a language breakdown by time, concept counts, and the recent
sessions with their notes (checklist notes render as checkboxes).

It ships two ways from one package:

- As a Flask blueprint package for a shared web-tools host: the
  host calls `code_journal_web.register(app, url_prefix)` and
  serves the dashboard and its `/api/stats` JSON endpoint at that
  prefix behind its own SSO.
- As a static build: `python -m code_journal_web.build <dir>`
  writes `index.html` and `stats.json` into the directory, for any
  static file server. A file watcher can rebuild on every journal
  change.

## The journal format

```org
#+TAGS: { Language : python typescript go rust sql }

* Focus
:PROPERTIES:
:Focus:    Example Focus Review
:Course:   [[https://example.com/course][Example Course]]
:END:

* Days
** 251127 Friday
*** Async patterns :typescript:generics:async:
:LOGBOOK:
CLOCK: [2025-11-27 Fri 07:02]--[2025-11-27 Fri 07:27] =>  0:25
:END:
Promise combinators.
```

Day headings are `YYMMDD Weekday` or an inactive timestamp
(`[2025-11-27 Fri]`). The Language group of the file's `#+TAGS:`
line defines the language list; without one, the fallback list is
python, typescript, go, rust, sql. A headline tag on the language
list is the session's language; every other tag is a concept.
Future-dated days are planning entries, not practice, and are
excluded from every figure.

## Configuration

Everything site-specific comes from the environment the host
provides; the package has no built-in paths or credentials.
`env.example` shows the shape:

- `CODE_JOURNAL_PATH` (required): the org-mode journal file. The
  package refuses to run without it.
- `CODE_JOURNAL_TZ` (optional, default UTC): the timezone "today"
  is computed in.
- `CODE_JOURNAL_OUT_DIR` (optional): the static build's output
  directory, when it is not passed as an argument.
- `CODE_JOURNAL_HABITS_URL`, `CODE_JOURNAL_HABITS_TOKEN`,
  `CODE_JOURNAL_HABITS_KEY` (optional): the static build's habits
  webhook hook. Off unless the URL is set; when a build sees
  practice time today it POSTs a check-in for the named habit
  (default `code-journal`), and a failed check-in never fails the
  build.

## Development

```
uv run pytest
```

The tests are hermetic: synthetic journals in temporary files,
mounted through the real register() contract, plus refusal coverage
for the required configuration. No test touches a real journal.
`scripts/bin/run-checks` is the full check: the suite plus the
estate's central public-repo gate.

## Deployment on the estate

The estate serves the static build: a path watcher rebuilds when
the journal changes, and the build runs from a dedicated serving
clone (never edited by hand) that a per-minute timer fast-forwards,
so a push to `main` deploys on the next timer tick with no version
bump. Every blueprint response carries an `X-Code-Journal-Web`
header with the package version, so a `curl -I` of the page tells
you what is deployed.

## License

MIT.
