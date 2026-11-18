# データモデル設計書: 引合書整理エージェント

> V モデル: L4 詳細設計・データモデル / 確かめるもの: 単体テスト（制約・状態遷移）
> 機能（02）・画面（04）・エージェント（03）が扱う全データを、テーブル・カラム・制約・関係として決める。
> DDL・マイグレーションは実装成果物。ここではこの表が正。

**ストアの種類**: リレーショナル（PostgreSQL）がすべての事実の正。原本ファイル（.eml の添付を含む）はファイルとして保存し、データベースはそのメタデータと保存先のパスを持つ。トレースは `backend/traces/{run_id}.jsonl` のファイル（03-agent.md Part 2）で、データベースは保存先のパスを持つ。PDF のページ画像は保存しない（表示のたびに作る）
**エンジン**: PostgreSQL（要求定義書 §6。版は §6 の選定した版の行とロックファイルが正）
**ID 方針**: 主キーは全テーブルで UUIDv4。アプリ側で作る。例外は実行（T-07 runs）で、主キーは `run_YYYYMMDD_HHMMSS_xxxx`（日時は実行の開始の UTC、`xxxx` は小文字英数字 4 文字のランダム）の文字列。トレースのファイル名と同じ値にする。画面と API に出す ID は主キーそのもの
**時刻**: 日時は timestamp with time zone で UTC のまま保存し、画面は日本時間（Asia/Tokyo）で表示する。受領日と回答期限は時刻を持たない date。「今日」は日本時間の日付
**削除**: 業務データはすべて物理削除。案件の削除（F-15）で、その案件のすべての行・原本ファイル・トレースファイルを消す（R-15-2）。論理削除（削除済みの印）は使わない。品目行の削除の記録は T-14 case_histories に中身ごと残す
**マルチテナント・所有**: テナントは無い（T社 鋼管室だけ）。業務データはすべて案件（T-03 cases）に属し、案件はすべての利用者が同じに扱う（ADR-002）。操作者は T-01 users への参照で持つ

## 1. テーブル一覧

| ID | テーブル | 目的 | 所有者（誰の行か） | 由来 (F- / S- / TOOL- / N-) | 想定行数 |
|----|---------|------|-------------------|---------------------------|---------|
| T-01 | users | 利用者（引合担当 3 名） | システム（初期データ） | F-01, N-07, N-10 | 3 |
| T-02 | sessions | ログインの状態 | 利用者 | F-01, N-07 | 数十 |
| T-03 | cases | 案件 | 全利用者で共有 | F-02, F-04, F-12, F-16, S-02, S-03 | 年 700〜1,000 |
| T-04 | documents | 原本の書類（.eml の添付を含む）のメタデータ | 案件 | F-03, TOOL-01, TOOL-05, S-03.E-08 | 案件あたり 20 まで |
| T-05 | standards | 同梱の規格 | システム（初期データ） | R-06-2, TOOL-06, TOOL-09 | 4 |
| T-06 | standard_dimensions | 規格の外径と肉厚の組み合わせ | システム（初期データ） | R-06-1 (b), TOOL-06, TOOL-09 | 数百 |
| T-07 | runs | エージェントの実行 | 案件 | F-08, F-14, TOOL-11, TOOL-12, S-03.E-13〜E-17, S-03.E-21 | 案件あたり数回 |
| T-08 | run_documents | 実行ごとの書類の読込状態 | 実行 | 完了条件 (i)、TOOL-01, TOOL-05, TOOL-10, S-03.E-23 | 実行あたり 20 程度 |
| T-09 | item_lines | 品目行 | 実行（採用された実行は案件の結果） | F-05, F-10, TOOL-10, S-04.E-10 | 実行あたり 200 まで |
| T-10 | line_fields | 品目行の項目（1 行に 11） | 品目行 | F-05〜F-07, F-10, F-11, TOOL-09, TOOL-10, S-04.E-11 | 実行あたり 2,200 まで |
| T-11 | field_citations | 項目の引用元 | 項目 | R-05-6, F-09, TOOL-10, S-04.E-17 | 項目あたり 1〜数件 |
| T-12 | field_conflicts | 食い違いの候補 | 項目 | R-06-6, R-06-7, F-10, TOOL-09, S-04.E-20 | 食い違いの項目あたり 2〜数件 |
| T-13 | field_histories | 項目の手修正・候補の選択・確認済みの記録 | 項目 | R-10-2, R-10-6, R-11-2, N-10, S-04.E-22 | 項目あたり 0〜数件 |
| T-14 | case_histories | 案件ごとの操作の記録 | 案件 | R-02-8, R-10-2, R-12-6, N-10 | 案件あたり数十 |
| T-15 | case_versions | 確定した版と、その中身の凍結 | 案件 | F-12, F-13, R-12-4, R-12-7, S-03.E-20, S-04.E-24 | 案件あたり数件 |
| T-16 | standard_grades | 規格のグレード | システム（初期データ） | R-06-1 (c), TOOL-06, TOOL-09 | 数十 |
| T-17 | correction_examples | 修正の例（手修正と候補の選択 1 回が 1 行） | 案件 | F-17, R-17-1〜R-17-6, API-17, JOB-01 | 案件あたり 0〜数十 |
| T-18 | case_customers | 案件の顧客名（伏せる対象） | 案件 | F-18, R-02-6, R-18-1, API-05, API-08, JOB-01 | 案件あたり 0〜5 |

## 2. ER 図

```mermaid
erDiagram
    T01_users ||--o{ T02_sessions : "logs in"
    T01_users ||--o{ T03_cases : "creates"
    T03_cases ||--o{ T04_documents : "has"
    T04_documents ||--o{ T04_documents : "attachment of"
    T03_cases ||--o{ T07_runs : "runs"
    T03_cases |o--o| T07_runs : "current_run"
    T07_runs ||--o{ T08_run_documents : "reads"
    T04_documents ||--o{ T08_run_documents : "read in"
    T07_runs ||--o{ T09_item_lines : "produces"
    T09_item_lines ||--|{ T10_line_fields : "has 11"
    T10_line_fields ||--o{ T11_field_citations : "cited by"
    T10_line_fields ||--o{ T12_field_conflicts : "candidates"
    T10_line_fields ||--o{ T13_field_histories : "history"
    T04_documents ||--o{ T11_field_citations : "source"
    T04_documents ||--o{ T12_field_conflicts : "source"
    T03_cases ||--o{ T14_case_histories : "history"
    T03_cases ||--o{ T15_case_versions : "versions"
    T05_standards ||--o{ T06_standard_dimensions : "dimensions"
    T05_standards ||--o{ T16_standard_grades : "grades"
    T03_cases ||--o{ T17_correction_examples : "examples"
    T03_cases ||--o{ T18_case_customers : "customers"
```

