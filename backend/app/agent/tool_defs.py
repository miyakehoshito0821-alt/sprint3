"""独自ツール TOOL-01〜TOOL-14 を、SDK の独自ツール（SdkMcpTool）
として包む（03-agent.md ツール一覧）。

役割ごとに使えるツールを分ける（サブエージェントのツールは部分集合。03-agent.md サブエージェント）。
どのハンドラも、呼ぶ前にハーネスで数え（GR-06・中止・上限）、エラーは「コード: 説明」の文で返す。
実行を止めるエラー（FILE_UNREADABLE・ROW_LIMIT・上限・中止）は、ハーネスに預けてから返す。
"""

import base64
import json
from collections.abc import Awaitable, Callable
from typing import Any

from claude_agent_sdk import SdkMcpTool

from app.agent.control import RunControl, Shutdown, Stop
from app.agent.harness import Harness
from app.agent.masking import Masker
from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.delivery import normalize_delivery
from app.agent.tools.documents import list_documents
from app.agent.tools.eml import expand_eml
from app.agent.tools.finish import finish_run
from app.agent.tools.progress import report_progress
from app.agent.tools.readers import read_pdf_page_image, read_pdf_text, read_xlsx
from app.agent.tools.save import correct_item, extract_rows, mark_document
from app.agent.tools.standards import look_up_standard
from app.agent.tools.units import convert_unit
from app.agent.tools.validate import validate_workspace

STOPPING = {"FILE_UNREADABLE", "ROW_LIMIT"}
Handler = Callable[[dict[str, Any]], Awaitable[Any]]

SOURCE = {
    "type": "object",
    "properties": {
        "doc_id": {"type": "string"},
        "location": {"type": "string"},
        "text": {"type": "string"},
        "page": {"type": ["integer", "null"]},
    },
    "required": ["doc_id", "location"],
}


def _schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or []}


def _text(value: Any) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}


