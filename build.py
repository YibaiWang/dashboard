"""Merge sessions/*.json into data.json for the dashboard. Run: python build.py"""
import json, glob, os, sys, datetime
here = os.path.dirname(os.path.abspath(__file__))
REQ = ["session", "project", "updated", "status", "conclusion"]
out, bad = [], []
for f in sorted(glob.glob(os.path.join(here, "sessions", "*.json"))):
    try:
        d = json.load(open(f, encoding="utf-8"))
        miss = [k for k in REQ if not d.get(k)]
        if miss: raise ValueError("missing " + ", ".join(miss))
        for k in ("done", "findings", "open"): d.setdefault(k, [])
        d.setdefault("next", "")
        out.append(d)
    except Exception as e:
        bad.append("%s: %s" % (os.path.basename(f), e))
out.sort(key=lambda d: d["updated"], reverse=True)
json.dump({"built": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "sessions": out},
          open(os.path.join(here, "data.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("data.json: %d sessions" % len(out))
for b in bad: print("SKIPPED", b)
sys.exit(1 if bad else 0)
