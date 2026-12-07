"""The mail queue, in SQLite so it survives reboots and power cuts.

One table holds both mail and the notices sent back to a sender ("delivered",
"expired"). A row's text is cleared as soon as it is no longer waiting, and the
row is removed once its expiry time has passed.

stage: "new" not yet offered, "announced" the recipient was told it is waiting,
"wanted" the recipient asked for it with /inbox.
"""

import sqlite3
import threading
import time

from mail import MailError

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE IF NOT EXISTS mail (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    sender TEXT NOT NULL,
    sender_name TEXT NOT NULL,
    recipient TEXT NOT NULL,
    recipient_name TEXT NOT NULL,
    text TEXT NOT NULL,
    created REAL NOT NULL,
    expires REAL NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued',
    stage TEXT NOT NULL DEFAULT 'new',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt REAL
);
CREATE TABLE IF NOT EXISTS nodes (
    node TEXT PRIMARY KEY,
    off INTEGER NOT NULL DEFAULT 0,
    last_from TEXT
);
"""


class Store:
    def __init__(self, path, clock=time.time):
        self.clock = clock
        # Used from the radio, command and main threads; callers that read and
        # then write hold this too.
        self.lock = threading.RLock()
        self.db = None
        try:
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA secure_delete = ON")    # overwrite cleared mail
            self._setup()
        except (sqlite3.Error, MailError) as e:
            self.close()
            raise MailError("cannot open the mail database %s: %s" % (path, e)) from e

    def _setup(self):
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS meta (version INTEGER NOT NULL)")
            row = self.db.execute("SELECT version FROM meta").fetchone()
            if row is None:
                self.db.execute("INSERT INTO meta VALUES (?)", (SCHEMA_VERSION,))
            elif row["version"] > SCHEMA_VERSION:
                raise MailError("it was written by a newer MeshToys")
            self.db.executescript(SCHEMA)

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def _write(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args)

    def _rows(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    # --- messages -------------------------------------------------------------
    def add(self, kind, sender, sender_name, recipient, recipient_name, text, ttl_s):
        now = self.clock()
        return self._write(
            "INSERT INTO mail (kind, sender, sender_name, recipient, recipient_name, text,"
            " created, expires) VALUES (?,?,?,?,?,?,?,?)",
            (kind, sender, sender_name, recipient, recipient_name, text,
             now, now + ttl_s)).lastrowid

    def get(self, mail_id):
        rows = self._rows("SELECT * FROM mail WHERE id = ?", (mail_id,))
        return rows[0] if rows else None

    def queued(self, recipient=None, sender=None, kind=None):
        """Waiting rows, oldest first."""
        sql, args = "SELECT * FROM mail WHERE state = 'queued'", []
        for column, value in (("recipient", recipient), ("sender", sender), ("kind", kind)):
            if value is not None:
                sql += " AND %s = ?" % column
                args.append(value)
        return self._rows(sql + " ORDER BY id", args)

    def finish(self, mail_id, state):
        """Move a waiting row to delivered, cancelled or expired. False if it was
        not waiting."""
        return self._write(
            "UPDATE mail SET state = ?, text = '' WHERE id = ? AND state = 'queued'",
            (state, mail_id)).rowcount > 0

    def attempted(self, ids):
        now = self.clock()
        with self.lock, self.db:
            self.db.executemany(
                "UPDATE mail SET attempts = attempts + 1, last_attempt = ? WHERE id = ?",
                [(now, i) for i in ids])

    def set_stage(self, ids, stage):
        """"wanted" also starts the retry count again; "announced" only applies to
        rows still "new"."""
        if stage == "wanted":
            sql = "UPDATE mail SET stage = ?, attempts = 0, last_attempt = NULL WHERE id = ?"
        else:
            sql = "UPDATE mail SET stage = ? WHERE id = ? AND stage = 'new'"
        with self.lock, self.db:
            self.db.executemany(sql, [(stage, i) for i in ids])

    def expire(self):
        """Expire what is due and return those rows as they were."""
        now = self.clock()
        with self.lock:
            self._write("DELETE FROM mail WHERE state != 'queued' AND expires <= ?", (now,))
            due = self._rows(
                "SELECT * FROM mail WHERE state = 'queued' AND expires <= ? ORDER BY id", (now,))
            for row in due:
                self.finish(row["id"], "expired")
                self._write("DELETE FROM mail WHERE id = ?", (row["id"],))
        return due

    # --- per node -------------------------------------------------------------
    def _node(self, node):
        rows = self._rows("SELECT * FROM nodes WHERE node = ?", (node,))
        return rows[0] if rows else {"off": 0, "last_from": None}

    def _set_node(self, node, column, value):
        with self.lock:
            self._write("INSERT OR IGNORE INTO nodes (node) VALUES (?)", (node,))
            self._write("UPDATE nodes SET %s = ? WHERE node = ?" % column, (value, node))

    def is_off(self, node):
        return bool(self._node(node)["off"])

    def set_off(self, node, off):
        self._set_node(node, "off", int(off))

    def last_from(self, node):
        return self._node(node)["last_from"]

    def set_last_from(self, node, sender):
        if self.last_from(node) != sender:
            self._set_node(node, "last_from", sender)
