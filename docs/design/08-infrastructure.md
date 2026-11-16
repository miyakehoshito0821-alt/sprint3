# インフラ・実行環境設計書: 引合書整理エージェント

> V モデル: L4 詳細設計・インフラ・実行環境 / 確かめるもの: 起動後の疎通確認（検証設計書の前提の環境）
> 導出元: 非機能要件（02 §4）。各行がどの N- を満たすかを書く。

**実行の形**: 1 台の機械の Docker Compose で動く 3 つのコンテナ（deployed-service の変種。置き場所はローカル）
**デプロイ先・実行場所**: 開発用のローカル PC（Linux / WSL2）の Docker Compose で 1 か所だけ動かす。課題の評価・デモ・自動テスト・評価シナリオ（EVAL-01〜EVAL-12）は、受講者の開発用 PC で `docker compose up` して、ブラウザから `http://localhost:3000` で行う。3 名のアカウントは、ブラウザとシークレットウィンドウで切り替えて使う。実運用では、社内 LAN の各自の PC のブラウザから、同じ機械の IP の 3000 番につなぐ想定。外に開けるポートは 3000 だけ。クラウドへのデプロイ・外部 SaaS・自動 CI は作らない（利用者の答え、要求定義書 §6、ブートキャンプの指示）
**技術スタック**: Next.js / Tailwind CSS / shadcn/ui（フロントエンド）、FastAPI / Python、Python のパッケージ管理は uv（バックエンド）、PostgreSQL（データ）、Claude Agent SDK（Python）と Anthropic Claude API の `claude-sonnet-5-5`（エージェント）、Docker Compose（実行）。いずれも要求定義書 §6 の与件。版は土台を作るときに選び、§6 の選定した版の行とロックファイルに書く
**運用者**: 受講者（開発者）が、起動・停止・更新・手動のバックアップを行う。承認者・当番は置かない（ローカルで完結し、外から見張る仕組みを持たないため）

## 1. 構成図

```mermaid
flowchart LR
    U[ブラウザ U-01] -->|http://localhost:3000| FE[frontend: Next.js]
    FE -->|edge: /api/* を中継 http://backend:8000| BE[backend: FastAPI + JOB-01/JOB-02]
    BE -->|internal| DB[(db: PostgreSQL)]
    BE --> DOC[(document_storage)]
    BE --> TR[(trace_storage)]
    DB --- DBV[(db_data)]
    BE -->|edge: HTTPS| CL[Anthropic Claude API]
```

| コンポーネント | 役割 | 実行形態 | 対応する N- |
|--------------|------|---------|------------|
| frontend | 画面（S-00〜S-05）。ブラウザの唯一の入口。`/api/*` を backend へ中継し、ブラウザから見て同じオリジンにする（07-api-ipo.md 冒頭） | コンテナ。ホストのポート 3000 を公開 | N-02, N-07, N-13 |
| backend | API-01〜API-24 と JOB-01（エージェントの実行）・JOB-02（起動時の回復）。原本とトレースのファイルを読み書きする | コンテナ。ホストにポートを公開しない（内部のポート 8000） | N-01〜N-12 |
| db | T-01〜T-16 | コンテナ。ホストにポートを公開しない（内部のポート 5432） | N-10, N-12 |
| db_data | PostgreSQL のデータ | 名前つきボリューム | N-12 |
| document_storage | 原本の書類（.eml の添付を含む）。backend だけがつなぐ | 名前つきボリューム。backend のコンテナの `/data/documents` | N-12, GR-03 |
| trace_storage | トレース `{run_id}.jsonl`。backend だけがつなぐ | 名前つきボリューム。backend のコンテナの `backend/traces/`（アプリの根からの相対パス） | N-09, N-12 |

## 2. 環境

