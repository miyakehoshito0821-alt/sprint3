# コミットの前の検査（commit-gate）

`git commit` の前に、ステージした変更の側の検査をすべて流し、通ってからコミットする。

## 何を流すか

| ステージした変更 | 流す検査 |
|---|---|
| `backend/` | `docker compose exec backend uv run ruff format --check .`、`ruff check .`、`mypy app`、`pytest tests/unit`、`pytest tests/eval -m stub` |
| `frontend/` | `npm --prefix frontend run format:check`、`lint`、`typecheck`、`test` |
| 文書だけ（`docs/`・`tasks/` など） | なし |

結合テスト `docker compose exec backend uv run pytest tests/integration`（約 2 分半）は、コミットのフックでは流さない。backend の API・DB・エージェントを変えたときは、コミットの前に自分で流す。

## なぜ

- 「テストを通さずに完了と報告する・コミットする」ことを防ぐため。完了の報告は、流した検査とその結果を添えて行う
- この決まりは `.claude/hooks/pre-commit-tests.sh`（PreToolUse フック）でも機械的に強制している。フックに止められたら、それは失敗の知らせであって、迂回する対象ではない

## 完了の報告

- 「完了」「できました」と報告するときは、流した検査とその結果を添える
- 応答を終えるたびに `.claude/hooks/stop-verify.sh`（Stop フック）が、backend／frontend の未コミットの変更が検査済みかを確かめる。検査が落ちていると、終わらずに続けさせられる。そのときはテストを弱めずに直す
- 2 回目も落ちたままなら Stop フックは終わらせるが、利用者に警告が出る。直せなかったことを隠さず、失敗の出力を見せて相談する

## 失敗したら

- テストを消す・skip する・期待値を弱めて通さない。コードを直す
- `git commit --no-verify` や `-n` は使わない（権限で拒否してある）
- 直せない・原因が分からないときは、止まって利用者に失敗の出力を見せて相談する
