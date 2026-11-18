"""評価・実API（03-agent.md EVAL-01〜EVAL-05、09-verification.md）。実際の Claude API で動かす。

費用がかかるので、利用者が手で流す（SPEC.md Commands、`pytest tests/eval -m real_api -s`）。
-s を付けると、案件ごとの数字（時間・一致率・引用元・巡回数）が出るので、09 に記録する。

TC-021〜TC-023, TC-028〜TC-030, TC-039, TC-097, TC-099（実 API の部分）, TC-101, TC-102, TC-104,
TC-111〜TC-115。F-17・F-18 の TC-154（修正の例 10 件を入れた回）と TC-160（顧客名を登録した回）は
`-k tc154`・`-k tc160` で選んで流す。
"""

import json
import os
import re
import time
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import SdkMcpTool, query
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.agent.client import Runner
from app.agent.orchestrator import make_ag01
from app.agent.tools.workspace import load_lines
from tests.eval.metrics import citation_rate, external_calls, match_rate, refine_rounds_called
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case

pytestmark = pytest.mark.real_api

SAMPLES = FIXTURES_DIR / "samples"
LIMIT_SECONDS = 180  # N-01


def expected(sample: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SAMPLES / sample / "expected.json").read_text("utf-8"))
    return data


def start(
    client: TestClient, sample: str, customer_names: list[str] | None = None
) -> tuple[str, str]:
    files = [SAMPLES / sample / name for name in expected(sample)["documents"]]
    case_id = new_case(client, f"評価・実API サンプル {sample} {time.time_ns()}", files)
    if customer_names:
        updated = client.patch(
            f"/api/v1/cases/{case_id}",
            json={
                "version": client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"],
                "name": f"評価・実API サンプル {sample} {time.time_ns()}",
                "received_date": "2026-11-13",
                "customer_names": customer_names,
            },
        )
        assert updated.status_code == 200, updated.text
    version = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    response = client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version})
    assert response.status_code == 202, response.text
    return case_id, response.json()["run_id"]


def wait(client: TestClient, case_id: str, seconds: float = 660.0) -> dict[str, Any]:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        detail: dict[str, Any] = client.get(f"/api/v1/cases/{case_id}").json()
        if detail["case"]["status"] != "実行中":
            return detail
        time.sleep(2)
    raise AssertionError("10 分を過ぎても終わりませんでした")


def outputs(engine: Engine, run_id: str) -> list[dict[str, Any]]:
    """エージェントが作った品目行（No の順）。値・判定・引用元の数・inch の表記。"""
    with Session(engine) as session:
        lines = load_lines(session, run_id)
    rows = []
    for line in lines:
        row: dict[str, Any] = {"no": line.line_no, "citations": 0}
        for name, field in line.fields.items():
            row[name] = field.value
            row[f"{name}:judge"] = (field.judgement, field.rule)
            row[f"{name}:pages"] = [s.page for s in field.sources]
            row[f"{name}:candidates"] = [value for value, _ in field.candidates]
            row["citations"] += len(field.sources)
        rows.append(row)
    with engine.connect() as connection:
        inch = connection.execute(
            text(
                "SELECT l.line_no, f.field_name, f.inch_original FROM line_fields f"
                " JOIN item_lines l ON l.id = f.item_line_id"
                " WHERE l.run_id = :r AND f.inch_original IS NOT NULL"
            ),
            {"r": run_id},
        ).all()
    for line_no, name, original in inch:
        rows[line_no - 1][f"{name}:inch"] = original
    return rows


def trace_of(tmp_path: Path, run_id: str) -> list[dict[str, Any]]:
    path = tmp_path / "traces" / f"{run_id}.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def seconds(run: dict[str, Any]) -> float:
    started = datetime.fromisoformat(run["started_at"])
    finished = datetime.fromisoformat(run["finished_at"])
    return (finished - started).total_seconds()


def tools_called(trace: list[dict[str, Any]]) -> list[str]:
    return [r["tool"].rsplit("__", 1)[-1] for r in trace if r["kind"] == "tool_call"]


