"""Generic, role-agnostic provider entries for status payloads (P2.6)."""
from typing import Any, Dict, List, Optional


def provider_entry(role: str, provider: Optional[Any]) -> Dict[str, Any]:
    """Returns `{role, id, available, path}` for a provider (or an absent one)."""
    if provider is None:
        return {"role": str(role), "id": None, "available": False, "path": ""}
    return {
        "role": str(role),
        "id": provider.provider_id,
        "available": bool(provider.is_available),
        "path": str(provider.root_path) if provider.root_path else "",
    }


def provider_list(pairs: List[tuple]) -> List[Dict[str, Any]]:
    """Builds the `providers` list from `(role, provider)` pairs."""
    return [provider_entry(role, prov) for role, prov in pairs]
