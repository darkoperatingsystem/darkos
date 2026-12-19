"""DarkOS Cognitive Code Repair Subsystem (Standard 50 / Standard 31)."""

from .diagnostics import ASTDeficitDiagnoser
from .engine import CognitiveRepairEngine
from .llm import LLMDriver, MockRepairDriver, OllamaDriver, extract_code_block
from .models import (
    DeficitType,
    RepairDeficit,
    RepairExecutionRecord,
    RepairExecutionSummary,
    RepairPlan,
    RepairPromptPayload,
)
from .pipeline import (
    FleetRepairPipeline,
    RepairSweepRecord,
    RepairSweepSummary,
)
from .prompt import RepairPromptSynthesizer
from .sandbox import COWSandbox
from .verifier import RepairVerifier
from .verifier_models import GateResult, GateStatus, VerificationGateReport

__all__ = [
    "ASTDeficitDiagnoser",
    "CognitiveRepairEngine",
    "RepairPromptSynthesizer",
    "COWSandbox",
    "RepairVerifier",
    "GateStatus",
    "GateResult",
    "VerificationGateReport",
    "FleetRepairPipeline",
    "RepairSweepRecord",
    "RepairSweepSummary",
    "LLMDriver",
    "OllamaDriver",
    "MockRepairDriver",
    "extract_code_block",
    "DeficitType",
    "RepairDeficit",
    "RepairPromptPayload",
    "RepairPlan",
    "RepairExecutionRecord",
    "RepairExecutionSummary",
]

