# checks: commit-gate（pre-commit-tests.sh）と stop-verify（stop-verify.sh）が共有する検査の一覧。
#
# 使い方: source してから run_side backend / run_side frontend を呼ぶ。
# - 通れば 0 を返す
# - 落ちれば 1 を返し、CHECK_REPORT に「失敗した検査の名前と出力の末尾」を入れる
# 呼ぶ側は、プロジェクトの根（CLAUDE_PROJECT_DIR）に cd してから呼ぶこと。
# 決まりの説明は .claude/rules/commit-gate.md。

CHECK_REPORT=""

_run_check() {
  local name=$1
  shift
  local log
  log=$(mktemp)
  if "$@" >"$log" 2>&1; then
    rm -f "$log"
    return 0
  fi
  CHECK_REPORT=$(printf '「%s」が失敗しました。\n--- 出力の末尾 ---\n%s' "$name" "$(tail -n 40 "$log")")
  rm -f "$log"
  return 1
}

_backend_running() {
  docker compose ps --status running --services 2>/dev/null | grep -qx backend
}

run_side() {
  CHECK_REPORT=""
  case "$1" in
  backend)
    if ! _backend_running; then
      CHECK_REPORT="backend のコンテナが動いていないため検査できません。docker compose up -d で起動してください"
      return 1
    fi
    _run_check "backend: ruff format --check" docker compose exec -T backend uv run ruff format --check . &&
      _run_check "backend: ruff check" docker compose exec -T backend uv run ruff check . &&
      _run_check "backend: mypy" docker compose exec -T backend uv run mypy app &&
      _run_check "backend: pytest tests/unit" docker compose exec -T backend uv run pytest tests/unit -q &&
      _run_check "backend: pytest tests/eval -m stub" docker compose exec -T backend uv run pytest tests/eval -m stub -q
    ;;
  frontend)
    _run_check "frontend: format:check" npm --prefix frontend run format:check &&
      _run_check "frontend: lint" npm --prefix frontend run lint &&
      _run_check "frontend: typecheck" npm --prefix frontend run typecheck &&
      _run_check "frontend: test" npm --prefix frontend run test
    ;;
  *)
    CHECK_REPORT="知らない側です: $1"
    return 1
    ;;
  esac
}
