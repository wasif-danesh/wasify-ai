# ruff: noqa: E501  (prose and test data are easier to read on one line)
"""wasifyai-musicvideo: a song and a timeline of scenes, each scene made from its own slice of the song (ADR-0112)."""

from wasifyai_platform_sdk import GraphRegistry


def build_none(caps, checkpointer):  # type: ignore[no-untyped-def]
    """The product has no conversation of its own: a graph that ends at once, so that the product is
    served (actions and routes check that) and a stray run finishes instead of failing."""
    from langgraph.graph import END, START, StateGraph
    from typing_extensions import TypedDict

    class State(TypedDict, total=False):
        status: str

    graph = StateGraph(State)
    graph.add_node("finish", lambda state: {"status": "done"})
    graph.add_edge(START, "finish")
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=checkpointer)


def register(registry: GraphRegistry) -> None:
    from wasifyai_musicvideo.actions import actions, library_kinds
    from wasifyai_musicvideo.index import musicvideo_index_source
    from wasifyai_musicvideo.routes import build_routes

    registry.register("wasifyai-musicvideo", build_none)
    registry.add_routes("wasifyai-musicvideo", build_routes)
    registry.add_actions("wasifyai-musicvideo", actions)  # what agents may ask (ADR-0068)
    registry.add_library_kinds("wasifyai-musicvideo", library_kinds)
    registry.add_index_source("wasifyai-musicvideo", musicvideo_index_source)  # searchable
