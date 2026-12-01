import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / 'jobs.sqlite3'
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, created REAL, updated REAL, status TEXT, payload TEXT, summary TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS uploads (id TEXT PRIMARY KEY, name TEXT, sha256 TEXT, size INTEGER)')
            db.execute('CREATE TABLE IF NOT EXISTS library_organization (entry_id TEXT PRIMARY KEY, metadata TEXT, updated REAL)')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            # sqlite3.Connection.__exit__ commits/rolls back but does not close.
            # Polling consultations must not retain handles until garbage collection.
            db.close()

    def create(self, payload):
        key = uuid.uuid4().hex
        now = time.time()
        with self.connect() as db:
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', (key, now, now, 'preparing', json.dumps(payload), '{}'))
        return self.get(key)

    def get(self, key):
        with self.connect() as db:
            row = db.execute('SELECT * FROM jobs WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        result = dict(row)
        result['payload'] = json.loads(result['payload'])
        result['summary'] = json.loads(result['summary'])
        return result

    def list(self):
        with self.connect() as db:
            ids = [r[0] for r in db.execute('SELECT id FROM jobs ORDER BY created DESC LIMIT 200')]
        return [self.get(key) for key in ids]

    def pending(self):
        with self.connect() as db:
            ids = [r[0] for r in db.execute("SELECT id FROM jobs WHERE status IN ('preparing','queued','running','cancelling') ORDER BY created")]
        return [self.get(key) for key in ids]

    def update(self, key, status, summary=None):
        with self.connect() as db:
            if summary is None:
                db.execute('UPDATE jobs SET status=?, updated=? WHERE id=?', (status, time.time(), key))
            else:
                db.execute('UPDATE jobs SET status=?, updated=?, summary=? WHERE id=?', (status, time.time(), json.dumps(summary), key))

    def transition(self, key, expected, status, summary=None):
        """Compare-and-set prevents a cancelled preparation from re-entering the queue."""
        with self.connect() as db:
            cursor = db.execute('UPDATE jobs SET status=?,updated=?,summary=? WHERE id=? AND status=?',
                                (status,time.time(),json.dumps(summary or {}),key,expected))
            return cursor.rowcount == 1

    def upload(self, key):
        with self.connect() as db:
            row = db.execute('SELECT * FROM uploads WHERE id=?', (key,)).fetchone()
        if row is None:
            raise KeyError(key)
        return dict(row)

    def add_upload(self, record):
        with self.connect() as db:
            db.execute('INSERT INTO uploads VALUES (:id,:name,:sha256,:size)', record)

    def library_metadata(self):
        with self.connect() as db:
            return {r['entry_id']:json.loads(r['metadata']) for r in db.execute('SELECT * FROM library_organization')}

    def update_payload(self, key, payload):
        with self.connect() as db:
            db.execute('UPDATE jobs SET payload=? WHERE id=?',(json.dumps(payload,ensure_ascii=False),key))

    def organize(self, entry_id, metadata):
        with self.connect() as db:
            db.execute('INSERT INTO library_organization VALUES (?,?,?) ON CONFLICT(entry_id) DO UPDATE SET metadata=excluded.metadata, updated=excluded.updated',
                       (entry_id,json.dumps(metadata,ensure_ascii=False),time.time()))
        return metadata