| ID | 環境 | 用途 | URL / 到達方法 | データ | 誰が使う |
|----|------|------|---------------|--------|---------|
| ENV-01 | ローカル（開発・評価） | 開発、自動テスト、評価シナリオ EVAL-01〜EVAL-12、デモ（検証設計書の TC を流す環境） | 開発用 PC で `docker compose up`、ブラウザで `http://localhost:3000` | 初期データ（3 名、4 規格の規格表）と、サンプル 5 案件の架空の書類。社外秘の実データは入れない | 受講者、課題の評価者 |
| ENV-02 | 社内 LAN（実運用の想定） | 引合担当 3 名の利用 | ENV-01 と同じ機械・同じ構成。各自の PC のブラウザから `http://{その機械の LAN の IP}:3000` | 実際の引合の書類（社外秘） | U-01 引合担当 3 名 |

ENV-02 は、課題の範囲では立てない。立てるときに ENV-01 と変えるのは、§4 の `APP_ORIGIN`（LAN の IP のオリジン）と、ポート 3000 を LAN に向けて開くことの 2 つだけ。LAN の中の通信は http のままになる（TLS を持たない）ことを、実運用の前提として受け入れる（ローカル完結の与件のため）。

## 3. ネットワーク・アクセス

| 項目 | 内容 | 対応する N- |
|------|------|------------|
| 公開範囲 | ホストに開けるのは frontend の 3000 番だけ。backend（8000）と db（5432）はホストに開けない | N-07, N-14 |
| ネットワーク分離 | Compose のネットワークを 2 つに分ける。`internal`（`internal: true`。外と通信できない）に backend と db、`edge`（普通のブリッジ）に frontend と backend をつなぐ。db は外と一切通信できない。frontend はポート 3000 を外から受けるために普通のネットワークに置く必要があり、外へ出る通信はネットワークでは止めない（Docker の内部のネットワークは、ほかのネットワークとの通信をすべて捨てる。https://docs.docker.com/reference/cli/docker/network/create/）。frontend のサーバーの処理は `/api/*` を `BACKEND_INTERNAL_URL` に中継するだけで、外の宛先を持たない（コードの側で守る） | N-08, N-14, GR-04 |
| 外への通信先 | 外へ通信するのは backend だけで、通信先は Anthropic Claude API（HTTPS）だけ。通信先を絞る中継サーバーは立てず、ネットワークにつながるツールを持たないコードの側（GR-04）で守り、EVAL-05 でトレースから確かめる | N-08, N-14 |
| 権限（人・サービス） | 原本は backend が読み取り専用で開く（書き込むのは書類の追加と TOOL-05 の添付の保存、消すのは書類を外す・案件の削除だけ）。db の利用者は backend の 1 つだけ | N-12, GR-03 |
| 書き込みの守り | backend は、GET 以外の操作で Origin（無ければ Referer）が `APP_ORIGIN` と一致することを確かめる（07-api-ipo.md） | N-07 |
| TLS・ドメイン・DNS | 持たない。ENV-01 は localhost、ENV-02 は LAN の IP で http | N-14 |

## 4. 設定と秘密情報（値は書かない）

値は `.env`（Git に入れない。`.gitignore` で除く）に置く。リポジトリには、名前・説明・ダミーの値だけを並べた `.env.example` を置く。