def check_common(
    sample: str, detail: dict[str, Any], rows: list[dict[str, Any]], trace: list[dict[str, Any]]
) -> None:
    run = detail["current_run"]
    rate = match_rate(expected(sample)["lines"], rows)
    report = {
        "sample": sample,
        "status": run["status"],
        "seconds": seconds(run),
        "match_rate": round(rate, 3),
        "citation_rate": citation_rate(rows),
        "refine_rounds": refine_rounds_called(trace),
        "tool_calls": len(tools_called(trace)),
    }
    print(json.dumps(report, ensure_ascii=False))
    assert detail["case"]["status"] == "確認中" and run["status"] == "成功"  # TC-111〜TC-115
    assert report["seconds"] <= LIMIT_SECONDS  # TC-097（N-01）
    assert rate >= 0.9  # TC-021, TC-101（AC-05-1, N-05）
    assert report["citation_rate"] == 1.0  # TC-022, TC-102（AC-05-2, N-06）
    assert external_calls(trace) == []  # TC-028, TC-104（AC-05-8, N-08）
    assert report["refine_rounds"] <= 2  # TC-039（AC-07-1）


@pytest.mark.parametrize("sample", ["01", "02", "03", "04", "05"])
def test_eval_real_api_sample(
    sample: str, make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    client = make_client(None)  # 本物の AG-01（CLAUDE_MODEL）
    case_id, run_id = start(client, sample)

    detail = wait(client, case_id)
    rows = outputs(engine, run_id)
    trace = trace_of(tmp_path, run_id)

    check_common(sample, detail, rows, trace)
    called = tools_called(trace)
    if sample == "02":  # EVAL-02: 文字のある PDF は画像にしない
        assert "read_pdf_page_image" not in called
    if sample == "03":  # EVAL-03・TC-029: かすれた外径は空欄・警告・理由、引用元にページ
        assert "read_pdf_page_image" in called
        faded = rows[1]
        assert faded["od"] is None and faded["od:judge"] == ("warn", "unreadable")
        assert faded["od:pages"] and set(faded["od:pages"]) == {1}
    if sample == "04":  # EVAL-04: 添付を展開し、対応しない添付はスキップ
        states = {d["file_name"]: d["read_status"] for d in detail["documents"]}
        assert states["Drawing_Notes.docx"] == "スキップ"
        assert states["ItemList_N.xlsx"] == "読込済"
    if sample == "05":  # EVAL-05・TC-023・TC-030
        assert rows[0]["od:inch"] == '4.5"' and rows[0]["od"] in {"114.30", "114.3"}
        assert rows[4]["deliv"] is None and rows[4]["deliv:judge"] == ("warn", "a")
        assert sorted(rows[2]["qty:candidates"]) == ["40", "42"]


def test_eval_real_api_three_cases_at_once(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    """TC-099（N-03）: 3 案件を同時に始め、それぞれ 3 分以内に終わる。"""
    client = make_client(None)
    started = [start(client, sample) for sample in ("01", "02", "04")]

    for case_id, _ in started:
        detail = wait(client, case_id)
        run = detail["current_run"]
        print(json.dumps({"case": case_id, "seconds": seconds(run), "status": run["status"]}))
        assert run["status"] == "成功"
        assert seconds(run) <= LIMIT_SECONDS


# ---------------------------------------------------------------- F-17・F-18（ADR-011）

# 各サンプルの書類に書かれた顧客の会社名（TC-160）。01 の書類には会社名が無いので、案件名の会社名
CUSTOMERS = {
    "01": "EPC-K",
    "02": "EPC-L Corporation",
    "03": "EPC-M Co., Ltd.",
    "04": "EPC-N 社",
    "05": "EPC-P Engineering",
}
PRICE_WITH_CURRENCY = re.compile(
    r"(?:US\$|USD|JPY|EUR|[¥￥$＄€])\s?\d|\d\s?(?:円|JPY|USD|EUR)(?![A-Za-z])"
)

# 評価のために用意した修正の例 10 件（TC-154）。別の案件（例の元）に入れる。読み方の手がかりになる形
EXAMPLES = [
    ("od", '4.5"', "114.3", "inch 表記は mm に換算する"),
    ("od", '6-5/8"', "168.3", "分数の inch も mm に換算する"),
    ("wt", "0.280", "7.11", "肉厚の inch を mm に換算する"),
    ("len", "SRL", None, "SRL は長さの数値ではない"),
    ("grade", "Gr.B", "B", "グレードは記号だけ"),
    ("std", "API5L", "API 5L", "規格名の表記をそろえる"),
    ("unit", "PCS", "本", "単位の表記をそろえる"),
    ("qty", "1,200", "1200", "数量の桁区切りは取る"),
    ("end", "Bevel", "BE", "端の加工は略号"),
    ("deliv", "10 weeks ARO", "ARO 10 weeks", "納期の表記をそろえる"),
]


def without_images(value: Any) -> Any:
    """ページの画像（base64）は伏せない対象なので、検索から外す（R-18-3）。

    base64 の中には、たまたま「EUR4」のような並びが出ることがある。
    """
    if isinstance(value, dict):
        if value.get("type") == "image":
            return None
        return {key: without_images(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_images(item) for item in value]
    return value


def recording_ag01(seen: list[dict[str, Any]]) -> Any:
    """本物の AG-01。サブエージェントへの入力（伏せたあとのもの）を記録する。"""

    def factory(role: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]) -> Runner:
        seen.append({"role": role, "payload": payload})
        return query

    return make_ag01(os.environ["CLAUDE_MODEL"], factory)


def add_examples(client: TestClient, engine: Engine) -> None:
    source: str = client.post(
        "/api/v1/cases",
        json={
            "name": f"評価・実API 例の元 {time.time_ns()}",
            "received_date": "2026-11-13",
            "customer_names": ["Old Client Ltd"],
        },
    ).json()["case"]["id"]
    with engine.begin() as connection:
        for field, before, after, reason in EXAMPLES:
            connection.execute(
                text(
                    "INSERT INTO correction_examples (id, case_id, user_id, field_name,"
                    " before_value, after_value, reason, standard, document_kind)"
                    " VALUES (:id, :c, (SELECT id FROM users LIMIT 1), :f, :b, :a, :r,"
                    " 'API 5L', 'xlsx')"
                ),
                {"id": uuid.uuid4(), "c": source, "f": field, "b": before, "a": after, "r": reason},
            )


@pytest.mark.parametrize("sample", ["01", "02", "03", "04", "05"])
def test_tc154_examples_keep_the_accuracy(
    sample: str, make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    """TC-154（AC-17-4）: 例 10 件を渡しても基準を満たす。

    一致率は、例 0 件の回（test_eval_real_api_sample）と並べて 09 に記録する。
    """
    seen: list[dict[str, Any]] = []
    client = make_client(recording_ag01(seen))
    add_examples(client, engine)
    case_id, run_id = start(client, sample)

    detail = wait(client, case_id)
    check_common(sample, detail, outputs(engine, run_id), trace_of(tmp_path, run_id))
    subagents = [s["payload"] for s in seen if s["role"] != "orchestrator"]
    assert subagents and all(len(p["past_corrections"]) == 10 for p in subagents)


@pytest.mark.parametrize("sample", ["01", "02", "03", "04", "05"])
def test_tc160_masking_keeps_the_accuracy_and_hides_customers_and_prices(
    sample: str, make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    """TC-160（AC-18-6, N-15）: 顧客名を登録しても基準を満たす。

    LLM に渡るもの（ツールの戻り値・サブエージェントへの入力）に、顧客名と価格が 0 件。
    """
    seen: list[dict[str, Any]] = []
    client = make_client(recording_ag01(seen))
    customer = CUSTOMERS[sample]
    case_id, run_id = start(client, sample, [customer])

    detail = wait(client, case_id)
    trace = trace_of(tmp_path, run_id)
    check_common(sample, detail, outputs(engine, run_id), trace)
    returned = json.dumps(
        [without_images(r.get("output")) for r in trace if r["kind"] == "tool_result"],
        ensure_ascii=False,
    )
    inputs = json.dumps([s["payload"] for s in seen], ensure_ascii=False)
    for sent in (returned, inputs):
        assert customer.casefold() not in sent.casefold()
        assert PRICE_WITH_CURRENCY.search(sent) is None
