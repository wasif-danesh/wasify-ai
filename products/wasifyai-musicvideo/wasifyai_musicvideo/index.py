# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""Music Video's projects in My creations search (ADR-0041): found by their title, song, style, cast, scenes and
lyrics, in whatever language they are written. The desktop's table is in `musicvideo.db` next to the app's other data;
the web's in the `musicvideo` schema of its Postgres (stage MU7)."""

import asyncio
import json
import sqlite3
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from wasifyai_platform_sdk import IndexItem, search_text

from wasifyai_musicvideo.document import index_words

PRODUCT_ID = "wasifyai-musicvideo"
KIND = "musicvideo_project"


def musicvideo_db(engine: AsyncEngine) -> Path | None:
    """`<data>/musicvideo/musicvideo.db` for a desktop engine (main database `wasifyai.db`)."""
    if engine.dialect.name != "sqlite" or not engine.url.database:
        return None
    path = Path(engine.url.database).parent / "musicvideo" / "musicvideo.db"
    return path if path.is_file() else None


class MusicVideoIndexSource:
    product_id = PRODUCT_ID
    kind = KIND
    same_words = True  # `page` gives the words saving indexes: a stale row is redone

    def __init__(self, engine: AsyncEngine):
        self._engine = engine

    def _connect(self) -> sqlite3.Connection | None:
        path = musicvideo_db(self._engine)
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5) if path else None

    def _page(self, after: str | None, limit: int) -> list[IndexItem]:
        db = self._connect()
        if db is None:
            return []
        try:
            rows = db.execute(
                "SELECT id, tenant_id, user_id, title, doc, facts FROM projects WHERE (? IS NULL OR id > ?) ORDER BY id LIMIT ?",
                (after, after, limit),
            ).fetchall()
            return [_item(*row) for row in rows]
        finally:
            db.close()

    def _present(self, ids: list[str]) -> set[str]:
        db = self._connect()
        if db is None:
            return set()
        try:
            marks = ",".join("?" * len(ids))
            return {r[0] for r in db.execute(f"SELECT id FROM projects WHERE id IN ({marks})", ids)}
        finally:
            db.close()

    @property
    def _postgres(self) -> bool:
        return self._engine.dialect.name == "postgresql"

    async def page(self, after: str | None, limit: int) -> list[IndexItem]:
        if self._postgres:
            try:
                async with self._engine.connect() as conn:
                    rows = (
                        await conn.execute(
                            text(
                                "SELECT id, tenant_id, user_id, title, doc, facts FROM musicvideo.projects "
                                "WHERE (CAST(:a AS text) IS NULL OR id > :a) ORDER BY id LIMIT :n"
                            ),
                            {"a": after, "n": limit},
                        )
                    ).all()
                return [_item(*row) for row in rows]
            except Exception:  # the web has no Music Video tables yet (MU7): nothing to index
                return []
        return await asyncio.to_thread(self._page, after, limit)

    async def present(self, item_ids: list[str]) -> set[str]:
        if not item_ids:
            return set()
        if self._postgres:
            try:
                async with self._engine.connect() as conn:
                    rows = await conn.execute(
                        text("SELECT id FROM musicvideo.projects WHERE id = ANY(:ids)"),
                        {"ids": item_ids},
                    )
                    return {r[0] for r in rows}
            except Exception:
                return set(item_ids)  # unknown is not gone: never remove what cannot be checked
        return await asyncio.to_thread(self._present, item_ids)


def _item(i: str, t: str, u: str, title: str, doc: str, facts: str | None) -> IndexItem:
    lyrics = " ".join(x.get("text", "") for x in json.loads(facts or "{}").get("lines", []))
    return IndexItem(
        t, PRODUCT_ID, u, KIND, i, search_text(*index_words(title, json.loads(doc), lyrics))
    )


def musicvideo_index_source(engine: AsyncEngine) -> MusicVideoIndexSource:
    return MusicVideoIndexSource(engine)
