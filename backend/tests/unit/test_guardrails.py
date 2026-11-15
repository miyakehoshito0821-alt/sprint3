"""上限の見張り（03-agent.md GR-06〜GR-10、R-08-8）。TC-132。"""

import pytest

from app.agent.guardrails import RunLimits, limit_reached, refine_allowed

LIMITS = RunLimits()


def reached(**over: float) -> str | None:
    return limit_reached(
        limits=LIMITS,
        tool_calls=int(over.get("tool_calls", 0)),
        tokens=int(over.get("tokens", 0)),
        elapsed_seconds=over.get("elapsed_seconds", 0.0),
        cost_usd=over.get("cost_usd", 0.0),
    )


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        ({"tool_calls": 299}, None),
        ({"tool_calls": 300}, "TOOL_CALL_LIMIT"),
        ({"tokens": 1_999_999}, None),
        ({"tokens": 2_000_000}, "TOKEN_LIMIT"),
        ({"elapsed_seconds": 599.0}, None),
        ({"elapsed_seconds": 600.0}, "TIMEOUT"),
        ({"cost_usd": 19.99}, None),
        ({"cost_usd": 20.0}, "BUDGET_LIMIT"),
    ],
)
def test_tc132_limits_stop_exactly_at_the_boundary(
    usage: dict[str, float], expected: str | None
) -> None:
    assert reached(**usage) == expected


def test_tc132_the_third_refine_round_is_refused() -> None:
    assert refine_allowed(0) and refine_allowed(1)
    assert not refine_allowed(2)
