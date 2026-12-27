"""Window-level PON simulator with rogue ONU behaviours and test actions."""

from .actions import Action, DisableGroup, PassiveObserve, PauseGrants, SilentWindow, SlotReassignment
from .activity import (
    ActivityProcess,
    ActivitySpec,
    Bursty,
    Continuous,
    HeavyTailBursty,
    Periodic,
    RandomIntermittent,
    activity_from_dict,
    register_activity,
)
from .control import ControlState, WindowContext, control_state
from .scenario import (
    ALL_KINDS,
    NEGATIVE_KINDS,
    ROGUE_KINDS,
    EmissionMode,
    FaultLocation,
    FibreFault,
    RogueSpec,
    Scenario,
    ScenarioKind,
    generate_scenario,
    scenario_library,
    with_params,
)
from .simulator import ActionResult, PonSimulator, TruthRecord, WindowObservation

__all__ = [
    "Action", "DisableGroup", "PassiveObserve", "PauseGrants", "SilentWindow", "SlotReassignment",
    "ActivityProcess", "ActivitySpec", "Bursty", "Continuous", "HeavyTailBursty", "Periodic", "RandomIntermittent",
    "activity_from_dict", "register_activity",
    "ControlState", "WindowContext", "control_state",
    "ALL_KINDS", "NEGATIVE_KINDS", "ROGUE_KINDS", "EmissionMode", "FaultLocation", "FibreFault",
    "RogueSpec", "Scenario", "ScenarioKind", "generate_scenario", "scenario_library", "with_params",
    "ActionResult", "PonSimulator", "TruthRecord", "WindowObservation",
]
