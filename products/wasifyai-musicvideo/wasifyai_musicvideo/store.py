# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Music Video's projects (ADR-0112 decision 2): one small SQLite file in the app's data folder (desktop first; one
store class on either database, stage J2, for when the web comes). A project holds its document and what was found in
its song. Every edit makes a numbered revision of the document, so Undo and Redo walk them. A scene's takes (its
pictures and its clips, each an item of the Library) are kept with the one chosen of each kind. Every query is scoped
by tenant and user.

A run left `running` by a process that is gone becomes `interrupted` when the store opens: what was made is kept, so
the person can go on."""

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from wasifyai_platform_sdk.sqlstore import PostgresStoreDb, SqliteStoreDb, StoreDb, ddl_for

SCHEMA = 1
KEEP_REVISIONS = 60

DDL = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL, user_id TEXT NOT NULL, title TEXT NOT NULL,
  doc TEXT NOT NULL, facts TEXT NOT NULL DEFAULT '{}', revision INTEGER NOT NULL DEFAULT 0,
  top INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS projects_owner ON projects(tenant_id, user_id, updated_at);
CREATE TABLE IF NOT EXISTS revisions(
  project_id TEXT NOT NULL, revision INTEGER NOT NULL, doc TEXT NOT NULL, note TEXT NOT NULL,
  created_at TEXT NOT NULL, PRIMARY KEY (project_id, revision));
CREATE TABLE IF NOT EXISTS takes(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, scene_id TEXT NOT NULL, kind TEXT NOT NULL,
  item_id TEXT NOT NULL, setting TEXT NOT NULL, seed INTEGER, inputs TEXT NOT NULL, prompt TEXT NOT NULL,
  took_s DOUBLE PRECISION, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS takes_scene ON takes(project_id, scene_id, created_at);
CREATE TABLE IF NOT EXISTS chosen(
  project_id TEXT NOT NULL, scene_id TEXT NOT NULL, kind TEXT NOT NULL, take_id TEXT NOT NULL,
  PRIMARY KEY (project_id, scene_id, kind));
CREATE TABLE IF NOT EXISTS runs(
  project_id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL,
  finished INTEGER NOT NULL, total INTEGER NOT NULL, failed INTEGER NOT NULL DEFAULT 0,
  error TEXT, started_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS videos(
  project_id TEXT NOT NULL, kind TEXT NOT NULL, rel TEXT NOT NULL, mark TEXT NOT NULL,
  seconds DOUBLE PRECISION NOT NULL, bytes INTEGER NOT NULL, took_s DOUBLE PRECISION NOT NULL,
  empty INTEGER NOT NULL DEFAULT 0, fps INTEGER NOT NULL DEFAULT 24, created_at TEXT NOT NULL,
  PRIMARY KEY (project_id, kind));
CREATE TABLE IF NOT EXISTS exports(
  id TEXT PRIMARY KEY, project_id TEXT NOT NULL, video_id TEXT NOT NULL, mark TEXT NOT NULL,
  title TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS exports_project ON exports(project_id, created_at);
"""
LEFT_RUNNING = "It stopped when the app closed. Go on, and it makes only what is missing."
LEFT_RUNNING_WEB = (
    "It stopped when the service restarted. Go on, and it makes only what is missing."
)
KINDS = (
    "picture",
    "clip",
)  # what a take is: a picture of the image product, a clip of the video product
VIDEO_KINDS = (
    "preview",
    "export",
)  # the project's own joined videos: the quick preview and the finished one


class NotFound(Exception):
    """No such project for this person."""


