"""What made a creation (ADR-0111): the model, where it ran, what a cloud run cost and how long it
took. Every product keeps one on each new item (`made_with`, JSON) and the window shows it as Model,
Ran on and Took. It is written where the job runs, never guessed afterwards: the media worker fills
where and how long and, for a cloud run, the model, provider and price; a graph adds the model it
chose on this computer, which the worker does not see (the job names a workflow, not a model)."""

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

from wasifyai_platform_sdk.offers import PROVIDER_TITLES, Priced


class Helper(BaseModel):
    """Another model the job used: the text model that wrote a song's lyrics or a caption."""

    role: str  # "words": what it did, said in the window as "words by ..."
    model: str
    title: str = ""


class MadeWith(BaseModel):
    model: str = ""  # the app's id for it: a local id (`flux2-klein-4b`) or the cloud catalogue's
    title: str = ""  # its name when it was made, so a later rename does not change old items
    where: Literal["local", "cloud"] = "local"
    provider: str = ""  # a cloud run's provider: runware, wavespeed or fal (or a backend's name)
    provider_title: str = ""
    cost: float | None = None  # US dollars, a cloud run only
    cost_from: Literal["charged", "list"] | None = None  # the provider said it, or the list price
    seconds: float | None = None  # how long the job took
    helpers: list[Helper] = Field(default_factory=list)

    def with_model(self, model: str | None, title: str | None) -> "MadeWith":
        """The model a graph chose on this computer, where the worker named none."""
        if self.model or not model:
            return self
        return self.model_copy(update={"model": model, "title": title or self.title or model})

    def with_helper(self, role: str, model: str | None, title: str | None = None) -> "MadeWith":
        if not model:
            return self
        helper = Helper(role=role, model=model, title=title or model)
        return self.model_copy(update={"helpers": [*self.helpers, helper]})

    def to_json(self) -> dict[str, Any]:
        """The stored form: only what is known (an item without a cost has no `cost`)."""
        return self.model_dump(exclude_defaults=True) | {"where": self.where}

    @classmethod
    def from_json(cls, data: Any) -> "MadeWith | None":
        """An item's stored record, or None for an item made before there was one."""
        if not isinstance(data, dict) or not data:
            return None
        try:
            return cls.model_validate(data)
        except ValueError:
            return None


def local(seconds: float | None = None, model: str = "", title: str = "") -> MadeWith:
    return MadeWith(
        model=model, title=title or model, where="local",
        seconds=round(seconds, 1) if seconds is not None else None,
    )  # fmt: skip


def cloud(
    used: Priced[Any] | None,
    model: str,
    title: str = "",
    seconds: float | None = None,
    charged: bool = False,
    provider: str = "",
) -> MadeWith:
    """A cloud run: the offer it ran on and its price, when there is one (`used`); else the
    provider or backend named."""
    pid = used.offer.provider if used is not None else provider
    return MadeWith(
        model=model, title=title or model, where="cloud", provider=pid,
        provider_title=PROVIDER_TITLES.get(pid, pid),
        cost=round(used.cost, 6) if used is not None else None,
        cost_from=("charged" if charged else "list") if used is not None else None,
        seconds=round(seconds, 1) if seconds is not None else None,
    )  # fmt: skip


def shown_to(record: dict[str, Any] | None, admin: bool) -> dict[str, Any] | None:
    """An item's record as a route sends it: on the web the service pays, so the price is for
    admins only (ADR-0111 question 1); the desktop's person is the admin of their own computer."""
    if not record or admin:
        return record or None
    return {k: v for k, v in record.items() if k not in ("cost", "cost_from")}


def search_words(record: Any) -> str:
    """What an item's record adds to its search text (ADR-0111 decision 5): the model's name and any
    helper's, so "nano banana" finds what Nano Banana made. Empty for no record. Takes the stored
    JSON (a dict, or the text of it) or a `MadeWith`."""
    if isinstance(record, str):
        try:
            record = json.loads(record)
        except ValueError:
            return ""
    made = record if isinstance(record, MadeWith) else MadeWith.from_json(record)
    if made is None:
        return ""
    names = [made.title or made.model, *(h.title or h.model for h in made.helpers)]
    return " ".join(n for n in names if n)


def add_up(records: list[MadeWith], seconds: float | None = None) -> MadeWith | None:
    """One record for a thing made in many cloud calls (a dub's lines, a meeting's pieces): the
    first call's model and provider, the prices added up (none when one is missing), and the whole
    time. None when no call left a record."""
    if not records:
        return None
    costs = [r.cost for r in records]
    total = round(sum(c for c in costs if c is not None), 6) if None not in costs else None
    charged = all(r.cost_from == "charged" for r in records)
    return records[0].model_copy(
        update={
            "cost": total,
            "cost_from": ("charged" if charged else "list") if total is not None else None,
            "seconds": round(seconds, 1) if seconds is not None else records[0].seconds,
        }
    )


async def text_model(text: Any, name: str) -> tuple[str, str] | None:
    """The (id, name) of the text model answering `text.<name>` on a product's `caps.text`, for a
    "words by" helper; None when it cannot be told."""
    ask = getattr(text, "named", None)
    if ask is None:
        return None
    try:
        named = await ask(name)
    except Exception:
        return None
    return named if isinstance(named, tuple) and len(named) == 2 else None
