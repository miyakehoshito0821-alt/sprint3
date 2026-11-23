#!/usr/bin/env bash
# pre-commit-tests: Claude が git commit を呼ぶ前に、ステージした側の検査を流す（PreToolUse フック）。
#
# - 標準入力の JSON の tool_input.command に git commit が無ければ、何もせず通す（終了 0）
# - ステージしたファイルを backend/・frontend/ に分け、その側の検査を順に流す
# - どれか 1 つでも失敗したら、検査の名前と出力の末尾を標準エラーに出して終了 2（呼び出しを止める）
# - 検査できない（コンテナが動いていない・jq が無い）ときも止める（通さない）
#
# 終了 2 の標準エラーは Claude に伝わる（https://code.claude.com/docs/en/hooks）。
# 決まりの説明は .claude/rules/commit-gate.md。

set -u

block() {
  echo "pre-commit-tests: $1" >&2
  exit 2
}

command -v jq >/dev/null 2>&1 || block "jq が見つからないため検査できません。jq を入れてからコミットしてください"

cmd=$(jq -r '.tool_input.command // ""')

# git commit を含む呼び出しだけを検査する（git の後にオプションが挟まる形も含む）
if ! printf '%s' "$cmd" | grep -Eq '(^|[^[:alnum:]_-])git([[:space:]]+-[^[:space:]]+([[:space:]]+[^-[:space:]][^[:space:]]*)?)*[[:space:]]+commit([[:space:]]|$)'; then
  exit 0
fi

cd "${CLAUDE_PROJECT_DIR:-.}" || block "プロジェクトのディレクトリに移れません"

files=$(git diff --cached --name-only)
# -a / --all / -am のように、コミットの時に追跡中の変更も入れる形なら、それも対象にする
if printf '%s' "$cmd" | grep -Eq '[[:space:]](-[a-zA-Z]*a[a-zA-Z]*|--all)([[:space:]]|$)'; then
  files=$(printf '%s\n%s' "$files" "$(git diff --name-only)")
fi

has_backend=0
has_frontend=0
printf '%s\n' "$files" | grep -q '^backend/' && has_backend=1
printf '%s\n' "$files" | grep -q '^frontend/' && has_frontend=1

if [ "$has_backend" -eq 0 ] && [ "$has_frontend" -eq 0 ]; then
  exit 0 # 文書だけのコミット
fi

log=$(mktemp)
trap 'rm -f "$log"' EXIT

run() {
  local name=$1
  shift
  if ! "$@" >"$log" 2>&1; then
    {
      echo "pre-commit-tests: 「$name」が失敗したため、コミットを止めました。"
      echo "テストを弱めず、コードを直してから、もう一度コミットしてください（.claude/rules/commit-gate.md）。"
      echo "--- 出力の末尾 ---"
      tail -n 40 "$log"
    } >&2
    exit 2
  fi
}

if [ "$has_backend" -eq 1 ]; then
  docker compose ps --status running --services 2>/dev/null | grep -qx backend ||
    block "backend のコンテナが動いていないため検査できません。docker compose up -d で起動してからコミットしてください"
  run "backend: ruff format --check" docker compose exec -T backend uv run ruff format --check .
  run "backend: ruff check" docker compose exec -T backend uv run ruff check .
  run "backend: mypy" docker compose exec -T backend uv run mypy app
  run "backend: pytest tests/unit" docker compose exec -T backend uv run pytest tests/unit -q
  run "backend: pytest tests/eval -m stub" docker compose exec -T backend uv run pytest tests/eval -m stub -q
fi

if [ "$has_frontend" -eq 1 ]; then
  run "frontend: format:check" npm --prefix frontend run format:check
  run "frontend: lint" npm --prefix frontend run lint
  run "frontend: typecheck" npm --prefix frontend run typecheck
  run "frontend: test" npm --prefix frontend run test
fi

exit 0
