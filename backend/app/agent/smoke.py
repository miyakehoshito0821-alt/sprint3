"""Claude API への最初の疎通（Task 4）。利用者が手で流す（費用は 1 回分）。

    docker compose exec backend uv run python -m app.agent.smoke

ダミーのツール echo を 1 回呼ばせ、トレース `TRACE_DIR/{run_id}.jsonl` を 1 つ作る。
成功なら終了コード 0、LLM API のエラーやツールが呼ばれなかったときは 1。
"""

import asyncio
import json
import sys
from typing import Any

from claude_agent_sdk import tool

from app.agent.client import run_agent
from app.agent.trace import TraceWriter, new_run_id
from app.config import load_settings, resolve_from_root

SYSTEM_PROMPT = "You are a connectivity check. Use only the tools you are given."
PROMPT = "Call the echo tool exactly once with text 'ping'. Then reply with the single word: done"


@tool("echo", "Return the given text.", {"text": str})
async def echo(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"echo: {args['text']}"}]}


async def main() -> int:
    settings = load_settings()
    run_id = new_run_id()
    trace_path = resolve_from_root(settings["TRACE_DIR"]) / f"{run_id}.jsonl"
    outcome = await run_agent(
        PROMPT,
        tools=[echo],
        system_prompt=SYSTEM_PROMPT,
        model=settings["CLAUDE_MODEL"],
        trace=TraceWriter(trace_path),
        max_budget_usd=0.5,
    )
    called = trace_path.exists() and any(
        json.loads(line)["kind"] == "tool_call"
        for line in trace_path.read_text(encoding="utf-8").splitlines()
    )
    print(
        json.dumps(
            {
                "run_id": run_id,
                "trace": str(trace_path),
                "ok": outcome.ok,
                "failure_code": outcome.failure_code,
                "detail": outcome.detail,
                "tool_called": called,
                "tokens_total": outcome.tokens_total,
                "cost_usd": outcome.cost_usd,
            },
            ensure_ascii=False,
        )
    )
    return 0 if outcome.ok and called else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
