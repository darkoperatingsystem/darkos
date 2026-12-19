"""Cognitive router (`dsfo:CognitiveRouterRole`) and semantic-context (`dsfo:SemanticContextProviderRole`) adapters."""

from pathlib import Path
from typing import Any, Dict, List, Protocol, Tuple

from .errors import SubstrateUnavailable
from .invokers import ChildPythonInvoker, ProcessInvoker

_CHUNK_CODE = '''
from reading_list.chunker import split_sections

def main(text, max_words):
    return [list(s) for s in split_sections(text, max_words_per_chunk=max_words)]
'''


class CognitiveRouter(Protocol):
    def route(self, task: str) -> Dict[str, Any]: ...


class NativeRouter:
    """Runs ``<bin> route <task>`` (read-only) through a pinned, trusted binary."""

    def __init__(self, binary: Path, timeout: float = 5.0) -> None:
        self._invoker = ProcessInvoker(binary, timeout)

    def route(self, task: str) -> Dict[str, Any]:
        res = self._invoker.run_json(["route", task])
        if not isinstance(res, dict):
            raise SubstrateUnavailable("router returned a non-object route")
        return res


class SemanticChunker(Protocol):
    def split(self, text: str) -> List[Tuple[str, str]]: ...


class ChildChunker:
    """Semantic markdown chunking via ``reading_list.chunker`` in a child ``python -I``."""

    def __init__(self, src_dir: Path, max_words: int = 80) -> None:
        self._src, self._max = Path(src_dir), max_words

    def split(self, text: str) -> List[Tuple[str, str]]:
        res = ChildPythonInvoker(self._src).call_code(_CHUNK_CODE, {"text": text, "max_words": self._max}, "reading_list.chunker")
        if not isinstance(res, list):
            raise SubstrateUnavailable("chunker returned a non-list result")
        return [(str(a), str(b)) for a, b in res]
