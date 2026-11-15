"""LLM のスタブ（09-verification.md 冒頭）。

Claude Agent SDK との境目（client.run_agent の runner）に差し込み、決まった順にツールを呼び、
決まった応答を返す。本物の SDK と同じく、ツールの前後で PreToolUse / PostToolUse のフックを呼ぶ。
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    HookContext,
    Message,
    ResultMessage,
    SdkMcpTool,
    TextBlock,
    ToolUseBlock,
)
from claude_agent_sdk.types import (
    HookEvent,
    HookInput,
    PostToolUseFailureHookInput,
    PostToolUseHookInput,
    PreToolUseHookInput,
)

from app.agent.client import tool_full_name


@dataclass
class StubStep:
    kind: str
    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    text: str = ""
    status: int | None = None

    @classmethod
    def call(cls, tool: str, args: dict[str, Any]) -> StubStep:
        return cls(kind="call", tool=tool, args=args)

    @classmethod
    def say(cls, text: str) -> StubStep:
        return cls(kind="say", text=text)

    @classmethod
    def api_error(cls, status: int) -> StubStep:
        return cls(kind="api_error", status=status)

    @classmethod
    def tokens(cls, count: int, message_id: str) -> StubStep:
        """使用量だけを報告する応答（同じ message_id は同じ応答のブロック）。"""
        return cls(kind="tokens", status=count, text=message_id)

    @classmethod
    def budget_exceeded(cls) -> StubStep:
        return cls(kind="budget")

    @classmethod
    def wait(cls, seconds: float) -> StubStep:
        """ゆっくり応答する（そのあいだ何も返さない）。"""
        return cls(kind="wait", status=int(seconds * 1000))


async def _run_hooks(options: ClaudeAgentOptions, hook_input: HookInput, tool_use_id: str) -> None:
    event: HookEvent = hook_input["hook_event_name"]
    for matcher in (options.hooks or {}).get(event, []):
        for callback in matcher.hooks:
            await callback(hook_input, tool_use_id, HookContext(signal=None))


async def run_post_hooks(
    options: ClaudeAgentOptions,
    name: str,
    args: dict[str, Any],
    output: dict[str, Any],
    tool_use_id: str,
) -> None:
    """本物の SDK と同じく、ツールの後のフックを呼ぶ。

    エラーの結果は PostToolUseFailure、それ以外は PostToolUse で知らせる。
    """
    if output.get("is_error"):
        error = " ".join(part.get("text", "") for part in output.get("content", []))
        hook_input: HookInput = PostToolUseFailureHookInput(
            hook_event_name="PostToolUseFailure",
            session_id="stub",
            transcript_path="",
            cwd="",
            tool_name=name,
            tool_input=args,
            tool_use_id=tool_use_id,
            error=error,
        )
    else:
        hook_input = PostToolUseHookInput(
            hook_event_name="PostToolUse",
            session_id="stub",
            transcript_path="",
            cwd="",
            tool_name=name,
            tool_input=args,
            tool_use_id=tool_use_id,
            tool_response=output,
        )
    await _run_hooks(options, hook_input, tool_use_id)


class StubRunner:
    def __init__(self, steps: list[StubStep], tools: list[SdkMcpTool[Any]]) -> None:
        self.steps = steps
        self.tools = {t.name: t for t in tools}

    def __call__(self, *, prompt: str, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        return self._run(options)

    async def _run(self, options: ClaudeAgentOptions) -> AsyncIterator[Message]:
        for index, step in enumerate(self.steps):
            if step.kind == "call" and step.tool is not None:
                name = tool_full_name(step.tool)
                tool_use_id = f"stub_{index}"
                yield AssistantMessage(
                    content=[ToolUseBlock(id=tool_use_id, name=name, input=step.args)],
                    model="stub",
                )
                await _run_hooks(
                    options,
                    PreToolUseHookInput(
                        hook_event_name="PreToolUse",
                        session_id="stub",
                        transcript_path="",
                        cwd="",
                        tool_name=name,
                        tool_input=step.args,
                        tool_use_id=tool_use_id,
                    ),
                    tool_use_id,
                )
                output = await self.tools[step.tool].handler(step.args)
                await run_post_hooks(options, name, step.args, output, tool_use_id)
            elif step.kind == "say":
                yield AssistantMessage(content=[TextBlock(text=step.text)], model="stub")
            elif step.kind == "api_error":
                yield self._result(is_error=True, status=step.status)
                return
            elif step.kind == "tokens":
                yield AssistantMessage(
                    content=[TextBlock(text="")],
                    model="stub",
                    usage={"input_tokens": step.status or 0, "output_tokens": 0},
                    message_id=step.text,
                )
            elif step.kind == "budget":
                yield self._result(is_error=False, status=None, subtype="error_max_budget_usd")
                return
            elif step.kind == "wait":
                await asyncio.sleep((step.status or 0) / 1000)
        yield self._result(is_error=False, status=None)

    @staticmethod
    def _result(*, is_error: bool, status: int | None, subtype: str = "success") -> ResultMessage:
        return ResultMessage(
            subtype=subtype,
            duration_ms=0,
            duration_api_ms=0,
            is_error=is_error,
            num_turns=1,
            session_id="stub",
            total_cost_usd=0.0,
            usage={"input_tokens": 10, "output_tokens": 5},
            api_error_status=status,
        )