### 関係一覧

| 親 | 子 | 多重度 | 外部キー | ON DELETE | 理由 |
|----|----|--------|---------|-----------|------|
| T-01 | T-02 | 1 : N | T-02.user_id | CASCADE | 利用者は消さないが、消すならログインも無効 |
| T-01 | T-03 | 1 : N | T-03.created_by | RESTRICT | 利用者は消さない。履歴の操作者を失わない |
| T-01 | T-07 | 1 : N | T-07.started_by | RESTRICT | 同上 |
| T-01 | T-09 | 1 : N | T-09.added_by | RESTRICT | 同上 |
| T-01 | T-10 | 1 : N | T-10.confirmed_by | RESTRICT | 同上 |
| T-01 | T-13 | 1 : N | T-13.user_id | RESTRICT | 同上 |
| T-01 | T-14 | 1 : N | T-14.user_id | RESTRICT | 同上 |
| T-01 | T-15 | 1 : N | T-15.confirmed_by, T-15.unconfirmed_by | RESTRICT | 同上 |
| T-03 | T-04 | 1 : N | T-04.case_id | CASCADE | 案件の削除で消す（R-15-2） |
| T-04 | T-04 | 1 : N | T-04.parent_document_id | CASCADE | .eml を外したら、その添付も外す |
| T-03 | T-07 | 1 : N | T-07.case_id | CASCADE | 案件の削除で消す（R-15-2） |
| T-07 | T-03 | 0..1 : 0..1 | T-03.current_run_id | SET NULL | 採用中の実行の行が消えたら、案件は結果を持たない（実際には案件の削除のときだけ起きる） |
| T-07 | T-08 | 1 : N | T-08.run_id | CASCADE | 実行の破棄・案件の削除で消す |
| T-04 | T-08 | 1 : N | T-08.document_id | CASCADE | 書類を外したら、その読込状態も消す |
| T-07 | T-09 | 1 : N | T-09.run_id | CASCADE | 失敗した実行・採用されなくなった実行の破棄で消す（R-08-2, R-08-3） |
| T-03 | T-09 | 1 : N | T-09.case_id | CASCADE | 案件の削除で消す |
| T-09 | T-10 | 1 : 11 | T-10.item_line_id | CASCADE | 品目行の削除で消す（R-10-2） |
| T-10 | T-11 | 1 : N | T-11.line_field_id | CASCADE | 項目とともに消す |
| T-04 | T-11 | 1 : N | T-11.document_id | CASCADE | 書類を外したら引用元も消す。その案件は再実行が要る状態になる（R-03-6） |
| T-10 | T-12 | 1 : N | T-12.line_field_id | CASCADE | 項目とともに消す |
| T-04 | T-12 | 1 : N | T-12.document_id | CASCADE | 同上 |
| T-10 | T-13 | 1 : N | T-13.line_field_id | CASCADE | 項目とともに消す（行の削除の記録は T-14 に残る） |
| T-03 | T-14 | 1 : N | T-14.case_id | CASCADE | 案件の削除で消す（R-15-2） |
| T-03 | T-15 | 1 : N | T-15.case_id | CASCADE | 案件の削除で消す（R-15-2） |
| T-05 | T-06 | 1 : N | T-06.standard_id | RESTRICT | 初期データ。規格は消さない |
| T-05 | T-16 | 1 : N | T-16.standard_id | RESTRICT | 同上 |
| T-03 | T-17 | 1 : N | T-17.case_id | CASCADE | 案件の削除で例も消す（R-17-6、N-12）。行の削除・再実行では消えない（T-10 とつながない） |
| T-01 | T-17 | 1 : N | T-17.user_id | RESTRICT | 利用者は消さない |
| T-03 | T-18 | 1 : N | T-18.case_id | CASCADE | 案件の削除で消す（N-12） |

## 3. テーブル定義

### T-01 users

**目的**: 利用者 1 名が 1 行 **由来**: F-01, N-07, N-10 **書く操作**: 初期データだけ（R-01-1） **読む操作**: ログイン、全操作の操作者の表示

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| login_name | text | NO | — | UNIQUE, CHECK (length 1〜50) | ログインのユーザー名（S-01.E-01） | F-01 |
| display_name | text | NO | — | CHECK (length 1〜50) | 画面に出す氏名（S-00.E-04、履歴の操作者） | F-01, N-10 |
| password_hash | text | NO | — | | パスワードのハッシュ（平文は持たない。N-07, AC-01-5） | N-07 |
| created_at | timestamptz | NO | now() | | 作成日時 | 方針 |

**状態遷移**: 該当なし

### T-02 sessions

**目的**: ログイン 1 回が 1 行 **由来**: F-01, N-07 **書く操作**: ログイン（作る）、ログアウト（消す） **読む操作**: ログインを要する全操作

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| user_id | uuid | NO | — | FK → T-01.id | ログインした利用者 | F-01 |
| token_hash | text | NO | — | UNIQUE | ブラウザの Cookie に渡したランダムなトークンのハッシュ | N-07 |
| expires_at | timestamptz | NO | — | | 有効期限 = created_at + 8 時間（R-01-5） | R-01-5 |
| created_at | timestamptz | NO | now() | | ログインした日時 | 方針 |

**状態遷移**: 該当なし（期限切れは expires_at と現在時刻で判定する）

### T-03 cases

