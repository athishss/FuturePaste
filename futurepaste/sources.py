"""A filesystem source adapter. Events wake the scanner. SQLite is the durable ledger."""

import hashlib
import stat
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from . import parsers, pictures
from .core import check, database, now

DUPLICATE = "Duplicate content"


@dataclass(frozen=True)
class Revision:
    origin: int
    name: str
    digest: str
    text: str
    error: str = ""
    picture: pictures.Picture | None = None


class SourceAdapter(Protocol):
    def reconcile(self) -> None: ...
    def current(self, source) -> bool: ...


def safe_file(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and not (getattr(info, "st_file_attributes", 0) & 0x400)


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def read_local(path):
    if not safe_file(path):
        raise OSError("Not a regular file.")
    with path.open("rb") as handle:
        return handle.read(parsers.MAX_BYTES + 1)


def ingest(db, revision):
    old = db.execute(
        "SELECT * FROM sources WHERE folder=? AND name=? AND active=1", (revision.origin, revision.name)
    ).fetchone()
    if old and old["digest"] == revision.digest:
        return
    if old:
        retire(db, old["id"])
    db.execute(
        """INSERT INTO sources(folder,name,digest,text,error,seen,active,method)
                  VALUES(?,?,?,?,?,?,1,?)""",
        (
            revision.origin,
            revision.name,
            revision.digest,
            revision.text,
            revision.error,
            now(),
            revision.picture.method if revision.picture else "",
        ),
    )
    if revision.picture:
        db.execute(
            "INSERT OR IGNORE INTO pictures(digest,content,preview) VALUES(?,?,?)",
            (revision.digest, revision.picture.data, revision.picture.preview),
        )


def recover_duplicates(db, retired=None):
    """Return one surviving copy to the queue when a pending original disappears.

    Only a stale, unarchived match can transfer responsibility. An approval,
    dismissal, superseded version or undo must never be replayed this way.
    """
    db.execute(
        """DELETE FROM matches WHERE id IN (
            SELECT MIN(m.id) FROM matches m JOIN sources copy ON copy.id=m.source
            JOIN sources old ON old.folder=copy.folder AND old.digest=copy.digest AND NOT old.active
            JOIN matches first ON first.source=old.id AND first.reservation=m.reservation
            WHERE m.state='ignored' AND m.reason=? AND copy.active AND NOT m.archived
              AND (? IS NULL OR old.id=?)
              AND first.state='stale' AND NOT first.archived
              AND NOT EXISTS (
                SELECT 1 FROM matches other JOIN sources s ON s.id=other.source
                WHERE other.reservation=m.reservation AND s.folder=copy.folder AND s.digest=copy.digest
                  AND (s.active OR other.id>first.id)
                  AND NOT (other.state='ignored' AND other.reason=?))
            GROUP BY m.reservation,copy.folder,copy.digest
        )""",
        (DUPLICATE, retired, retired, DUPLICATE),
    )


def retire(db, source_id):
    db.execute("UPDATE sources SET active=0 WHERE id=?", (source_id,))
    db.execute(
        """UPDATE matches SET state='stale' WHERE source=? AND state NOT IN
                ('applied','undone','declined','ignored','superseded','unchanged')""",
        (source_id,),
    )
    recover_duplicates(db, source_id)


def authorize(db, root):
    check(isinstance(root, str) and root and not root.startswith(("//", "\\\\")), "Choose a local folder.")
    p = Path(root).expanduser()
    check(
        p.is_absolute() and p.is_dir() and not p.is_symlink() and not p.is_junction(),
        "Enter the full path to an existing local folder.",
    )
    p = p.resolve()
    check(p != Path(p.anchor) and not str(p).startswith(("//", "\\\\")), "Choose a dedicated local folder.")
    for row in db.execute("SELECT id,path FROM folders"):
        if Path(row["path"]) == p:
            db.execute("UPDATE folders SET enabled=1 WHERE id=?", (row["id"],))
            return row["id"]
    return db.execute("INSERT INTO folders(path) VALUES(?)", (str(p),)).lastrowid


class LocalFolders(FileSystemEventHandler):
    def __init__(self, path, settle=2.0):
        super().__init__()
        self.path = path
        self.settle = settle
        self.pending = {}
        self.known = {}
        self.dirty = set()
        self.event_lock = threading.Lock()
        self.next_audit = time.monotonic() + 300
        self.observer = None
        self.watched = {}
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.error = ""

    def on_any_event(self, event):
        if event.event_type in ("created", "moved", "deleted", "modified", "closed"):
            if not event.is_directory:
                with self.event_lock:
                    self.dirty.add(Path(event.src_path))
                    if event.dest_path:
                        self.dirty.add(Path(event.dest_path))
            self.wake.set()

    def current(self, source):
        try:
            root = Path(source["path"])
            if root.resolve() != root or root.is_junction() or root.is_symlink():
                return False
            return fingerprint(read_local(root / source["name"])) == source["digest"]
        except OSError:
            return False

    def reconcile(self):
        with database(self.path) as db:
            folders = {
                row["id"]: Path(row["path"]) for row in db.execute("SELECT * FROM folders WHERE enabled")
            }
        # Same-size saves may preserve the Windows file timestamps. Consume
        # file events on the scanner thread and periodically cover missed events.
        with self.event_lock:
            dirty, self.dirty = self.dirty, set()
        if time.monotonic() >= self.next_audit:
            self.known.clear()
            self.next_audit = time.monotonic() + 300
        if dirty:
            roots = {root: fid for fid, root in folders.items()}
            for path in dirty:
                self.known.pop((roots.get(path.parent), path.name), None)
        missing = []
        for fid, root in folders.items():
            try:
                if root.resolve() != root or root.is_junction() or root.is_symlink():
                    raise OSError("Folder changed.")
                self._scan(fid, root)
            except OSError:
                missing.append(root.name)
        self.error = "Folder unavailable: " + ", ".join(missing) if missing else ""
        if self.observer:
            for fid in set(self.watched) - set(folders):
                self.observer.unschedule(self.watched.pop(fid))
            for fid, root in folders.items():
                if fid not in self.watched and root.is_dir() and root.resolve() == root:
                    try:
                        self.watched[fid] = self.observer.schedule(self, str(root), recursive=False)
                    except OSError:
                        self.error = "Watchdog unavailable for a folder. Periodic checks continue."

    def _scan(self, fid, root):
        paths = [
            p
            for p in root.iterdir()
            if p.suffix.lower() in parsers.SUFFIXES | pictures.SUFFIXES and not p.name.startswith((".", "~"))
        ]
        names = {p.name for p in paths}
        with database(self.path) as db:
            old = {
                r["name"]: r
                for r in db.execute("SELECT id,name,digest FROM sources WHERE active AND folder=?", (fid,))
            }
        for name in old.keys() - names:
            with database(self.path, True) as db:
                retire(db, old[name]["id"])
            self.known.pop((fid, name), None)
            self.pending.pop((fid, name), None)
        for p in paths:
            try:
                self._observe(fid, p, old.get(p.name))
            except OSError:
                self.pending.pop((fid, p.name), None)

    def _observe(self, fid, p, old):
        if not safe_file(p):
            self.pending.pop((fid, p.name), None)
            self.known.pop((fid, p.name), None)
            if old:
                with database(self.path, True) as db:
                    retire(db, old["id"])
            return
        before = p.stat()
        key = (fid, p.name)
        stamp = (before.st_mtime_ns, before.st_size, before.st_ctime_ns)
        if self.known.get(key) == stamp and old:
            return
        self.known.pop(key, None)
        if before.st_size > parsers.MAX_BYTES:
            data = b""
            digest = "oversize:" + str(stamp)
        else:
            data = read_local(p)
            digest = fingerprint(data)
        after = p.stat()
        if before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns:
            self.pending.pop(key, None)
            return
        signature = (stamp, digest)
        if self.pending.get(key, (None,))[0] != signature:
            self.pending[key] = (signature, time.monotonic())
            if self.settle:
                return
        if time.monotonic() - self.pending[key][1] < self.settle:
            return
        if not old or old["digest"] != digest:
            text = error = ""
            picture = None
            if before.st_size > parsers.MAX_BYTES:
                error = "Larger than 8 MB."
            elif p.suffix.lower() in pictures.SUFFIXES:
                try:
                    picture = pictures.read_picture(data)
                    text = picture.text
                    if not text:
                        error = "No description or readable text."
                except Exception:
                    error = "Use a readable, still PNG or JPEG up to 16 megapixels."
            else:
                try:
                    text = parsers.parse(p.suffix.lower(), data)
                except Exception:
                    error = "No usable text. Check the file format, size, encoding or PDF text layer."
            with database(self.path, True) as db:
                if db.execute("SELECT 1 FROM folders WHERE id=? AND enabled", (fid,)).fetchone():
                    ingest(db, Revision(fid, p.name, digest, text, error, picture))
        self.pending.pop(key, None)
        self.known[key] = stamp

    def run(self):
        self.observer = Observer()
        self.observer.start()
        try:
            while not self.stopped.is_set():
                self.wake.clear()
                try:
                    self.reconcile()
                except Exception:
                    self.error = "A folder scan failed. Retrying automatically."
                self.wake.wait(1 if self.pending else 12)
        finally:
            self.observer.stop()
            self.observer.join(3)

    def stop(self):
        self.stopped.set()
        self.wake.set()
