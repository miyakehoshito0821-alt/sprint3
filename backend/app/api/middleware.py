"""全操作に効く守りと記録（07-api-ipo.md 冒頭、08-infrastructure.md §3・§7）。

- GET 以外: Origin（無ければ Referer）のオリジンが APP_ORIGIN と一致すること（失敗 → E-FORBIDDEN）
- GET 以外: 本文は application/json（書類の追加だけ multipart/form-data）。それ以外 → E-VALIDATION
- API の 1 回ごとに request_id を振り、1 行の JSON でログに出す（本文は書かない）
"""

import time
import uuid
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import Request, Response

from app.api.errors import INTERNAL_MESSAGES, MESSAGES, ApiError, error_response, route_key
from app.logging import log

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
ALLOWED_CONTENT_TYPES = {"application/json", "multipart/form-data"}


def request_origin(request: Request) -> str | None:
    origin = request.headers.get("origin")
    if origin:
        return origin
    referer = request.headers.get("referer")
    if referer:
        parts = urlsplit(referer)
        return f"{parts.scheme}://{parts.netloc}"
    return None


def body_is_acceptable(request: Request) -> bool:
    content_type = request.headers.get("content-type")
    if content_type is None:
        has_body = request.headers.get("content-length", "0") != "0" or (
            "transfer-encoding" in request.headers
        )
        return not has_body
    return content_type.split(";")[0].strip().lower() in ALLOWED_CONTENT_TYPES


def make_guard(
    app_origin: str,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def guard(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()

        response: Response
        if request.method not in SAFE_METHODS and request_origin(request) != app_origin:
            response = error_response(ApiError("E-FORBIDDEN"))
        elif request.method not in SAFE_METHODS and not body_is_acceptable(request):
            response = error_response(ApiError("E-VALIDATION"))
        else:
            try:
                response = await call_next(request)
            except Exception as error:  # 予期しない失敗は共通形式の E-INTERNAL にする（TC-091）
                log("error", "予期しない失敗", request_id=request_id, error=type(error).__name__)
                message = INTERNAL_MESSAGES.get(route_key(request), MESSAGES["E-INTERNAL"])
                response = error_response(ApiError("E-INTERNAL", message))

        log(
            "info",
            "request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        response.headers["X-Request-Id"] = request_id
        return response

    return guard