**目的**: 案件 1 件が 1 行 **由来**: F-02, F-04, F-12, F-16 **書く操作**: 案件の登録・案件情報の変更・実行の開始と完了と失敗・書類の変更・確定・確定解除・削除 **読む操作**: 案件一覧、案件詳細、確認・修正、月次集計

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| name | text | NO | — | UNIQUE、CHECK (length 1〜100)、CHECK (`\ / : * ? " < > \|` を含まない) | 案件名 | R-02-1, R-02-2, R-02-3 |
| received_date | date | NO | — | | 受領日 | R-02-4 |
| due_date | date | NO | — | | 回答期限。received_date の翌日から土日を除いて 3 日目。受領日を登録・変更するたびに計算して保存する | R-02-5 |
| status | text | NO | '未実行' | CHECK (in '未実行', '実行中', '確認中', '失敗', '確定済み') | 案件の状態（下の状態遷移） | R-04-2 |
| current_run_id | text | YES | null | FK → T-07.id | 結果として採用している実行。未実行・初回の実行中・初回の失敗では null | ADR-004 |
| needs_rerun | boolean | NO | false | | 確認中・失敗で書類を変えたら true、次の実行が成功したら false（R-03-6、R-12-2） | R-03-6 |
| version | integer | NO | 1 | CHECK (version >= 1) | 楽観ロックの版。案件の状態・内容・書類・品目を変える操作のたびに 1 増やす（07-api-ipo.md） | 段 7 ラウンド 1 |
| created_by | uuid | NO | — | FK → T-01.id | 作成者 | N-10 |
| created_at | timestamptz | NO | now() | | 作成日時（経過時間の起点。R-04-6） | R-04-6 |
| first_confirmed_at | timestamptz | YES | null | | 初回の確定日時。初めて確定したときだけ書き、以後は変えない（R-04-6, R-04-7） | R-04-6 |
| updated_at | timestamptz | NO | now() | | 更新日時 | 方針 |

経過時間（S-02.E-07）は created_at と first_confirmed_at（無ければ現在）から、期限内・期限超過（S-02.E-08）は first_confirmed_at の日本時間の日付と due_date から、その場で計算する。保存しない。「確認中（品目なし）」は status が確認中で、current_run_id の品目行が 0 件のときの表示（R-04-2）。

**状態遷移**

```mermaid
stateDiagram-v2
    [*] --> 未実行 : 案件の登録
    未実行 --> 実行中 : 実行の開始
    失敗 --> 実行中 : 実行の開始（再実行）
    確認中 --> 実行中 : 実行の開始（再実行、確認の了承後）
    実行中 --> 確認中 : TOOL-12 ok（成功・品目なし）
    実行中 --> 失敗 : 失敗・中止・上限到達
    確認中 --> 確定済み : 確定
    確定済み --> 確認中 : 確定解除
```

| 遷移 | 起こす操作 | 許可される利用者 | 条件 |
|------|-----------|----------------|------|
| [*] → 未実行 | 案件の登録 | U-01 | R-02-1〜R-02-4 |
| 未実行 / 失敗 / 確認中 → 実行中 | 実行の開始 | U-01 | 書類が 1 つ以上。実行中の案件が全体で 3 未満（R-08-6）。確認中からは R-08-3 の確認を了承したとき |
| 実行中 → 確認中 | TOOL-12（ハーネス） | システム | 完了条件 (i)〜(v)。current_run_id を新しい実行に付け替え、needs_rerun を false にし、古い実行の T-09 以下を消す |
| 実行中 → 失敗 | ハーネス、実行の中止 | システム / U-01（中止） | R-08-1, R-08-5, R-08-8。その実行の T-09 以下を消す。current_run_id は変えない |
| 確認中 → 確定済み | 確定 | U-01 | R-12-1〜R-12-3 |
| 確定済み → 確認中 | 確定解除 | U-01 | 理由が空でない（R-12-6） |

失敗から実行中に戻すとき、current_run_id がある（前に成功した実行がある）案件では、その結果は新しい実行が成功するまで残る。失敗した実行の結果は採用されない。

### T-04 documents

**目的**: 原本の書類 1 つが 1 行（.eml の添付も 1 行） **由来**: F-03, TOOL-01, TOOL-05 **書く操作**: 書類のアップロード・外す、TOOL-05（添付の登録） **読む操作**: 案件詳細の書類の表、TOOL-01〜TOOL-05、引用元の表示

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー（ツールの doc_id） | 方針 |
| case_id | uuid | NO | — | FK → T-03.id | 属する案件 | F-03 |
| parent_document_id | uuid | YES | null | FK → T-04.id | .eml の添付なら、その .eml。利用者が上げた書類は null | R-03-5, TOOL-05 |
| file_name | text | NO | — | CHECK (length 1〜255) | 元のファイル名（S-03.E-08） | F-03 |
| kind | text | NO | — | CHECK (in 'xlsx', 'pdf', 'eml', 'attachment_unsupported') | 形式。利用者が上げる書類は xlsx / pdf / eml だけ（R-03-1）。attachment_unsupported は .eml の対応しない形式の添付だけ | R-03-1, R-03-5 |
| size_bytes | bigint | NO | — | CHECK (size_bytes > 0)。parent_document_id が null のとき CHECK (size_bytes <= 20,971,520) | サイズ（バイト）。利用者が上げる書類は 20MB まで | R-03-3 |
| sha256 | text | NO | — | CHECK (64 文字の 16 進) | 中身のハッシュ（原本が変わっていないことの確認に使う） | 利用者の指定（段 6 ラウンド 1） |
| storage_path | text | NO | — | UNIQUE | 原本の保存先（置き場所の根は L4 インフラで決める）。原本は書き換えない | GR-03 |
| page_count | integer | YES | null | CHECK (page_count > 0) | PDF のページ数。PDF 以外は null | TOOL-01 |
| is_scanned | boolean | NO | false | | スキャンした PDF か。書類の追加のときに、PDF のどのページにも文字が無ければ true。PDF 以外と、開けない PDF は false（S-03.E-08 の「（スキャン）」） | S-03.E-08, ADR-007 |
| uploaded_by | uuid | YES | null | FK → T-01.id | 上げた利用者。添付は null | N-10 |
| created_at | timestamptz | NO | now() | | 登録日時 | 方針 |

1 案件 20 ファイルまで（R-03-4）は、parent_document_id が null の行の数で、書類のアップロードの操作が確かめる（データベースの制約にはしない）。

