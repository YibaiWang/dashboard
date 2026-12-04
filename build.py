"""Merge sessions/*.json into data.json for the dashboard. Run: python build.py
Times are local Central time, "YYYY-MM-DD HH:MM"; older entries with only a date are accepted."""
from html.parser import HTMLParser
import json, glob, os, re, sys, datetime

here = os.path.dirname(os.path.abspath(__file__))
REQ = ["session", "project", "updated", "status", "conclusion"]
STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?$")
out, bad, warn, recent = [], [], [], []
WAITS = ("user", "github", "data", "session")


def classify(o):
    """Open item -> {"text", "waits"}. Explicit {"text","waits"} wins; else read the trailing "(...)" tag:
    user/you -> user; Github Manager -> github; data/measurement -> data; anything else -> session."""
    if isinstance(o, dict):
        w = o.get("waits", "session")
        return {"text": o.get("text", ""), "waits": w if w in WAITS else "session"}
    m = re.search(r"\(([^()]*)\)\s*$", o)
    tag = (m.group(1) if m else "").lower()
    text = o[:m.start()].rstrip() if m else o
    if re.search(r"\buser\b|\byou\b", tag):
        w = "user"
    elif "github" in tag:
        w = "github"
    elif re.search(r"\bdata\b|measure", tag):
        w = "data"
    else:
        w = "session"
    return {"text": text, "waits": w}


for f in sorted(glob.glob(os.path.join(here, "sessions", "*.json"))):
    name = os.path.basename(f)
    try:
        d = json.load(open(f, encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("card must be a JSON object")
        miss = [k for k in REQ if not d.get(k)]
        if miss:
            raise ValueError("missing " + ", ".join(miss))
        nonstr = [k for k in REQ if not isinstance(d[k], str)]
        if nonstr:
            raise ValueError("must be text: " + ", ".join(nonstr))
        if not STAMP.match(d["updated"]):
            raise ValueError("'updated' must be YYYY-MM-DD HH:MM, got %r" % d["updated"])
        if len(d["updated"]) == 10:
            warn.append("%s: 'updated' has no time" % name)
        for k in ("done", "findings", "open"):
            if not isinstance(d.get(k, []), list):
                raise ValueError("%s must be a list" % k)
            d.setdefault(k, [])
        d.setdefault("next", "")
        d["open"] = [classify(o) for o in d["open"]]
        mine = []   # added to the feed only once the whole card is valid
        for x in d["done"]:
            if not isinstance(x, dict) or not isinstance(x.get("item"), str):
                raise ValueError("done item must be an object with text 'item': %r" % (x,))
            x["time"] = x.get("time") or x.get("date", "")
            x.pop("date", None)
            if not isinstance(x["time"], str) or not STAMP.match(x["time"]):
                raise ValueError("done item has bad time %r" % x["time"])
            mine.append({"time": x["time"], "session": d["session"], "item": x["item"]})
        if "today" in d and not (isinstance(d["today"], str) and len(d["today"]) <= 300):
            raise ValueError("'today' must be one line of text (max 300 characters)")
        d["_slug"] = name[:-5]
        recent.extend(mine)
        out.append(d)
    except Exception as e:
        bad.append("%s: %s" % (name, e))

def write_json(path, obj):
    """Write atomically: a temp file next to the target, then replace, so a failed write never leaves half a file."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def next_run(t, now):
    """Next local (CT) run of a daily/weekly task, as "YYYY-MM-DD HH:MM" (this PC runs on CT)."""
    h, m = map(int, t["at"].split(":"))
    cand = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if t["every"] == "weekly":
        cand += datetime.timedelta(days=(DAYS.index(t["day"]) - cand.weekday()) % 7)
        if cand <= now:
            cand += datetime.timedelta(days=7)
    elif cand <= now:
        cand += datetime.timedelta(days=1)
    return cand.strftime("%Y-%m-%d %H:%M")


def load_list(fname, key, check):
    """Read rules.json / schedules.json: a list kept in the order it was set, numbered 1..n."""
    path = os.path.join(here, fname)
    if not os.path.exists(path):
        return []
    try:
        items = json.load(open(path, encoding="utf-8"))[key]
        for i, x in enumerate(items, 1):
            check(x)
            x["n"] = i
        return items
    except Exception as e:
        bad.append("%s: %s" % (fname, e))
        return []


def check_rule(r):
    if not (r.get("rule") and r.get("scope") and DATE.match(r.get("since", ""))):
        raise ValueError("rule needs rule, scope and since YYYY-MM-DD: %r" % r)
    if not isinstance(r.setdefault("parts", []), list) or not all(isinstance(x, str) and x for x in r["parts"]):
        raise ValueError("rule parts must be a list of non-empty strings: %r" % r)


now = datetime.datetime.now()


def check_task(t):
    if not (t.get("name") and t.get("what") and DATE.match(t.get("since", ""))):
        raise ValueError("task needs name, what and since YYYY-MM-DD: %r" % t)
    if t.get("every") not in ("daily", "weekly") or not HHMM.match(t.get("at", "")):
        raise ValueError("task needs every daily|weekly and at HH:MM: %r" % t)
    if t["every"] == "weekly" and t.get("day") not in DAYS:
        raise ValueError("weekly task needs day Mon..Sun: %r" % t)
    t.setdefault("status", "active")
    t["next"] = next_run(t, now) if t["status"] == "active" else ""


COLORS = ("red", "orange", "yellow", "green", "cyan", "blue", "purple", "pink")


def job_colors():
    """Local job name -> Claude Code colour, from this PC's ~/.claude/jobs/*/state.json. Never written to disk."""
    jobs = {}
    for f in glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "jobs", "*", "state.json")):
        try:
            st = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(st, dict):
            continue
        name, color = st.get("name"), st.get("color")
        if isinstance(name, str) and name.strip() and color in COLORS:
            jobs[name.strip()] = color
    return jobs


