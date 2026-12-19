"""Pure helpers for the `darkos image` command: action resolution and JSON payloads."""

from typing import Any, Dict


def resolve_action(action: Any, invoked_cmd: str) -> str:
    """Map alias invocations (iso/birth/update) to an image action; default is build."""
    if action:
        return action
    return invoked_cmd if invoked_cmd in ("iso", "birth", "update") else "build"


def build_payload(res: Any) -> Dict[str, Any]:
    return {
        "tag": res.tag,
        "dockerfile": str(res.dockerfile),
        "success": res.success,
        "command": res.command,
        "output": res.output,
        "error": res.error,
    }


def iso_payload(res: Any) -> Dict[str, Any]:
    return {
        "output_path": str(res.output_path),
        "success": res.success,
        "command": res.command,
        "output": res.output,
        "error": res.error,
    }


def birth_payload(res: Any) -> Dict[str, Any]:
    return {
        "workspace": str(res.workspace),
        "initialized": res.initialized,
        "compliance_passed": res.compliance_passed,
        "updated": res.updated,
        "trace_path": str(res.trace_path) if res.trace_path else None,
        "errors": res.errors,
    }


def sync_payload(res: Any) -> Dict[str, Any]:
    return {
        "upstream_url": res.upstream_url,
        "updated_standards": res.updated_standards,
        "updated_templates": res.updated_templates,
        "drift_detected": res.drift_detected,
        "success": res.success,
        "message": res.message,
    }