**状態遷移**: 該当なし（読込状態は実行ごとに T-08 が持つ）

### T-05 standards

**目的**: 同梱の規格 1 つが 1 行 **由来**: R-06-2 **書く操作**: 初期データだけ **読む操作**: TOOL-06, TOOL-09

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| code | text | NO | — | UNIQUE | 規格の表記（'API 5L', 'ASTM A106', 'ASTM A53', 'JIS G3454'）。抽出した規格の値と突き合わせる | R-06-2 |
| created_at | timestamptz | NO | now() | | 投入日時 | 方針 |

**状態遷移**: 該当なし

### T-06 standard_dimensions

**目的**: 規格の外径と肉厚の組み合わせ 1 つが 1 行 **由来**: R-06-1 (b) **書く操作**: 初期データだけ **読む操作**: TOOL-06, TOOL-09

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| standard_id | uuid | NO | — | FK → T-05.id | 規格 | R-06-1 (b) |
| od_mm | numeric(7,2) | NO | — | CHECK (od_mm > 0) | 外径（mm、小数第 2 位まで） | R-05-2 |
| wt_mm | numeric(6,2) | NO | — | CHECK (wt_mm > 0 AND wt_mm < od_mm / 2) | 肉厚（mm、小数第 2 位まで） | R-05-2 |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_standard_dimension | (standard_id, od_mm, wt_mm) | 同じ組み合わせを 2 回持たない |

**状態遷移**: 該当なし

### T-07 runs

**目的**: エージェントの実行 1 回が 1 行 **由来**: F-08, F-14 **書く操作**: 実行の開始、TOOL-11（進捗）、TOOL-12（完了）、ハーネス（失敗・上限到達）、実行の中止 **読む操作**: 案件詳細の実行カードと実行の履歴、同時実行数の確認

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | text | NO | アプリで生成 | PK、CHECK (形式 `run_YYYYMMDD_HHMMSS_xxxx`) | run_id。トレースのファイル名と同じ | F-14, R-14-1 |
| case_id | uuid | NO | — | FK → T-03.id | 対象の案件 | F-08 |
| status | text | NO | '実行中' | CHECK (in '実行中', '成功', '品目なし', '失敗') | 実行の結果 | F-08 |
| phase | text | NO | '読み込み' | CHECK (in '読み込み', '抽出', '検証', '自己修正', '完了') | 今の段階（S-03.E-13） | F-08, TOOL-11 |
| docs_done | integer | NO | 0 | CHECK (>= 0) | 読み終えた書類の数（S-03.E-14） | TOOL-11 |
| docs_total | integer | NO | 0 | CHECK (>= 0) | 読む書類の数 | TOOL-11 |
| line_count | integer | NO | 0 | CHECK (0〜200) | 品目行の数 | TOOL-11, R-05-9 |
| warn_count | integer | NO | 0 | CHECK (>= 0) | 警告の数 | TOOL-11, S-03.E-17 |
| check_count | integer | NO | 0 | CHECK (>= 0) | 要確認の数 | TOOL-11, S-03.E-17 |
| auto_fixed_count | integer | NO | 0 | CHECK (>= 0) | 自動修正した項目の数 | S-03.E-17 |
| refine_rounds | integer | NO | 0 | CHECK (0〜2) | 自己修正の巡回数 | R-07-1, GR-10 |
| tool_calls | integer | NO | 0 | CHECK (0〜300) | ツール呼び出しの回数 | R-08-8, GR-06 |
| tokens_total | bigint | NO | 0 | CHECK (>= 0) | LLM のトークンの累計（入力と出力の合計） | R-08-8, GR-07 |
| failure_code | text | YES | null | CHECK (in 'LLM_API_ERROR', 'FILE_UNREADABLE', 'ROW_LIMIT', 'CANCELLED', 'TIMEOUT', 'TOOL_CALL_LIMIT', 'TOKEN_LIMIT', 'BUDGET_LIMIT', 'INTERRUPTED', 'MASKING_FAILED')。status = '失敗' のとき NOT NULL、それ以外は null | 失敗の理由（S-03.E-16 の文言は 04-screens.md の表）。BUDGET_LIMIT は GR-09 の安全網で、画面の文言は「上限到達（費用 $20）」。INTERRUPTED はサーバーの再起動で中断した実行（JOB-02）。MASKING_FAILED は機密情報を伏せられなかった実行（R-18-6） | R-08-1, R-08-8, JOB-02, R-18-6 |
| failure_detail | text | YES | null | | 失敗の詳細。文言に差し込む値で、FILE_UNREADABLE は開けなかったファイル名、それ以外は null | R-08-1 |
| trace_path | text | NO | — | UNIQUE | トレースファイルの保存先 | R-14-1 |
| cancel_requested | boolean | NO | false | | 中止の要求（API-13 が書き、JOB-01 が見て止まる） | R-08-5 |
| started_by | uuid | NO | — | FK → T-01.id | 実行を始めた利用者 | N-10 |
| started_at | timestamptz | NO | now() | | 開始日時 | F-14 |
| finished_at | timestamptz | YES | null | CHECK (実行中なら null、それ以外は NOT NULL) | 終了日時 | F-14 |

失敗した実行の行と、その実行の T-08（読込状態）は残す（実行の履歴 S-03.E-21、書類の読込状態 S-03.E-23 に出すため。ADR-005）。消すのは、その実行の T-09〜T-12 だけ。採用されなくなった成功の実行も同じく、T-07 と T-08 を残して T-09〜T-12 を消す。

**状態遷移**

```mermaid
stateDiagram-v2
    [*] --> 実行中 : 実行の開始
    実行中 --> 成功 : TOOL-12 ok（品目あり）
    実行中 --> 品目なし : TOOL-12 ok（品目 0 行）
    実行中 --> 失敗 : 失敗・中止・上限到達
```

| 遷移 | 起こす操作 | 許可される利用者 | 条件 |
|------|-----------|----------------|------|
| [*] → 実行中 | 実行の開始 | U-01 | T-03 の遷移の条件 |
| 実行中 → 成功 / 品目なし | TOOL-12 | システム | 完了条件 (i)〜(v) |
| 実行中 → 失敗 | ハーネス（JOB-01）、実行の中止（API-13）、再起動時の回復（JOB-02） | システム / U-01（中止） | R-08-1, R-08-5, R-08-8 |

