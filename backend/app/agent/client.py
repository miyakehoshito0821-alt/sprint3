"""Claude Agent SDK を呼ぶ唯一の入口（01-request.md §6、03-agent.md GR-01・GR-04）。

- 組み込みツールは 1 つも使わせない（tools=[]）。名前の分かるものは禁止の一覧にも入れる
- 設定ファイル（user / project / local）は読み込ませない（setting_sources=[]）
- 使えるのは、このプロダクトの独自ツール（SDK の MCP サーバー `salt`）だけ
- ツール呼び出しはフックでトレースに書く
- テストでは runner をスタブ（app/agent/stub.py）に差し替える

確かめた文書: https://code.claude.com/docs/en/agent-sdk/python と、
claude_agent_sdk/types.py の ClaudeAgentOptions（tools=[] で組み込みツールをすべて外す）
"""

import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Protocol

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKError,
    HookContext,
    HookInput,
    HookJSONOutput,
    HookMatcher,
    Message,
    ResultMessage,
    SdkMcpTool,
    TextBlock,
    ThinkingBlock,
    create_sdk_mcp_server,
    query,
)
from claude_agent_sdk.types import HookEvent

from app.agent.masking import ToolOutputMasker
from app.agent.trace import TraceWriter

SERVER_NAME = "salt"

# Claude Code の組み込みツール。tools=[] で外れるが、GR-01 に従い禁止の一覧にも入れる
BUILTIN_TOOLS = [
    "Agent",
    "Bash",
    "BashOutput",
    "Edit",
    "ExitPlanMode",
    "Glob",
    "Grep",
    "KillShell",
    "LS",
    "MultiEdit",
    "NotebookEdit",
    "NotebookRead",
    "Read",
    "Skill",
    "SlashCommand",
    "Task",
    "TodoWrite",
    "WebFetch",
    "WebSearch",
    "Write",
]

Runner = Callable[..., AsyncIterator[Message]]


class Watch(Protocol):
    """実行の見張り（app/agent/control.py の RunControl）。止めるときは例外を投げる。"""

    def check(self) -> None: ...

    def add_tokens(self, tokens: int) -> None: ...

    def add_cost(self, cost_usd: float) -> None: ...

    def raise_pending(self) -> None: ...


Hooks = dict[HookEvent, list[HookMatcher]]


@dataclass
class AgentOutcome:
    ok: bool
    failure_code: str | None = None
    detail: str | None = None
    tokens_total: int = 0
    cost_usd: float | None = None


def tool_full_name(name: str) -> str:
    return f"mcp__{SERVER_NAME}__{name}"


def build_options(
    *,
    model: str,
    tools: list[SdkMcpTool[Any]],
    system_prompt: str,
    hooks: Hooks,
    max_budget_usd: float | None = None,
) -> ClaudeAgentOptions:
    server = create_sdk_mcp_server(name=SERVER_NAME, version="1.0.0", tools=tools)
    return ClaudeAgentOptions(
        model=model,
        system_prompt=system_prompt,
        tools=[],
        disallowed_tools=list(BUILTIN_TOOLS),
        setting_sources=[],
        mcp_servers={SERVER_NAME: server},
        allowed_tools=[tool_full_name(t.name) for t in tools],
        hooks=dict(hooks),
        max_budget_usd=max_budget_usd,
        # 組み込みのサブエージェントも出さない（GR-01）。
        # サブエージェントはハーネスが起動する（ADR-008）
        env={"CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1"},
    )


def trace_hooks(trace: TraceWriter, masking: ToolOutputMasker | None = None) -> Hooks:
    """トレースには伏せたあとの値だけを書く（R-18-7）。

    同じイベントのフックは並行に動き、置き換えの結果を受け取らないので、ここでも伏せる。
    伏せられなかった戻り値は書かない。
    """

    def masked_input(value: Any) -> Any:
        return masking.masker.mask_json(value) if masking is not None else value

    async def before(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] == "PreToolUse":
            trace.write(
                "tool_call",
                tool=hook_input["tool_name"],
                input=masked_input(hook_input["tool_input"]),
                tool_use_id=tool_use_id,
            )
        return {}

    async def after(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] == "PostToolUse":
            name, args = hook_input["tool_name"], hook_input["tool_input"]
            output = hook_input["tool_response"]
            if masking is not None:
                try:
                    output = masking.mask(name, args, output)
                except Exception:
                    trace.write(
                        "tool_result",
                        tool=name,
                        input=masked_input(args),
                        is_error=True,
                        error="MASKING_FAILED",
                        tool_use_id=tool_use_id,
                    )
                    return {}
            trace.write(
                "tool_result",
                tool=name,
                input=masked_input(args),
                output=output,
                tool_use_id=tool_use_id,
            )
        return {}

    async def failed(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        # エラーを返した呼び出しは PostToolUse ではなくこちらで知らされる（N-09、ADR-009）
        if hook_input["hook_event_name"] == "PostToolUseFailure":
            trace.write(
                "tool_result",
                tool=hook_input["tool_name"],
                input=masked_input(hook_input["tool_input"]),
                is_error=True,
                error=masked_input(hook_input["error"]),
                tool_use_id=tool_use_id,
            )
        return {}

    return {
        "PreToolUse": [HookMatcher(matcher=None, hooks=[before])],
        "PostToolUse": [HookMatcher(matcher=None, hooks=[after])],
        "PostToolUseFailure": [HookMatcher(matcher=None, hooks=[failed])],
    }


DENY_REASON = (
    "伏せる前の顧客名か価格が引数にあるため、この呼び出しを拒みました。"
    "伏せ字（[CLIENT_A]・[PRICE_1] など）のまま渡してください"
)


def masking_hooks(
    masking: ToolOutputMasker, trace: TraceWriter, on_failure: Callable[[], None]
) -> Hooks:
    """GR-12: 自前のツールの戻り値を伏せ字に置き換える。伏せられなければ止める（MASKING_FAILED）。

    GR-13: 引数に伏せる前の顧客名か通貨の記号つきの数値があれば、その呼び出しを拒む。
    """

    async def guard(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] != "PreToolUse":
            return {}
        if not masking.masker.contains_raw(
            json.dumps(hook_input["tool_input"], ensure_ascii=False)
        ):
            return {}
        trace.write(  # 伏せる前の値は書かない（R-18-7）
            "tool_denied", tool=hook_input["tool_name"], reason=DENY_REASON, tool_use_id=tool_use_id
        )
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": DENY_REASON,
            }
        }

    async def mask(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        if hook_input["hook_event_name"] != "PostToolUse":
            return {}
        try:
            output = masking.mask(
                hook_input["tool_name"], hook_input["tool_input"], hook_input["tool_response"]
            )
        except Exception:
            on_failure()  # 実行を止める（R-18-6）。例外は投げ直し、出力を LLM に渡さない
            raise
        return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": output}}

    matcher = f"^mcp__{SERVER_NAME}__"
    return {
        "PreToolUse": [HookMatcher(matcher=matcher, hooks=[guard])],
        "PostToolUse": [HookMatcher(matcher=matcher, hooks=[mask], on_failure="block")],
    }


def _merge(*all_hooks: Hooks) -> Hooks:
    merged: Hooks = {}
    for hooks in all_hooks:
        for event, matchers in hooks.items():
            merged.setdefault(event, []).extend(matchers)
    return merged


def _tokens(usage: dict[str, Any] | None) -> int:
    if not usage:
        return 0
    return int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))


