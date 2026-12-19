"""DarkOS Control Layer: substrate role IRIs and provider dataclass (split from substrate_registry)."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Optional


class SubstrateRole:
    """Normative Tier 3 DSF-O Ontological Role IRIs (subclasses of dsfo:SubstrateRole / bfo:0000023)."""

    CONSTITUTIONAL_KERNEL = "dsfo:ConstitutionalKernelRole"
    FORMAL_LOGIC_VERIFIER = "dsfo:FormalLogicVerifierRole"
    ONTOLOGY_TRANSLATOR = "dsfo:OntologyTranslatorRole"
    SEMANTIC_CONTEXT_PROVIDER = "dsfo:SemanticContextProviderRole"
    CRYPTOGRAPHIC_PKI_PROVIDER = "dsfo:CryptographicPKIProviderRole"
    SECURITY_VERIFIER = "dsfo:SecurityVerifierRole"
    COGNITIVE_ROUTER = "dsfo:CognitiveRouterRole"
    DISTRIBUTED_MESH_BUS = "dsfo:DistributedMeshBusRole"
    EXECUTION_SANDBOX_PROVIDER = "dsfo:ExecutionSandboxProviderRole"

    ROLE_TO_STRATUM: Dict[str, int] = {
        CONSTITUTIONAL_KERNEL: 10,
        FORMAL_LOGIC_VERIFIER: 20,
        ONTOLOGY_TRANSLATOR: 20,
        SEMANTIC_CONTEXT_PROVIDER: 30,
        CRYPTOGRAPHIC_PKI_PROVIDER: 40,
        SECURITY_VERIFIER: 40,
        COGNITIVE_ROUTER: 50,
        DISTRIBUTED_MESH_BUS: 50,
        EXECUTION_SANDBOX_PROVIDER: 60,
    }


@dataclass
class SubstrateProvider:
    """Represents a pluggable, removable provider bound to a `dsfo:SubstrateRole` construct."""

    provider_id: str
    role_iri: str
    root_path: Path
    stratum_tier: int = 80
    priority: int = 50
    entrypoint_bin: Optional[Path] = None
    python_src_dir: Optional[Path] = None
    adapter: Optional[Callable[..., Any]] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_available(self) -> bool:
        return self.root_path.is_dir() or self.adapter is not None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "role_iri": self.role_iri,
            "root_path": str(self.root_path),
            "stratum_tier": self.stratum_tier,
            "priority": self.priority,
            "available": self.is_available,
            "entrypoint_bin": str(self.entrypoint_bin) if self.entrypoint_bin else None,
            "python_src_dir": str(self.python_src_dir) if self.python_src_dir else None,
        }
