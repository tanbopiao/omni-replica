"""OmniReplica 包入口。"""
from .radar import TechRadar, TechSignal, score_signal
from .spec import ReplicaSpec, build_spec
from .forge import ReplicaForge
from .ledger import ReplicaLedger
from .daemon import OmniDaemon
from .orchestrator import OmniOrchestrator

__version__ = "1.0.0"
ANCHOR = "Ω₀⊂⊙∞⊂Ω"
DID = "DID-BR-000002"

__all__ = [
    "TechRadar", "TechSignal", "score_signal",
    "ReplicaSpec", "build_spec",
    "ReplicaForge", "ReplicaLedger", "OmniDaemon", "OmniOrchestrator",
    "ANCHOR", "DID", "__version__",
]
