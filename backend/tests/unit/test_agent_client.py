"""Task 4: Claude Agent SDK を呼ぶ唯一の入口と、トレースのフック（03-agent.md GR-01・実行の記録）。

LLM は SDK との境目でスタブに差し替える（09-verification.md 冒頭）。
"""

import asyncio
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claude_agent_sdk import ProcessError, tool

from app.agent.client import BUILTIN_TOOLS, SERVER_NAME, build_options, run_agent
from app.agent.stub import StubRunner, StubStep
from app.agent.trace import TraceWriter, new_run_id


@tool("echo", "受け取った文字列を返す", {"text": str})
async def echo(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"echo: {args['text']}"}]}


def read_trace(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_options_disable_every_builtin_tool_and_settings_files() -> None:
    options = build_options(model="claude-sonnet-5-5", tools=[echo], system_prompt="s", hooks={})
    assert options.tools == []
    assert set(BUILTIN_TOOLS) <= set(options.disallowed_tools)
    assert {"Bash", "Read", "Write", "WebSearch", "WebFetch"} <= set(options.disallowed_tools)
    assert options.setting_sources == []
    assert options.allowed_tools == [f"mcp__{SERVER_NAME}__echo"]
    assert options.model == "claude-sonnet-5-5"


def test_a_tool_call_is_written_to_the_trace_with_name_input_and_output(tmp_path: Path) -> None:
    writer = TraceWriter(tmp_path / "run.jsonl")
    runner = StubRunner(
        steps=[StubStep.call("echo", {"text": "ping"}), StubStep.say("done")], tools=[echo]
    )
    outcome = asyncio.run(
        run_agent("go", tools=[echo], system_prompt="s", model="m", trace=writer, runner=runner)
    )

    assert outcome.ok
    records = read_trace(tmp_path / "run.jsonl")
    calls = [r for r in records if r["kind"] == "tool_call"]
    results = [r for r in records if r["kind"] == "tool_result"]
    assert [c["tool"] for c in calls] == [f"mcp__{SERVER_NAME}__echo"]
    assert calls[0]["input"] == {"text": "ping"}
    assert results[0]["output"] == {"content": [{"type": "text", "text": "echo: ping"}]}
    assert any(r["kind"] == "text" and r["text"] == "done" for r in records)


def test_sdk_error_is_returned_as_llm_api_error_not_raised(tmp_path: Path) -> None:
    def broken(prompt: str, options: object) -> Any:
        raise ProcessError("CLI が終了した", exit_code=1)

    outcome = asyncio.run(
        run_agent(
            "go",
            tools=[echo],
            system_prompt="s",
            model="m",
            trace=TraceWriter(tmp_path / "run.jsonl"),
            runner=broken,
        )
    )
    assert not outcome.ok
    assert outcome.failure_code == "LLM_API_ERROR"


def test_error_result_from_the_api_is_llm_api_error(tmp_path: Path) -> None:
    runner = StubRunner(steps=[StubStep.api_error(401)], tools=[echo])
    outcome = asyncio.run(
        run_agent(
            "go",
            tools=[echo],
            system_prompt="s",
            model="m",
            trace=TraceWriter(tmp_path / "run.jsonl"),
            runner=runner,
        )
    )
    assert not outcome.ok
    assert outcome.failure_code == "LLM_API_ERROR"
    assert any(r["kind"] == "result" for r in read_trace(tmp_path / "run.jsonl"))


def test_run_id_has_the_t07_format() -> None:
    run_id = new_run_id(datetime(2026, 11, 13, 3, 4, 5, tzinfo=UTC))
    assert re.fullmatch(r"run_20261113_030405_[a-z0-9]{4}", run_id)
