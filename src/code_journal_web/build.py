"""Static build for the Coding Gym dashboard.

Renders the dashboard to index.html plus a stats.json in an output
directory, for static hosting: a file watcher runs this whenever the
journal changes, and a static file server serves the output
directory. Usage: python -m code_journal_web.build [output-dir]
(the output directory may also come from CODE_JOURNAL_OUT_DIR).

The habits hook: when the build sees practice time today, it can
POST a check-in to a habits webhook. The hook is off unless
CODE_JOURNAL_HABITS_URL is configured; CODE_JOURNAL_HABITS_TOKEN
(when set) goes in the x-habits-token header, and
CODE_JOURNAL_HABITS_KEY names the habit in the payload (default
"code-journal"). The hook never fails the build: any error is
logged to stderr and swallowed.
"""

import json
import os
import sys
import urllib.request
from datetime import datetime

from flask import Flask, render_template

from . import journal as journal_module
from .blueprint import journal_path, register, timezone


def render_html(stats):
    app = Flask(__name__)
    register(app, "/")
    with app.app_context():
        return render_template("code_journal.html", **stats)


def _post_habit_check(key, date_str):
    """One POST to the habits webhook. Tests replace this with a
    recorder."""
    req = urllib.request.Request(
        os.environ["CODE_JOURNAL_HABITS_URL"],
        data=json.dumps(
            {"habit": key, "date": date_str, "done": True}
        ).encode(),
        headers={
            "Content-Type": "application/json",
            "x-habits-token": os.getenv("CODE_JOURNAL_HABITS_TOKEN", ""),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def notify_habit_done(key, today):
    try:
        _post_habit_check(key, today.isoformat())
    except Exception as e:  # network, API down, bad response: log, swallow
        print(f"habits check failed for {key}: {e}", file=sys.stderr)


def build(outdir, today=None):
    today = today or datetime.now(timezone()).date()
    with open(journal_path(), encoding="utf-8") as f:
        text = f.read()
    stats = journal_module.build_stats(text, today)
    os.makedirs(outdir, exist_ok=True)
    for name, content in (
        ("index.html", render_html(stats)),
        ("stats.json", json.dumps(journal_module.stats_json(stats), indent=1)),
    ):
        tmp = os.path.join(outdir, f".{name}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, os.path.join(outdir, name))
    # Done means a clocked session with real time today; a bare
    # clock-in with zero minutes does not count. The hook is off
    # unless its URL is configured.
    if os.getenv("CODE_JOURNAL_HABITS_URL") and (
        stats["day_minutes"].get(today, 0) > 0
    ):
        notify_habit_done(
            os.getenv("CODE_JOURNAL_HABITS_KEY", "code-journal"), today
        )
    return stats


def main(argv):
    outdir = argv[1] if len(argv) > 1 else os.getenv("CODE_JOURNAL_OUT_DIR", "")
    if not outdir:
        print(
            "usage: python -m code_journal_web.build <output-dir> "
            "(or set CODE_JOURNAL_OUT_DIR)",
            file=sys.stderr,
        )
        raise SystemExit(2)
    stats = build(outdir)
    print(
        f"code journal built: {stats['total_sessions']} sessions, "
        f"streak {stats['current_streak']} -> {outdir}"
    )


if __name__ == "__main__":
    main(sys.argv)