def apply_session_colors():
    """Give each card its Claude Code colour. Order: the card's own "color"; the local job with the same name;
    the longest local job name the card name starts with (card "读博日记 + daily update" <- job "读博日记");
    else the colour cached for that card on an earlier build. session-colors.json is keyed by CARD names only,
    which are already public, so no other local job title is ever published."""
    cache_path = os.path.join(here, "session-colors.json")
    cache = {}
    try:
        old = json.load(open(cache_path, encoding="utf-8")) if os.path.exists(cache_path) else {}
        if isinstance(old, dict):
            cache = {k: v for k, v in old.items() if isinstance(k, str) and v in COLORS}
    except Exception:
        warn.append("session-colors.json unreadable; rebuilt from job states")
    jobs = job_colors()
    by_len = sorted(jobs.items(), key=lambda kv: -len(kv[0]))
    for d in out:
        c = d.get("color")
        if c not in COLORS:
            c = jobs.get(d["session"]) or next((v for k, v in by_len if d["session"].startswith(k)), "") \
                or cache.get(d["session"], "")
        d["color"] = c
    card_cache = {d["session"]: d["color"] for d in out if d["color"] in COLORS}
    try:
        write_json(cache_path, dict(sorted(card_cache.items())))
    except Exception as e:
        warn.append("could not write session-colors.json (%s); colours still applied" % e)


apply_session_colors()
for r in recent:
    r["color"] = next((d["color"] for d in out if d["session"] == r["session"]), "")

rules = load_list("rules.json", "rules", check_rule)
tasks = load_list("schedules.json", "tasks", check_task)


# ---- Timed tasks: last run and what the latest output contains (public-safe: counts and titles only) ----
# Folders and Windows task names live in local-paths.json (git-ignored), so no local path is ever published.
# Without it (e.g. a build on another PC) the timed-task cards simply show no last run / latest output.
try:
    LOCAL = json.load(open(os.path.join(here, "local-paths.json"), encoding="utf-8"))
    LOCAL = LOCAL if isinstance(LOCAL, dict) else {}
except Exception:
    LOCAL = {}
DIARY_DIR = os.environ.get("DIARY_DIR") or LOCAL.get("diary_dir") or ""
WEEKLY_DIR = os.environ.get("WEEKLY_DIR") or LOCAL.get("weekly_dir") or ""
TASK_NAMES = LOCAL.get("tasks") if isinstance(LOCAL.get("tasks"), dict) else {}
if not LOCAL:
    warn.append("local-paths.json missing: timed tasks shown without last run / latest output")


