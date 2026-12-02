"""Static build for the Coding Gym dashboard.

Renders app.py's dashboard to index.html plus a stats.json, for the
a systemd service: a path unit watches
journal.org and runs this on every change, and Caddy serves
the output directory. Usage: python build.py [output-dir]
"""

import json
import os
import sys
import urllib.request
from datetime import datetime

from flask import render_template_string

import app as app_module


def render_html(stats):
    with app_module.app.app_context():
        return render_template_string(
            app_module.PAGE, languages=app_module.LANGUAGES, **stats
        )


def stats_json(stats):
    out = {k: v for k, v in stats.items() if k not in ("heatmap", "recent")}
    out["recent"] = [
        {**e, "date": e["date"].isoformat()} for e in stats["recent"]
    ]
    out["day_minutes"] = {
        d.isoformat(): m for d, m in stats["day_minutes"].items()
    }
    out["practiced"] = [d.isoformat() for d in stats["practiced"]]
    return out


# -- Habits hook ------------------------------------------------------
# When today is verifiably done, mark the matching habit checked via
# the API (POST to the habits check endpoint, key "code-journal"). Never fails
# the build: any error is logged to stderr and swallowed.

HABITS_API_URL = os.getenv(
    "HABITS_API_URL", "")


def _post_habit_check(key, date_str):
    """One POST to the habits API. Tests replace this with a recorder."""
    req = urllib.request.Request(
        HABITS_API_URL,
        data=json.dumps({"habit": key, "date": date_str, "done": True}).encode(),
        headers={"Content-Type": "application/json",
                 "x-habits-token": os.getenv("HABITS_TOKEN", "")},
        method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def notify_habit_done(key, today):
    try:
        _post_habit_check(key, today.isoformat())
    except Exception as e:  # network, API down, bad response: log, swallow
        print(f"habits check failed for {key}: {e}", file=sys.stderr)


def build(outdir, today=None):
    today = today or datetime.now(app_module.TZ).date()
    with open(app_module.JOURNAL_PATH, encoding="utf-8") as f:
        text = f.read()
    stats = app_module.build_stats(text, today)
    os.makedirs(outdir, exist_ok=True)
    for name, content in (
        ("index.html", render_html(stats)),
        ("stats.json", json.dumps(stats_json(stats), indent=1)),
    ):
        tmp = os.path.join(outdir, f".{name}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, os.path.join(outdir, name))
    # Done means a clocked session with real time today; a bare
    # clock-in with zero minutes does not count.
    if stats["day_minutes"].get(today, 0) > 0:
        notify_habit_done("code-journal", today)
    return stats


def main(argv):
    outdir = argv[1] if len(argv) > 1 else "/var/lib/code-journal-web"
    stats = build(outdir)
    print(
        f"code journal built: {stats['total_sessions']} sessions, "
        f"streak {stats['current_streak']} -> {outdir}"
    )


if __name__ == "__main__":
    main(sys.argv)
