"""Ontology translator (`dsfo:OntologyTranslatorRole`) adapter: CLIF to OntoLogic in a child interpreter."""

from pathlib import Path
from typing import Optional, Protocol

from .errors import SubstrateUnavailable
from .invokers import ChildPythonInvoker

_CODE = '''
import tempfile
from pathlib import Path
from clif2ontologic.translate import run_translation

def main(clif_text):
    with tempfile.TemporaryDirectory(prefix="darkos-clif-") as tmp:
        src, out = Path(tmp) / "input.clif", Path(tmp) / "out"
        src.write_text(clif_text, encoding="utf-8")
        res = run_translation(target_path=src, output_dir=out, dry_run=False)
        files = sorted(out.rglob("*.logic")) if out.is_dir() else []
        return files[0].read_text(encoding="utf-8") if res.exit_code == 0 and files else None
'''


class OntologyTranslator(Protocol):
    def translate(self, clif_text: str) -> Optional[str]: ...


class ChildTranslator:
    """Runs ``clif2ontologic.translate.run_translation`` inside ``python -I``; the parent imports nothing foreign."""

    def __init__(self, src_dir: Path) -> None:
        self._src = Path(src_dir)

    def translate(self, clif_text: str) -> Optional[str]:
        res = ChildPythonInvoker(self._src).call_code(_CODE, {"clif_text": clif_text}, "clif2ontologic")
        if res is not None and not isinstance(res, str):
            raise SubstrateUnavailable("clif2ontologic returned a non-text result")
        return res or None
