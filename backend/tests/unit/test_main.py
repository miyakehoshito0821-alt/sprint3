"""08-infrastructure.md §5 起動の手順: 設定が足りなければ backend は起動しない。"""

import json
from pathlib import Path

import pytest
from fastapi import FastAPI

from app.config import MissingSettingsError
from app.main import create_app


def test_create_app_starts_when_every_variable_is_set(tmp_path: Path) -> None:
    example = tmp_path / ".env.example"
    example.write_text("DATABASE_URL=x\nAPP_ORIGIN=y\nCLAUDE_MODEL=z\n", encoding="utf-8")
    env = {
        "DATABASE_URL": "postgresql+psycopg://u:p@db:5432/x",
        "APP_ORIGIN": "http://localhost:3000",
        "CLAUDE_MODEL": "claude-sonnet-5-5",  # AG-01 を組み立てるのに使う（Task 20）
    }
    app = create_app(example_path=example, env=env)
    assert isinstance(app, FastAPI)


def test_create_app_logs_missing_names_as_one_json_line_and_refuses(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    example = tmp_path / ".env.example"
    example.write_text("CLAUDE_MODEL=x\nTRACE_DIR=y\n", encoding="utf-8")
    with pytest.raises(MissingSettingsError):
        create_app(example_path=example, env={})
    record = json.loads(capsys.readouterr().out.strip())
    assert record["level"] == "error"
    assert record["missing"] == ["CLAUDE_MODEL", "TRACE_DIR"]


def test_app_factory_checks_settings_then_migrates_to_head(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main

    calls: list[str] = []
    monkeypatch.setattr(main, "create_app", lambda: calls.append("settings") or FastAPI())
    monkeypatch.setattr(main, "upgrade_to_head", lambda url: calls.append(f"migrate {url}"))
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")
    main.app_factory()
    assert calls == ["settings", "migrate postgresql+psycopg://u:p@db:5432/x"]
