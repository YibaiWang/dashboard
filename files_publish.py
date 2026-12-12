"""Publish each session's and timed task's output files into files/ so the dashboard can open them.

Which files: local-exports/<owner>.json (git-ignored; one per session card slug, written by that session) and, for
timed tasks, the folders in local-paths.json. No local path ever lands in a tracked file: only the copies in files/
and a manifest (title, href, kind, locked, updated) go into data.json.

Locked files are encrypted (AES-256-GCM, key from PBKDF2-SHA256 of the passphrase in local-paths.json and the public
salt in files/keyinfo.json). The page decrypts them in the browser after asking for the passphrase.

local-exports/<owner>.json:
  {"files": [{"title": "Mask preview", "src": "<local path>", "locked": false},
             {"title": "Reading report: Guo 2001", "src_glob": "<local glob>", "locked": true, "last": 5}]}
"""
import base64, datetime, glob, hashlib, json, os, re, secrets

KINDS = {".html": "html", ".htm": "html", ".pdf": "pdf", ".png": "image", ".jpg": "image", ".jpeg": "image",
         ".gif": "image", ".svg": "image", ".webp": "image", ".md": "text", ".txt": "text", ".csv": "text",
         ".canvas": "canvas"}
MAX_BYTES = 25 * 1024 * 1024
ITER = 250000
CHECK_TEXT = b"dashboard-files-ok"
TEXT_EXT = {".html", ".htm", ".svg", ".md", ".txt", ".csv", ".canvas", ".json"}
# Public HTML/SVG are stored with ".raw" added: GitHub Pages then serves them as plain downloads, so their scripts
# never run on the dashboard's own origin (view.html shows them inside a sandboxed frame instead).
INERT_EXT = {".html", ".htm", ".svg"}
# Local drive paths (two or more folder levels), home folders and e-mail addresses are scrubbed from public text.
PATH_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:(?:\\{1,2}|/)(?:[^\\/\"'<>\s]+(?:\\{1,2}|/))*[^\\/\"'<>\s]*")
HOME_RE = re.compile(r"(?<![A-Za-z0-9.:/])/(?:Users|home|tmp|mnt|c|g)/[^\"'<>\s]*")
MAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def scrub_text(data, private_words=()):
    """Remove local paths and e-mail addresses from a public text file. Returns (bytes, remaining_problem)."""
    t = data.decode("utf-8", errors="replace")
    t = PATH_RE.sub("(local folder)", t)
    t = HOME_RE.sub("(local folder)", t)
    # keep '@' inside URLs (CDN versions like katex@0.16.9), drop real addresses
    t = MAIL_RE.sub("(address removed)", t)
    for w in private_words:
        if w and w in t:
            return t.encode("utf-8"), True
    left = PATH_RE.search(t) or HOME_RE.search(t) or MAIL_RE.search(t)
    return t.encode("utf-8"), left


def _slug(s, n=60):
    s = re.sub(r"[^A-Za-z0-9]+", "-", s.encode("ascii", "ignore").decode()).strip("-").lower()
    return (s or "file")[:n]


def _kind(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json" and path.lower().endswith((".canvas.json", "canvas_copy.json")):
        return "canvas"
    return KINDS.get(ext, "file")


def _ct(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")   # this PC runs on CT


class Publisher:
    def __init__(self, here, local, warn, public_ok):
        self.here, self.local, self.warn, self.public_ok = here, local, warn, public_ok
        self.root = os.path.join(here, "files")
        self.cache_path = os.path.join(here, ".files-cache.json")
        try:
            self.cache = json.load(open(self.cache_path, encoding="utf-8"))
        except Exception:
            self.cache = {}
        self.key, self.kid = None, ""
        pw = local.get("passphrase")
        if isinstance(pw, str) and len(pw) >= 12:
            self.key = self._key(pw)
        self.written = set()
        self.srcs = {}
        # exact private strings that must never appear in a public file (Windows task names, folders, passphrase)
        self.private = [v for v in ([pw] + list((local.get("tasks") or {}).values()) +
                                    [local.get("diary_dir"), local.get("weekly_dir")]) if isinstance(v, str) and len(v) >= 6]

    # ---- encryption: files/keyinfo.json holds the public salt and a check value for the passphrase ----
    def _key(self, pw):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
        from cryptography.hazmat.primitives import hashes
        os.makedirs(self.root, exist_ok=True)
        ki_path = os.path.join(self.root, "keyinfo.json")
        try:
            ki = json.load(open(ki_path, encoding="utf-8"))
            salt = base64.b64decode(ki["salt"])
        except Exception:
            ki, salt = None, secrets.token_bytes(16)
        key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(pw.encode("utf-8"))
        ok = False
        if ki:
            try:
                blob = base64.b64decode(ki["check"])
                ok = AESGCM(key).decrypt(blob[:12], blob[12:], None) == CHECK_TEXT
            except Exception:
                ok = False
        if not ok:   # new passphrase (or first run): new salt, all locked files are re-encrypted
            if ki:
                salt = secrets.token_bytes(16)
                key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(pw.encode("utf-8"))
                self.cache = {}
            iv = secrets.token_bytes(12)
            check = iv + AESGCM(key).encrypt(iv, CHECK_TEXT, None)
            json.dump({"v": 1, "kdf": "PBKDF2-SHA256", "iter": ITER, "cipher": "AES-256-GCM",
                       "salt": base64.b64encode(salt).decode(), "check": base64.b64encode(check).decode()},
                      open(ki_path, "w", encoding="utf-8"), indent=1)
        # Cache entries of locked files carry this key id, so a new salt/passphrase always re-encrypts everything,
        # even after an interrupted build or a lost keyinfo.json.
        self.kid = hashlib.sha256(salt + key).hexdigest()[:12]
        return key

    def _encrypt(self, data):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        iv = secrets.token_bytes(12)
        return b"DSH1" + iv + AESGCM(self.key).encrypt(iv, data, None)

    # ---- one file ----
    def _publish(self, owner, title, src, locked, tool=False):
        if not os.path.isfile(src):
            return None
        if os.path.islink(src):   # never follow a link: it could point at a private file elsewhere
            self.warn.append("%s: '%s' is a link, not a file; skipped" % (owner, title))
            return None
        size = os.path.getsize(src)
        if size > MAX_BYTES:
            self.warn.append("%s: '%s' skipped (over %d MB)" % (owner, title, MAX_BYTES // 2**20))
            return None
        if not self.public_ok(title):
            self.warn.append("%s: a file title was not public-safe and was skipped" % owner)
            return None
        if locked and not self.key:
            self.warn.append("%s: '%s' needs the passphrase in local-paths.json; skipped" % (owner, title))
            return None
        kind = _kind(src)
        ext = os.path.splitext(src)[1].lower()
        if tool:
            if ext not in (".html", ".htm") or not locked:
                self.warn.append("%s: '%s' tools must be locked .html files; skipped" % (owner, title))
                return None
            kind, ext = "tool", ".tool.html"   # view.html opens these as a full page (they need storage, downloads, folders)
        suffix = ".enc" if locked else (".raw" if ext in INERT_EXT else "")
        name = _slug(title) + "-" + hashlib.sha1(src.encode("utf-8")).hexdigest()[:6] + ext + suffix
        rel = "files/%s/%s" % (_slug(owner, 40), name)
        out = os.path.join(self.here, *rel.split("/"))
        data = open(src, "rb").read()
        if not locked and ext not in KINDS:
            self.warn.append("%s: '%s' is not a supported public file type; lock it or convert it; skipped" % (owner, title))
            return None
        if not locked and ext in TEXT_EXT:
            data, left = scrub_text(data, self.private)
            if left:
                self.warn.append("%s: '%s' still names a local folder after scrubbing; skipped" % (owner, title))
                return None
        sig = hashlib.sha256(data).hexdigest() + (":L" + self.kid if locked else ":P")
        # The cache entry holds the source signature AND the hash of the published copy, so a files/ folder taken from
        # another checkout (e.g. a temp copy of HEAD) is never trusted unless its copy is the one this cache wrote.
        if self.srcs.get(rel, src) != src:   # two exports would share one published name
            self.warn.append("%s: two files map to the same name ('%s'); give them different titles; skipped" % (owner, title))
            return None
        self.srcs[rel] = src
        cached = self.cache.get(rel)
        cached = cached if isinstance(cached, str) else ""
        ok = False
        if cached.startswith(sig + "|") and os.path.exists(out):
            with open(out, "rb") as fh:
                ok = hashlib.sha256(fh.read()).hexdigest() == cached.split("|", 1)[1]
        if not ok:
            os.makedirs(os.path.dirname(out), exist_ok=True)
            blob = self._encrypt(data) if locked else data
            tmp = out + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(blob)
            os.replace(tmp, out)
            self.cache[rel] = sig + "|" + hashlib.sha256(blob).hexdigest()
        self.written.add(rel)
        return {"title": title, "href": rel, "kind": kind, "locked": bool(locked),
                "updated": _ct(os.path.getmtime(src)), "size": size}

    def owner_files(self, owner, entries):
        out = []
        for e in entries if isinstance(entries, list) else []:
            if not isinstance(e, dict) or not isinstance(e.get("title"), str):
                continue
            locked = e.get("locked", True) is not False          # locked unless the session says otherwise
            srcs = []
            last = e.get("last", 10)
            if not (isinstance(last, int) and not isinstance(last, bool) and 1 <= last <= 50):
                last = 10
            try:
                if isinstance(e.get("src"), str):
                    srcs = [e["src"]]
                elif isinstance(e.get("src_glob"), str):
                    srcs = sorted((f for f in glob.glob(e["src_glob"]) if os.path.isfile(f)), key=(os.path.basename if e.get("order") == "name" else os.path.getmtime))[-last:]
            except Exception:
                self.warn.append("%s: a file list entry could not be read" % owner)
                srcs = []
            for i, s in enumerate(srcs):
                t = e["title"] if len(srcs) == 1 else "%s: %s" % (e["title"], os.path.splitext(os.path.basename(s))[0][:60])
                try:
                    f = self._publish(owner, t, s, locked, e.get("tool") is True)
                except Exception as x:
                    self.warn.append("%s: a file could not be published (%s)" % (owner, x.__class__.__name__))
                    f = None
                if f:
                    # list order: by file name (dates) when the entry asks for it, else newest file first
                    f["_k"] = os.path.basename(s) if e.get("order") == "name" else f["updated"]
                    g = e.get("group", "")
                    f["group"] = g if isinstance(g, str) and len(g) <= 80 and self.public_ok(g) else ""
                    f["_d"] = os.path.normcase(os.path.dirname(os.path.abspath(s)))
                    out.append(f)
        out.sort(key=lambda f: f["_k"], reverse=True)
        # Brief + full report pairs: a "Brief..." entry and a full-report entry whose files sit in the same folder get a
        # shared "pair" id (a hash of owner + folder, so no path is published) and a "role", so the pages can show them
        # side by side.
        by_dir = {}
        for f in out:
            by_dir.setdefault((f["_d"], f["group"]), []).append(f)   # one bucket per folder AND group
        for (d, grp), fs in by_dir.items():
            briefs = [f for f in fs if f["title"].lower().startswith("brief") and f["kind"] == "html"]
            # full reports are titled "Report...", or (naming rule of 2026-12-11) "Topic review: ..." / "Critical reading: ...";
            # the "Critical reading (short report)" / "(draft)" variants are not the full report and stay unpaired
            reports = [f for f in fs if f["title"].lower().startswith(("report", "topic review:", "critical reading:")) and f["kind"] == "html"]
            # exactly one of each in the bucket: anything ambiguous stays unpaired
            if len(briefs) == 1 and len(reports) == 1:
                pid = hashlib.sha256(json.dumps([owner, d, grp]).encode("utf-8")).hexdigest()[:10]
                briefs[0]["pair"] = reports[0]["pair"] = pid
                briefs[0]["role"], reports[0]["role"] = "brief", "report"
        for f in out:
            f.pop("_k", None)
            f.pop("_d", None)
        return out

    def session_files(self, slug):
        p = os.path.join(self.here, "local-exports", slug + ".json")
        if not os.path.exists(p):
            return []
        try:
            spec = json.load(open(p, encoding="utf-8"))
        except Exception:
            self.warn.append("local-exports/%s.json unreadable" % slug)
            return []
        return self.owner_files(slug, spec.get("files") if isinstance(spec, dict) else None)

    def finish(self):
        """Remove published copies nobody lists any more; save the cache."""
        if os.path.isdir(self.root):
            for dirpath, _, names in os.walk(self.root):
                for n in names:
                    rel = os.path.relpath(os.path.join(dirpath, n), self.here).replace(os.sep, "/")
                    if rel == "files/keyinfo.json" or rel in self.written:
                        continue
                    try:
                        os.remove(os.path.join(dirpath, n))
                        self.cache.pop(rel, None)
                    except Exception:
                        self.warn.append("SKIPPED removing an old published file: %s (remove it before pushing)" % rel)
            for dirpath, dirs, names in sorted(os.walk(self.root), key=lambda x: -len(x[0])):
                if dirpath != self.root and not os.listdir(dirpath):
                    os.rmdir(dirpath)
        json.dump(self.cache, open(self.cache_path, "w", encoding="utf-8"), indent=1)