### T-08 run_documents

**目的**: 1 回の実行で 1 つの書類をどう読んだかが 1 行 **由来**: 完了条件 (i) **書く操作**: 実行の開始（その時点の書類を未読込で登録）、TOOL-05（添付を追加）、TOOL-10 `mark_document` **読む操作**: TOOL-01、TOOL-12、S-03.E-23

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| run_id | text | NO | — | PK（run_id, document_id）、FK → T-07.id | 実行 | 完了条件 (i) |
| document_id | uuid | NO | — | PK（同上）、FK → T-04.id | 書類 | 完了条件 (i) |
| status | text | NO | '未読込' | CHECK (in '未読込', '読込中', '読込済', 'スキップ', '読込失敗') | 読込状態 | 完了条件 (i)、S-03.E-23 |
| skip_reason | text | YES | null | status = 'スキップ' のとき NOT NULL | スキップの理由（「対応しない形式の添付」） | R-03-5 |
| updated_at | timestamptz | NO | now() | | 更新日時 | 方針 |

S-03.E-23 は、その案件の最新の実行（started_at が最も新しいもの）の行を出す。最新の実行より後に足した書類と、その案件にまだ実行が無い書類は「未読込」と出す（ADR-005）。

**状態遷移**

```mermaid
stateDiagram-v2
    [*] --> 未読込 : 実行の開始 / TOOL-05
    [*] --> スキップ : TOOL-05（対応しない添付）
    未読込 --> 読込中 : 抽出サブエージェントへの割り当て（ハーネス）
    読込中 --> 読込済 : TOOL-10 mark_document
    読込中 --> 読込失敗 : FILE_UNREADABLE（ハーネス）
```

| 遷移 | 起こす操作 | 許可される利用者 | 条件 |
|------|-----------|----------------|------|
| 各遷移 | 上の図の操作 | システム（エージェントとハーネス） | 対象の実行が実行中 |

### T-09 item_lines

**目的**: Item List の 1 行が 1 行 **由来**: F-05, F-10 **書く操作**: TOOL-10 `extract`、TOOL-09（書類どうしの同じ品目をまとめる）、行の追加、行の削除 **読む操作**: 確認・修正の表、TOOL-09、TOOL-12、確定（版の凍結）

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー（ツールの row_id） | 方針 |
| case_id | uuid | NO | — | FK → T-03.id | 属する案件 | 方針 |
| run_id | text | NO | — | FK → T-07.id | この行を作った実行（手で追加した行は、追加した時点の current_run_id） | ADR-004 |
| line_no | integer | NO | — | CHECK (line_no >= 1) | 表示と出力の No。行の追加は末尾、行の削除のあとは詰めて振り直す | S-04.E-10, R-13-1 |
| source_document_id | uuid | YES | null | FK → T-04.id ON DELETE SET NULL | 抽出した書類（同じ書類の中の重複の判定 R-06-7 に使う）。手で追加した行と、書類どうしでまとめた行は null | R-06-7 |
| is_manually_added | boolean | NO | false | | 手で追加した行か（引用元を「手入力」と出す。R-09-5, R-13-5） | R-10-3 |
| added_by | uuid | YES | null | FK → T-01.id。is_manually_added = true のとき NOT NULL | 手で追加した利用者 | R-10-3 |
| added_at | timestamptz | YES | null | is_manually_added = true のとき NOT NULL | 手で追加した日時 | R-10-3 |
| created_at | timestamptz | NO | now() | | 作成日時 | 方針 |
| updated_at | timestamptz | NO | now() | | 更新日時 | 方針 |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_line_no | (run_id, line_no) | 1 つの実行の中で No が重ならない |

1 つの実行の行は 200 まで（R-05-9）。TOOL-10 が数えて「ROW_LIMIT」を返す（データベースの制約にはしない）。

**状態遷移**: 該当なし

### T-10 line_fields

**目的**: 品目行の項目 1 つが 1 行（品目行 1 つに 11 行） **由来**: F-05〜F-07, F-10, F-11 **書く操作**: TOOL-10 `extract` と `correct`、TOOL-09（判定）、手修正、候補の選択、確認済み **読む操作**: 確認・修正の表とサイドパネル、TOOL-09、TOOL-12、確定

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| item_line_id | uuid | NO | — | FK → T-09.id | 品目行 | F-05 |
| field_name | text | NO | — | CHECK (in 'desc', 'std', 'grade', 'od', 'wt', 'len', 'end', 'qty', 'unit', 'deliv', 'rem') | 項目（品名・規格・グレード・外径・肉厚・長さ・端部仕様・数量・数量単位・納期・備考） | R-05-1 |
| value | text | YES | null | | 値。空欄は null。外径・肉厚・固定長の長さは mm の数字の文字列（小数第 2 位まで）、納期は `YYYY-MM-DD` か `ARO {n} weeks` | R-05-2〜R-05-5 |
| judgement | text | NO | 'ok' | CHECK (in 'ok', 'check', 'warn') | 判定（OK／要確認／警告） | R-06-1 |
| rule | text | YES | null | CHECK (in 'a', 'b', 'c', 'd', 'e', 'f', 'unreadable', 'length_unparsed')。judgement = 'ok' のとき null | 判定の根拠のルール | R-06-1, R-05-3, R-05-12 |
| reason | text | YES | null | judgement が 'ok' 以外のとき NOT NULL | 判定の理由（文言は 04-screens.md S-04 の表） | R-06-3 |
| inch_original | text | YES | null | | inch から換算したときの原本の表記（例: `6.625"`） | R-05-2, S-04.E-28 |
| unreadable | boolean | NO | false | | 原本の該当箇所が判読できなかったか | R-05-12 |
| auto_fixed_from | text | YES | null | | 自己修正の前の値（空欄からの修正は空文字） | R-07-3 |
| auto_fix_reason | text | YES | null | auto_fixed_from が NOT NULL のとき NOT NULL | 自己修正の理由 | R-07-3 |
| is_manually_edited | boolean | NO | false | | 手修正・候補の選択をしたか（印「手」S-04.E-13） | R-10-2 |
| confirmed_comment | text | YES | null | CHECK (length 1〜500)。confirmed_at が null なら null | 確認済みのコメント（任意。ADR-012） | R-11-1 |
| confirmed_by | uuid | YES | null | FK → T-01.id。confirmed_at と同時に NOT NULL / null | 確認済みにした利用者 | R-11-2 |
| confirmed_at | timestamptz | YES | null | confirmed_by と同時に NOT NULL / null | 確認済みにした日時。確認済みかどうかはこの列で決める | R-11-2 |
| updated_at | timestamptz | NO | now() | | 更新日時 | 方針 |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_line_field | (item_line_id, field_name) | 品目行 1 つに各項目 1 行 |

