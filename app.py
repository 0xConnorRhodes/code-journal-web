"""Coding Gym dashboard.

Reads an org-mode journal (datetree-style day headings, one
heading per practice session, Org CLOCK lines for time, headline tags
for language and concepts) and renders the Profile dashboard: streaks,
a GitHub-style contribution heatmap, a language breakdown, concept
counts, and recent entries. Parsing and aggregation are pure
functions; the route just reads the file and renders.
"""

import html
import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, render_template_string

app = Flask(__name__)

JOURNAL_PATH = os.getenv(
    "CODE_JOURNAL_PATH", "/path/to/journal.org"
)
TZ = ZoneInfo("America/Chicago")

# Fallback language list: a headline tag on the language list is
# the session's language; every other tag is a concept tag. The
# journal's own list wins: parse_journal reads the Language group
# from the file's #+TAGS line, so adding a language there is
# enough, no code change needed.
LANGUAGES = ["python", "typescript", "go", "rust", "sql"]
TAGS_LINE_RE = re.compile(r"^#\+TAGS:\s*\{[^}]*?\bLanguage\s*:\s*([^}]+)\}", re.IGNORECASE)

HEADING_RE = re.compile(r"^(\*+)\s+(.*\S)\s*$")
DAY_RE = re.compile(r"^(\d{6})\s+\w+$")
DAY_TS_RE = re.compile(r"^\[(\d{4})-(\d{2})-(\d{2}) [A-Z][a-z][a-z]\]$")
TAGS_RE = re.compile(r"^(.*?)\s+(:[A-Za-z0-9_@#%:]+:)$")
CLOCK_RE = re.compile(
    r"^CLOCK:\s*\[(\d{4}-\d{2}-\d{2}) \w+ (\d{2}):(\d{2})\]"
    r"--\[(\d{4}-\d{2}-\d{2}) \w+ (\d{2}):(\d{2})\]"
)
CLOCK_OPEN_RE = re.compile(r"^CLOCK:\s*\[")
PROP_RE = re.compile(r"^:([A-Za-z_]+):\s*(.*)$")
ORG_LINK_RE = re.compile(r"^\[\[(.+?)\]\[(.+)\]\]$")
CHECKBOX_RE = re.compile(r"^-\s+\[( |x|X)\]\s+(.*\S)\s*$")
LIST_ITEM_RE = re.compile(r"^-\s+(.*\S)\s*$")


def _is_list_line(text):
    return bool(LIST_ITEM_RE.match(text))


def _note_html(para):
    """Render a note paragraph as HTML: org checkbox/plain list items
    become a list (checkboxes as disabled inputs), other lines become
    a paragraph with wrapped lines joined by a space."""
    blocks = []
    items = []  # (checked or None, text); None means a plain list item
    prose = []

    def flush_items():
        if not items:
            return
        is_check = any(checked is not None for checked, _ in items)
        cls = ' class="checklist"' if is_check else ""
        lis = []
        for checked, text in items:
            if checked is None:
                lis.append(f"<li>{html.escape(text)}</li>")
            else:
                mark = " checked" if checked else ""
                lis.append(
                    f'<li><input type="checkbox" disabled{mark}> '
                    f"{html.escape(text)}</li>"
                )
        blocks.append(f"<ul{cls}>{''.join(lis)}</ul>")
        items.clear()

    def flush_prose():
        if prose:
            blocks.append(f"<p>{html.escape(' '.join(prose))}</p>")
            prose.clear()

    for text in para:
        cm = CHECKBOX_RE.match(text)
        if cm:
            flush_prose()
            items.append((cm.group(1).lower() == "x", cm.group(2).strip()))
            continue
        lm = LIST_ITEM_RE.match(text)
        if lm:
            flush_prose()
            items.append((None, lm.group(1).strip()))
            continue
        flush_items()
        prose.append(text)
    flush_items()
    flush_prose()
    return "".join(blocks)