def task_info(names):
    """Windows Task Scheduler: last run time and result per task name (empty dict where unavailable).
    Lists every task named "Claude*" and matches names here, so names with brackets or Chinese need no quoting."""
    import subprocess
    ps = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; $o = @{}; "
          "Get-ScheduledTask -TaskName 'Claude*' -ErrorAction SilentlyContinue | ForEach-Object { $i = $_ | Get-ScheduledTaskInfo; "
          "$o[$_.TaskName] = @{last = $i.LastRunTime.ToString('yyyy-MM-dd HH:mm'); code = $i.LastTaskResult} }; "
          "$o | ConvertTo-Json -Compress")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60)
        allinfo = json.loads(r.stdout.decode("utf-8", "replace").strip() or "{}") or {}
    except Exception as e:
        warn.append("task scheduler not readable (%s)" % e.__class__.__name__)
        return {}
    if not isinstance(allinfo, dict):
        return {}
    return {n: allinfo[n] for n in names if isinstance(allinfo.get(n), dict)}


# Text copied from a private output onto the public page: short topic lines only. Anything that looks like a path,
# address, link, e-mail or long number (raw data) is dropped rather than published.
NOT_PUBLIC = re.compile(r"[A-Za-z]:[\\/]|\\\\|/(?:Users|home|mnt|c|g)/|https?://|www\.|@|\b\d{5,}\b|\b\d+(?:\.\d+)?\s*(?:mA|uA|µA|Ω|ohm|V|mV|nm|cm|mm)\b", re.I)


def public_lines(xs, n, width=140):
    out = []
    for x in xs:
        if isinstance(x, str):
            x = " ".join(x.split())
            if x and len(x) <= width and not NOT_PUBLIC.search(x):
                out.append(x)
        if len(out) >= n:
            break
    return out


DIARY_LINE = re.compile(r"^(\d+) entries across (\d+) sessions")


# a card is an element whose class list contains exactly the token "qa" (quoted or not); themes are <h2> elements
NOT_THEMES = {"built or changed", "open threads"}


