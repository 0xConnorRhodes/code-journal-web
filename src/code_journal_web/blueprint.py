"""Code Journal web: the Coding Gym dashboard as a Flask blueprint.

The shared web-tools host mounts this blueprint at a tool prefix;
the package also renders through the static build
(code_journal_web.build) for static hosting. Both paths render the
same template from the same figures (journal.build_stats).

Configuration comes from the host environment, never from defaults
baked into the package: CODE_JOURNAL_PATH is required (the journal
is the user's own data file; there is no sensible built-in path),
and register() refuses to mount without it. CODE_JOURNAL_TZ names
the timezone "today" is computed in (default UTC).
"""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, jsonify, render_template

from . import journal as journal_module

bp = Blueprint("code_journal_web", __name__, template_folder="templates")

# The package version, stamped on every response this blueprint
# serves. The host deploys this package by fast-forwarding a serving
# clone and restarting, so the header is the live version signal:
# `curl -I` the page and compare with the repo.
VERSION = "0.1.0"


@bp.after_request
def _version_header(response):
    response.headers["X-Code-Journal-Web"] = VERSION
    return response


def journal_path():
    """The configured journal path, or a clear error when unset."""
    path = os.getenv("CODE_JOURNAL_PATH", "")
    if not path:
        raise RuntimeError(
            "CODE_JOURNAL_PATH is not set: Code Journal web needs the "
            "path of the org-mode journal file to render (see "
            "env.example)."
        )
    return path


def timezone():
    return ZoneInfo(os.getenv("CODE_JOURNAL_TZ", "UTC"))


def register(host_app, url_prefix):
    """Mount this tool on the shared web-tools host.

    The mount contract: the host calls register() with its Flask app
    and the URL prefix for this tool. Mounting validates the required
    configuration, so a misconfigured host fails at startup instead of
    serving errors.
    """
    journal_path()
    host_app.register_blueprint(bp, url_prefix=url_prefix)


def _load_stats():
    try:
        with open(journal_path(), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    return journal_module.build_stats(text, datetime.now(timezone()).date())


@bp.route("/")
def index():
    return render_template("code_journal.html", **_load_stats())


@bp.route("/api/stats")
def api_stats():
    return jsonify(journal_module.stats_json(_load_stats()))
