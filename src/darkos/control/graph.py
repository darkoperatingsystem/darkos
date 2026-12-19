"""
DarkOS Control Layer: Lightweight Graph State Machine
Provides pure-Python StateGraph, END, and MemorySaver implementations compatible with LangGraph.
"""

import asyncio
import inspect
from typing import Any, AsyncIterator, Callable, Dict, List, Optional, Tuple, Union

END = "__end__"


class MemorySaver:
    """In-memory checkpoint saver fallback for thread state persistence."""

    def __init__(self):
        self.storage: Dict[str, List[Dict[str, Any]]] = {}

    def put(self, config: Optional[Dict[str, Any]], checkpoint: Dict[str, Any]) -> None:
        thread_id = (config or {}).get("configurable", {}).get("thread_id", "default")
        self.storage.setdefault(thread_id, []).append(dict(checkpoint))

    async def aput(self, config: Optional[Dict[str, Any]], checkpoint: Dict[str, Any]) -> None:
        self.put(config, checkpoint)

    def get(self, config: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        thread_id = (config or {}).get("configurable", {}).get("thread_id", "default")
        records = self.storage.get(thread_id, [])
        return records[-1] if records else None

    async def aget(self, config: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return self.get(config)


class CompiledGraph:
    """Compiled state graph supporting async streaming and invocation."""

    def __init__(
        self,
        nodes: Dict[str, Callable],
        edges: Dict[str, str],
        conditional_edges: Dict[str, Tuple[Callable, Dict[str, str]]],
        entry_point: str,
        checkpointer: Optional[Any] = None,
        state_schema: Optional[Any] = None,
    ):
        self.nodes = nodes
        self.edges = edges
        self.conditional_edges = conditional_edges
        self.entry_point = entry_point
        self.checkpointer = checkpointer
        self.state_schema = state_schema

    async def astream(
        self,
        input_state: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[Dict[str, Dict[str, Any]]]:
        current_state = dict(input_state)
        current_node = self.entry_point
        max_steps = 100
        step = 0

        while current_node != END and step < max_steps:
            step += 1
            if current_node not in self.nodes:
                raise RuntimeError(f"Unknown node in state graph: {current_node}")

            node_fn = self.nodes[current_node]
            if inspect.iscoroutinefunction(node_fn):
                update = await node_fn(current_state)
            else:
                update = node_fn(current_state)

            if not isinstance(update, dict):
                update = {}

            # Update state with reducers
            for k, v in update.items():
                if k in ("errors", "history", "security_violations") and isinstance(v, list):
                    current_state.setdefault(k, [])
                    current_state[k].extend(v)
                else:
                    current_state[k] = v

            # Persist checkpoint if checkpointer present
            if self.checkpointer:
                if hasattr(self.checkpointer, "aput"):
                    await self.checkpointer.aput(config, current_state)
                elif hasattr(self.checkpointer, "put"):
                    self.checkpointer.put(config, current_state)

            yield {current_node: update}

            # Determine next node via edges or conditional gates
            if current_node in self.conditional_edges:
                cond_fn, path_map = self.conditional_edges[current_node]
                res = cond_fn(current_state)
                if inspect.iscoroutine(res):
                    res = await res
                if path_map and res in path_map:
                    next_node = path_map[res]
                else:
                    next_node = res
            elif current_node in self.edges:
                next_node = self.edges[current_node]
            else:
                next_node = END

            current_node = next_node

    async def ainvoke(
        self,
        input_state: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        final_state = dict(input_state)
        async for event in self.astream(input_state, config=config):
            for _, update in event.items():
                for k, v in update.items():
                    if k in ("errors", "history", "security_violations") and isinstance(v, list):
                        final_state.setdefault(k, [])
                        final_state[k].extend(v)
                    else:
                        final_state[k] = v
        return final_state

    def invoke(
        self,
        input_state: Dict[str, Any],
        config: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        return asyncio.run(self.ainvoke(input_state, config=config))


class StateGraph:
    """Constructs a state machine graph for multi-agent workflows."""

    def __init__(self, state_schema: Any):
        self.state_schema = state_schema
        self.nodes: Dict[str, Callable] = {}
        self.edges: Dict[str, str] = {}
        self.conditional_edges: Dict[str, Tuple[Callable, Dict[str, str]]] = {}
        self.entry_point: Optional[str] = None

    def add_node(self, name: str, action: Callable) -> None:
        self.nodes[name] = action

    def set_entry_point(self, name: str) -> None:
        self.entry_point = name

    def add_edge(self, start_node: str, end_node: str) -> None:
        self.edges[start_node] = end_node

    def add_conditional_edges(
        self,
        source: str,
        path: Callable,
        path_map: Optional[Dict[str, str]] = None,
    ) -> None:
        self.conditional_edges[source] = (path, path_map or {})

    def compile(self, checkpointer: Optional[Any] = None) -> CompiledGraph:
        if not self.entry_point:
            raise ValueError("Entry point must be set before compiling StateGraph")
        return CompiledGraph(
            nodes=self.nodes,
            edges=self.edges,
            conditional_edges=self.conditional_edges,
            entry_point=self.entry_point,
            checkpointer=checkpointer,
            state_schema=self.state_schema,
        )
