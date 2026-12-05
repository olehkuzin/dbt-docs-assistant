"""Pure evidence formatting and greedy packing for retrieval candidates."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from app.models import ScoredChunk

RenderedPrompt = tuple[str, str, dict[str, ScoredChunk]]


class ContextError(ValueError):
    """The configured budget or a supplied evidence item is invalid."""


@dataclass(slots=True)
class PackedContext:
    chunks: list[ScoredChunk] = field(default_factory=list)
    system: str = ""
    user: str = ""
    lookup: dict[str, ScoredChunk] = field(default_factory=dict)
    input_bytes: int = 0
    omissions: list[tuple[str, str]] = field(default_factory=list)

    @property
    def packed_ids(self) -> tuple[str, ...]:
        return tuple(item.chunk_id for item in self.chunks)


def build_context(chunks: list[ScoredChunk]) -> tuple[str, dict[str, ScoredChunk]]:
    """Number chunks c1..cN and return the context block plus id lookup."""
    lines: list[str] = []
    lookup: dict[str, ScoredChunk] = {}
    for i, scored in enumerate(chunks, start=1):
        key = f"c{i}"
        lookup[key] = scored
        lines.append(
            f"[{key}] doc: {scored.chunk.title} | section: "
            f"{' > '.join(scored.chunk.heading_path) or scored.chunk.section}\n"
            f"{scored.chunk.text}"
        )
    return "\n\n".join(lines), lookup


def pack_context(
    candidates: Sequence[ScoredChunk],
    byte_budget: int,
    render: Callable[[list[ScoredChunk]], RenderedPrompt],
) -> PackedContext:
    """Preserve retrieval order and test the full prompt before admitting each chunk."""
    if byte_budget < 1:
        raise ContextError("context byte budget must be positive")
    pack = PackedContext()
    for item in candidates:
        if not item.chunk_id or not item.chunk.text.strip():
            raise ContextError("invalid context evidence")
        trial = [*pack.chunks, item]
        system, user, lookup = render(trial)
        size = len((system + user).encode("utf-8"))
        if size <= byte_budget:
            pack.chunks = trial
            pack.system, pack.user, pack.lookup, pack.input_bytes = system, user, lookup, size
        else:
            pack.omissions.append((item.chunk_id, "byte_budget"))
    return pack
