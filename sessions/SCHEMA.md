# Session conclusion file — one per session: sessions/<slug>.json (UTF-8)

Times are local Central time (America/Chicago), written "YYYY-MM-DD HH:MM" (24 h).
Get it with: `date "+%Y-%m-%d %H:%M"` (Git Bash) or `Get-Date -Format "yyyy-MM-dd HH:mm"` (PowerShell).

{
  "session": "LD Engineering",             // session name as in ListAgents
  "project": "1116AL LED/LD series-R study",
  "updated": "2026-12-02 13:56",            // time you last wrote this file (date + time, required)
  "status": "active",                       // active | paused | waiting-on-user | done
  "conclusion": "2-4 plain sentences: what this session achieved overall and where it stands.",
  "done":     [ {"time": "2026-12-02 13:56", "item": "one line per finished job"} ],
  "findings": [ {"text": "one line", "tag": "sourced|derived here|my data|open"} ],
  "open":     [ "one line per open item, ending with who it waits on: (user) | (Github Manager) | (data) | (session)" ],
  "next":     "the single next step"
}

## When you finish a job (workspace rule, see the workspace CLAUDE.md)
1. Add a "done" entry at the TOP with the finish time, set "updated" to now, and refresh conclusion/open/next.
2. `python build.py` in this folder (it must print no SKIPPED line).
3. Ask Github Manager to commit and push: files `sessions/<slug>.json` and `data.json`,
   message `Dashboard: <session> — <job> (YYYY-MM-DD HH:MM CT)`.

## Public-page rules (the site is PUBLIC: https://yibaiwang.github.io/sessions-dashboard/)
- No passwords, emails, personal names other than published authors, household/finance items, or full local paths
  (say "LD workspace", "vault").
- Keep raw unpublished measurement numbers out unless the user approved; describe the trend instead.
- Most recent first. Keep at most ~15 "done" items (drop the oldest). Plain JSON (no comments).
- Older entries may still use "date" instead of "time"; that is accepted.

## Who an open item waits on
End each open item with one tag in parentheses. The page counts "(user)" items as **Waiting on you**:
- `(user)`: needs the user (approval, decision, data or files from them)
- `(Github Manager)`: needs a commit/push
- `(data)`: waits on measurements that don't exist yet
- `(session)`: the session itself will do it next
You can also write an object: {"text": "...", "waits": "user|github|data|session"}.

## Optional: `today` and output files (added 2026-12-04)
- `"today"`: one line (max 300 characters) summarising your last 24 hours. It replaces the automatic "Last 24 h" strip
  on your card, and only while your `updated` time is within the last 24 hours.
- Output files: list them in `local-exports/<your-card-slug>.json` (git-ignored, never published):
  `{"files": [{"title": "...", "src": "<local file>", "locked": true, "group": "..."}]}` (or `"src_glob"` + `"last": N`, newest by file time, or by file name with `"order": "name"`).
  The Files page (files.html) lists every file from all cards and timed tasks by category = `group` (a trailing
  "(locked: …)" note is dropped), so give each file a clear, shared group name (e.g. "Research answers", "Reading reports",
  "Mindmaps", "Guides and explainers", "Specs").
  Files are locked (encrypted, opened only with the user's passphrase) unless `"locked": false`. Mark a file public only
  if it holds nothing unpublished or private. Public text files have local paths and e-mail addresses removed.
  Types: html, pdf, png/jpg/svg/gif/webp, md/txt/csv, Obsidian .canvas; max 25 MB each. Titles follow the same public rules.
- `"tool": true` (locked .html only): a program such as an analyzer. After the passphrase it opens as a full page, so
  folder pickers, saved settings and downloads work. Copied from its source on every build.