未解消の項目は、judgement が 'check' か 'warn' で、confirmed_at が null のもの（R-06-4）。手修正で値が変わったら、確認済みの 3 カラムを null に戻し、判定をかけ直す（R-11-3）。

**状態遷移**

```mermaid
stateDiagram-v2
    [*] --> OK : TOOL-09
    [*] --> 未解消 : TOOL-09（check / warn）
    未解消 --> OK : 自己修正・手修正・候補の選択のあとの TOOL-09
    未解消 --> 確認済み : 確認済みにする
    確認済み --> OK : 手修正のあとの TOOL-09（判定が ok）
    確認済み --> 未解消 : 手修正のあとの TOOL-09（判定が check / warn）
    OK --> 未解消 : 手修正のあとの TOOL-09
```

| 遷移 | 起こす操作 | 許可される利用者 | 条件 |
|------|-----------|----------------|------|
| [*] → OK / 未解消 | TOOL-09 | システム | 実行中 |
| 未解消 → OK | 自己修正（TOOL-10 `correct`）＋ TOOL-09 | システム | 引用元がある（R-07-5） |
| 未解消 / 確認済み / OK → OK / 未解消 | 手修正・候補の選択 ＋ 規則の検証 | U-01 | 案件が確認中（R-10-5） |
| 未解消 → 確認済み | 確認済みにする | U-01 | コメントが空でない（R-11-1）。案件が確認中 |

### T-11 field_citations

**目的**: 項目の引用元 1 つが 1 行 **由来**: R-05-6, F-09 **書く操作**: TOOL-10 `extract` と `correct`、TOOL-09（まとめた行の引用元を移す）、候補の選択（選んだ候補の引用元を移す） **読む操作**: 確認・修正のサイドパネル（S-04.E-17）、表の引用元列、TOOL-12 (iv)、確定（版の凍結）

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| line_field_id | uuid | NO | — | FK → T-10.id | 項目 | R-05-6 |
| document_id | uuid | NO | — | FK → T-04.id | 引用元の書類 | R-05-6 |
| location | text | NO | — | CHECK (length >= 1) | 位置。PDF は「p.{n} {箇所}」、.xlsx は「{シート名}!{セル番地}」、.eml は「本文 {n} 行目」 | R-05-6 |
| page | integer | YES | null | CHECK (page >= 1) | PDF のページ（ページ画像の表示に使う）。PDF 以外は null | R-09-1 |
| text_snippet | text | NO | '' | | 該当テキスト（判読できなかったときは空） | R-05-6, R-05-12 |
| sort_order | integer | NO | 0 | | 表示の順 | S-04.E-17 |

**状態遷移**: 該当なし

### T-12 field_conflicts

**目的**: 食い違いの候補 1 つが 1 行 **由来**: R-06-6, R-06-7 **書く操作**: TOOL-09（まとめたときに作る） **読む操作**: 確認・修正の候補（S-04.E-20）、判定の理由の文言

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| line_field_id | uuid | NO | — | FK → T-10.id | 項目 | R-06-6 |
| candidate_value | text | NO | — | | 候補の値 | R-06-6 |
| document_id | uuid | NO | — | FK → T-04.id | 候補の書類 | R-06-6 |
| location | text | NO | — | | 候補の位置（T-11.location と同じ形式） | R-06-6 |
| page | integer | YES | null | CHECK (page >= 1) | PDF のページ | R-09-1 |
| text_snippet | text | NO | '' | | 該当テキスト | R-06-6 |

候補は、食い違いが手修正・候補の選択で解消しても消さない（画面は判定が警告のあいだだけ候補を出す。S-04.E-20）。

**状態遷移**: 該当なし

### T-13 field_histories

**目的**: 項目への人の操作 1 回が 1 行 **由来**: R-10-2, R-10-6, R-11-2, N-10 **書く操作**: 手修正、候補の選択、確認済み **読む操作**: 確認・修正のサイドパネル（S-04.E-22）

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| line_field_id | uuid | NO | — | FK → T-10.id | 項目 | R-10-2 |
| user_id | uuid | NO | — | FK → T-01.id | 操作者 | N-10 |
| action_type | text | NO | — | CHECK (in 'edit', 'pick_candidate', 'confirm') | 手修正／候補の選択／確認済み | R-10-2, R-10-6, R-11-2 |
| before_value | text | YES | null | | 前の値（空欄は null） | R-10-2 |
| after_value | text | YES | null | | 後の値（confirm は null） | R-10-2 |
| comment | text | YES | null | CHECK (length 1〜500) | confirm は確認済みのコメント（任意。ADR-012）、edit・pick_candidate は修正理由（任意。R-10-2） | R-10-2, R-11-2 |
| created_at | timestamptz | NO | now() | | 操作日時 | N-10 |

**状態遷移**: 該当なし（追記だけ。更新しない）

### T-14 case_histories

