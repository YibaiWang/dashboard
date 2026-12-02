# Session conclusion file — one per session: sessions/<slug>.json (UTF-8)

{
  "session": "LD Engineering",            // session name as in ListAgents
  "project": "1116AL LED/LD series-R study",
  "updated": "2026-12-02",                 // date you last wrote this file
  "status": "active",                      // active | paused | waiting-on-user | done
  "conclusion": "2-4 plain sentences: what this session achieved overall and where it stands.",
  "done":     [ {"date": "2026-12-02", "item": "one line per finished piece of work"} ],
  "findings": [ {"text": "one line", "tag": "sourced|derived here|my data|open"} ],
  "open":     [ "one line per open item; say who it waits on (user / Github Manager / data)" ],
  "next":     "the single next step"
}

Rules: this page is published on GitHub Pages, which can be PUBLIC.
- No passwords, emails, personal names other than published authors, or full local paths (say "LD workspace", "vault").
- Keep raw unpublished measurement numbers out of "findings" unless the user approved; describe the trend instead.
- Most recent first. 5-12 "done" items is enough. Plain JSON (no comments).
