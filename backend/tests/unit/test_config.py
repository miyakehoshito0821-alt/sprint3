"""08-infrastructure.md §5 起動の手順 1: .env が .env.example の全変数を持つことを確かめる。"""

from pathlib import Path

import pytest

from app.config import MissingSettingsError, load_settings, required_names

EXAMPLE = """\
# コメントの行は数えない
ANTHROPIC_API_KEY=sk-ant-REPLACE_ME

CLAUDE_MODEL=claude-sonnet-5-5
TRACE_DIR=backend/traces
"""


def write_example(tmp_path: Path) -> Path:
    path = tmp_path / ".env.example"
    path.write_text(EXAMPLE, encoding="utf-8")
    return path


def test_required_names_are_the_variables_listed_in_env_example(tmp_path: Path) -> None:
    assert required_names(write_example(tmp_path)) == [
        "ANTHROPIC_API_KEY",
        "CLAUDE_MODEL",
        "TRACE_DIR",
    ]


def test_load_settings_returns_values_when_every_variable_is_set(tmp_path: Path) -> None:
    env = {
        "ANTHROPIC_API_KEY": "k",
        "CLAUDE_MODEL": "claude-sonnet-5-5",
        "TRACE_DIR": "backend/traces",
    }
    settings = load_settings(write_example(tmp_path), env)
    assert settings["CLAUDE_MODEL"] == "claude-sonnet-5-5"


def test_load_settings_refuses_to_start_and_names_every_missing_variable(tmp_path: Path) -> None:
    env = {"CLAUDE_MODEL": "claude-sonnet-5-5"}
    with pytest.raises(MissingSettingsError) as excinfo:
        load_settings(write_example(tmp_path), env)
    assert excinfo.value.missing == ["ANTHROPIC_API_KEY", "TRACE_DIR"]
    assert "ANTHROPIC_API_KEY" in str(excinfo.value)


def test_an_empty_value_counts_as_missing(tmp_path: Path) -> None:
    env = {"ANTHROPIC_API_KEY": "", "CLAUDE_MODEL": "m", "TRACE_DIR": "t"}
    with pytest.raises(MissingSettingsError) as excinfo:
        load_settings(write_example(tmp_path), env)
    assert excinfo.value.missing == ["ANTHROPIC_API_KEY"]
