import pytest

from roguetrace.sim import (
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
)
from roguetrace.sim.activity import Continuous


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_generation_is_reproducible(kind):
    assert generate_scenario(kind, 7) == generate_scenario(kind, 7)


@pytest.mark.parametrize("kind", ROGUE_KINDS)
def test_seeds_vary_the_rogue(kind):
    onus = {generate_scenario(kind, s).rogue_onu for s in range(40)}
    assert len(onus) > 8
    assert all(1 <= o <= 16 for o in onus)


@pytest.mark.parametrize("kind", ROGUE_KINDS)
def test_rogue_kinds_have_exactly_one_rogue_and_no_faults(kind):
    sc = generate_scenario(kind, 3)
    assert sc.rogue is not None and sc.faults == ()


@pytest.mark.parametrize("kind", NEGATIVE_KINDS)
def test_negative_kinds_have_no_rogue(kind):
    assert generate_scenario(kind, 3).rogue is None


def test_kind_specific_properties():
    assert generate_scenario("continuous", 0).rogue.mode is EmissionMode.ALWAYS_ON
    assert generate_scenario("non_obedient", 0).rogue.obeys_disable is False
    assert all(generate_scenario(k, s).rogue.obeys_disable for k in ROGUE_KINDS[:-1] for s in range(10))
    assert generate_scenario("no_rogue", 0).faults == ()
    fault_locs = {generate_scenario("fibre_fault", s).faults[0].location for s in range(30)}
    assert fault_locs == {FaultLocation.DROP, FaultLocation.FEEDER}


def test_intermittent_kinds_draw_both_modes_and_mode_override():
    modes = {generate_scenario("random_intermittent", s).rogue.mode for s in range(30)}
    assert modes == {EmissionMode.OUT_OF_SLOT, EmissionMode.GRANT_TIED}
    assert generate_scenario("bursty", 1, mode="grant_tied").rogue.mode is EmissionMode.GRANT_TIED


def test_n_onus_and_params_passed_through():
    sc = generate_scenario("periodic", 5, n_onus=64, eps=0.01, q=0.7, window_s=0.5)
    assert (sc.n_onus, sc.eps, sc.q, sc.window_s) == (64, 0.01, 0.7, 0.5)
    assert sc.rogue_onu < 64


@pytest.mark.parametrize("kind", ALL_KINDS)
def test_json_round_trip(kind):
    sc = generate_scenario(kind, 11)
    assert Scenario.from_json(sc.to_json()) == sc


def test_library_covers_every_kind_and_seed():
    lib = scenario_library(range(5))
    assert len(lib) == 5 * len(ALL_KINDS)
    assert len({s.name for s in lib}) == len(lib)
    assert {s.kind for s in lib} == {k.value for k in ScenarioKind}


def test_validation():
    with pytest.raises(ValueError):
        Scenario("x", "hand", 0, n_onus=4, rogue=RogueSpec(5, Continuous()))
    with pytest.raises(ValueError):
        Scenario("x", "hand", 0, n_onus=4, rogue=RogueSpec(0, Continuous()))
    with pytest.raises(ValueError):
        RogueSpec(1, Continuous(), target_onu=1)
    with pytest.raises(ValueError):
        FibreFault(FaultLocation.DROP, 0.5)
    with pytest.raises(ValueError):
        FibreFault(FaultLocation.FEEDER, 0.5, onu=2)
    with pytest.raises(ValueError):
        Scenario("x", "hand", 0, n_onus=4, eps=1.0)
