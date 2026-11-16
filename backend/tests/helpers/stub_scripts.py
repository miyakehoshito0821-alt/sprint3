"""評価・スタブと E2E が使う、LLM の代わりのスクリプト（03-agent.md の典型的な 1 実行）。

本物の AG-01 を組み立て、LLM だけをこのスクリプトに差し替える（評価・スタブ、ADR-010 の E2E）。
"""

import json
import re
from collections.abc import Callable
from typing import Any

from claude_agent_sdk import SdkMcpTool

from app.agent.client import Runner
from app.agent.orchestrator import make_ag01
from tests.helpers.llm import Llm, ScriptRunner

FIELDS = ["desc", "std", "grade", "od", "wt", "len", "end", "qty", "unit", "deliv", "rem"]
COLUMNS = "BCDEFGHIJKL"


# ---------------------------------------------------------------- スタブの手順


async def progress(llm: Llm, phase: str) -> None:
    await llm.call(
        "report_progress",
        {
            "phase": phase,
            "docs_done": 0,
            "docs_total": 0,
            "rows": 0,
            "warn": 0,
            "check": 0,
            "refine_round": 0,
        },
    )


async def orchestrate(llm: Llm) -> None:
    """03-agent.md の典型的な 1 実行どおりに、結果を見て次を決める。"""
    await llm.think("書類の一覧を見て、読む順を決める")
    documents = await llm.call("list_documents", {})
    await progress(llm, "読み込み")
    for document in documents:
        if document["kind"] == "eml":
            await llm.call("expand_eml", {"doc_id": document["doc_id"]})
            documents = await llm.call("list_documents", {})
    await progress(llm, "抽出")
    unread = [d["doc_id"] for d in documents if d["status"] == "未読込"]
    extracted = await llm.call("extract_documents", {"doc_ids": unread})
    if "error" in extracted:
        await llm.say(f"抽出が止まりました: {extracted['error']}")
        return
    await progress(llm, "検証")
    judged = await llm.call("validate", {})
    rounds = 0
    while judged["open_count"] and rounds < 2:
        await progress(llm, "自己修正")
        await llm.call("refine_once", {})
        judged = await llm.call("validate", {})
        rounds += 1
    finished = await llm.call("finish", {})
    await llm.say(f"終わりました: {json.dumps(finished, ensure_ascii=False)}")


def deliv_in_body(payload: dict[str, Any]) -> dict[str, Any] | None:
    """親のメールの本文に「受注後 n 週」があれば、その値と引用元（ADR-009）。"""
    parent = payload.get("parent")
    for line in (parent or {}).get("body_lines", []):
        if "受注後" in line["text"] and "週" in line["text"]:
            weeks = "".join(
                c for c in line["text"].split("受注後")[1].split("週")[0] if c.isdigit()
            )
            source = {
                "doc_id": parent["doc_id"],
                "location": f"本文 {line['line']} 行目",
                "text": line["text"],
            }
            return {"value": f"ARO {weeks} weeks", "sources": [source]}
    return None


async def extract(llm: Llm, payload: dict[str, Any]) -> None:
    """.xlsx は 5 行目からの表を 13 列として読み、50 行ずつ保存する。PDF は読むだけ。

    .eml は本文から読む（このスタブの本文には品目が無い）。添付は親の本文の納期を使う。
    """
    doc_id = payload["doc_id"]
    if payload["kind"] == "pdf":
        pages = await llm.call("read_pdf_text", {"doc_id": doc_id, "page_from": 1, "page_to": 10})
        if "error" in pages:
            return  # 開けない書類。ハーネスが止める
    elif payload["kind"] == "xlsx":
        cells = await llm.call("read_xlsx", {"doc_id": doc_id})
        rows: dict[int, dict[str, Any]] = {}
        for cell in cells["cells"]:
            column, number = cell["address"][0], int(cell["address"][1:])
            if number < 5 or column not in COLUMNS:
                continue
            name = FIELDS[COLUMNS.index(column)]
            location = f"{cell['sheet']}!{cell['address']}"
            rows.setdefault(number, {})[name] = {
                "value": cell["value"].replace("/", "-") if name == "deliv" else cell["value"],
                "sources": [{"doc_id": doc_id, "location": location, "text": cell["value"]}],
            }
        body = deliv_in_body(payload)
        for items in rows.values():
            if body is not None and "deliv" not in items:
                items["deliv"] = body
        ordered = [{"row_key": str(n), "items": items} for n, items in sorted(rows.items())]
        for start in range(0, len(ordered), 50):
            saved = await llm.call(
                "save_rows", {"doc_id": doc_id, "rows": ordered[start : start + 50]}
            )
            if "error" in saved:
                return  # ROW_LIMIT。ハーネスが止める
    await llm.call("mark_document", {"doc_id": doc_id, "status": "読込済"})


