# SPDX-License-Identifier: Apache-2.0
"""What made the items kept before there was a record (ADR-0111, stage MW4), filled in once when
the engine starts. Only what is known is written:

- a picture whose recipe names a model of this computer: that model (no price, no time);
- a picture or clip whose run left a `cloud.cost` usage event: its provider, model and price;
- a speech, transcript, song, talking video or meeting whose model is one of this computer's.

Nothing else is guessed; an item that matches none of these keeps no record. Running it again
finds nothing more to do, as only items with no record are looked at."""

import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from wasifyai_platform_sdk.made_with import MadeWith, local
from wasifyai_platform_sdk.offers import CLOUD_COST, PROVIDER_TITLES
from wasifyai_platform_sdk.providers import model_titles

log = logging.getLogger(__name__)

BATCH = 500


def _json(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


def cloud_from_event(product: str, meta: Any, cost: float) -> MadeWith | None:
    """A record from a run's `cloud.cost` event: the catalogue's name for its model, the provider
    and the price it recorded (whether charged or the list price is not known: it says neither)."""
    from wasifyai_api.own_keys_catalogue import media_model

    meta = _json(meta) or {}
    model, provider = str(meta.get("model") or ""), str(meta.get("provider") or "")
    if not model or not provider:
        return None
    m = media_model(product, model)
    return MadeWith(
        model=model, title=m.title if m else model, where="cloud", provider=provider,
        provider_title=PROVIDER_TITLES.get(provider, provider), cost=round(float(cost), 6),
    )  # fmt: skip


async def _fill_table(
    db: AsyncEngine, table: str, product: str, titles: dict[str, str], has_recipe: bool
) -> int:
    """Pictures (`images`) or clips (`videos`) with no record, from their run's cost event or, for
    a picture, the model its recipe names."""
    recipe = "recipe" if has_recipe else "NULL"
    filled = 0
    async with db.begin() as conn:
        rows = (
            await conn.execute(
                text(
                    f"SELECT t.id, {recipe}, u.meta, u.quantity FROM {table} t "
                    "LEFT JOIN usage_events u ON u.run_id = t.run_id AND u.kind = :k "
                    "AND t.run_id IS NOT NULL "
                    "WHERE t.made_with IS NULL LIMIT :n"
                ),
                {"k": CLOUD_COST, "n": BATCH},
            )
        ).all()
        done: set[str] = set()
        for item_id, rec, meta, cost in rows:
            if item_id in done:  # a run with two cost events: the first is kept
                continue
            made = cloud_from_event(product, meta, cost) if meta is not None else None
            if made is None and rec is not None:
                model = str((_json(rec) or {}).get("model") or "")
                if model in titles:
                    made = local(None, model, titles[model])
            if made is None:
                continue
            await conn.execute(
                text(f"UPDATE {table} SET made_with = :m WHERE id = :i AND made_with IS NULL"),
                {"m": json.dumps(made.to_json()), "i": item_id},
            )
            done.add(item_id)
            filled += 1
    return filled


async def fill_older(db: AsyncEngine, products_dir: Path, state: Any) -> dict[str, int]:
    """Fill in what is known; each part on its own, so one that cannot run leaves the others."""
    out: dict[str, int] = {}
    image_titles = model_titles(products_dir / "wasifyai-image" / "models.yaml")
    voice_titles = model_titles(products_dir / "wasifyai-voice" / "models.yaml")
    for table, product, titles, has_recipe in (
        ("images", "images", image_titles, True),
        ("videos", "video", {}, False),
    ):
        try:
            out[table] = await _fill_table(db, table, product, titles, has_recipe)
        except Exception:  # the product is not in this build, or its table is not made yet
            log.info("no older %s to fill in", table, exc_info=True)
    for name, attr in (("voice", "voice_store"), ("meetings", "meetings_store")):
        store = getattr(state, attr, None)
        if store is None:
            store = _open(name, state)
        if store is None:
            continue
        try:
            out[name] = int(store.fill_made_with(voice_titles))
        except Exception:
            log.info("no older %s items to fill in", name, exc_info=True)
    return out


def _open(name: str, state: Any) -> Any:
    """The desktop's store of a product, opened as its routes would open it; None when there is
    none (the product is not in this build, or on the web it is not made yet)."""
    try:
        if name == "voice":
            from wasifyai_voice.runtime import store_for
        else:
            from wasifyai_meetings.runtime import store_for
        return store_for(state)
    except Exception:
        return None
