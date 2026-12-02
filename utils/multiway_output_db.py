"""Transactional global output revisions and explicit active selection."""
from dataclasses import dataclass
import json
from pathlib import Path

from utils.sqlite_repository import connect_sqlite, canonical_json, content_sha256, utc_now
from utils.multiway_output_channels import validate_pool


class OutputRevisionConflict(ValueError):
    pass


@dataclass(frozen=True)
class OutputRevision:
    revision: int
    payload: dict
    source: dict
    created_at: str


def _ensure(db):
    db.execute('CREATE TABLE IF NOT EXISTS output_pool_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    version = db.execute("SELECT value FROM output_pool_meta WHERE key='version'").fetchone()
    if version is not None and str(version[0]) != '1':
        raise ValueError('Unsupported output pool database version')
    db.execute("INSERT OR IGNORE INTO output_pool_meta VALUES('version','1')")
    db.execute('''CREATE TABLE IF NOT EXISTS output_pool_revisions (
        revision INTEGER PRIMARY KEY, payload TEXT NOT NULL, content_hash TEXT NOT NULL,
        source TEXT NOT NULL, created_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS output_pool_assignments (
        channel_id TEXT PRIMARY KEY, assignment_id TEXT NOT NULL,
        revision INTEGER NOT NULL, context TEXT NOT NULL)''')


def _active(db):
    row = db.execute("SELECT value FROM output_pool_meta WHERE key='active'").fetchone()
    return int(row[0]) if row else 0


def _record(row):
    if row is None:
        return None
    payload = json.loads(row['payload'])
    if content_sha256(row['payload']) != row['content_hash']:
        raise ValueError('Output revision integrity mismatch')
    validate_pool(payload)
    return OutputRevision(int(row['revision']), payload, json.loads(row['source']), str(row['created_at']))


def active_revision(path):
    if not Path(path).is_file():
        return None
    with connect_sqlite(path, read_only=True) as db:
        version = db.execute("SELECT value FROM output_pool_meta WHERE key='version'").fetchone()
        if version is None or str(version[0]) != '1':
            raise ValueError('Unsupported output pool database version')
        active = _active(db)
        result = _record(db.execute('SELECT * FROM output_pool_revisions WHERE revision=?', (active,)).fetchone())
        if active and result is None:
            raise ValueError('Selected output revision is missing')
        return result


def list_revisions(path):
    if not Path(path).is_file():
        return []
    active_revision(path)  # Same integrity/version contract for both entry points.
    with connect_sqlite(path, read_only=True) as db:
        return [_record(row) for row in db.execute('SELECT * FROM output_pool_revisions ORDER BY revision DESC')]


def save_revision(path, pool, *, expected_active, activate=True, source=None, backup_payload=None):
    validate_pool(pool)
    encoded = canonical_json(pool)
    backup_encoded = None
    if backup_payload is not None:
        validate_pool(backup_payload)
        backup_encoded = canonical_json(backup_payload)
    with connect_sqlite(path) as db:
        db.execute('BEGIN IMMEDIATE')
        _ensure(db)
        if _active(db) != expected_active:
            raise OutputRevisionConflict('Common outputs changed; reload and compare before saving')
        revision = int(db.execute('SELECT COALESCE(MAX(revision),0)+1 FROM output_pool_revisions').fetchone()[0])
        if backup_encoded is not None:
            db.execute('INSERT INTO output_pool_revisions VALUES(?,?,?,?,?)',
                (revision, backup_encoded, content_sha256(backup_encoded),
                 canonical_json(dict(operation='before-legacy-adoption', active_revision=expected_active)), utc_now(db)))
            revision += 1
        db.execute('INSERT INTO output_pool_revisions VALUES(?,?,?,?,?)',
                   (revision, encoded, content_sha256(encoded), canonical_json(source or {}), utc_now(db)))
        if activate:
            db.execute("INSERT OR REPLACE INTO output_pool_meta VALUES('active',?)", (str(revision),))
            db.execute('DELETE FROM output_pool_assignments')
    with connect_sqlite(path, read_only=True) as db:
        return _record(db.execute('SELECT * FROM output_pool_revisions WHERE revision=?', (revision,)).fetchone())


def select_revision(path, revision, *, expected_active):
    with connect_sqlite(path) as db:
        db.execute('BEGIN IMMEDIATE')
        _ensure(db)
        if _active(db) != expected_active:
            raise OutputRevisionConflict('Common outputs changed before selection')
        record = _record(db.execute('SELECT * FROM output_pool_revisions WHERE revision=?', (revision,)).fetchone())
        if record is None:
            raise ValueError('Selected output revision is missing')
        db.execute("INSERT OR REPLACE INTO output_pool_meta VALUES('active',?)", (str(revision),))
        db.execute('DELETE FROM output_pool_assignments')
    return record


def bind_assignment(path, channel_id, assignment_id, *, revision, context):
    with connect_sqlite(path) as db:
        db.execute('BEGIN IMMEDIATE')
        _ensure(db)
        if _active(db) != revision:
            raise OutputRevisionConflict('Common outputs changed during transfer')
        db.execute('INSERT OR REPLACE INTO output_pool_assignments VALUES(?,?,?,?)',
                   (channel_id, assignment_id, revision, context))


def assignment_bindings(path, *, revision, context):
    if not Path(path).is_file():
        return {}
    with connect_sqlite(path, read_only=True) as db:
        if _active(db) != revision:
            return {}
        exists = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='output_pool_assignments'").fetchone()
        if exists is None:
            return {}
        return {row['channel_id']:row['assignment_id'] for row in db.execute(
            'SELECT channel_id,assignment_id FROM output_pool_assignments WHERE revision=? AND context=?', (revision,context))}


def remember_system(path, system_id):
    with connect_sqlite(path) as db:
        _ensure(db)
        db.execute("INSERT OR REPLACE INTO output_pool_meta VALUES('selected_system',?)", (system_id,))


def selected_system(path):
    if not Path(path).is_file():
        return ''
    active_revision(path)
    with connect_sqlite(path, read_only=True) as db:
        row = db.execute("SELECT value FROM output_pool_meta WHERE key='selected_system'").fetchone()
        return str(row[0]) if row else ''