async def run_agent(
    prompt: str,
    *,
    tools: list[SdkMcpTool[Any]],
    system_prompt: str,
    model: str,
    trace: TraceWriter,
    runner: Runner | None = None,
    max_budget_usd: float | None = None,
    watch: Watch | None = None,
    masking: ToolOutputMasker | None = None,
    on_masking_failed: Callable[[], None] | None = None,
) -> AgentOutcome:
    """watch を渡すと、応答ごとにトークンを足し、メッセージのたびに止まるべきかを確かめる。

    watch が投げた例外（中止・上限・預かった停止）は、そのまま呼び出し元に上がる。
    """
    options = build_options(
        model=model,
        tools=tools,
        system_prompt=system_prompt,
        hooks=_merge(
            trace_hooks(trace, masking),
            masking_hooks(masking, trace, on_masking_failed or (lambda: None))
            if masking is not None
            else {},
        ),
        max_budget_usd=max_budget_usd,
    )
    run = runner or query
    outcome = AgentOutcome(ok=False, failure_code="LLM_API_ERROR", detail="応答が終わらなかった")
    counted: set[str] = set()
    try:
        stream = run(prompt=prompt, options=options)
        try:
            async for message in stream:
                outcome = _observe(message, trace, watch, counted, outcome)
        finally:
            close = getattr(stream, "aclose", None)  # 途中で止めたときも SDK の処理を閉じる
            if close is not None:
                await close()
    except ClaudeSDKError as error:
        trace.write("error", error=type(error).__name__, message=str(error))
        return AgentOutcome(ok=False, failure_code="LLM_API_ERROR", detail=type(error).__name__)
    if watch is not None:
        watch.raise_pending()
    return outcome


def _observe(
    message: Message,
    trace: TraceWriter,
    watch: Watch | None,
    counted: set[str],
    outcome: AgentOutcome,
) -> AgentOutcome:
    """メッセージ 1 つをトレースに書き、見張りに知らせる。

    預かった停止（MASKING_FAILED など）があれば、そのメッセージを書く前に止める。
    """
    if watch is not None:
        watch.raise_pending()
    if isinstance(message, AssistantMessage):
        if watch is not None and message.usage:
            key = message.message_id or f"anon-{len(counted)}"
            if key not in counted:  # 同じ応答のブロックは 1 回だけ数える
                counted.add(key)
                watch.add_tokens(_tokens(message.usage))
        for block in message.content:
            if isinstance(block, TextBlock):
                trace.write("text", text=block.text)
            elif isinstance(block, ThinkingBlock):
                trace.write("thinking", text=block.thinking)
    elif isinstance(message, ResultMessage):
        trace.write(
            "result",
            subtype=message.subtype,
            is_error=message.is_error,
            usage=message.usage,
            cost_usd=message.total_cost_usd,
            api_error_status=message.api_error_status,
        )
        if watch is not None:
            if not counted:  # 応答ごとの使用量が無かったときは、結果の使用量で数える
                watch.add_tokens(_tokens(message.usage))
            watch.add_cost(message.total_cost_usd or 0.0)
        failure = None
        if message.is_error or message.subtype == "error_max_budget_usd":
            failure = (
                "BUDGET_LIMIT" if message.subtype == "error_max_budget_usd" else "LLM_API_ERROR"
            )
        outcome = AgentOutcome(
            ok=failure is None,
            failure_code=failure,
            detail=message.subtype if failure else None,
            tokens_total=_tokens(message.usage),
            cost_usd=message.total_cost_usd,
        )
    if watch is not None:
        watch.check()
    return outcome
