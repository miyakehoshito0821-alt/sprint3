"""上限の判定（03-agent.md GR-06〜GR-10、R-08-1、R-08-8）。データベースに触れない純粋な判定。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class RunLimits:
    max_tool_calls: int = 300  # GR-06（300 回目の呼び出しで止める）
    max_tokens: int = 2_000_000  # GR-07
    timeout_seconds: float = 600.0  # GR-08
    max_cost_usd: float = 20.0  # GR-09（安全網）
    max_refine_rounds: int = 2  # GR-10
    max_concurrent_subagents: int = 4  # GR-11


def limit_reached(
    *,
    limits: RunLimits,
    tool_calls: int,
    tokens: int,
    elapsed_seconds: float,
    cost_usd: float,
) -> str | None:
    """達した上限の failure_code（T-07）。どれにも達していなければ None。"""
    if tool_calls >= limits.max_tool_calls:
        return "TOOL_CALL_LIMIT"
    if tokens >= limits.max_tokens:
        return "TOKEN_LIMIT"
    if elapsed_seconds >= limits.timeout_seconds:
        return "TIMEOUT"
    if cost_usd >= limits.max_cost_usd:
        return "BUDGET_LIMIT"
    return None


def refine_allowed(rounds_done: int, limits: RunLimits = RunLimits()) -> bool:
    """自己修正の次の 1 巡に入ってよいか（3 巡目は拒む）。"""
    return rounds_done < limits.max_refine_rounds