def new_id() -> str:
    return uuid.uuid4().hex


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class MusicVideoStore:
    def __init__(self, db: StoreDb):
        self.db = db
        db.open_tables(ddl_for(DDL, db.dialect))
        if db.one("SELECT value FROM meta WHERE key = 'schema'") is None:
            db.exec("INSERT INTO meta VALUES ('schema', ?)", (str(SCHEMA),))

    @classmethod
    def in_folder(cls, folder: Path) -> "MusicVideoStore":
        """The desktop's store: `musicvideo.db`. A run a closed app left going can go on."""
        store = cls(SqliteStoreDb(folder / "musicvideo.db"))
        store.db.exec(
            "UPDATE runs SET status = 'interrupted', error = ?, stage = '' WHERE status = 'running'",
            (LEFT_RUNNING,),
        )
        return store

    @classmethod
    def on_postgres(
        cls, dsn: str, *, schema: str = "musicvideo", max_connections: int = 8
    ) -> "MusicVideoStore":
        """The web's store, in its own schema of the deployment's Postgres (stage MU7)."""
        return cls(PostgresStoreDb(dsn, schema, max_connections=max_connections))

    def fail_stale(self, before: str) -> int:
        """Runs not touched since `before` belong to a service that is gone."""
        return self.db.exec(
            "UPDATE runs SET status = 'interrupted', error = ?, stage = '' WHERE status = 'running' AND updated_at < ?",
            (LEFT_RUNNING_WEB, before),
        )

    def drop_schema(self) -> None:
        drop = getattr(self.db, "drop", None)
        if drop is not None:
            drop()

    def close(self) -> None:
        self.db.close()

    # ---- projects ----------------------------------------------------------------------------

    @staticmethod
    def _project(row: Any) -> dict[str, Any]:
        out = dict(row)
        out["doc"] = json.loads(out["doc"])
        out["facts"] = json.loads(out["facts"])
        return out

    def add(self, tenant: str, user: str, title: str, doc: dict[str, Any]) -> dict[str, Any]:
        item, at, text = new_id(), now(), json.dumps(doc)
        self.db.exec(
            "INSERT INTO projects(id, tenant_id, user_id, title, doc, revision, top, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?)",
            (item, tenant, user, title[:200], text, at, at),
        )
        self.db.exec(
            "INSERT INTO revisions(project_id, revision, doc, note, created_at) VALUES (?, 1, ?, ?, ?)",
            (item, text, "New project", at),
        )
        return self.get(tenant, user, item)

    def get(self, tenant: str, user: str, item: str) -> dict[str, Any]:
        row = self.db.one(
            "SELECT * FROM projects WHERE id = ? AND tenant_id = ? AND user_id = ?",
            (item, tenant, user),
        )
        if row is None:
            raise NotFound(item)
        return self._project(row)

    def list_projects(
        self, tenant: str, user: str, ids: list[str] | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM projects WHERE tenant_id = ? AND user_id = ?", [tenant, user]
        if ids:
            sql += f" AND id IN ({','.join('?' * len(ids))})"
            args += ids
        sql += " ORDER BY updated_at DESC, id DESC LIMIT ?"
        return [self._project(r) for r in self.db.all(sql, (*args, limit))]

    def rename(self, tenant: str, user: str, item: str, title: str) -> dict[str, Any]:
        n = self.db.exec(
            "UPDATE projects SET title = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND user_id = ?",
            (title[:200], now(), item, tenant, user),
        )
        if n == 0:
            raise NotFound(item)
        return self.get(tenant, user, item)

    def set_facts(self, item: str, facts: dict[str, Any]) -> None:
        self.db.exec(
            "UPDATE projects SET facts = ?, updated_at = ? WHERE id = ?",
            (json.dumps(facts), now(), item),
        )

    def delete(self, tenant: str, user: str, item: str) -> bool:
        n = self.db.exec(
            "DELETE FROM projects WHERE id = ? AND tenant_id = ? AND user_id = ?",
            (item, tenant, user),
        )
        if n:
            for table in ("revisions", "takes", "chosen", "runs", "videos", "exports"):
                self.db.exec(f"DELETE FROM {table} WHERE project_id = ?", (item,))
        return n > 0

    # ---- the document and its revisions --------------------------------------------------------

    def save_doc(self, item: str, doc: dict[str, Any], note: str) -> int:
        """A new revision; a Redo past it is forgotten, as in any editor."""
        row = self.db.one("SELECT revision FROM projects WHERE id = ?", (item,))
        if row is None:
            raise NotFound(item)
        revision, text, at = int(row["revision"]) + 1, json.dumps(doc), now()
        self.db.exec(
            "DELETE FROM revisions WHERE project_id = ? AND revision >= ?", (item, revision)
        )
        self.db.exec(
            "INSERT INTO revisions(project_id, revision, doc, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (item, revision, text, note[:200], at),
        )
        self.db.exec(
            "UPDATE projects SET doc = ?, revision = ?, top = ?, updated_at = ? WHERE id = ?",
            (text, revision, revision, at, item),
        )
        self.db.exec(
            "DELETE FROM revisions WHERE project_id = ? AND revision <= ?",
            (item, revision - KEEP_REVISIONS),
        )
        return revision

    def step(self, item: str, by: int) -> bool:
        """Undo (-1) or Redo (+1). False when there is nothing that way."""
        row = self.db.one("SELECT revision, top FROM projects WHERE id = ?", (item,))
        if row is None:
            raise NotFound(item)
        to = int(row["revision"]) + by
        found = self.db.one(
            "SELECT doc FROM revisions WHERE project_id = ? AND revision = ?", (item, to)
        )
        if found is None or to > int(row["top"]):
            return False
        self.db.exec(
            "UPDATE projects SET doc = ?, revision = ?, updated_at = ? WHERE id = ?",
            (found["doc"], to, now(), item),
        )
        return True

    def history(self, item: str) -> dict[str, Any]:
        row = self.db.one("SELECT revision, top FROM projects WHERE id = ?", (item,))
        if row is None:
            raise NotFound(item)
        have = {
            r["revision"]
            for r in self.db.all("SELECT revision FROM revisions WHERE project_id = ?", (item,))
        }
        at = int(row["revision"])
        notes = self.db.all(
            "SELECT revision, note FROM revisions WHERE project_id = ? AND revision IN (?, ?)",
            (item, at, at + 1),
        )
        by = {r["revision"]: r["note"] for r in notes}
        return {
            "revision": at, "can_undo": at - 1 in have, "can_redo": at < int(row["top"]) and at + 1 in have,
            "undo_note": by.get(at, ""), "redo_note": by.get(at + 1, ""),
        }  # fmt: skip

    # ---- takes -------------------------------------------------------------------------------

    def add_take(
        self, item: str, scene: str, kind: str, item_id: str, setting: str, seed: int | None,
        inputs: str, prompt: str, took_s: float | None, *, choose: bool,
    ) -> str:  # fmt: skip
        take = new_id()
        self.db.exec(
            "INSERT INTO takes(id, project_id, scene_id, kind, item_id, setting, seed, inputs, prompt, took_s, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (take, item, scene, kind, item_id, setting, seed, inputs, prompt[:600], took_s, now()),
        )
        if choose:
            self.choose(item, scene, kind, take)
        return take

    def takes_of(self, item: str) -> list[dict[str, Any]]:
        rows = self.db.all(
            "SELECT * FROM takes WHERE project_id = ? ORDER BY created_at, id", (item,)
        )
        return [dict(r) for r in rows]

    def take(self, item: str, take: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM takes WHERE project_id = ? AND id = ?", (item, take))
        return dict(row) if row else None

    def drop_take(self, item: str, take: str) -> None:
        self.db.exec("DELETE FROM takes WHERE project_id = ? AND id = ?", (item, take))
        self.db.exec("DELETE FROM chosen WHERE project_id = ? AND take_id = ?", (item, take))

    def choose(self, item: str, scene: str, kind: str, take: str) -> None:
        self.db.exec(
            "DELETE FROM chosen WHERE project_id = ? AND scene_id = ? AND kind = ?",
            (item, scene, kind),
        )
        self.db.exec(
            "INSERT INTO chosen(project_id, scene_id, kind, take_id) VALUES (?, ?, ?, ?)",
            (item, scene, kind, take),
        )
        self.db.exec("UPDATE projects SET updated_at = ? WHERE id = ?", (now(), item))

    def unchoose(self, item: str, scene: str, kind: str) -> None:
        self.db.exec(
            "DELETE FROM chosen WHERE project_id = ? AND scene_id = ? AND kind = ?",
            (item, scene, kind),
        )

    def chosen_of(self, item: str) -> dict[tuple[str, str], str]:
        """(scene, kind) -> the chosen take."""
        rows = self.db.all(
            "SELECT scene_id, kind, take_id FROM chosen WHERE project_id = ?", (item,)
        )
        return {(r["scene_id"], r["kind"]): r["take_id"] for r in rows}

    # ---- runs --------------------------------------------------------------------------------

    def begin_run(self, item: str, kind: str, stage: str, total: int) -> None:
        at = now()
        self.db.exec("DELETE FROM runs WHERE project_id = ?", (item,))
        self.db.exec(
            "INSERT INTO runs(project_id, kind, status, stage, finished, total, failed, error, started_at, updated_at) "
            "VALUES (?, ?, 'running', ?, 0, ?, 0, NULL, ?, ?)",
            (item, kind, stage, total, at, at),
        )

    def run_progress(
        self, item: str, stage: str | None, finished: int | None = None, failed: int | None = None
    ) -> None:
        self.db.exec(
            "UPDATE runs SET stage = COALESCE(?, stage), finished = COALESCE(?, finished), failed = COALESCE(?, failed), "
            "updated_at = ? WHERE project_id = ? AND status = 'running'",
            (stage, finished, failed, now(), item),
        )

    def end_run(self, item: str, status: str, error: str | None) -> None:
        self.db.exec(
            "UPDATE runs SET status = ?, error = ?, stage = '', updated_at = ? WHERE project_id = ? AND status = 'running'",
            (status, error, now(), item),
        )

    def run_of(self, item: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM runs WHERE project_id = ?", (item,))
        return {k: v for k, v in dict(row).items() if k != "project_id"} if row else None

    # ---- the joined videos ----------------------------------------------------------------------

    def set_video(
        self, item: str, kind: str, rel: str, mark: str, seconds: float, size: int, took_s: float,
        empty: int = 0, fps: int = 24,
    ) -> None:  # fmt: skip
        self.db.exec("DELETE FROM videos WHERE project_id = ? AND kind = ?", (item, kind))
        self.db.exec(
            "INSERT INTO videos(project_id, kind, rel, mark, seconds, bytes, took_s, empty, fps, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (item, kind, rel, mark, seconds, size, took_s, empty, fps, now()),
        )

    def video_of(self, item: str, kind: str) -> dict[str, Any] | None:
        row = self.db.one("SELECT * FROM videos WHERE project_id = ? AND kind = ?", (item, kind))
        return dict(row) if row else None

    def add_export(self, item: str, video_id: str, mark: str, title: str) -> None:
        self.db.exec(
            "INSERT INTO exports(id, project_id, video_id, mark, title, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (new_id(), item, video_id, mark, title[:200], now()),
        )

    def exports_of(self, item: str) -> list[dict[str, Any]]:
        rows = self.db.all(
            "SELECT video_id, mark, title, created_at FROM exports WHERE project_id = ? ORDER BY created_at DESC",
            (item,),
        )
        return [dict(r) for r in rows]
