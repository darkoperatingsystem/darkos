"""Data models for DarkOS Self-Introspection & Complexity Forecasting."""

import dataclasses
from enum import Enum
from typing import Any, Dict, List, Optional


class EntropyRisk(str, Enum):
    """Complexity creep and architectural entropy risk rating."""

    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IntrospectionGate(str, Enum):
    """Introspection lifecycle gate per Standard 37."""

    PLANNING = "planning"
    ACTION = "action"
    AUDIT = "audit"


@dataclasses.dataclass
class FileComplexity:
    """Metrics and complexity forecast for a single source file."""

    path: str
    name: str
    loc: int
    code_loc: int
    comment_loc: int
    blank_loc: int
    function_count: int
    class_count: int
    import_count: int
    max_indent_depth: int
    complexity_score: float
    entropy_risk: EntropyRisk
    violations: List[str] = dataclasses.field(default_factory=list)
    recommended_refactoring: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["entropy_risk"] = self.entropy_risk.value
        return d


@dataclasses.dataclass
class ComplexityBudget:
    """Thresholds governing when a file or module crosses into behemoth territory."""

    max_file_loc: int = 250
    max_cli_loc: int = 350
    max_model_loc: int = 350
    max_test_loc: int = 400
    max_function_count: int = 15
    max_test_function_count: int = 25
    max_class_count: int = 5
    max_indent_depth: int = 4
    max_import_count: int = 20
    max_complexity_score: float = 50.0

    def get_loc_budget_for_file(self, file_path: Any) -> int:
        """Resolve stratified logical SLOC budget based on file category."""
        path_str = str(file_path).lower().replace("\\", "/")
        name = path_str.split("/")[-1]

        # Proportionally scale if max_file_loc was overridden via CLI (--max-loc)
        if (
            self.max_file_loc != 250
            and self.max_cli_loc == 350
            and self.max_model_loc == 350
            and self.max_test_loc == 400
        ):
            scale = self.max_file_loc / 250.0
            cli_b = max(1, int(self.max_cli_loc * scale))
            model_b = max(1, int(self.max_model_loc * scale))
            test_b = max(1, int(self.max_test_loc * scale))
        else:
            cli_b = self.max_cli_loc
            model_b = self.max_model_loc
            test_b = self.max_test_loc

        if "/test/" in path_str or "/tests/" in path_str or name.startswith("test_") or name.endswith("_test.py"):
            return test_b
        if "/commands/" in path_str or "/cli/" in path_str or name in ("cli.py", "commands.py"):
            return cli_b
        if "/models/" in path_str or "/schemas/" in path_str or name in ("models.py", "schemas.py", "types.py"):
            return model_b
        return self.max_file_loc

    def get_function_budget_for_file(self, file_path: Any) -> int:
        """Resolve function count budget based on file category."""
        path_str = str(file_path).lower().replace("\\", "/")
        name = path_str.split("/")[-1]
        if "/test/" in path_str or "/tests/" in path_str or name.startswith("test_") or name.endswith("_test.py"):
            return self.max_test_function_count
        return self.max_function_count

    def to_dict(self) -> Dict[str, Any]:
        return dataclasses.asdict(self)


@dataclasses.dataclass
class IntrospectionReport:
    """System-wide introspection analysis and refactoring recommendations."""

    root_path: str
    timestamp: str
    total_files: int
    total_loc: int
    total_code_loc: int
    average_file_loc: float
    overall_entropy_score: float
    entropy_risk: EntropyRisk
    budget: ComplexityBudget
    files: List[FileComplexity] = dataclasses.field(default_factory=list)
    violations_count: int = 0
    refactoring_advisories: List[str] = dataclasses.field(default_factory=list)
    gate: IntrospectionGate = IntrospectionGate.AUDIT
    gate_passed: bool = True
    gate_message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = dataclasses.asdict(self)
        d["entropy_risk"] = self.entropy_risk.value
        d["budget"] = self.budget.to_dict()
        d["gate"] = self.gate.value
        d["files"] = [f.to_dict() for f in self.files]
        return d
