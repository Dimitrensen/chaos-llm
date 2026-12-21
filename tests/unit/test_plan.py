from chaosllm.injectors.plan import choose, plan_for, seeded
from chaosllm.scenario import Fault


class _Rolls:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0

    def random(self):
        value = self.values[self.calls]
        self.calls += 1
        return value


def _fault(kind, **kwargs):
    body = {"type": kind, "probability": 1}
    body.update(kwargs)
    return Fault.model_validate(body)


def test_probability_one_always_fires_and_zero_never_does():
    always = [_fault("unavailable")]
    never = [_fault("unavailable", probability=0)]
    rng = seeded(1)
    assert all(choose(always, "put", rng) is not None for _ in range(20))
    assert all(choose(never, "put", rng) is None for _ in range(20))


def test_first_matching_fault_wins_and_a_miss_does_not_roll():
    faults = [
        _fault("permission", tool="get"),
        _fault("unavailable", tool="put"),
        _fault("timeout", tool="put", delay_seconds=1),
    ]
    rng = _Rolls([0.0, 0.0])
    chosen = choose(faults, "put", rng)
    assert chosen is not None
    assert chosen.type == "unavailable"
    assert rng.calls == 1


def _names(seed):
    rng = seeded(seed)
    faults = [_fault("unavailable", probability=0.5), _fault("permission", probability=0.5)]
    names = []
    for _ in range(8):
        chosen = choose(faults, "put", rng)
        names.append(None if chosen is None else chosen.type)
    return names


def test_the_same_seed_repeats():
    assert _names(7) == _names(7)


def test_timeout_fits_or_does_not():
    fault = _fault("timeout", delay_seconds=2)
    assert plan_for(fault, 2).action == "wait_then_forward"
    assert plan_for(fault, 1).action == "error"
    assert plan_for(fault, 1).message == "timeout"


def test_plans_name_the_effect():
    assert plan_for(None, 1).action == "forward"
    assert plan_for(_fault("lost_acknowledgement"), 1).action == "forward_then_error"
    assert plan_for(_fault("permission"), 1).message == "permission denied"
    assert plan_for(_fault("unavailable"), 1).action == "error"
    assert plan_for(_fault("malformed", payload="{"), 1).action == "payload"
    assert plan_for(_fault("stale", payload="{}"), 1).payload == "{}"
