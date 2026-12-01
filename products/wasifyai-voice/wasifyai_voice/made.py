# SPDX-License-Identifier: Apache-2.0
"""What made a speech, transcript, song or clip (ADR-0111). A cloud engine names its model,
provider and price on the result; a run on this computer is named here, from the voice model."""

from typing import Any

from wasifyai_platform_sdk.made_with import MadeWith, add_up, cloud, local, search_words, shown_to
from wasifyai_platform_sdk.search import search_text
from wasifyai_platform_sdk.voice_models import VoiceModel


def made_of(result: Any, model: VoiceModel) -> MadeWith:
    made = getattr(result, "made_with", None)
    if isinstance(made, MadeWith):
        return made
    seconds = getattr(result, "elapsed_s", None)
    if model.engine == "remote":  # a cloud run whose engine named nothing: no provider or price
        return cloud(None, model.id, model.title, seconds)
    return local(seconds, model.id, model.title)


def index_words(text: str, made: MadeWith | None) -> str:
    """The words search keeps for an item: its own, then the model's name, so a search for the
    model finds what it made."""
    return search_text(text, search_words(made) if made is not None else "")


def made_out(made: MadeWith | None, admin: bool) -> dict[str, Any] | None:
    """The record as a run's result sends it: the price only to an admin (ADR-0111 question 1)."""
    return shown_to(made.to_json(), admin) if made is not None else None


class Tally:
    """What made a thing spoken in many calls (a dub's lines, a book's pieces): the model, and on
    a cloud model the price of every call added up."""

    def __init__(self) -> None:
        self._cloud: list[MadeWith] = []

    def add(self, result: Any) -> Any:
        made = getattr(result, "made_with", None)
        if isinstance(made, MadeWith):
            self._cloud.append(made)
        return result

    def record(self, model: VoiceModel, seconds: float) -> MadeWith:
        return add_up(self._cloud, seconds) or made_of(_Took(seconds), model)


class _Took:
    def __init__(self, seconds: float):
        self.elapsed_s = seconds
