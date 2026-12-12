"""Capability interfaces. Graphs ask for capabilities, never models (ADR-0010, rule 4).

async for delta in caps.text.stream("lyrics", system, prompt): ...
handle = await caps.image.generate(prompt=..., width=1024, height=1024)
key = await caps.storage.put("songs/42/audio.mp3", data)
"""

import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncEngine

from wasifyai_platform_sdk.config import CapabilityBinding, ProductConfig
from wasifyai_platform_sdk.context import require_context
from wasifyai_platform_sdk.jobs import JobHandle
from wasifyai_platform_sdk.parts import Prompt, UnsupportedInput, modalities
from wasifyai_platform_sdk.storage import ScopedStorage
from wasifyai_platform_sdk.usage import UsageEvent, UsageRecorder, record_safely

log = logging.getLogger(__name__)


class CapabilityNotConfigured(LookupError):
    pass


@dataclass(frozen=True)
class ToolCall:
    """A tool the model asked for. `arguments` is the JSON text the model wrote."""

    id: str
    name: str
    arguments: str


@dataclass
class ChatChunk:
    """One piece of a chat answer: a text delta, a delta of the model's thinking (`reasoning`, never
    part of the answer and never sent back as context), or (once, at the end) the tool calls."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    reasoning: str = ""


class TextProvider(Protocol):
    def chat(
        self,
        capability: str,
        binding: CapabilityBinding,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        thinking: bool = False,
    ) -> AsyncIterator[ChatChunk]: ...

    def stream(
        self,
        capability: str,
        binding: CapabilityBinding,
        system: str,
        prompt: Prompt,
        schema: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]: ...

    async def embed(
        self, capability: str, binding: CapabilityBinding, texts: list[str]
    ) -> list[list[float]]: ...


class MediaProvider(Protocol):
    async def generate(
        self, capability: str, binding: CapabilityBinding, inputs: dict[str, Any]
    ) -> JobHandle: ...


class RagStore(Protocol):
    async def ingest(
        self, collection: str, document_id: str, content: str, metadata: dict[str, Any] | None = ...
    ) -> int: ...

    async def search(self, collection: str, query: str, k: int = ...) -> list[Any]: ...


class TextCapabilities:
    def __init__(self, bound: dict[str, tuple[CapabilityBinding, TextProvider]], product: str = ""):
        self._bound = bound  # "chat" -> (binding for "text.chat", provider)
        self._product = product

    def _get(self, name: str) -> tuple[CapabilityBinding, TextProvider]:
        try:
            return self._bound[name]
        except KeyError:
            raise CapabilityNotConfigured(
                f"capability 'text.{name}' is not configured for product {self._product!r}"
            ) from None

    def stream(
        self, name: str, system: str, prompt: Prompt, schema: dict[str, Any] | None = None
    ) -> AsyncIterator[str]:
        """`prompt` is a string or a list of strings, `Image` and `Audio` parts. With `schema`
        (a JSON Schema) the model is constrained to reply with matching JSON."""
        binding, provider = self._get(name)
        extra = modalities(prompt) - set(binding.inputs)
        if extra:
            raise UnsupportedInput(
                f"capability 'text.{name}' accepts {sorted(binding.inputs)} but the prompt "
                f"contains {sorted(extra)}; bind a model that supports it (inputs: in product.yaml)"
            )
        return provider.stream(f"text.{name}", binding, system, prompt, schema)

    def chat(
        self,
        name: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        thinking: bool = False,
    ) -> AsyncIterator[ChatChunk]:
        """A conversation turn: OpenAI-style `messages` (system, user, assistant, tool) and,
        optionally, tool definitions. Yields text as it streams and the model's tool calls at the
        end. `thinking` asks a model that can think to do so (off by default, ADR-0078): its
        thinking then arrives as `reasoning` chunks. Text only: a conversation with pictures is
        a later step."""
        binding, provider = self._get(name)
        return provider.chat(f"text.{name}", binding, messages, tools, thinking)

    async def complete(
        self, name: str, system: str, prompt: Prompt, schema: dict[str, Any] | None = None
    ) -> str:
        return "".join([d async for d in self.stream(name, system, prompt, schema)])

    async def embed(self, name: str, texts: list[str]) -> list[list[float]]:
        binding, provider = self._get(name)
        return await provider.embed(f"text.{name}", binding, texts)

    async def named(self, name: str) -> tuple[str, str] | None:
        """The (id, name) of the model that answers `text.<name>` now, for the record of what made
        an item (ADR-0111); None when the provider cannot say (an alias on the web's gateway)."""
        try:
            binding, provider = self._get(name)
            ask = getattr(provider, "named", None)
            return await ask(binding) if ask is not None else None
        except Exception:  # the record is a nicety: it never fails a run
            return None


class MediaCapabilities:
    """`caps.image` / `caps.video`: generate() enqueues a job, returns a handle."""

    def __init__(
        self,
        family: str,
        bound: dict[str, tuple[CapabilityBinding, MediaProvider]],
        product: str = "",
        models: dict[str, dict[str, tuple[CapabilityBinding, MediaProvider]]] | None = None,
        settings: dict[str, dict[str, Any]] | None = None,
        titles: dict[str, str] | None = None,
    ):
        self._family = family
        self._bound = bound  # the first model's, or the product's own when it lists no models
        self._product = product
        # model id -> verb -> binding (ADR-0097); a request names one with `model=`
        self._models = models or {}
        self._settings = settings or {}  # model id -> its `settings` in product.yaml
        self._titles = titles or {}  # model id -> its name in the product's models.yaml

    def models(self) -> dict[str, list[str]]:
        """Each model this product offers in this family, with the verbs it can do."""
        return {m: sorted(b) for m, b in self._models.items() if b}

    def setting(self, model: str | None, name: str, default: Any = None) -> Any:
        """A model's setting (`frames_per_second`, say); the first model's when `model` is None,
        and `default` when the model does not say or the product lists no models."""
        if model is None:
            model = next(iter(self._models), None)
        return self._settings.get(model or "", {}).get(name, default)

    def chosen(self, model: str | None) -> tuple[str, str]:
        """The id and name of the model a request runs on (`model`, or the first when it names
        none), for the "made with" record (ADR-0111); empty when the product's own bindings answer
        and no model is named."""
        if model is None:
            first = next(iter(self._models), None)
            if first is None or self._models[first] is not self._bound:
                return "", ""
            model = first
        return model, self._titles.get(model, model)

    async def generate(self, **inputs: Any) -> JobHandle:
        return await self._run("generate", inputs)

    async def edit(self, **inputs: Any) -> JobHandle:
        """Change a picture the user uploaded: pass its storage key as `image_key`."""
        return await self._run("edit", inputs)

    async def reference(self, **inputs: Any) -> JobHandle:
        """Make a new picture from two the user uploaded (`image_key`, `image2_key`), at a size."""
        return await self._run("reference", inputs)

    async def inpaint(self, **inputs: Any) -> JobHandle:
        """Change only a painted area of a picture: `image_key` and `mask_key` (white = change)."""
        return await self._run("inpaint", inputs)

    async def animate(self, **inputs: Any) -> JobHandle:
        """Make a clip from a picture the user uploaded: pass its storage key as `image_key`."""
        return await self._run("animate", inputs)

    async def extend(self, **inputs: Any) -> JobHandle:
        """Carry on a clip: pass its copy in the user's uploads as `video_key`."""
        return await self._run("extend", inputs)

    async def animate_audio(
        self, setting: str = "final", ends: bool = False, **inputs: Any
    ) -> JobHandle:
        """Make a clip from a picture (`image_key`) that moves to a sound (`audio_key`): Music
        Video's scene (ADR-0112). With `ends`, a last picture (`image2_key`) guides its last frame.
        `setting` is draft (quick, half size), final or smooth (twice the frames)."""
        if setting not in ("draft", "final", "smooth"):
            raise ValueError(f"no such setting {setting!r}")
        suffix = "" if setting == "final" else f"_{setting}"
        verb = "animate_audio" + ("_ends" if ends else "") + suffix
        return await self._run(verb, inputs)

    async def _run(self, verb: str, inputs: dict[str, Any]) -> JobHandle:
        name = f"{self._family}.{verb}"
        model = inputs.pop(
            "model", None
        )  # which of the product's models (ADR-0097); None: the first
        bound = self._bound
        if model is not None:
            if model not in self._models:
                raise CapabilityNotConfigured(
                    f"model {model!r} is not offered by product {self._product!r}"
                )
            bound = self._models[model]
        try:
            binding, provider = bound[verb]
        except KeyError:
            what = f"capability {name!r}" + (f" of model {model!r}" if model else "")
            raise CapabilityNotConfigured(
                f"{what} is not configured for product {self._product!r}"
            ) from None
        return await provider.generate(name, binding, inputs)


@dataclass
class Capabilities:
    text: TextCapabilities
    image: MediaCapabilities
    video: MediaCapabilities
    storage: ScopedStorage | None = None
    rag: RagStore | None = None
    config: ProductConfig | None = None  # this product's validated config (uploads, settings)
    db: AsyncEngine | None = None  # the shared database, for product tables and usage queries
    usage: UsageRecorder | None = None
    indexer: Any = None  # CreationIndexer: makes a creation searchable (ADR-0041); None in tests
    extras: dict[str, Any] = field(default_factory=dict)

    async def index_creation(self, kind: str, item_id: str, text: str) -> None:
        """Make a saved creation searchable (ADR-0041): call this when a creation is saved. It never
        fails the run: if the embedder is down the item is picked up by the background indexer."""
        if self.indexer is None or not text.strip():
            return
        try:
            await self.indexer.index(kind, item_id, text)
        except Exception:
            log.warning("could not index %s %s; the background indexer will retry", kind, item_id)

    async def record_usage(self, kind: str, quantity: float, unit: str, **meta: Any) -> None:
        """Write a usage event for the current run (tenant, product, user, run from context)."""
        if self.usage is not None:
            await record_safely(
                self.usage, UsageEvent.for_context(require_context(), kind, quantity, unit, **meta)
            )
