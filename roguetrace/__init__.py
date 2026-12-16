"""RogueTrace: find a rogue ONU on a PON with Bayesian adaptive testing.

Packages and modules (V1):
- ``roguetrace.beliefs``       Module 1, Bayesian belief engine
- ``roguetrace.sim``           Modules 2 and 3, scenario generator and window-level PON simulator
- ``roguetrace.detection``     alarm stage (threshold rule, not ML)
- ``roguetrace.environment``   safety filter and budgets shared by every method
- ``roguetrace.baselines``     Module 4, sequential isolation, group testing, timeslot correlation
- ``roguetrace.planner``, ``roguetrace.stopping``, ``roguetrace.investigation``  Module 5
- ``roguetrace.evaluation``, ``roguetrace.experiments``  reproducible evaluation
- ``roguetrace.dashboard``     Module 6, Streamlit dashboard
- ``roguetrace.models``        named model versions (v1, v1.1)
- ``roguetrace.calibration``   calibration metrics and simulation-based calibration (V1.1 Stage 2)
"""

__version__ = "1.1.0.dev2"  # V1.1 Stage 2 checkpoint; v1.0.0 is the frozen V1
