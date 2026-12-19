"""Kubernetes Custom Resource models and validation schemas for DarkOS.

Standard 01 / Standard 05 / Standard 31 / Standard 49 compliance: Pure Python,
zero external dependencies, strict dataclass schema validation.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

VALID_DOMAINS = {
    "data-science",
    "cybersecurity",
    "autonomous-ai",
    "software-engineering",
    "infrastructure-devops",
    "hardware-iot",
    "ontologies-semantics",
    "systems-programming",
    "media-rendering",
}

VALID_ISOLATIONS = {"cvm", "kvm", "host"}


class ResourcePhase(str, Enum):
    """Lifecycle phase state of Kubernetes DarkOS custom resource."""

    PENDING = "Pending"
    PROVISIONING = "Provisioning"
    RUNNING = "Running"
    READY = "Ready"
    SUCCEEDED = "Succeeded"
    FAILED = "Failed"


@dataclass
class ObjectMeta:
    """Kubernetes ObjectMeta dataclass."""

    name: str
    namespace: str = "default"
    generation: int = 1
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)


@dataclass
class WorkspaceSpec:
    """Specification for DarkOSWorkspace custom resource."""

    domain: str
    repository_uri: str
    topology_tier: int = 30
    branch: str = "main"
    sandbox_isolation: str = "cvm"

    def __post_init__(self) -> None:
        if self.domain not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain '{self.domain}'. Must be one of {sorted(VALID_DOMAINS)}")
        if self.sandbox_isolation not in VALID_ISOLATIONS:
            raise ValueError(f"Invalid isolation '{self.sandbox_isolation}'. Must be one of {sorted(VALID_ISOLATIONS)}")
        if not (10 <= self.topology_tier <= 70):
            raise ValueError(f"topology_tier {self.topology_tier} must be between 10 and 70")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "repositoryUri": self.repository_uri,
            "topologyTier": self.topology_tier,
            "branch": self.branch,
            "sandboxIsolation": self.sandbox_isolation,
        }


@dataclass
class WorkspaceStatus:
    """Status subresource for DarkOSWorkspace."""

    phase: ResourcePhase = ResourcePhase.PENDING
    observed_generation: int = 0
    last_sync_time: Optional[str] = None
    message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.value,
            "observedGeneration": self.observed_generation,
            "lastSyncTime": self.last_sync_time,
            "message": self.message,
        }


@dataclass
class DarkOSWorkspace:
    """Top-level DarkOSWorkspace Custom Resource."""

    metadata: ObjectMeta
    spec: WorkspaceSpec
    status: WorkspaceStatus = field(default_factory=WorkspaceStatus)
    api_version: str = "darkos.io/v1alpha1"
    kind: str = "DarkOSWorkspace"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "apiVersion": self.api_version,
            "kind": self.kind,
            "metadata": asdict(self.metadata),
            "spec": self.spec.to_dict(),
            "status": self.status.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DarkOSWorkspace:
        meta_d = data.get("metadata", {})
        meta = ObjectMeta(
            name=meta_d["name"],
            namespace=meta_d.get("namespace", "default"),
            generation=meta_d.get("generation", 1),
            labels=meta_d.get("labels", {}),
            annotations=meta_d.get("annotations", {}),
        )
        spec_d = data.get("spec", {})
        spec = WorkspaceSpec(
            domain=spec_d["domain"],
            repository_uri=spec_d.get("repositoryUri") or spec_d.get("repository_uri", ""),
            topology_tier=spec_d.get("topologyTier", spec_d.get("topology_tier", 30)),
            branch=spec_d.get("branch", "main"),
            sandbox_isolation=spec_d.get("sandboxIsolation", spec_d.get("sandbox_isolation", "cvm")),
        )
        status_d = data.get("status", {})
        status = WorkspaceStatus(
            phase=ResourcePhase(status_d.get("phase", ResourcePhase.PENDING.value)),
            observed_generation=status_d.get("observedGeneration", 0),
            last_sync_time=status_d.get("lastSyncTime"),
            message=status_d.get("message"),
        )
        return cls(metadata=meta, spec=spec, status=status)


@dataclass
class WaveTaskSpec:
    """Specification for DarkOSWaveTask custom resource."""

    task_name: str
    wave_number: int
    command: str
    target_repository: Optional[str] = None
    timeout_seconds: int = 300

    def __post_init__(self) -> None:
        if self.wave_number < 1:
            raise ValueError("wave_number must be >= 1")
        if self.timeout_seconds < 1:
            raise ValueError("timeout_seconds must be >= 1")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "taskName": self.task_name,
            "waveNumber": self.wave_number,
            "command": self.command,
            "targetRepository": self.target_repository,
            "timeoutSeconds": self.timeout_seconds,
        }


@dataclass
class WaveTaskStatus:
    """Status subresource for DarkOSWaveTask."""

    phase: ResourcePhase = ResourcePhase.PENDING
    observed_generation: int = 0
    exit_code: Optional[int] = None
    start_time: Optional[str] = None
    completion_time: Optional[str] = None
    duration_seconds: Optional[float] = None
    message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "phase": self.phase.value,
            "observedGeneration": self.observed_generation,
            "exitCode": self.exit_code,
            "startTime": self.start_time,
            "completionTime": self.completion_time,
            "durationSeconds": self.duration_seconds,
            "message": self.message,
        }


@dataclass
class DarkOSWaveTask:
    """Top-level DarkOSWaveTask Custom Resource."""

    metadata: ObjectMeta
    spec: WaveTaskSpec
    status: WaveTaskStatus = field(default_factory=WaveTaskStatus)
    api_version: str = "darkos.io/v1alpha1"
    kind: str = "DarkOSWaveTask"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "apiVersion": self.api_version,
            "kind": self.kind,
            "metadata": asdict(self.metadata),
            "spec": self.spec.to_dict(),
            "status": self.status.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DarkOSWaveTask:
        meta_d = data.get("metadata", {})
        meta = ObjectMeta(
            name=meta_d["name"],
            namespace=meta_d.get("namespace", "default"),
            generation=meta_d.get("generation", 1),
            labels=meta_d.get("labels", {}),
            annotations=meta_d.get("annotations", {}),
        )
        spec_d = data.get("spec", {})
        spec = WaveTaskSpec(
            task_name=spec_d.get("taskName") or spec_d.get("task_name", ""),
            wave_number=spec_d.get("waveNumber", spec_d.get("wave_number", 1)),
            command=spec_d["command"],
            target_repository=spec_d.get("targetRepository") or spec_d.get("target_repository"),
            timeout_seconds=spec_d.get("timeoutSeconds", spec_d.get("timeout_seconds", 300)),
        )
        status_d = data.get("status", {})
        status = WaveTaskStatus(
            phase=ResourcePhase(status_d.get("phase", ResourcePhase.PENDING.value)),
            observed_generation=status_d.get("observedGeneration", 0),
            exit_code=status_d.get("exitCode"),
            start_time=status_d.get("startTime"),
            completion_time=status_d.get("completionTime"),
            duration_seconds=status_d.get("durationSeconds"),
            message=status_d.get("message"),
        )
        return cls(metadata=meta, spec=spec, status=status)
