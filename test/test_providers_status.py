"""P2.6 (release N): generic `providers` list coexists with deprecated legacy keys."""
from darkos.control.bil_bridge import BilLogicBridge
from darkos.control.mad_router import MadRouterBridge
from darkos.control.provider_status import provider_entry

_KEYS = {"role", "id", "available", "path"}


def _check(providers: list) -> None:
    assert providers and all(set(p) == _KEYS for p in providers)
    assert all(isinstance(p["available"], bool) and isinstance(p["path"], str) for p in providers)


def test_provider_entry_absent() -> None:
    assert provider_entry("r", None) == {"role": "r", "id": None, "available": False, "path": ""}


def test_mad_status_has_generic_and_legacy_keys() -> None:
    st = MadRouterBridge.get_status()
    _check(st["providers"])
    assert {"mad_checkout_present", "mad_path"} <= set(st)


def test_bil_status_has_generic_and_legacy_keys() -> None:
    st = BilLogicBridge.get_status()
    _check(st["providers"])
    assert {"bil_checkout_present", "bil_path"} <= set(st)