def reread_fixing(corrections: dict[str, str]) -> Callable[[Llm, dict[str, Any]], Any]:
    """決まった修正を返す再読: corrections にある (項目の値) だけを直す。"""

    async def reread(llm: Llm, payload: dict[str, Any]) -> None:
        for item in payload["items"]:
            fixed = corrections.get(item["value"] or "")
            if fixed is None:
                await llm.say(f"{item['item']} は原本に根拠が見つかりません")
                continue
            await llm.call(
                "correct_item",
                {
                    "row_id": item["row_id"],
                    "item": item["item"],
                    "new_value": fixed,
                    "source": item["sources"][0],
                    "reason": f"原本を読み直すと {fixed}",
                },
            )

    return reread


Scripts = dict[str, Callable[..., Any]]


def ag01(scripts: Scripts, tokens: int = 10) -> Any:
    def factory(role: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]) -> Runner:
        script = scripts[role]
        if role == "orchestrator":
            return ScriptRunner(script, tools, tokens)
        return ScriptRunner(lambda llm: script(llm, payload), tools, tokens)

    return make_ag01("stub", factory)


NORMAL: Scripts = {"orchestrator": orchestrate, "extractor": extract, "rereader": reread_fixing({})}


PDF_ROW = re.compile(
    r"(?P<desc>[A-Za-z ]+?) (?P<std>ASTM A\d+|API 5L) Gr\. (?P<grade>\w+), "
    r"OD (?P<od>[\d.]+) mm x WT (?P<wt>[\d.]+) mm, (?P<len>\d+) mm, (?P<end>\w+), "
    r"Qty (?P<qty>\d+) (?P<unit>\S+)"
)


async def extract_with_pdf_rows(llm: Llm, payload: dict[str, Any]) -> None:
    """E2E 用（ADR-010）: .xlsx は extract と同じ。PDF は品目の形の行を読み、保存する。

    サンプル 5 では PDF の行が .xlsx の 3 行目と同じ品目で数量が違い、
    検証のまとめで食い違いの候補になる。
    """
    if payload["kind"] != "pdf":
        await extract(llm, payload)
        return
    doc_id = payload["doc_id"]
    pages = await llm.call("read_pdf_text", {"doc_id": doc_id, "page_from": 1, "page_to": 1})
    if isinstance(pages, dict) and "error" in pages:
        return  # 開けない書類。ハーネスが止める
    rows = []
    for page in pages:
        for line in page["text"].splitlines():
            found = PDF_ROW.search(line)
            if not found:
                continue
            source = {
                "doc_id": doc_id,
                "location": f"{page['page']} ページ",
                "page": page["page"],
                "text": line.strip(),
            }
            rows.append(
                {
                    "row_key": f"p{page['page']}-{len(rows) + 1}",
                    "items": {
                        name: {"value": value.strip(), "sources": [source]}
                        for name, value in found.groupdict().items()
                    },
                }
            )
    if rows:
        await llm.call("save_rows", {"doc_id": doc_id, "rows": rows})
    await llm.call("mark_document", {"doc_id": doc_id, "status": "読込済"})


E2E: Scripts = {**NORMAL, "extractor": extract_with_pdf_rows}
