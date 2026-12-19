"""
DarkOS Control Layer: Multi-Agent Automation Machinery & Roles

Public names are resolved lazily on first access (PEP 562), so importing one
submodule (e.g. ``darkos.control.paths``) does not load the whole package.
Add new public names to ``_EXPORTS`` as ``"Name": ".module"``.
"""

from importlib import import_module
from importlib.util import find_spec
from typing import Any, Dict, List

_EXPORTS: Dict[str, str] = {
    "FactoryState": ".roles",
    "factory_manager_node": ".roles",
    "supervisor_node": ".roles",
    "line_lead_node": ".roles",
    "safety_officer_node": ".roles",
    "build_factory_machinery": ".machinery",
    "CheckpointerFactory": ".checkpointer",
    "FactoryRuntime": ".runtime",
    "GenericLLMClient": ".llm",
    "CircuitBreaker": ".llm",
    "CircuitBreakerOpenError": ".llm",
    "extract_balanced_json": ".llm",
    "strip_secrets": ".llm",
    "BaseExecutor": ".executor",
    "SubprocessExecutor": ".executor",
    "ExecutorFactory": ".executor",
    "CVMExecutor": ".cvm",
    "IsolationBoundaryError": ".cvm",
    "UpstreamPoisoningProtectionError": ".cvm",
    "SafetyOfficer": ".safety",
    "PosetStratum": ".fleet",
    "AnchorIntegrityError": ".fleet",
    "AnchorBlock": ".fleet",
    "AnchorVerificationResult": ".fleet",
    "FleetNode": ".fleet",
    "FleetTopology": ".fleet",
    "FleetSynchronizer": ".fleet",
    "FleetLockError": ".fleet",
    "FleetLock": ".fleet",
    "FleetTransaction": ".fleet",
    "ReplicationConfig": ".replicator",
    "ReplicationResult": ".replicator",
    "FleetReplicator": ".replicator",
    "DomainMapping": ".workspace",
    "RepoNodeCoordinate": ".workspace",
    "WorkspaceTopologyMapper": ".workspace",
    "ProvisioningConfig": ".provisioner",
    "ProvisioningReport": ".provisioner",
    "PristineWorkspaceProvisioner": ".provisioner",
    "RepoDriftRecord": ".drift",
    "WorkspaceDriftSummary": ".drift",
    "WorkspaceDriftDetector": ".drift",
    "PosetCycleError": ".scheduler",
    "PosetWave": ".scheduler",
    "WaveSchedulePlan": ".scheduler",
    "PosetWaveScheduler": ".scheduler",
    "TaskDefinition": ".dispatcher",
    "RepoTaskResult": ".dispatcher",
    "WaveExecutionReport": ".dispatcher",
    "WaveTaskExecutor": ".dispatcher",
    "RepositoryScaffolder": ".init",
    "ScaffoldingResult": ".init",
    "IntentContext": ".intent",
    "IntentIngestor": ".intent",
    "CommitResult": ".git",
    "GitCommitter": ".git",
    "FilePatch": ".synthesizer",
    "SnapshotEntry": ".synthesizer",
    "SynthesisResult": ".synthesizer",
    "SynthesisTransaction": ".synthesizer",
    "CodeSynthesizer": ".synthesizer",
    "ImageBuildResult": ".image",
    "ISOBuildResult": ".image",
    "BirthResult": ".image",
    "UpdateResult": ".image",
    "ToolchainMissingError": ".image",
    "CVMImageBuilder": ".image",
    "CVMISOBuilder": ".image",
    "BirthLifecycle": ".image",
    "UpdateClient": ".image",
    "DiskBuildResult": ".kvm",
    "CloudInitConfig": ".kvm",
    "CloudInitGenerator": ".kvm",
    "CVMDiskImageBuilder": ".kvm",
    "KVMExecutor": ".kvm",
    "ChangelogManager": ".changelog",
    "ChangelogStatus": ".changelog",
    "CapabilityRecord": ".capabilities",
    "CapabilityRegistry": ".capabilities",
    "CapabilityRecordV2": ".manifest_v2",
    "CapabilityManifestV2": ".manifest_v2",
    "ReconciliationReport": ".manifest_v2",
    "generate_capabilities_markdown": ".manifest_v2",
    "ASTCapabilityInspector": ".reconcile",
    "RecursiveCapabilityReconciler": ".reconcile",
    "ToolchainResolution": ".toolchain",
    "PythonToolchain": ".toolchain",
    "SpiderResult": ".ontology",
    "OntologySpider": ".ontology",
    "find_factory_root": ".paths",
    "HarvestedSkill": ".harvest",
    "SkillHarvester": ".harvest",
    "EventEnvelope": ".events",
    "EventBus": ".events",
    "AsyncIOEventBus": ".events",
    "SQLiteWALEventBus": ".events",
    "CancellationToken": ".events",
    "LatencyStats": ".benchmark",
    "BenchmarkResult": ".benchmark",
    "MessageBrokerBenchmarkHarness": ".benchmark",
    "CandidatePatch": ".swarm",
    "SwarmWorker": ".swarm",
    "SwarmResult": ".swarm",
    "SpeculativeSwarmCoordinator": ".swarm",
    "BaseSwarmWorker": ".swarm_workers",
    "InProcessWorker": ".swarm_workers",
    "SubprocessWorker": ".swarm_workers",
    "ContainerWorker": ".swarm_workers",
    "DecoupledFactoryRuntime": ".decoupled",
    "DAWPFrame": ".mesh_frame",
    "WireProtocolError": ".mesh_frame",
    "BaseTransport": ".mesh",
    "SharedMemoryTransport": ".mesh",
    "UDSTransport": ".mesh",
    "TCPTransport": ".mesh",
    "FileMailboxTransport": ".mesh",
    "CausalityTokenTracker": ".mesh",
    "DarkMeshRouter": ".mesh",
    "MgTLSConfig": ".mesh_postoffice",
    "PostOfficeTransport": ".mesh_postoffice",
    "MadRouteDecision": ".mad_router",
    "MadRouterBridge": ".mad_router",
    "BilLogicBridge": ".bil_bridge",
    "PlaneReport": ".inventory",
    "InventoryReport": ".inventory",
    "InventoryScanner": ".inventory",
    "RefreshReport": ".refresh",
    "EcosystemRefresher": ".refresh",
}

__all__: List[str] = list(_EXPORTS)


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is not None:
        value = getattr(import_module(module_name, __name__), name)
    elif not name.startswith("_") and find_spec(f"{__name__}.{name}") is not None:
        value = import_module(f".{name}", __name__)
    else:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    globals()[name] = value
    return value


def __dir__() -> List[str]:
    return sorted(set(globals()) | set(__all__))