def _error(code: str, message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": f"{code}: {message}"}], "is_error": True}


def _wrap(
    name: str, control: RunControl, handler: Handler, masker: Masker | None = None
) -> Handler:
    """エラーの文は、ここで伏せ字にしてから返す（GR-12）。

    エラーの結果は PostToolUseFailure で知らされ、フックでは差し替えられないため。
    """

    async def run(args: dict[str, Any]) -> dict[str, Any]:
        try:
            control.before_tool(name)
            result = await handler(args)
        except (Stop, Shutdown) as stop:
            control.hold(stop)
            return _error("STOPPED", "実行を止めます")
        except ToolError as error:
            if error.code in STOPPING:
                detail = error.message if error.code == "FILE_UNREADABLE" else None
                control.hold(Stop(error.code, detail, error.document_id))
            message = masker.mask(error.message) if masker is not None else error.message
            return _error(error.code, message)
        if isinstance(result, dict) and isinstance(result.get("image"), bytes):
            data = base64.b64encode(result["image"]).decode("ascii")
            return {
                "content": [
                    {"type": "image", "data": data, "mimeType": "image/png"},
                    {"type": "text", "text": f"page {result['page']}"},
                ]
            }
        return _text(result)

    return run


def _sync(fn: Callable[..., Any]) -> Callable[..., Awaitable[Any]]:
    async def run(*args: Any) -> Any:
        return fn(*args)

    return run


RESTORING = {"save_rows", "correct_item"}  # TOOL-10 は保存の前に伏せ字を元に戻す（R-18-4）


def _restoring(masker: Masker, handler: Handler) -> Handler:
    async def run(args: dict[str, Any]) -> Any:
        return await handler(masker.restore_json(args))

    return run


def build_tools(
    role: str,
    ctx: RunContext,
    control: RunControl,
    harness: Harness | None = None,
    masker: Masker | None = None,
) -> list[SdkMcpTool[Any]]:
    """role は orchestrator / extractor / rereader。"""
    c = ctx
    defs: dict[str, tuple[str, dict[str, Any], Handler]] = {
        # TOOL-01
        "list_documents": (
            "その実行の書類の一覧（doc_id・形式・ページ数・シート名・読込状態）を返す",
            _schema({}),
            lambda a: _sync(list_documents)(c),
        ),
        # TOOL-02
        "read_xlsx": (
            ".xlsx の値の入ったセルを、シート名とセル番地つきで返す。sheet と range で絞れる",
            _schema(
                {
                    "doc_id": {"type": "string"},
                    "sheet": {"type": ["string", "null"]},
                    "range": {"type": ["string", "null"]},
                },
                ["doc_id"],
            ),
            lambda a: _sync(read_xlsx)(c, a["doc_id"], a.get("sheet"), a.get("range")),
        ),
        # TOOL-03
        "read_pdf_text": (
            "PDF のページのテキストと文字数（空白を除く）を返す。"
            "1 回 10 ページまで、ページは 1 から",
            _schema(
                {
                    "doc_id": {"type": "string"},
                    "page_from": {"type": "integer"},
                    "page_to": {"type": "integer"},
                },
                ["doc_id", "page_from", "page_to"],
            ),
            lambda a: _sync(read_pdf_text)(c, a["doc_id"], a["page_from"], a["page_to"]),
        ),
        # TOOL-04
        "read_pdf_page_image": (
            "文字の無いページ（char_count が少ないページ）だけを画像（長辺 2000px）で返す",
            _schema(
                {"doc_id": {"type": "string"}, "page": {"type": "integer"}}, ["doc_id", "page"]
            ),
            lambda a: _sync(read_pdf_page_image)(c, a["doc_id"], a["page"]),
        ),
        # TOOL-05
        "expand_eml": (
            ".eml の本文を行番号つきで返し、添付を書類の一覧に足す（対応しない添付はスキップ）",
            _schema({"doc_id": {"type": "string"}}, ["doc_id"]),
            lambda a: _sync(expand_eml)(c, a["doc_id"]),
        ),
        # TOOL-06
        "look_up_standard": (
            "同梱の 4 規格の表で、規格・寸法・グレードの組み合わせがあるかを返す",
            _schema(
                {
                    "standard": {"type": "string"},
                    "od_mm": {"type": ["string", "null"]},
                    "wt_mm": {"type": ["string", "null"]},
                    "grade": {"type": ["string", "null"]},
                },
                ["standard"],
            ),
            lambda a: _sync(look_up_standard)(
                c.engine, a["standard"], a.get("od_mm"), a.get("wt_mm"), a.get("grade")
            ),
        ),
        # TOOL-07
        "convert_unit": (
            "外径・肉厚・長さを mm（小数第 2 位まで）にする。SRL・DRL は記号のまま",
            _schema(
                {
                    "value": {"type": "string"},
                    "unit": {"enum": ["inch", "mm", "m", "ft"]},
                    "kind": {"enum": ["od", "wt", "len"]},
                },
                ["value", "unit", "kind"],
            ),
            lambda a: _sync(convert_unit)(a["value"], a["unit"], a["kind"]),
        ),
        # TOOL-08
        "normalize_delivery": (
            "納期を YYYY-MM-DD か ARO {n} weeks にそろえる。できなければ null と理由",
            _schema({"text": {"type": "string"}}, ["text"]),
            lambda a: _sync(normalize_delivery)(a["text"]),
        ),
        # TOOL-09
        "validate": (
            "作業領域の全品目行に仕様の検証をかけ、判定と未解消の件数を返す",
            _schema({"row_ids": {"type": ["array", "null"], "items": {"type": "string"}}}),
            lambda a: _sync(validate_workspace)(c, a.get("row_ids")),
        ),
        # TOOL-10 extract
        "save_rows": (
            "書類 1 つから読んだ品目行を作業領域に足す（200 行を超えると ROW_LIMIT）",
            _schema(
                {
                    "doc_id": {"type": "string"},
                    "rows": {"type": "array", "items": {"type": "object"}},
                },
                ["doc_id", "rows"],
            ),
            lambda a: _sync(extract_rows)(c, a["doc_id"], a["rows"]),
        ),
        # TOOL-10 correct
        "correct_item": (
            "自己修正で 1 項目の値を直す。原本の該当箇所の引用元が要る（無ければ SOURCE_REQUIRED）",
            _schema(
                {
                    "row_id": {"type": "string"},
                    "item": {"type": "string"},
                    "new_value": {"type": "string"},
                    "source": SOURCE,
                    "reason": {"type": "string"},
                },
                ["row_id", "item", "new_value", "reason"],
            ),
            lambda a: _sync(correct_item)(
                c, a["row_id"], a["item"], a["new_value"], a.get("source"), a["reason"]
            ),
        ),
        # TOOL-10 mark_document
        "mark_document": (
            "書類の読込状態を書く（読込中 → 読込済）",
            _schema(
                {"doc_id": {"type": "string"}, "status": {"enum": ["読込済", "読込失敗"]}},
                ["doc_id", "status"],
            ),
            lambda a: _sync(mark_document)(c, a["doc_id"], a["status"]),
        ),
        # TOOL-11
        "report_progress": (
            "段階と件数を報告する（S-03 の進捗）",
            _schema(
                {
                    "phase": {"enum": ["読み込み", "抽出", "検証", "自己修正"]},
                    "docs_done": {"type": "integer"},
                    "docs_total": {"type": "integer"},
                    "rows": {"type": "integer"},
                    "warn": {"type": "integer"},
                    "check": {"type": "integer"},
                    "refine_round": {"type": "integer"},
                },
                ["phase", "docs_done", "docs_total", "rows", "warn", "check", "refine_round"],
            ),
            lambda a: _sync(report_progress)(
                c,
                a["phase"],
                a["docs_done"],
                a["docs_total"],
                a["rows"],
                a["warn"],
                a["check"],
                a["refine_round"],
            ),
        ),
        # TOOL-12
        "finish": (
            "完了条件 (i)〜(v) を確かめて終える。満たさなければ unmet を返す",
            _schema({}),
            lambda a: _sync(finish_run)(c),
        ),
    }
    if harness is not None:
        defs["extract_documents"] = (  # TOOL-13
            "未読込の書類の抽出を、書類ごとの抽出サブエージェントに頼む（同時 4 つまで）",
            _schema(
                {"doc_ids": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
                ["doc_ids"],
            ),
            lambda a: harness.extract_documents(a["doc_ids"]),
        )
        defs["refine_once"] = (  # TOOL-14
            "未解消の項目を再読サブエージェントに読み直させる（自己修正の 1 巡。2 巡まで）",
            _schema({}),
            lambda a: harness.refine_once(),
        )
    names = ROLE_TOOLS[role]
    return [
        SdkMcpTool(
            name=n,
            description=defs[n][0],
            input_schema=defs[n][1],
            handler=_wrap(
                n,
                control,
                _restoring(masker, defs[n][2])
                if masker is not None and n in RESTORING
                else defs[n][2],
                masker,
            ),
        )
        for n in names
    ]


ROLE_TOOLS = {
    "orchestrator": [
        "list_documents",
        "expand_eml",
        "validate",
        "mark_document",
        "report_progress",
        "finish",
        "extract_documents",
        "refine_once",
    ],
    "extractor": [
        "read_xlsx",
        "read_pdf_text",
        "read_pdf_page_image",
        "convert_unit",
        "normalize_delivery",
        "save_rows",
        "mark_document",
    ],
    "rereader": [
        "read_xlsx",
        "read_pdf_text",
        "read_pdf_page_image",
        "look_up_standard",
        "convert_unit",
        "normalize_delivery",
        "correct_item",
    ],
}
