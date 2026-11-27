"""Static build for the Code Journal dashboard.

Renders app.py's dashboard to index.html plus a stats.json, for the
a systemd service: a path unit watches
journal.org and runs this on every change, and Caddy serves
the output directory. Usage: python build.py [output-dir]
"""

import json
import os
import sys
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


def build(outdir):
    with open(app_module.JOURNAL_PATH, encoding="utf-8") as f:
        text = f.read()
    stats = app_module.build_stats(
        text, datetime.now(app_module.TZ).date()
    )
    os.makedirs(outdir, exist_ok=True)
    for name, content in (
        ("index.html", render_html(stats)),
        ("stats.json", json.dumps(stats_json(stats), indent=1)),
    ):
        tmp = os.path.join(outdir, f".{name}.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(content)
        os.replace(tmp, os.path.join(outdir, name))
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