class _DayCounter(HTMLParser):
    """Counts findings (<li class="fact">), earlier-format question cards (class "qa") and themes (<h2> headings,
    except the two fixed end sections) with a real HTML parser: script/style text, comments, entities and odd
    attribute values cannot inflate the counts."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.facts = self.qa = 0
        self.heads, self._h2 = [], None

    def handle_starttag(self, tag, attrs):
        cls = next((v for k, v in attrs if k == "class" and v), "").split()
        if tag == "li" and "fact" in cls:
            self.facts += 1
        if "qa" in cls:
            self.qa += 1
        if tag == "h2":
            self._h2 = []

    def handle_endtag(self, tag):
        if tag == "h2" and self._h2 is not None:
            self.heads.append(re.sub(r"\s+", " ", "".join(self._h2)).strip().lower())
            self._h2 = None

    def handle_data(self, data):
        if self._h2 is not None:
            self._h2.append(data)


def _count_day(text):
    c = _DayCounter()
    c.feed(text)
    c.close()
    return (c.facts or c.qa), sum(1 for h in c.heads if h and h not in NOT_THEMES)


def diary_output():
    """Counts only, from the daily summary pages (daily/tldr-YYYY-MM-DD.html): findings and themes per day."""
    days = []
    if not DIARY_DIR:
        return None
    folder = os.path.join(DIARY_DIR, "daily")
    try:
        names = sorted(f for f in os.listdir(folder) if re.match(r"^tldr-\d{4}-\d{2}-\d{2}\.html$", f))
    except Exception:
        return None
    for f in reversed(names):          # newest first, keep the last 7 readable days
        if len(days) == 7:
            break
        p = os.path.join(folder, f)
        try:
            if os.path.islink(p):
                continue
            with open(p, encoding="utf-8") as fh:
                n, themes = _count_day(fh.read())
            days.insert(0, {"day": f[5:15], "entries": n, "sessions": themes})
        except Exception:
            pass
    if not days:
        return None
    last = days[-1]
    if last["entries"]:
        s = "%s: %d finding%s across %d theme%s" % (last["day"], last["entries"], "" if last["entries"] == 1 else "s",
                                                   last["sessions"], "" if last["sessions"] == 1 else "s")
    else:
        s = "%s: no research that day" % last["day"]
    return {"summary": s, "days": days}


def weekly_output():
    import html as H
    if not WEEKLY_DIR:
        return None
    try:
        weeks = sorted(d for d in os.listdir(WEEKLY_DIR) if re.match(r"^\d{4}-\d{2}-\d{2}$", d))
    except Exception:
        return None
    if not weeks:
        return None
    wk = weeks[-1]
    page = os.path.join(WEEKLY_DIR, wk, "research-week-%s.html" % wk)
    try:
        src = open(page, encoding="utf-8").read()
    except Exception:
        return None
    titles = [re.sub(r"^\d+\.\s*", "", H.unescape(re.sub(r"<[^>]+>", "", t))).strip()
              for t in re.findall(r"<h2[^>]*>(.*?)</h2>", src, re.S)]
    titles = [t for t in titles if t and t.lower() not in ("suggested next steps", "to confirm")]
    qa = len(re.findall(r'class="qa', src))
    # The report is private: publish counts only, never its titles or text.
    return {"summary": "Week of %s: %d themes, %d questions answered (the report itself stays in the private diary)" % (wk, len(titles), qa)}


def questions_output():
    try:
        idx = json.load(open(os.path.join(here, "questions", "index.json"), encoding="utf-8"))
        day = sorted(d for d in idx.get("dates", []) if isinstance(d, str) and DATE.match(d))[-1]
        q = json.load(open(os.path.join(here, "questions", day + ".json"), encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(q, dict) or not DATE.match(str(day)):
        return None
    ranked = q.get("questions") if isinstance(q.get("questions"), list) else []
    more = q.get("more") if isinstance(q.get("more"), list) else []
    # these questions are already published on questions.html; still filtered like any copied text
    return {"summary": "%s: %d ranked questions, %d more" % (day, len(ranked), len(more)),
            "items": public_lines([x.get("q") for x in ranked if isinstance(x, dict)], 3, 260), "link": "questions.html"}


OUTPUTS = {"diary": diary_output, "weekly": weekly_output, "questions": questions_output}
for t in tasks:
    t["task"] = TASK_NAMES.get(t.get("output"), "")
info = task_info([t["task"] for t in tasks if t.get("task")])
for t in tasks:
    run = info.get(t.get("task")) if t.get("task") else None
    run = run if isinstance(run, dict) else {}
    code = run.get("code") if isinstance(run.get("code"), int) else None
    if not (isinstance(run.get("last"), str) and STAMP.match(run.get("last", ""))):
        run["last"] = ""
    t["last"] = ({"time": run.get("last", ""), "state": "ok" if code == 0 else "not run on schedule yet" if code == 267011 else
                  "running" if code == 267009 else "failed (code %s)" % code} if run and code is not None else {})
    if t["last"].get("state") == "not run on schedule yet":
        t["last"]["time"] = ""
    fn = OUTPUTS.get(t.get("output"))
    try:
        t["latest"] = (fn() if fn else None) or {}
    except Exception as e:      # a damaged output never stops the build
        warn.append("%s: latest output not readable (%s)" % (t["name"], e.__class__.__name__))
        t["latest"] = {}
    t.pop("task", None)          # the Windows task name stays local

# ---- Output files readable on the page (files/ + manifest); locked ones are encrypted, see files_publish.py ----
try:
    from files_publish import Publisher
    pub = Publisher(here, LOCAL, warn, lambda t: not NOT_PUBLIC.search(t) and len(t) <= 160)
except Exception as e:   # e.g. the cryptography package is missing: the page simply shows no files
    pub = None
    warn.append("SKIPPED publishing files (%s); files/ is stale, do not push it" % e.__class__.__name__)
TASK_FILES = {
    "diary": lambda: [{"title": "Research TL;DR", "src_glob": os.path.join(DIARY_DIR, "daily", "tldr-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].html"),
                       "locked": True, "order": "name", "last": 7}] if DIARY_DIR else [],
    "weekly": lambda: [{"title": "Weekly report", "src_glob": os.path.join(WEEKLY_DIR, "*", "research-week-*.html"),
                        "locked": True, "order": "name", "last": 4}] if WEEKLY_DIR else [],
}
for d in out:
    d["files"] = pub.session_files(d["_slug"]) if pub else []
for t in tasks:
    fn = TASK_FILES.get(t.get("output"))
    t["files"] = (pub.owner_files("task-" + t["output"], fn()) if pub and fn else [])
if pub:
    pub.finish()
for d in out:
    d.pop("_slug", None)


out.sort(key=lambda d: d["updated"], reverse=True)
recent.sort(key=lambda r: r["time"], reverse=True)
write_json(os.path.join(here, "data.json"), {"built": now.strftime("%Y-%m-%d %H:%M"), "tz": "CT",
           "recent": recent[:60], "sessions": out, "rules": rules, "schedules": tasks})
print("data.json: %d sessions, %d recent items, %d rules, %d timed tasks"
      % (len(out), len(recent[:60]), len(rules), len(tasks)))
for w in warn: print("WARN", w)
for b in bad: print("SKIPPED", b)
sys.exit(1 if bad else 0)