def _note_text(para):
    """Plain-text note: list items keep their own line, wrapped prose
    lines join with a space."""
    out = []
    for text in para:
        if out and not _is_list_line(text) and not _is_list_line(out[-1]):
            out[-1] = f"{out[-1]} {text}"
        else:
            out.append(text)
    return "\n".join(out)


def _parse_day(text):
    m = DAY_TS_RE.match(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = DAY_RE.match(text)
    if not m:
        return None
    digits = m.group(1)
    try:
        return date(2000 + int(digits[0:2]), int(digits[2:4]), int(digits[4:6]))
    except ValueError:
        return None


def _split_tags(heading_text):
    m = TAGS_RE.match(heading_text)
    if not m:
        return heading_text.strip(), []
    tags = [t for t in m.group(2).strip(":").split(":") if t]
    return m.group(1).strip(), tags


def _clock_minutes(line):
    m = CLOCK_RE.match(line)
    if not m:
        return 0
    start = datetime.strptime(f"{m.group(1)} {m.group(2)}:{m.group(3)}",
                              "%Y-%m-%d %H:%M")
    end = datetime.strptime(f"{m.group(4)} {m.group(5)}:{m.group(6)}",
                            "%Y-%m-%d %H:%M")
    return max(0, int((end - start).total_seconds() // 60))


def parse_journal(text):
    """Return {focus: {name, course, course_url}, days: {date: [session, ...]}}
    where a session is {title, language, concepts, minutes, note,
    note_html}. Time lives in a LOGBOOK under the session heading."""
    focus = {"name": "", "course": "", "course_url": ""}
    days = {}
    languages = list(LANGUAGES)
    section = None  # "focus" | "days"
    current_day = None
    session = None
    in_drawer = None  # "PROPERTIES" | "LOGBOOK" | other drawer name
    note_lines = []

    def flush_note():
        if session is not None and note_lines:
            para = []
            for line in note_lines:
                if line.strip():
                    para.append(line.strip())
                elif para:
                    break
            session["note"] = _note_text(para)
            session["note_html"] = _note_html(para)
        note_lines.clear()

    for raw in text.splitlines():
        line = raw.rstrip()
        tm = TAGS_LINE_RE.match(line)
        if tm:
            langs = [t for t in tm.group(1).split() if t]
            if langs:
                languages = langs
            continue
        hm = HEADING_RE.match(line)
        if hm:
            flush_note()
            in_drawer = None
            level = len(hm.group(1))
            heading = hm.group(2)
            if level == 1:
                section = heading.strip().lower()
                current_day = None
                session = None
            elif level == 2 and section == "days":
                current_day = _parse_day(heading)
                session = None
                if current_day is not None:
                    days.setdefault(current_day, [])
            elif level == 3 and section == "days" and current_day is not None:
                title, tags = _split_tags(heading)
                language = next((t for t in tags if t in languages), None)
                concepts = [t for t in tags if t not in languages]
                session = {
                    "title": title,
                    "language": language,
                    "concepts": concepts,
                    "minutes": 0,
                    "note": "",
                    "note_html": "",
                }
                days[current_day].append(session)
            else:
                session = None
            continue
        stripped = line.strip()
        if stripped == ":END:":
            in_drawer = None
            continue
        if stripped.startswith(":") and stripped.endswith(":") and " " not in stripped:
            in_drawer = stripped.strip(":")
            continue
        if in_drawer == "PROPERTIES" and section == "focus":
            pm = PROP_RE.match(stripped)
            if pm:
                key = pm.group(1).lower()
                value = pm.group(2).strip()
                if key == "focus":
                    focus["name"] = value
                elif key == "course":
                    lm = ORG_LINK_RE.match(value)
                    if lm:
                        focus["course_url"] = lm.group(1)
                        focus["course"] = lm.group(2)
                    else:
                        focus["course"] = value
            continue
        if in_drawer == "LOGBOOK" and session is not None:
            if CLOCK_RE.match(stripped):
                session["minutes"] += _clock_minutes(stripped)
            continue
        if in_drawer:
            continue
        if session is not None and not CLOCK_OPEN_RE.match(stripped):
            note_lines.append(line)
    flush_note()
    return {"focus": focus, "days": days, "languages": languages}


def aggregate(parsed, today):
    days = parsed["days"]
    languages = parsed.get("languages") or list(LANGUAGES)
    practiced = sorted(d for d, s in days.items() if s)
    total_minutes = sum(
        s["minutes"] for sessions in days.values() for s in sessions
    )
    total_sessions = sum(len(s) for s in days.values())

    lang_minutes = {lang: 0 for lang in languages}
    lang_sessions = {lang: 0 for lang in languages}
    concept_counts = {}
    for sessions in days.values():
        for s in sessions:
            if s["language"] in lang_minutes:
                lang_minutes[s["language"]] += s["minutes"]
                lang_sessions[s["language"]] += 1
            for c in s["concepts"]:
                concept_counts[c] = concept_counts.get(c, 0) + 1

    # Streaks over practiced dates.
    longest = 0
    run = 0
    prev = None
    for d in practiced:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        longest = max(longest, run)
        prev = d
    current = 0
    anchor = None
    if practiced and practiced[-1] in (today, today - timedelta(days=1)):
        anchor = practiced[-1]
    if anchor is not None:
        pset = set(practiced)
        d = anchor
        while d in pset:
            current += 1
            d -= timedelta(days=1)

    recent = []
    for d in sorted(days.keys(), reverse=True):
        for s in reversed(days[d]):
            recent.append({"date": d, **s})
    recent = recent[:10]

    day_minutes = {
        d: sum(s["minutes"] for s in sessions) for d, sessions in days.items()
    }
    return {
        "total_minutes": total_minutes,
        "total_hours": round(total_minutes / 60, 1),
        "total_days": len(practiced),
        "total_sessions": total_sessions,
        "current_streak": current,
        "longest_streak": longest,
        "lang_minutes": lang_minutes,
        "lang_sessions": lang_sessions,
        "concept_counts": concept_counts,
        "recent": recent,
        "day_minutes": day_minutes,
        "practiced": practiced,
        "languages": languages,
    }


def heatmap_weeks(day_minutes, practiced, today, weeks=26):
    """GitHub-style grid: list of week columns, each 7 cells
    (Sunday..Saturday) of {date, minutes, level} or None."""
    # Sunday on or before today.
    end_sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    start = end_sunday - timedelta(weeks=weeks - 1)
    practiced = set(practiced)
    grid = []
    for w in range(weeks):
        col = []
        for dow in range(7):
            d = start + timedelta(days=w * 7 + dow)
            if d > today:
                col.append(None)
                continue
            mins = day_minutes.get(d, 0)
            level = 0
            if d in practiced:
                level = 1 if mins < 20 else 2 if mins < 40 else 3 if mins < 60 else 4
            h, m = divmod(mins, 60)
            dur = f"{h} hr {m} min" if h and m else f"{h} hr" if h else f"{m} min"
            label = (
                f"{dur} studied on {d:%a, %b} {d.day}"
                if mins
                else f"No study time on {d:%a, %b} {d.day}"
            )
            col.append(
                {"date": d, "minutes": mins, "level": level, "label": label}
            )
        grid.append(col)
    return grid


def build_stats(text, today):
    parsed = parse_journal(text)
    # Future-dated days are planning entries, not practice: the
    # dashboard shows today and the past only. Filtering here, rather
    # than in parse_journal, keeps the parser's contract intact and
    # covers every derived figure (recent list, streaks, totals,
    # day_minutes) in one place.
    visible = {d: s for d, s in parsed["days"].items() if d <= today}
    stats = aggregate({**parsed, "days": visible}, today)
    stats["focus"] = parsed["focus"]
    stats["heatmap"] = heatmap_weeks(
        stats["day_minutes"], stats["practiced"], today
    )
    lang_total = sum(stats["lang_minutes"].values())
    stats["lang_share"] = {
        lang: (round(100 * mins / lang_total) if lang_total else 0)
        for lang, mins in stats["lang_minutes"].items()
    }
    return stats


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Coding Gym</title>
<style>
 body{font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;
   margin:0;background:#f6f8fa;color:#1f2328}
 .wrap{max-width:880px;margin:0 auto;padding:24px 16px 48px}
 h1{font-size:26px;margin:0 0 4px}
 .focus{color:#59636e;margin-bottom:20px}
 .focus b{color:#1f2328}
 .focus-name{font-size:20px;font-weight:600;color:#1f2328}
 .focus-course{margin-top:2px}
 .focus-course a{color:#0969da;text-decoration:none}
 .focus-course a:hover{text-decoration:underline}
 .stats{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:24px}
 .stat{background:#fff;border:1px solid #d1d9e0;border-radius:8px;
   padding:12px 16px;min-width:120px}
 .stat .n{font-size:24px;font-weight:600}
 .stat .l{color:#59636e;font-size:13px}
 h2{font-size:16px;margin:24px 0 10px}
 .heat{display:flex;gap:3px;overflow-x:auto;padding-bottom:4px}
 .wk{display:flex;flex-direction:column;gap:3px}
 .cell{width:11px;height:11px;border-radius:2px;background:#ebedf0}
 .cell.l1{background:#9be9a8}.cell.l2{background:#40c463}
 .cell.l3{background:#30a14e}.cell.l4{background:#216e39}
 .cell.none{background:transparent}
 .tip{position:fixed;z-index:10;pointer-events:none;background:#24292f;color:#fff;padding:4px 8px;border-radius:6px;font-size:12px;white-space:nowrap;opacity:0;transition:opacity .08s}
 .tip.on{opacity:1}
 .bar{display:flex;height:14px;border-radius:6px;overflow:hidden;
   border:1px solid #d1d9e0}
 .seg.python{background:#3572A5}.seg.typescript{background:#3178c6}
 .seg.go{background:#00ADD8}.seg.rust{background:#dea584}
 .seg.sql{background:#e38c00}
 .legend{display:flex;gap:16px;flex-wrap:wrap;margin-top:8px;font-size:13px;color:#59636e}
 .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
 .dot.python{background:#3572A5}.dot.typescript{background:#3178c6}
 .dot.go{background:#00ADD8}.dot.rust{background:#dea584}
 .dot.sql{background:#e38c00}
 .chips{display:flex;gap:8px;flex-wrap:wrap}
 .chip{background:#fff;border:1px solid #d1d9e0;border-radius:999px;
   padding:3px 10px;font-size:13px}
 .chip b{font-weight:600}
 .entry{background:#fff;border:1px solid #d1d9e0;border-radius:8px;
   padding:12px 16px;margin-bottom:10px}
 .entry .meta{color:#59636e;font-size:13px;margin-bottom:2px}
 .entry .title{font-weight:600}
 .tag{display:inline-block;border-radius:999px;padding:1px 8px;font-size:12px;
   background:#ddf4ff;color:#0969da;margin-left:6px}
 .tag.concept{background:#f6f8fa;color:#59636e;border:1px solid #d1d9e0}
 .note{color:#1f2328;margin-top:4px}
 .note p{margin:4px 0}
 .note ul{margin:4px 0;padding-left:20px}
 .note ul.checklist{list-style:none;padding-left:2px}
 .note li{margin:2px 0}
 .note li input[type=checkbox]{margin-right:6px}
 .empty{color:#59636e}
</style></head><body><div class="wrap">
<h1>Coding Gym</h1>
{% if focus.name or focus.course %}<div class="focus">{% if focus.name %}<div class="focus-name">{{ focus.name }}</div>{% endif %}
{% if focus.course %}<div class="focus-course">{% if focus.course_url %}<a href="{{ focus.course_url }}">{{ focus.course }}</a>{% else %}<b>{{ focus.course }}</b>{% endif %}</div>{% endif %}</div>{% endif %}
<div class="stats">
 <div class="stat"><div class="n">{{ current_streak }}</div><div class="l">day streak</div></div>
 <div class="stat"><div class="n">{{ longest_streak }}</div><div class="l">longest streak</div></div>
 <div class="stat"><div class="n">{{ total_days }}</div><div class="l">practice days</div></div>
 <div class="stat"><div class="n">{{ total_hours }}</div><div class="l">hours practiced</div></div>
 <div class="stat"><div class="n">{{ total_sessions }}</div><div class="l">sessions</div></div>
</div>
<h2>Last 26 weeks</h2>
<div class="heat">
{% for wk in heatmap %}<div class="wk">
{% for cell in wk %}{% if cell is none %}<div class="cell none"></div>
{% else %}<div class="cell l{{ cell.level }}" data-tip="{{ cell.label }}"></div>{% endif %}
{% endfor %}</div>{% endfor %}
</div>
{% if total_minutes %}
<h2>Languages by time</h2>
<div class="bar">
{% for lang in languages %}{% if lang_share[lang] %}<div class="seg {{ lang }}" style="width:{{ lang_share[lang] }}%"></div>{% endif %}{% endfor %}
</div>
<div class="legend">
{% for lang in languages %}{% if lang_sessions[lang] %}<span><span class="dot {{ lang }}"></span>{{ lang }} · {{ lang_share[lang] }}% · {{ lang_sessions[lang] }} sessions</span>{% endif %}{% endfor %}
</div>
{% endif %}
{% if concept_counts %}
<h2>Concepts</h2>
<div class="chips">
{% for name, count in concept_counts|dictsort(by='value', reverse=true) %}<span class="chip">{{ name }} <b>×{{ count }}</b></span>{% endfor %}
</div>
{% endif %}
<h2>Recent sessions</h2>
{% if recent %}
{% for e in recent %}
<div class="entry">
 <div class="meta">{{ e.date.strftime('%a %b %d, %Y') }} · {{ e.minutes }} min</div>
 <div class="title">{{ e.title }}{% if e.language %}<span class="tag">{{ e.language }}</span>{% endif %}{% for c in e.concepts %}<span class="tag concept">{{ c }}</span>{% endfor %}</div>
 {% if e.note_html %}<div class="note">{{ e.note_html|safe }}</div>{% elif e.note %}<div class="note">{{ e.note }}</div>{% endif %}
</div>
{% endfor %}
{% else %}
<p class="empty">No sessions logged yet.</p>
{% endif %}
</div>
<script>
(function(){
  var tip=document.createElement('div');tip.className='tip';document.body.appendChild(tip);
  document.querySelectorAll('.cell[data-tip]').forEach(function(c){
    c.addEventListener('mouseenter',function(){
      tip.textContent=c.getAttribute('data-tip');
      var r=c.getBoundingClientRect();tip.classList.add('on');
      var w=tip.offsetWidth;
      var x=Math.min(Math.max(4,r.left+r.width/2-w/2),window.innerWidth-w-4);
      tip.style.left=x+'px';tip.style.top=(r.top-tip.offsetHeight-6)+'px';
    });
    c.addEventListener('mouseleave',function(){tip.classList.remove('on');});
  });
})();
</script></body></html>"""


def _load_stats():
    try:
        with open(JOURNAL_PATH, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        text = ""
    return build_stats(text, datetime.now(TZ).date())


@app.route("/")
def index():
    stats = _load_stats()
    return render_template_string(PAGE, **stats)


@app.route("/api/stats")
def api_stats():
    stats = _load_stats()
    out = {k: v for k, v in stats.items() if k not in ("heatmap", "recent")}
    out["recent"] = [
        {**e, "date": e["date"].isoformat()} for e in stats["recent"]
    ]
    out["day_minutes"] = {
        d.isoformat(): m for d, m in stats["day_minutes"].items()
    }
    return jsonify(out)