**目的**: 案件への操作 1 回が 1 行 **由来**: R-02-8, R-10-2, R-12-6, N-10 **書く操作**: 案件の登録・案件情報の変更・書類の追加と削除・行の追加と削除・確定・確定解除・実行の開始・実行の中止 **読む操作**: 画面には出さない（段 4 で合意）。監査で直接読む

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| case_id | uuid | NO | — | FK → T-03.id | 案件 | N-10 |
| user_id | uuid | NO | — | FK → T-01.id | 操作者 | N-10 |
| action_type | text | NO | — | CHECK (in 'case_created', 'case_updated', 'document_added', 'document_removed', 'line_added', 'line_deleted', 'confirmed', 'unconfirmed', 'run_started', 'run_cancelled') | 操作の種類 | N-10 |
| before_data | jsonb | YES | null | | 変更前の値（case_updated は名前と受領日と顧客名、document_removed は書類のメタデータ、line_deleted は行と 11 項目と引用元の中身、unconfirmed は版番号と理由） | R-02-8, R-10-2 |
| after_data | jsonb | YES | null | | 変更後の値（case_created・case_updated は名前と受領日と回答期限と顧客名、document_added は書類のメタデータ、line_added は行の No、confirmed は版番号、run_started は run_id） | R-02-8 |
| created_at | timestamptz | NO | now() | | 操作日時 | N-10 |

**状態遷移**: 該当なし（追記だけ。更新しない）

### T-15 case_versions

**目的**: 確定した版 1 つが 1 行 **由来**: F-12, F-13 **書く操作**: 確定（作る）、確定解除（解除の 3 カラムを書く） **読む操作**: 案件詳細の確定の履歴（S-03.E-20）、確定版の表示（S-04）、Excel の出力

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| case_id | uuid | NO | — | FK → T-03.id | 案件 | F-12 |
| version_no | integer | NO | — | CHECK (version_no >= 1) | 版番号（案件ごとに 1 から） | R-12-4 |
| snapshot_data | jsonb | NO | — | | 確定した時点の Item List の全行。`{"rows": [[No（整数）, 11 項目の値（文字列か null）, 引用元列（文字列）], …]}` で、各行は 13 列（R-13-5 の形）。引用元列は項目の並び → 引用元の順に「ファイル名 位置」を重複なく `; ` でつなぐ。Excel はここから作る | R-12-5, R-13-1, R-13-5 |
| line_count | integer | NO | — | CHECK (line_count >= 1) | 行数（品目 0 行では確定できない。R-12-3） | R-12-3 |
| confirmed_by | uuid | NO | — | FK → T-01.id | 確定者 | R-12-4 |
| confirmed_at | timestamptz | NO | now() | | 確定日時 | R-12-4 |
| unconfirmed_by | uuid | YES | null | FK → T-01.id | 確定解除した利用者 | R-12-6 |
| unconfirmed_at | timestamptz | YES | null | | 確定解除の日時 | R-12-6 |
| unconfirm_reason | text | YES | null | CHECK (length >= 1)。unconfirmed_by・unconfirmed_at・unconfirm_reason は 3 つとも null か、3 つとも NOT NULL | 確定解除の理由 | R-12-6 |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_case_version | (case_id, version_no) | 版番号は案件ごとに一意（R-12-4） |

最新の版は version_no が最大のもの。確定済みの案件では、最新の版の解除の 3 カラムは null。

**状態遷移**: 該当なし（確定で作り、確定解除で 1 回だけ解除の 3 カラムを書く。中身は変えない。R-12-7）

### T-16 standard_grades

**目的**: 規格のグレード 1 つが 1 行 **由来**: R-06-1 (c) **書く操作**: 初期データだけ **読む操作**: TOOL-06, TOOL-09

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| standard_id | uuid | NO | — | FK → T-05.id | 規格 | R-06-1 (c) |
| grade | text | NO | — | CHECK (length >= 1) | グレードの表記（例: 'X52 PSL2'、'Gr.B'、'STPG370'）。抽出したグレードの値と突き合わせる | R-06-1 (c) |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_standard_grade | (standard_id, grade) | 同じグレードを 2 回持たない |

**状態遷移**: 該当なし

### T-17 correction_examples

**目的**: 修正の例 1 件が 1 行（ADR-011） **由来**: F-17, R-17-1〜R-17-6 **書く操作**: API-17（手修正・候補の選択。T-13 と同じトランザクション） **読む操作**: JOB-01（実行の始めに、すべての案件の例を新しい順に読む。R-17-3）

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| case_id | uuid | NO | — | FK → T-03.id ON DELETE CASCADE | 例の元の案件（伏せるときに、その案件の T-18 を使う） | R-17-5, R-17-6 |
| user_id | uuid | NO | — | FK → T-01.id | 直した利用者 | N-10 |
| field_name | text | NO | — | CHECK (in T-10.field_name の 11 項目) | 項目名 | R-17-2 |
| before_value | text | YES | null | | 元の値（空欄は null） | R-17-2 |
| after_value | text | YES | null | | 直した値（空欄は null） | R-17-2 |
| reason | text | YES | null | CHECK (length 1〜500) | 修正理由（任意） | R-10-2, R-17-2 |
| standard | text | YES | null | | その行の規格（直したときの T-10 の std の値） | R-17-2 |
| document_kind | text | YES | null | CHECK (in 'xlsx', 'pdf', 'eml') | 直した項目の最初の引用元の書類の形式（.eml の添付は添付の形式。手で追加した行は null） | R-17-2 |
| created_at | timestamptz | NO | now() | | 直した日時（新しい順に並べる） | R-17-3 |

**状態遷移**: 該当なし（追記だけ。更新しない。消すのは案件の削除だけ）

### T-18 case_customers

**目的**: 案件の顧客名 1 件が 1 行 **由来**: F-18, R-02-6, R-18-1 **書く操作**: API-05（登録）、API-08（変更。その案件の行を消して書き直す） **読む操作**: API-06（案件の詳細）、JOB-01（伏せ字の対応表）

| カラム | 型 | NULL | 既定値 | 制約 | 説明 | 由来 |
|-------|-----|------|--------|------|------|------|
| id | uuid | NO | アプリで生成 | PK | 主キー | 方針 |
| case_id | uuid | NO | — | FK → T-03.id ON DELETE CASCADE | 案件 | R-02-6 |
| position | integer | NO | — | CHECK (1〜5) | 順番（`[CLIENT_A]`〜`[CLIENT_E]` の割り当て順） | R-18-1 |
| name | text | NO | — | CHECK (length 1〜100) | 顧客名 | R-02-6 |

| 名前 | カラム | 意味 |
|------|--------|------|
| uq_case_customer_position | (case_id, position) | 1 案件に同じ順番を 2 つ持たない（5 件まで） |

**状態遷移**: 該当なし

