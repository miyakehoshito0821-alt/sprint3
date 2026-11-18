"""AG-01 引合書整理エージェントの組み立て（03-agent.md Part 2、ADR-004、ADR-008）。

オーケストレーターは SDK の 1 つのクエリで動かす。
サブエージェントはハーネスが TOOL-13・TOOL-14 の中で
独立したクエリとして起動する（組み込みの Agent ツールは使わない）。
どのクエリも同じ見張り（RunControl）と
同じトレースを使い、上限は実行全体で合算する。
"""

import json
from collections.abc import Callable
from typing import Any

from claude_agent_sdk import SdkMcpTool, query

from app.agent import prompts
from app.agent.client import Runner, run_agent
from app.agent.control import RunControl, Stop
from app.agent.examples import load_examples
from app.agent.harness import Harness
from app.agent.job import AgentFn
from app.agent.tool_defs import build_tools
from app.agent.tools.context import RunContext
from app.agent.trace import TraceWriter

# 役割、そのクエリのツール、サブエージェントへの依頼の中身 → SDK の runner（テストではスタブ）
RunnerFactory = Callable[[str, list[SdkMcpTool[Any]], dict[str, Any]], Runner]

SYSTEM_PROMPTS = {
    "orchestrator": prompts.ORCHESTRATOR,
    "extractor": prompts.EXTRACTOR,
    "rereader": prompts.REREADER,
}


def real_runner(role: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]) -> Runner:
    return query


def _subagent_prompt(role: str, payload: dict[str, Any]) -> str:
    corrections = json.dumps(payload.get("past_corrections", []), ensure_ascii=False)
    examples = f"\n過去の手修正の例（past_corrections。読み方の手がかり）: {corrections}"
    if role == "extractor":
        document = json.dumps(
            {k: v for k, v in payload.items() if k != "past_corrections"}, ensure_ascii=False
        )
        return (
            f"担当の書類（この書類だけを読む。body_lines・parent は .eml の本文）: {document}"
            + examples
        )
    items = json.dumps(payload["items"], ensure_ascii=False)
    return f"担当の書類: doc_id = {payload['doc_id']}。未解消の項目: {items}" + examples


def make_ag01(model: str, runner_factory: RunnerFactory = real_runner) -> AgentFn:
    async def ag01(ctx: RunContext, control: RunControl, trace: TraceWriter) -> None:
        async def run_query(
            role: str, prompt: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]
        ) -> None:
            outcome = await run_agent(
                prompt,
                tools=tools,
                system_prompt=SYSTEM_PROMPTS[role],
                model=model,
                trace=trace,
                runner=runner_factory(role, tools, payload),
                max_budget_usd=control.remaining_budget(),
                watch=control,
            )
            if not outcome.ok:
                raise Stop(outcome.failure_code or "LLM_API_ERROR")

        async def run_subagent(role: str, payload: dict[str, Any]) -> None:
            tools = build_tools(role, ctx, control)
            await run_query(role, _subagent_prompt(role, payload), tools, payload)

        harness = Harness(ctx, control, trace, run_subagent, load_examples(ctx.engine))
        tools = build_tools("orchestrator", ctx, control, harness)
        await run_query("orchestrator", "この案件の書類一式を整理してください。", tools, {})

    return ag01
