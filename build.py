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

out.sort(key=lambda d: d["updated"], reverse=True)
recent.sort(key=lambda r: r["time"], reverse=True)
json.dump({"built": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "tz": "CT",
           "recent": recent[:20], "sessions": out},
          open(os.path.join(here, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("data.json: %d sessions, %d recent items" % (len(out), len(recent[:20])))
for w in warn: print("WARN", w)
for b in bad: print("SKIPPED", b)
sys.exit(1 if bad else 0)
