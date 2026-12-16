import pytest

from roguetrace.sim import EmissionMode, RandomIntermittent, RogueSpec, Scenario


@pytest.fixture
def make_scenario():
    """Build a hand-written scenario with sensible defaults."""

    def _make(rogue=None, faults=(), n_onus=4, eps=0.05, q=0.9, seed=0, name="hand"):
        return Scenario(name=name, kind="hand", seed=seed, n_onus=n_onus, rogue=rogue, faults=tuple(faults), eps=eps, q=q)

    return _make


def rogue(onu=1, d=1.0, mode=EmissionMode.OUT_OF_SLOT, **kw):
    return RogueSpec(onu=onu, activity=RandomIntermittent(d), mode=mode, **kw)
