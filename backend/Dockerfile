# backend（08-infrastructure.md §1）。uv の入れ方: https://docs.astral.sh/uv/guides/integration/docker/
FROM python:3.15.2-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /uvx /bin/

ENV UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# リポジトリと同じ並び（<根>/backend）にして、TRACE_DIR=backend/traces を根から解決する
WORKDIR /workspace/backend

# 検査とテストもこのコンテナで流す（SPEC.md Commands）ので、dev の依存も入れる。
# venv は /opt/venv に置き、ソースのバインドマウントで隠れないようにする
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    UV_COMPILE_BYTECODE=1 uv sync --locked --no-install-project

COPY . /workspace/backend

EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "app.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000"]
