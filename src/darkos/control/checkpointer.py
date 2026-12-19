"""
DarkOS Control Layer: Checkpointer Persistence Factory
Instantiates persistent checkpointers with graceful fallback hierarchy.
"""

import os
from pathlib import Path
import sys
from typing import Any, Optional

try:
    from langgraph.checkpoint.memory import MemorySaver
except ImportError:
    from .graph import MemorySaver


async def _setup_saver(saver: Any) -> Any:
    """Invokes async setup hook on saver if supported."""
    if hasattr(saver, "setup"):
        await saver.setup()
    return saver


class CheckpointerFactory:
    """Instantiates persistent checkpointers with graceful fallback hierarchy."""

    @staticmethod
    async def create(db_url: Optional[str] = None) -> Any:
        url = db_url or os.getenv("DARKOS_DB_URI") or os.getenv("POSTGRES_URL")
        if url and url.startswith(("postgres://", "postgresql://")):
            try:
                from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

                saver = AsyncPostgresSaver.from_conn_string(url)
                return await _setup_saver(saver)
            except Exception as e:
                print(f"⚠️ [Runtime] PostgreSQL checkpointer unavailable ({e}), falling back.", file=sys.stderr)

        sqlite_path = os.getenv("DARKOS_SQLITE_PATH")
        if sqlite_path:
            try:
                from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

                saver = AsyncSqliteSaver.from_conn_string(sqlite_path)
                return await _setup_saver(saver)
            except Exception as e:
                print(f"⚠️ [Runtime] SQLite checkpointer unavailable ({e}), falling back to MemorySaver.", file=sys.stderr)

        return MemorySaver()
