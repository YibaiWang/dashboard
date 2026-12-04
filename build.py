"""Merge sessions/*.json into data.json for the dashboard. Run: python build.py
Times are local Central time, "YYYY-MM-DD HH:MM"; older entries with only a date are accepted."""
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
        miss = [k for k in REQ if not d.get(k)]
        if miss:
            raise ValueError("missing " + ", ".join(miss))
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
        for x in d["done"]:
            x["time"] = x.get("time") or x.get("date", "")
            x.pop("date", None)
            if not STAMP.match(x["time"]):
                raise ValueError("done item has bad time %r" % x["time"])
            recent.append({"time": x["time"], "session": d["session"], "item": x["item"]})
        out.append(d)
    except Exception as e:
        bad.append("%s: %s" % (name, e))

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


rules = load_list("rules.json", "rules", check_rule)
tasks = load_list("schedules.json", "tasks", check_task)

out.sort(key=lambda d: d["updated"], reverse=True)
recent.sort(key=lambda r: r["time"], reverse=True)
json.dump({"built": now.strftime("%Y-%m-%d %H:%M"), "tz": "CT",
           "recent": recent[:20], "sessions": out, "rules": rules, "schedules": tasks},
          open(os.path.join(here, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("data.json: %d sessions, %d recent items, %d rules, %d timed tasks"
      % (len(out), len(recent[:20]), len(rules), len(tasks)))
for w in warn: print("WARN", w)
for b in bad: print("SKIPPED", b)
sys.exit(1 if bad else 0)
