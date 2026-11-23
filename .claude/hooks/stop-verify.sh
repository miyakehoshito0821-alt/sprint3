#!/usr/bin/env bash
# stop-verify: Claude が応答を終えるたびに、backend／frontend の未コミットの変更が検査済みかを確かめる（Stop フック）。
#
# - 側（backend／frontend）ごとに、変更の指紋（git diff HEAD と未追跡のファイルの中身の sha256）を作る
# - 変更が無い側、指紋が「前回検査が通った指紋」（.claude/.state/verified-<側>）と同じ側は飛ばす
# - 残った側の検査を流し（.claude/hooks/lib/checks.sh）、通った側は指紋を記録する
# - 落ちたら:
#     1 回目（stop_hook_active が false）: {"decision":"block","reason":…} を返し、Claude に続けさせる
#     2 回目（stop_hook_active が true）: 終わらせ、systemMessage で利用者に警告を出す（空回りさせない）
#
# 止め方と stop_hook_active・systemMessage の決まり: https://code.claude.com/docs/en/hooks（Stop）
# 決まりの説明は .claude/rules/commit-gate.md。

set -u

if ! command -v jq >/dev/null 2>&1; then
  echo '{"systemMessage":"stop-verify: jq が見つからないため、完了の前の検査ができませんでした"}'
  exit 0
fi

active=$(jq -r '.stop_hook_active // false')

cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0

state=".claude/.state"
mkdir -p "$state"

# shellcheck source=lib/checks.sh
. "$(dirname "$0")/lib/checks.sh"

fingerprint() {
  local side=$1
  {
    git diff HEAD -- "$side"
    git ls-files -o --exclude-standard -z -- "$side" | xargs -0 -r sha256sum
  } | sha256sum | cut -d' ' -f1
}

has_changes() {
  local side=$1
  ! git diff HEAD --quiet -- "$side" || [ -n "$(git ls-files -o --exclude-standard -- "$side")" ]
}

failed=""
for side in backend frontend; do
  has_changes "$side" || continue
  fp=$(fingerprint "$side")
  [ "$(cat "$state/verified-$side" 2>/dev/null)" = "$fp" ] && continue
  if run_side "$side"; then
    printf '%s\n' "$fp" >"$state/verified-$side"
  else
    failed=$(printf '%s\n%s' "$failed" "$CHECK_REPORT")
  fi
done

[ -z "$failed" ] && exit 0

if [ "$active" = "true" ]; then
  jq -n --arg msg "stop-verify: 検査が失敗したまま止まりました。完了とは扱わないでください。$failed" \
    '{systemMessage: $msg}'
  exit 0
fi

jq -n --arg reason "stop-verify: 未コミットの変更の検査が通っていないため、まだ完了にできません。テストを弱めず、コードを直してから終えてください（.claude/rules/commit-gate.md）。直せないときは、失敗の出力を利用者に見せて相談してください。$failed" \
  '{decision: "block", reason: $reason}'
exit 0
