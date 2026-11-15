"""手順を関数で書ける LLM のスタブ（09-verification.md 冒頭。SDK との境目の runner に差し込む）。

app/agent/stub.py の StubRunner は決まった手順だけを返す。こちらは、ツールの結果を見て次の呼び出しを
決められる（どの doc_id を渡すか、未解消が残っているか）。本物の SDK と同じく、ツールの前後で
PreToolUse / PostToolUse のフックを呼び、メッセージを 1 つずつ返す。
"""

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    Message,
    ResultMessage,
    SdkMcpTool,
    TextBlock,
    ThinkingBlock,
    ToolUseBlock,
)
from claude_agent_sdk.types import PostToolUseHookInput, PreToolUseHookInput

from app.agent.client import tool_full_name
from app.agent.stub import _run_hooks

_DONE = object()


class ApiError(Exception):
    """スタブの LLM API のエラー（結果を is_error にして終える）。"""


class Llm:
    """スクリプトに渡す操作。call はツールの結果（JSON を読んだもの）か、エラーの文を返す。"""

    def __init__(self, runner: ScriptRunner, options: ClaudeAgentOptions) -> None:
        self.runner = runner
        self.options = options
        self.calls: list[str] = []

    async def call(self, tool: str, args: dict[str, Any]) -> Any:
        name = tool_full_name(tool)
        tool_use_id = f"stub_{self.runner.counter}"
        self.runner.counter += 1
        self.calls.append(tool)
        await self.runner.emit(
            AssistantMessage(
                content=[ToolUseBlock(id=tool_use_id, name=name, input=args)],
                model="stub",
                usage={"input_tokens": self.runner.tokens_per_response, "output_tokens": 0},
                message_id=tool_use_id,
            )
        )
        common = {"session_id": "stub", "transcript_path": "", "cwd": "", "tool_name": name}
        await _run_hooks(
            self.options,
            PreToolUseHookInput(
                hook_event_name="PreToolUse", tool_input=args, tool_use_id=tool_use_id, **common
            ),
            tool_use_id,
        )
        output = await self.runner.tools[tool].handler(args)
        await _run_hooks(
            self.options,
            PostToolUseHookInput(
                hook_event_name="PostToolUse",
                tool_input=args,
                tool_response=output,
                tool_use_id=tool_use_id,
                **common,
            ),
            tool_use_id,
        )
        text = output["content"][-1].get("text", "")
        if output.get("is_error"):
            return {"error": text}
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text

    async def say(self, text: str, tokens: int | None = None) -> None:
        self.runner.counter += 1
        await self.runner.emit(
            AssistantMessage(
                content=[TextBlock(text=text)],
                model="stub",
                usage={
                    "input_tokens": tokens or self.runner.tokens_per_response,
                    "output_tokens": 0,
                },
                message_id=f"say_{self.runner.counter}",
            )
        )

    async def think(self, text: str) -> None:
        self.runner.counter += 1
        await self.runner.emit(
            AssistantMessage(
                content=[ThinkingBlock(thinking=text, signature="stub")],
                model="stub",
                message_id=f"think_{self.runner.counter}",
            )
        )


Script = Callable[[Llm], Awaitable[None]]


class ScriptRunner:
    def __init__(self, script: Script, tools: list[SdkMcpTool[Any]], tokens: int = 10) -> None:
        self.script = script
        self.tools = {t.name: t for t in tools}
        self.tokens_per_response = tokens
        self.counter = 0
        self.queue: asyncio.Queue[Any] = asyncio.Queue()

    async def emit(self, message: Message) -> None:
        await self.queue.put(message)
        await asyncio.sleep(0)  # 受け取る側（見張り）に順番を渡す

    def __call__(self, *, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        return self._run(options)

    async def _run(self, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        llm = Llm(self, options)

        async def body() -> None:
            try:
                await self.script(llm)
                await self.queue.put(_result(is_error=False))
            except ApiError:
                await self.queue.put(_result(is_error=True))
            finally:
                await self.queue.put(_DONE)

        task = asyncio.create_task(body())
        try:
            while True:
                message = await self.queue.get()
                if message is _DONE:
                    break
                yield message
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


def _result(*, is_error: bool) -> ResultMessage:
    return ResultMessage(
        subtype="success",
        duration_ms=0,
        duration_api_ms=0,
        is_error=is_error,
        num_turns=1,
        session_id="stub",
        total_cost_usd=0.0,
        usage={"input_tokens": 0, "output_tokens": 0},
        api_error_status=500 if is_error else None,
    )