| 変数名 | 用途 | 環境ごとに異なるか | 管理場所 | 由来 |
|--------|------|-----------------|---------|------|
| ANTHROPIC_API_KEY | Claude API の鍵（社内承認済みの契約のもの）。backend だけに渡す | Yes | `.env`（秘密） | JOB-01, N-08 |
| CLAUDE_MODEL | エージェントのモデル。値は `claude-sonnet-5-5` | No | `.env.example` に既定値 | 01-request.md §6 |
| POSTGRES_DB | データベース名 | No | `.env` | T-01〜T-16 |
| POSTGRES_USER | データベースの利用者名 | No | `.env` | T-01〜T-16 |
| POSTGRES_PASSWORD | データベースのパスワード | Yes | `.env`（秘密） | T-01〜T-16 |
| DATABASE_URL | backend が db につなぐ接続文字列（上の 3 つと `db:5432` から組み立てる） | Yes | `.env`（秘密を含む） | T-01〜T-16 |
| SEED_USER_1_LOGIN / SEED_USER_1_NAME / SEED_USER_1_PASSWORD | 初期データの利用者 1 のログイン名・氏名・初期パスワード（パスワードは投入時にハッシュにする） | Yes | `.env`（PASSWORD は秘密） | 06-data-model.md §5, R-01-1 |
| SEED_USER_2_LOGIN / SEED_USER_2_NAME / SEED_USER_2_PASSWORD | 利用者 2（同上） | Yes | `.env`（PASSWORD は秘密） | 同上 |
| SEED_USER_3_LOGIN / SEED_USER_3_NAME / SEED_USER_3_PASSWORD | 利用者 3（同上） | Yes | `.env`（PASSWORD は秘密） | 同上 |
| APP_ORIGIN | Origin の確認で許すオリジン。ENV-01 は `http://localhost:3000` | Yes | `.env` | 07-api-ipo.md（書き込みの守り）, N-07 |
| BACKEND_INTERNAL_URL | frontend が `/api/*` を中継する先。値は `http://backend:8000` | No | `.env.example` に既定値 | 07-api-ipo.md（方式） |
| DOCUMENT_STORAGE_DIR | 原本の置き場所。値は `/data/documents` | No | `.env.example` に既定値 | T-04.storage_path |
| TRACE_DIR | トレースの置き場所。値は `backend/traces`（アプリの根からの相対パス） | No | `.env.example` に既定値 | R-14-1, T-07.trace_path |

エージェントの上限（ツール呼び出し 300 回、トークン 200 万、10 分、費用 $20、自己修正 2 巡、抽出サブエージェント 4 並行、同時実行 3 案件）とログインの有効期間（8 時間）は、要件で決まった値なので設定にせず、コードの定数にする（R-01-5, R-07-1, R-08-6, R-08-8, GR-06〜GR-11）。

## 5. ビルド・起動・更新・ロールバック

| 項目 | 内容 |
|------|------|
| ブランチ戦略 | `main` に直接コミットする（このリポジトリのこれまでの運用） |
| CI で走る検査 | CI は作らない（要求定義書 §6）。検査のコマンドは SPEC.md の Commands に書き、コミットの前に開発者が手で流す |
| 起動のトリガー | 開発者が `docker compose up --build` を実行する |
| 起動の手順 | 1. `.env` が `.env.example` の全変数を持つことを確かめる（足りなければ backend は起動しない） → 2. コンテナを作る → 3. db が受け付けるまで待つ → 4. backend が起動時にマイグレーションを最新まで適用する（初期データを含む） → 5. backend が JOB-02（実行中のまま残った実行を失敗にする）を行う → 6. backend が API を受け付け始める → 7. frontend が 3000 番で受け付け始める → 8. §8 の疎通確認 |
| マイグレーション適用 | Alembic。backend の起動のたびに最新まで適用する（手順 4）。論理スキーマは 06-data-model.md |
| 更新 | 1. `docker compose down`（ボリュームは消さない） → 2. 新しいコミットを取り込む → 3. `docker compose up --build`（手順 4 で新しいマイグレーションが当たる） |
| ロールバック | 1. `docker compose down` → 2. マイグレーションを 1 つ前に戻す（Alembic の downgrade を backend のコンテナで実行） → 3. 1 つ前のコミットに戻す → 4. `docker compose up --build`。データを消す・形を変えるマイグレーションは戻せない場合があるので、その前に §6 の手動のバックアップを取る |
| リリース承認 | 持たない（開発者 1 人が判断する） |
| E2E（TC-144） | 開発用とは別のプロジェクト名で立ち上げる: `docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build` → `E2E_BASE_URL=http://localhost:3100 npm --prefix frontend run e2e` → `docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml down -v`。上書きは backend の起動コマンドを `tests/e2e/serve.py`（LLM だけをスタブに差し替えた AG-01）にし、frontend を 3100 番で開け、backend の APP_ORIGIN を `http://localhost:3100` にする。ボリュームが別なので空の DB から始まる。本番のコードにスタブへの切り替えは持たない（ADR-010） |

```mermaid
flowchart LR
    Commit[コミット] --> Check[検査を手で流す] --> Up[docker compose up --build] --> Migrate[マイグレーション] --> Recover[JOB-02] --> Smoke[疎通確認]
```

