"""RogueTrace V1.2: burst-aware beliefs, victim-location evidence, slot moves,
hard disruption limits and a model-mismatch check. See docs/v1.2-model.md."""

from .engine import AdaptiveBelief
from .hypotheses import Dynamics, HypothesisSpace, SpacePrior
from .investigation import MODEL_MISMATCH, AdaptiveConfig, AdaptivePolicy, make_adaptive_belief, run_adaptive
from .likelihood import ObservationModel, WindowSetup, window_setup
from .mismatch import MismatchConfig, MismatchMonitor
from .planner import AdaptivePlanner, AdaptivePlannerConfig, Candidate
from .safety import DiagnosticCost, SafetyLimits

__all__ = [
    "AdaptiveBelief", "Dynamics", "HypothesisSpace", "SpacePrior", "MODEL_MISMATCH", "AdaptiveConfig", "AdaptivePolicy",
    "make_adaptive_belief", "run_adaptive", "ObservationModel", "WindowSetup", "window_setup", "MismatchConfig",
    "MismatchMonitor", "AdaptivePlanner", "AdaptivePlannerConfig", "Candidate", "DiagnosticCost", "SafetyLimits",
]
