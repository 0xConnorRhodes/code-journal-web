"""Code Journal web: the Coding Gym dashboard package.

A dashboard over an org-mode hand-coding practice journal: streaks,
a contribution-style heatmap, a language breakdown, concept counts,
and recent sessions. The shared web-tools host mounts it by calling
code_journal_web.register(host_app, url_prefix); the static build
(python -m code_journal_web.build) renders the same dashboard to
index.html + stats.json for static hosting.
"""

from .blueprint import VERSION, bp, register

__all__ = ["VERSION", "bp", "register"]
