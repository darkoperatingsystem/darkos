"""Live smoke test for provider=cli: really calls `claude -p` / `agy -p`. Run with -m live."""

import shutil

import pytest

from darkos.control.llm_cli import CliAgentClient

pytestmark = pytest.mark.live


@pytest.mark.parametrize("agent", ["claude", "agy"])
def test_live_cli_returns_json_patch(agent):
    if not shutil.which(agent):
        pytest.skip(f"{agent} not installed")
    resp = CliAgentClient(agent=agent, timeout=120).complete(
        "You output only JSON.",
        'calc.py has `def add(a,b): return a-b`. Reply with JSON {"thought":"..","files":'
        '[{"path":"calc.py","content":"<fixed file>"}]}.',
    )
    assert isinstance(resp.get("files"), list)
