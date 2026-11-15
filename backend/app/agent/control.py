"""ハーネスの見張り（03-agent.md GR-06〜GR-10、R-08-5、07-api-ipo.md JOB-01 の手順 3）。

エージェントのループの外側で、中止の要求・ツール呼び出しの回数・トークン・時間・費用を数え、
上限に達したら Stop を投げて JOB-01 に止めさせる。サブエージェントの分も同じ実行に合算する。

ツールのハンドラの中で起きた停止は、SDK がエラーの結果に変えてモデルに返してしまう。
そのため hold() で預かり、メッセージのたびに raise_pending() で表に出す。
"""

import threading
import time
import uuid

from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.agent.guardrails import RunLimits, limit_reached
from app.agent.tools.context import move_document
from app.db.models import Run

__all__ = ["RunControl", "RunLimits", "Shutdown", "Stop"]


class Stop(Exception):
    """実行を失敗にして止める（failure_code は T-07 の値）。"""

    def __init__(self, code: str, detail: str | None = None, document_id: str | None = None):
        super().__init__(code)
        self.code = code
        self.detail = detail
        self.document_id = document_id


class Shutdown(Exception):
    """サーバーの停止。何も書かずに止まり、次の起動の JOB-02 が失敗（INTERRUPTED）にする。"""


class RunControl:
    def __init__(
        self,
        engine: Engine,
        run_id: str,
        limits: RunLimits,
        shutdown: threading.Event,
    ) -> None:
        self.engine = engine
        self.run_id = run_id
        self.limits = limits
        self.shutdown = shutdown
        self.started = time.monotonic()
        self.cost_usd = 0.0
        self.pending: Stop | Shutdown | None = None
        self._lock = threading.Lock()

    def _check_limits(self, tool_calls: int, tokens: int) -> None:
        code = limit_reached(
            limits=self.limits,
            tool_calls=tool_calls,
            tokens=tokens,
            elapsed_seconds=time.monotonic() - self.started,
            cost_usd=self.cost_usd,
        )
        if code is not None:
            raise Stop(code)

    def check(self) -> None:
        """止まるべきかを確かめる。ツール呼び出しの前と LLM の応答のたびに呼ぶ。"""
        self.raise_pending()
        if self.shutdown.is_set():
            raise Shutdown
        with Session(self.engine) as session:
            run = session.get(Run, self.run_id)
            if run is None or run.cancel_requested:
                raise Stop("CANCELLED")
            tokens = run.tokens_total
        self._check_limits(0, tokens)  # 回数は数えた時点（before_tool）で判定する

    def before_tool(self, name: str) -> None:
        """ツールを呼ぶ前に数える。300 回目の呼び出しで止める（GR-06）。"""
        self.check()
        with Session(self.engine) as session, session.begin():
            calls = session.execute(
                update(Run)
                .where(Run.id == self.run_id)
                .values(tool_calls=Run.tool_calls + 1)
                .returning(Run.tool_calls)
            ).scalar_one()
        if calls >= self.limits.max_tool_calls:
            raise Stop("TOOL_CALL_LIMIT")

    def add_tokens(self, tokens: int) -> None:
        """LLM の応答のたびに使用量を足す。200 万に達したら止める（GR-07）。"""
        if tokens <= 0:
            return
        with Session(self.engine) as session, session.begin():
            total = session.execute(
                update(Run)
                .where(Run.id == self.run_id)
                .values(tokens_total=Run.tokens_total + tokens)
                .returning(Run.tokens_total)
            ).scalar_one()
        if total >= self.limits.max_tokens:
            raise Stop("TOKEN_LIMIT")

    def add_cost(self, cost_usd: float) -> None:
        """クエリ 1 つの費用を足す。$20 に達したら止める（GR-09）。"""
        with self._lock:
            self.cost_usd += max(cost_usd, 0.0)
            total = self.cost_usd
        if total >= self.limits.max_cost_usd:
            raise Stop("BUDGET_LIMIT")

    def remaining_budget(self) -> float:
        with self._lock:
            return max(self.limits.max_cost_usd - self.cost_usd, 0.01)

    def hold(self, error: Stop | Shutdown) -> None:
        """ツールの中で起きた停止を預かる（最初のものだけ）。"""
        with self._lock:
            if self.pending is None:
                self.pending = error

    def raise_pending(self) -> None:
        with self._lock:
            pending = self.pending
        if pending is not None:
            raise pending

    def start_document(self, document_id: str) -> None:
        """抽出サブエージェントに書類を割り当てる（T-08 を読込中に）。"""
        with Session(self.engine) as session, session.begin():
            move_document(session, self.run_id, uuid.UUID(document_id), "読込中")
