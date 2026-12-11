# 引合書整理エージェント（salt2_sprint3）

**形式がばらばらな引合書類を AI エージェントが読み、品目の表にまとめて仕様を検証する書類処理パイプライン。**
SALT2 ブートキャンプ Sprint 3 の作品です。

顧客から届いた引合書の書類一式（.xlsx・文字の PDF・スキャン PDF・.eml）を、LLM のエージェントが読んで品目の表（Item List）にまとめ、仕様を検証します。引合担当は、引用元と照らして確かめ・直し、確定して Excel で出力します。

## 何を解決するか

鋼管の引合（見積依頼）が月55件（繁忙期80件）届き、1件に約4時間かかっていました。担当3名の手が回らず、3営業日以内の回答率は約8割まで下がっていました。外径と肉厚の取り違えによる手配ミスも起きていました。
目標は、1件あたりの作業を 4時間から 1時間以内にし、転記ミスによる見積の誤りを確定前に全件見つけることです（[要求定義書](docs/design/01-request.md) §0）。

## 設計のポイント

- **エージェントの構成**: Claude Agent SDK のエージェントが、書類の種類ごとのツール（Excel・PDF のテキスト・PDF のページ画像・.eml の展開）で読み取る。書類ごとの抽出と、未解消の項目の読み直し（自己修正）はサブエージェントに任せる。抽出した値は、同梱の4規格の表（API 5L・ASTM A106・ASTM A53・JIS G3454）で検証する。社外秘の値は、LLM に渡す前に伏せ字にする（[03-agent.md](docs/design/03-agent.md)、[ADR-004](docs/decisions/ADR-004-agent-architecture.md)・[ADR-008](docs/decisions/ADR-008-subagents-launched-by-harness.md)）
- **論文にもとづく改善の仕組み**: 担当者の手修正を「元の値・直した値・項目名・書類の種類・取引先の区分」として構造化して残し、以後の抽出のプロンプトに例と制約として足す。論文 MADP（Gosmar & Zenezini, *A Multi-Agent Pipeline for Sustainable Document Processing with Human-in-the-Loop*, arXiv:2605.17159）の PFTFI をもとに設計した（[ADR-011](docs/decisions/ADR-011-correction-examples-and-masking.md)）
- **人が最後に確かめる**: 抽出した値には必ず引用元が付き、画面で原本と照らして直してから確定する。AI の抽出は 9 割合っていればよく、残りは人の確認で直す
- **検証できる作り**: 実行ごとのトレース（ツールの呼び出し・戻り値）を JSONL に残す。架空の5案件の正解データで、抽出の一致率（目標 90%以上）を測る評価テストがある。E2E ではエージェントをスタブに差し替える（[ADR-010](docs/decisions/ADR-010-e2e-with-stub-agent.md)）

## 技術スタック

- **frontend**: Next.js（App Router）・TypeScript・Tailwind CSS・shadcn/ui
- **backend**: Python・FastAPI・SQLAlchemy・Alembic、openpyxl・pypdfium2
- **agent**: Claude Agent SDK（Python）、`claude-sonnet-5-5`
- **DB**: PostgreSQL
- **テスト**: pytest（単体・結合・評価）、Vitest・Testing Library、Playwright
- **実行**: Docker Compose（frontend / backend / db の3コンテナ）

サンプルの書類（[backend/tests/fixtures/](backend/tests/fixtures/)）は、[generate.py](backend/tests/fixtures/generate.py) で作った架空の顧客・案件です。

## 設計書

- 何を・なぜ作るか: [docs/design/01-request.md](docs/design/01-request.md)
- 仕様の要約・技術スタック・コマンド: [SPEC.md](SPEC.md)
- 設計書の索引と、設計書どうしのつながり: [docs/design/README.md](docs/design/README.md)
- 設計の判断の記録: [docs/decisions/](docs/decisions/)

ローカルの Docker だけで動きます（クラウドや CI は使いません）。

## 必要なもの

- Docker（Docker Compose v2 以降）
- Anthropic Claude API の鍵（社内承認済みの、入力が学習に使われない契約のもの）
- E2E を流すときだけ: ホストの Node.js と npm（`frontend/` で `npm ci` と `npx playwright install chromium`）

## 起動（08-infrastructure.md §5）

1. 設定ファイルを作り、本当の値を入れる（`.env` は Git に入れません）

   ```
   cp .env.example .env
   ```

   少なくとも `ANTHROPIC_API_KEY`、`POSTGRES_PASSWORD`（と、それに合わせた `DATABASE_URL`）、初期データの利用者 3 名の `SEED_USER_n_PASSWORD` を、自分の値に変えてください。どれか 1 つでも欠けていると、backend は欠けた変数名をログに出して起動しません。

2. 起動する

   ```
   docker compose up --build
   ```

   db が受け付けるのを待ち、backend がマイグレーションと初期データ（利用者 3 名・規格表）を当ててから、frontend が開きます。

3. ブラウザで http://localhost:3000 を開き、`.env` の `SEED_USER_1_LOGIN` と `SEED_USER_1_PASSWORD` でログインする

ホストに開くのは frontend の 3000 番だけです。backend（8000）と db（5432）には、ホストからつながりません。

## 停止・更新・ロールバック

| 操作 | コマンド |
|------|---------|
| 停止 | `docker compose down`（データは残ります。`-v` は付けない） |
| 更新 | `docker compose down` → 新しいコミットを取り込む → `docker compose up --build`（新しいマイグレーションは起動時に当たります） |
| ロールバック | 動いているうちに `docker compose exec backend uv run alembic downgrade -1` → `docker compose down` → 1 つ前のコミットに戻す → `docker compose up --build` |

データを消す・形を変えるマイグレーションは戻せないことがあるので、その前に手でバックアップを取ってください（08 §6）。

## 起動後の確かめ（08 §8）

| # | 確認 | 期待 |
|---|------|------|
| 1 | http://localhost:3000 を開く | ログイン画面が出る |
| 2 | 初期データの利用者でログインする | 案件一覧に移る |
| 3 | 案件一覧が出る | 一覧が出る |
| 4 | ホストから `localhost:8000`・`localhost:5432` につなぐ | つながらない |
| 5 | サンプル 1（`backend/tests/fixtures/samples/01/`）で案件を作り、実行する | 確認中になり、件数が出る（実際の Claude API を呼ぶので、少し費用がかかります） |

## 検査とテスト

コマンドの一覧は [SPEC.md の Commands](SPEC.md) にあります。backend の検査とテストは、backend のコンテナの中で流します（先に `docker compose up -d --build`）。

- backend: 整形・lint・型・単体・結合・評価（スタブ）
- frontend: 整形・lint・型・部品テスト・ビルド
- 評価（実 API）: `docker compose exec backend uv run pytest tests/eval -m real_api`。実際の Claude API を呼ぶので費用がかかります（1 回 $1〜2 程度の見込み）
- E2E: LLM をスタブにした backend を、開発用とは別に立てて流します（ADR-010）

  ```
  docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build
  E2E_BASE_URL=http://localhost:3100 npm --prefix frontend run e2e
  docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml down -v
  ```

## 主な置き場所

| 場所 | 中身 |
|------|------|
| `backend/app/` | FastAPI の API、エージェント（Claude Agent SDK）、検証の規則 |
| `backend/traces/{run_id}.jsonl` | エージェントの実行ごとのトレース（ツールの呼び出し・戻り値・思考の要約） |
| `frontend/src/` | Next.js の画面 |
| `docs/design/mocks/screens.html` | 合意した画面のモック（見た目の正） |
