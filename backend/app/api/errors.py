"""共通エラー形式（07-api-ipo.md 冒頭とエラーコード一覧）。ここに無いコードは返さない。

{ "error": { "code": "E-…", "message": "<画面にそのまま出せる日本語>", "details": [...] } }
message は 04-screens.md の共通のエラー表示の文言。
"""

from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging import log

MESSAGES = {
    "E-UNAUTHORIZED": "ログインの有効期間（8 時間）が切れました。もう一度ログインしてください",
    "E-FORBIDDEN": "操作を受け付けられませんでした。画面を読み込み直してください",
    "E-NOT-FOUND": "対象が見つかりません（削除された可能性があります）",
    "E-STALE": "他の人が先に変更しました。画面を読み込み直してください",
    "E-RUN-LIMIT": (
        "同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください"
    ),
    "E-INTERNAL": "保存できませんでした。もう一度お試しください",
    "E-VALIDATION": "入力の内容を確かめてください",
}

# 操作ごとの文言（07-api-ipo.md 各操作の Output（エラー）の表）。キーは (メソッド, ルートのパス)
VALIDATION_MESSAGES: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/sessions"): "ユーザー名とパスワードを入力してください",
}
INTERNAL_MESSAGES: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/sessions"): "ログインできませんでした。もう一度お試しください",
    (
        "GET",
        "/api/v1/cases/{case_id}/versions/latest/excel",
    ): "Excel を作れませんでした。もう一度お試しください",
}


def route_key(request: Request) -> tuple[str, str]:
    route = request.scope.get("route")
    path = getattr(route, "path", request.url.path)
    return request.method, str(path)


STATUS = {
    "E-VALIDATION": 400,
    "E-LOGIN-FAILED": 401,
    "E-UNAUTHORIZED": 401,
    "E-FORBIDDEN": 403,
    "E-NOT-FOUND": 404,
    "E-STALE": 409,
    "E-STATE": 409,
    "E-DUPLICATE-NAME": 409,
    "E-RUN-LIMIT": 409,
    "E-TOO-MANY-FILES": 409,
    "E-FILE-TOO-LARGE": 413,
    "E-UNSUPPORTED-FILE": 415,
    "E-INTERNAL": 500,
}


@dataclass
class ApiError(Exception):
    code: str
    message: str = ""
    details: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.code not in STATUS:
            raise ValueError(f"エラーコード一覧に無いコード: {self.code}")
        if not self.message:
            self.message = MESSAGES[self.code]


def error_body(code: str, message: str, details: list[dict[str, str]]) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


def error_response(error: ApiError) -> JSONResponse:
    return JSONResponse(
        status_code=STATUS[error.code],
        content=error_body(error.code, error.message, error.details),
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def on_api_error(request: Request, error: ApiError) -> JSONResponse:
        return error_response(error)

    @app.exception_handler(RequestValidationError)
    async def on_validation(request: Request, error: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in item["loc"][1:]),
                "rule": "",
                "message": MESSAGES["E-VALIDATION"],
            }
            for item in error.errors()
        ]
        message = VALIDATION_MESSAGES.get(route_key(request), MESSAGES["E-VALIDATION"])
        return error_response(ApiError("E-VALIDATION", message, details))

    @app.exception_handler(StarletteHTTPException)
    async def on_http(request: Request, error: StarletteHTTPException) -> JSONResponse:
        code = "E-NOT-FOUND" if error.status_code == 404 else "E-VALIDATION"
        return error_response(ApiError(code))

    @app.exception_handler(Exception)
    async def on_unexpected(request: Request, error: Exception) -> JSONResponse:
        log(
            "error",
            "予期しない失敗",
            request_id=getattr(request.state, "request_id", None),
            error=type(error).__name__,
        )
        message = INTERNAL_MESSAGES.get(route_key(request), MESSAGES["E-INTERNAL"])
        return error_response(ApiError("E-INTERNAL", message))
