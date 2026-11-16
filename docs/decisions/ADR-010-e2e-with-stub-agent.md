# ADR-010: E2E は compose の上書きでスタブのエージェントの backend を立て、Chrome だけで流す

## Status
Accepted

## Date
2026-11-16

## Context
Task 33 の E2E（TC-144）は「LLM はサンプル 5 の結果を返すスタブ」で、Docker で動くアプリに対して J-01 を端から端まで流す。しかし 08-infrastructure.md と SPEC.md には、backend をスタブのエージェントで起動する方法が無かった。開発用の DB の上で流すと開発中のデータが混ざり、TC-144 の「S-05 で集計に 1 件」を確かめられない。

TC-109 は E2E を Chrome と Edge（Playwright の msedge チャネル）で流す。WSL の Linux に Microsoft Edge を入れるには管理者の権限（sudo）が要る。

## Decision
1. `docker-compose.e2e.yml`（上書き）を足す。backend の起動コマンドを、テストのコードの入口 `tests/e2e/serve.py` の `app_factory` に差し替える。入口は本物の AG-01 を組み立て、LLM だけを評価・スタブと同じスクリプト（`tests/helpers/stub_scripts.py`、サンプルの書類を読んで保存する）に差し替える。マイグレーションと JOB-02 は本番の入口と同じ
2. E2E は別のプロジェクト名 `salt2-e2e` で立ち上げ、ボリュームを分けて空の DB から始める。frontend は 3100 番で開け（`ports: !override`）、開発用の 3000 番と重ねない。backend の APP_ORIGIN（Origin の確認）も `http://localhost:3100` にする。終わったら `down -v` で E2E のボリュームを消す
3. 本番のコードにはスタブへの切り替えを入れない
4. TC-109 は Chrome だけで流し、Edge は未確認と記録する（利用者の判断）。Edge も Chromium 系なので、描画と操作の差は小さいと見込む

## Alternatives Considered

### 設定（例: AGENT_MODE=stub）で本番の backend をスタブに切り替える
- Pros: compose の上書きが要らない
- Cons: 本番のコードにスタブの経路が入り、設定の間違いで本番がスタブで動く危険がある
- Rejected: 利用者の判断（2026-11-16）

### 実 API で流す
- Pros: 本物のエージェントの動きも通しで確かめられる
- Cons: 費用がかかり、結果が毎回少し変わるので、手順の値を決め打ちできない
- Rejected: 利用者の判断（2026-11-16）。実 API の通しは評価・実API（EVAL-01〜05）で行っている

### Edge を WSL に入れて両方で流す
- Pros: TC-109 を設計どおりに満たせる
- Cons: sudo での導入が要る
- Rejected: 利用者の判断（2026-11-16）。Edge での確認は未確認として残す

## Consequences
- E2E は `docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build` のあと `E2E_BASE_URL=http://localhost:3100 npm --prefix frontend run e2e` で流す（SPEC.md Commands、08 §5）
- TC-109 は「Chrome で Pass、Edge は未確認」と記録する。N-13 の Edge の対応は確かめていないまま残る

## References
- https://docs.docker.com/reference/compose-file/merge/ （`!override`、Docker Compose v5.5.1）