## 4. インデックス

主キーと UNIQUE 制約のインデックスは書かない。

| テーブル | カラム | 種類 | 対応する操作・画面 | 理由 |
|---------|--------|------|-------------------|------|
| T-03 | (due_date) | btree | 案件一覧（S-02、回答期限の昇順。R-04-1） | 並び順 |
| T-03 | (received_date) | btree | 月次集計（S-05、受領日の月で数える。R-16-1） | 月の範囲で絞る |
| T-07 | (case_id, started_at desc) | btree | 案件詳細の実行の履歴（S-03.E-21） | 案件ごとに新しい順 |
| T-07 | (status) WHERE status = '実行中' | 部分 btree | 実行の開始（同時に 3 案件まで。R-08-6） | 実行中の数を数える |
| T-04 | (case_id) | btree | 案件詳細の書類の表、TOOL-01 | 案件の書類を引く |
| T-09 | (case_id) | btree | 案件の削除、確定 | 案件の行を引く |
| T-11 | (line_field_id) | btree | サイドパネルの引用元、確定 | 項目の引用元を引く |
| T-12 | (line_field_id) | btree | サイドパネルの候補 | 項目の候補を引く |
| T-13 | (line_field_id, created_at) | btree | サイドパネルの履歴（S-04.E-22） | 項目ごとに古い順 |
| T-14 | (case_id, created_at) | btree | 監査（案件ごとの操作の記録） | 案件ごとに古い順 |
| T-02 | (expires_at) | btree | 期限切れのログインの削除 | 期限で絞る |
| T-17 | (created_at desc) | btree | JOB-01 の修正の例（新しい順に 30 件。R-17-3） | 新しい順に読む |

案件名の部分一致の検索（R-04-4）は、案件が年 1,000 件程度なのでインデックスを張らない。

## 5. 初期データ・マスタ

| テーブル | 内容 | 投入タイミング | 由来 |
|---------|------|--------------|------|
| T-01 | 引合担当 3 名（ログイン名・氏名・パスワードのハッシュ）。初期パスワードの値は環境ごとの設定から読み、リポジトリには書かない（L4 インフラ） | マイグレーション時 | R-01-1 |
| T-05 | API 5L、ASTM A106、ASTM A53、JIS G3454 の 4 行 | マイグレーション時 | R-06-2 |
| T-06 | サンプル 5 案件（EVAL-01〜05）に出てくる外径と肉厚の組み合わせ。公開されている規格の代表的な寸法表から手で起こした CSV をリポジトリに置き、そこから投入する | マイグレーション時 | R-06-1 (b)（段 6 ラウンド 2） |
| T-16 | サンプル 5 案件に出てくるグレード。同じく CSV から投入する | マイグレーション時 | R-06-1 (c)（段 6 ラウンド 2） |

## 6. 保持・削除・個人情報

| テーブル | 個人情報・社外秘のカラム | 保持期間 | 削除方法 | 由来 (N-) |
|---------|----------------------|---------|---------|-----------|
| T-01 users | login_name, display_name（社員の氏名） | システムを使うあいだ | 消さない（履歴の操作者として要る） | N-10 |
| T-02 sessions | token_hash | 有効期限まで | ログアウトで物理削除。期限切れの行は、ログインの処理のたびに期限切れのものをまとめて物理削除 | N-07 |
| T-03 cases | name（顧客名を含みうる） | 案件を削除するまで | 案件の削除で物理削除（R-15-2） | N-12 |
| T-04 documents ＋ 原本ファイル | file_name、ファイルの中身（顧客名・価格・納期の社外秘） | 案件を削除するまで | 案件の削除・書類を外すことで、行とファイルを物理削除 | N-12 |
| T-07 runs ＋ トレースファイル | トレースの中身（書類の中身を含む） | 案件を削除するまで | 案件の削除で、行とトレースファイルを物理削除 | N-12 |
| T-09〜T-13 | value, text_snippet, candidate_value（社外秘を含みうる） | 採用中の実行のものは案件を削除するまで。失敗・採用されなくなった実行のものは、その時点まで | 実行の破棄（R-08-2, R-08-3）、行の削除、案件の削除で物理削除 | N-12 |
| T-14 case_histories | before_data, after_data（削除した行の中身を含む） | 案件を削除するまで | 案件の削除で物理削除 | N-10, N-12 |
| T-15 case_versions | snapshot_data（社外秘を含みうる） | 案件を削除するまで | 案件の削除で物理削除 | N-12 |
| T-17 correction_examples | before_value, after_value, reason（社外秘を含みうる） | 案件を削除するまで（行の削除・再実行では消さない） | 案件の削除で物理削除（R-17-6） | N-12 |
| T-18 case_customers | name（顧客名。社外秘） | 案件を削除するまで | 案件の削除で物理削除。変更のときは書き直す（前の値は T-14 に残る） | N-12 |

自動削除はしない（R-15-4）。T-02 の期限切れの削除は、ログインの状態の掃除で、業務データの自動削除ではない。

## 7. マイグレーション方針

マイグレーションは Alembic で書く（段 6 ラウンド 2）。expand → backfill → contract を守り、どの変更にも戻る道を用意する（`database-and-schema-design` の規則に従う）。初期データ（§5）もマイグレーションで投入する。適用のタイミングと環境の順は L4 インフラ・実行環境が持つ。

ADR-011・ADR-012 の変更は、実装のタスクごとに 1 つずつマイグレーションを足し、それぞれ戻せるようにする: (1) ADR-012（Task 37）: T-10 の確認済みの制約を「confirmed_by と confirmed_at が同時に NOT NULL / null、コメントは確認済みのときだけ持てる」に緩め、T-13 の「confirm のときコメント必須」の制約を外し、comment に 500 文字の上限を足す (2) F-17（Task 35）: T-17 を作る (3) F-18（Task 36）: T-18 を作り、T-07.failure_code の許す値に MASKING_FAILED を足す（戻すときは MASKING_FAILED の実行があれば止めて件数を出す）。戻すとき（downgrade）は、コメントの無い確認済みの行と、T-13 のコメントの無い confirm の行があると元の制約に戻せないので、その行を見つけたら止めて件数を出す（黙って書き換えない）。