## 6. データストア運用

| 項目 | 内容 | 対応する N- |
|------|------|------------|
| 配置・冗長化 | db 1 つ、冗長化しない（1 台の機械で完結） | N-14 |
| バックアップ・復元 | 自動のバックアップは取らない。案件を削除しても社外秘がバックアップに残り、N-12 と食い違うため。メンテナンスや移行のときだけ、手で取る: データベースは `docker compose exec db pg_dump`、原本とトレースは document_storage と trace_storage のボリュームのコピー。取ったバックアップは、作業が終わったら消す。復元は `psql` でダンプを流し込み、ボリュームを戻す | N-12 |
| 容量・増加見込み | 原本は 1 案件最大 400MB（20MB × 20）。年 1,000 件のときの総量は、評価のサンプル 5 案件の実測（原本とトレースの大きさ）から見積もり直す。案件の削除で減る | N-04, N-12 |
| 削除 | 案件の削除（API-07）で、db の行、document_storage の原本、trace_storage のトレースを物理削除する | N-12 |

## 7. 監視・ログ・アラート

| 項目 | 内容 | 対応する N- |
|------|------|------------|
| ログ | frontend と backend は、標準出力に 1 行 1 件の JSON でログを出し、`docker compose logs` で見る。backend は API の 1 回ごとに request_id を振り、そのログのすべてに付ける。JOB-01 のログには run_id を付ける。ログには書類の中身（値・該当テキスト）を書かない（中身はトレースだけに置き、案件の削除で消せるようにする） | N-09, N-12 |
| トレース | `backend/traces/{run_id}.jsonl`（03-agent.md Part 2、JOB-01）。ツールの呼び出しと戻り値は SDK のフック（PreToolUse・PostToolUse・PostToolUseFailure）で書き、エラーを返した呼び出しの戻り値も残す（ADR-009）。戻り値とサブエージェントへの入力は、伏せ字にしたあとの値（LLM が見たもの）を書く（R-18-7、ADR-011） | N-09 |
| 操作の記録 | T-13 field_histories、T-14 case_histories（06-data-model.md） | N-10 |
| メトリクス | 持たない。実行時間・ツール呼び出し数・トークン数は T-07 runs に残る | N-01 |
| 死活監視 | 持たない（ローカルで、見張る人がいない）。backend が止まったら、次の起動の JOB-02 で実行中のものを回復する | N-14 |
| アラート | 持たない（同上） | N-14 |

1 回の操作は、ブラウザの操作 → frontend の中継 → backend のログ（request_id）→ T-14 の記録の順でたどれる。1 回の実行は、T-07 の run_id → トレース `{run_id}.jsonl` → JOB-01 のログ（run_id）でたどれる。

## 8. 疎通確認（起動後）

| # | 確認 | 期待 | 環境 |
|---|------|------|------|
| 1 | ブラウザで `http://localhost:3000` を開く | S-01 ログインが出る | ENV-01 |
| 2 | 初期データの利用者でログインする（API-01。TC-001） | 200、S-02 案件一覧に移る | ENV-01 |
| 3 | 案件一覧を取る（API-04） | 200 | ENV-01 |
| 4 | ホストから backend の 8000 番、db の 5432 番につなぐ（TC-110） | つながらない | ENV-01 |
| 5 | サンプル 1（.xlsx だけの案件）を登録して実行し、確認中になる（EVAL-01 の一部。TC-111） | 成功、S-03 に件数が出る | ENV-01 |

検証設計書の TC- は表の中に書いた。

## 9. コスト概算

| 項目 | 月額の目安 | 前提 |
|------|-----------|------|
| Claude API（`claude-sonnet-5-5`、入力 $2 / 出力 $10 per 100 万トークン） | 上限は 1 実行 $20（GR-09）。1 案件の実際の額は、EVAL-01〜05 の実行で T-07.tokens_total から測り、月 55 件（繁忙期 80 件）に掛けて見積もる | 料金は claude-api の料金表（2026-11 時点） |
| 実行環境 | 0 円 | 開発用 PC で動かす |
