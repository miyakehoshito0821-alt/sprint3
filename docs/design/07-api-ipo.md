# API・IPO 契約書: 引合書整理エージェント

> V モデル: L4 詳細設計・API・IPO 契約 / 確かめるもの: 単体テスト（各操作）・結合テスト（フロー）
> 画面（04）の全操作と、機能（02）の画面を持たない部分（エージェントの実行）を、操作の契約として決める。
> 型・構造はこの文書が正。実装のスキーマ・型定義はここから起こす。

**方式**: HTTP + JSON（REST 風）。サーバーは FastAPI（Python）。ブラウザがつなぐのは Next.js のオリジンだけで、`/api/*` は Next.js が FastAPI へ中継する（同じオリジン）。書類のアップロードだけ multipart/form-data、PDF のページ画像は image/png、確定版 Excel は application/vnd.openxmlformats-officedocument.spreadsheetml.sheet で返す（要求定義書 §6、段 7 ラウンド 1・2）
**認証**: セッション Cookie `session`（HttpOnly、SameSite=Lax、Path=/）。中身はランダムなトークンで、T-02 にハッシュを持つ。有効期限はログインから 8 時間（R-01-5）。API-01 以外の全操作でログインを要する（R-01-6）。権限の差は無い（N-07、ADR-002）
**書き込みの守り**: GET 以外の全操作で、Origin ヘッダー（無ければ Referer）が自分のオリジンであることを確かめる（失敗 → E-FORBIDDEN）。本文は application/json（API-09 だけ multipart/form-data）に限る（それ以外 → E-VALIDATION）
**楽観ロック**: 案件の版 `T-03.version`（整数、案件の状態・内容を変えるたびに 1 増える）。API-08〜API-11、API-17〜API-22 の 10 操作は、画面が読んだときの `version` を本文に入れる。現在値と違えば E-STALE。成功した応答は新しい `version` を返す
**共通エラー形式**: `{ "error": { "code": "E-…", "message": "<画面にそのまま出せる日本語>", "details": [ { "field": "<入力の名前>", "rule": "R-xx-x", "message": "<文言>" } ] } }` — 全操作で同じ。details は E-VALIDATION のときだけ中身を持ち、それ以外は空の配列
**共通の入力規則**: 文字コード UTF-8。日付は `YYYY-MM-DD`、日時は ISO 8601 の UTC（例 `2026-11-12T01:30:00Z`）。ID は UUID の文字列、実行の ID は `run_YYYYMMDD_HHMMSS_xxxx`。JSON の本文は 1MB まで（API-09 のファイルは R-03-3）
**ページング**: 無し。一覧は全件を返す（案件は年 1,000 件程度。段 7 ラウンド 1）
**バージョニング**: パスは `/api/v1/` で始める。後方互換の追加（フィールドの追加）だけを v1 のまま行い、削除・型の変更・意味の変更は v2 とする
**冪等性**: Idempotency-Key は使わない。二重の送信は、楽観ロック（E-STALE）、状態の確認（E-STATE）、案件名の一意（E-DUPLICATE-NAME）で 2 回目を拒む（段 7 ラウンド 1）

### エラーコード一覧（全操作共通。ここに無いコードは返さない）

| コード | ステータス | 意味 | 画面での扱い |
|--------|-----------|------|------------|
| E-VALIDATION | 400 | 入力の規則に反する。details に規則ごとの文言 | 04-screens.md の各画面の入力バリデーションの表の位置に、details の文言を出す |
| E-LOGIN-FAILED | 401 | ユーザー名かパスワードが違う（API-01 だけ） | S-01.E-04 |
| E-UNAUTHORIZED | 401 | ログインしていない・ログインの期限切れ | S-01 へ移り S-01.E-06 |
| E-FORBIDDEN | 403 | Origin の確認に失敗 | トースト「操作を受け付けられませんでした。画面を読み込み直してください」 |
| E-NOT-FOUND | 404 | 案件・書類・品目行・項目・版・ページが無い | S-02 へ移り、トースト「対象が見つかりません（削除された可能性があります）」 |
| E-STALE | 409 | 楽観ロックの版が古い | トースト「他の人が先に変更しました。画面を読み込み直してください」 |
| E-STATE | 409 | 今の状態ではできない操作 | message をトーストに出す（文言は各操作の表） |
| E-DUPLICATE-NAME | 409 | 案件名の重複（R-02-3） | 「既に存在する案件名です」を入力の直下に出す |
| E-RUN-LIMIT | 409 | 同時に実行できる 3 案件に達している（R-08-6） | トースト「同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください」 |
| E-TOO-MANY-FILES | 409 | 1 案件の書類が 20 を超える（R-03-4） | S-03.E-10「1 案件の上限（20 ファイル）を超えています」 |
| E-FILE-TOO-LARGE | 413 | 1 ファイルが 20MB を超える（R-03-3） | S-03.E-10「1 ファイルの上限（20MB）を超えています: {ファイル名}」 |
| E-UNSUPPORTED-FILE | 415 | 対応しない形式（R-03-2） | S-03.E-10「対応していない形式です（.xlsx / .pdf / .eml のみ）: {ファイル名}」 |
| E-INTERNAL | 500 | 予期しない失敗 | トースト「保存できませんでした。もう一度お試しください」（取得の操作は各画面のエラー状態） |

## 1. 操作一覧

| ID | 操作 | メソッド / パス | 目的 | 認証 | 権限 (U-) | 呼び出し元 (S-) | 由来 (F-) | 読む (T-) | 書く (T-) | 冪等 |
|----|------|---------------|------|------|-----------|----------------|-----------|-----------|-----------|------|
| API-01 | ログイン | POST /api/v1/sessions | 認証してセッションを作る | 不要 | U-01 | S-01.E-03 | F-01 | T-01 | T-02 | 不要（毎回新しいセッション） |
| API-02 | ログアウト | DELETE /api/v1/sessions/current | セッションを消す | 要 | U-01 | S-00.E-05 | F-01 | T-02 | T-02 | 自然（2 回目も 204） |
| API-03 | ログイン中の利用者 | GET /api/v1/sessions/current | 操作者名と期限を返す（期限切れの検出） | 要 | U-01 | S-00.E-04（全画面の表示時） | F-01 | T-01, T-02 | — | 読み取り |
| API-04 | 案件一覧 | GET /api/v1/cases | 全案件を期限の近い順に返す | 要 | U-01 | S-02（表示時・実行中があるあいだ 10 秒ごと） | F-04 | T-03, T-09 | — | 読み取り |
| API-05 | 案件の登録 | POST /api/v1/cases | 案件を作る | 要 | U-01 | S-02.E-16 | F-02 | T-03 | T-03, T-14 | 自然（案件名の一意） |
| API-06 | 案件の詳細 | GET /api/v1/cases/{case_id} | 案件・書類・読込状態・実行の履歴・確定の履歴を返す | 要 | U-01 | S-03（表示時）、S-04（表示時の見出し） | F-02, F-03, F-08, F-12, F-14 | T-03, T-04, T-07, T-08, T-09, T-15, T-01 | — | 読み取り |
| API-07 | 案件の削除 | DELETE /api/v1/cases/{case_id} | 案件と、属するすべてを物理削除する | 要 | U-01 | S-02.E-18, S-03.E-22 | F-15 | T-03, T-07 | T-03〜T-15（CASCADE）、原本ファイル、トレースファイル | 自然（2 回目は E-NOT-FOUND） |
| API-08 | 案件情報の変更 | PATCH /api/v1/cases/{case_id} | 案件名と受領日を変え、回答期限を計算し直す | 要 | U-01 | S-03.E-06 | F-02 | T-03 | T-03, T-14 | 楽観ロック |
| API-09 | 書類の追加 | POST /api/v1/cases/{case_id}/documents | 書類を上げる（複数可） | 要 | U-01 | S-02.E-16（登録の直後）、S-03.E-07 | F-03 | T-03, T-04 | T-04, T-03, T-14、原本ファイル | 楽観ロック |
| API-10 | 書類を外す | DELETE /api/v1/cases/{case_id}/documents/{document_id} | 書類（と、その添付）を外す | 要 | U-01 | S-03.E-09 | F-03 | T-03, T-04 | T-04, T-08, T-11, T-12（CASCADE）, T-03, T-14、原本ファイル | 楽観ロック |
| API-11 | 実行の開始 | POST /api/v1/cases/{case_id}/runs | エージェントの実行を始める（JOB-01 を起動） | 要 | U-01 | S-03.E-12, S-03.E-19 | F-08 | T-03, T-04, T-07 | T-07, T-08, T-03, T-14 | 楽観ロック＋状態（実行中は E-STATE） |
| API-12 | 実行の状態 | GET /api/v1/cases/{case_id}/execution-status | 実行中の段階と件数、終わり方を返す | 要 | U-01 | S-03（実行中のあいだ 2 秒ごと） | F-08 | T-03, T-07, T-08 | — | 読み取り |
| API-13 | 実行の中止 | POST /api/v1/cases/{case_id}/runs/current/cancel | 実行中の実行を止める | 要 | U-01 | S-03.E-15 | F-08 | T-03, T-07 | T-07, T-03, T-14（JOB-01 が T-09〜T-12 の破棄） | 状態（実行中でなければ E-STATE） |
| API-14 | 品目の表 | GET /api/v1/cases/{case_id}/items | 採用中の実行の全品目行と全項目を返す | 要 | U-01 | S-04（表示時） | F-05, F-06, F-07, F-10 | T-03, T-09, T-10, T-11, T-04, T-15 | — | 読み取り |
| API-15 | 項目の詳細 | GET /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name}/detail | 引用元・候補・項目の履歴を返す | 要 | U-01 | S-04.E-11（選んだとき）, S-04.E-16 | F-09, F-10, F-11 | T-10, T-11, T-12, T-13, T-04, T-01 | — | 読み取り |
| API-16 | PDF のページ画像 | GET /api/v1/documents/{document_id}/pages/{page}.png | 引用元の PDF のページを画像で返す | 要 | U-01 | S-04.E-17 | F-09 | T-04、原本ファイル | — | 読み取り |
| API-17 | 項目の手修正 | PATCH /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name} | 値を直すか候補を選び、規則の検証をかけ直す | 要 | U-01 | S-04.E-30, S-04.E-20 | F-10 | T-03, T-09, T-10, T-12, T-05, T-06, T-16 | T-10, T-11, T-13, T-03 | 楽観ロック |
| API-18 | 確認済みにする | POST /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name}/confirmations | コメントつきで確認済みにする | 要 | U-01 | S-04.E-21 | F-11 | T-03, T-10 | T-10, T-13, T-03 | 楽観ロック |
| API-19 | 行の追加 | POST /api/v1/cases/{case_id}/items | 空の品目行を末尾に足す | 要 | U-01 | S-04.E-14 | F-10 | T-03, T-09 | T-09, T-10, T-03, T-14 | 楽観ロック |
| API-20 | 行の削除 | DELETE /api/v1/cases/{case_id}/items/{item_id} | 品目行を消し、No を詰める | 要 | U-01 | S-04.E-15 | F-10 | T-03, T-09, T-10, T-11 | T-09〜T-13（CASCADE）, T-03, T-14 | 楽観ロック |
| API-21 | 確定 | POST /api/v1/cases/{case_id}/confirm | 確定し、版を作って中身を凍結する | 要 | U-01 | S-04.E-23 | F-12 | T-03, T-09, T-10, T-11, T-04, T-15 | T-15, T-03, T-14 | 楽観ロック |
| API-22 | 確定解除 | POST /api/v1/cases/{case_id}/unconfirm | 理由つきで確定を解除する | 要 | U-01 | S-04.E-29 | F-12 | T-03, T-15 | T-15, T-03, T-14 | 楽観ロック |
| API-23 | 確定版 Excel | GET /api/v1/cases/{case_id}/versions/latest/excel | 最新の版を .xlsx で返す | 要 | U-01 | S-04.E-24 | F-13 | T-03, T-15 | — | 読み取り |
| API-24 | 月次集計 | GET /api/v1/stats/monthly | 月ごとの件数・平均作業時間・期限遵守率を返す | 要 | U-01 | S-05（表示時） | F-16 | T-03 | — | 読み取り |
| JOB-01 | エージェントの実行 | なし（API-11 が FastAPI の中の背景の処理として起動） | AG-01 を動かし、結果を採用するか破棄する | — | システム | なし（API-11） | F-05〜F-08, F-14 | T-03〜T-12, T-16 | T-04, T-07〜T-12, T-03、トレースファイル、添付のファイル | 1 実行 1 回（run_id ごと） |
| JOB-02 | 中断した実行の回復 | なし（FastAPI の起動時） | 実行中のまま残った実行を失敗にする | — | システム | なし（起動時） | F-08 | T-07, T-03 | T-07, T-03, T-09〜T-12 | 自然（実行中が無ければ何もしない） |

## 2. ジャーニーフロー（J- → S- → API- → T-）

J-01-1 と J-01-7 の受け渡し・回答は製品外（02-requirements.md §1）。

### J-01-2 書類一式を集めて読み始める

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-01.E-03 ログイン | login_name, password | 利用者を引き、パスワードのハッシュを照合 → セッションを作る | Cookie、利用者 | API-01 | T-01 (R), T-02 (W) |
| 2 | S-02 表示 | — | 全案件を期限の順に読み、経過時間・期限の判定を計算 | 案件の一覧 | API-04 | T-03 (R), T-09 (R) |
| 3 | S-02.E-16 登録 | name, received_date | R-02-1〜R-02-4 → 回答期限を計算 → 作る | 案件、version | API-05 | T-03 (W), T-14 (W) |
| 4 | S-02.E-16 登録の直後（書類をドロップしていたとき） | version, files | R-03-1〜R-03-4 → ファイルを保存 → 書類を作る | 書類の一覧、version | API-09 | T-04 (W), T-03 (W), T-14 (W) |
| 5 | S-03 表示 | case_id | 案件・書類・読込状態・実行・版を読む | 案件の詳細 | API-06 | T-03, T-04, T-07, T-08, T-15 (R) |
| 6 | S-03.E-07 書類を足す | version, files | #4 と同じ。確認中・失敗なら needs_rerun を true | 書類の一覧、version | API-09 | T-04 (W), T-03 (W), T-14 (W) |
| 7 | S-03.E-06 案件情報の保存 | version, name, received_date | R-02-1〜R-02-3, R-02-7 → 回答期限を計算し直す | 案件、version | API-08 | T-03 (W), T-14 (W) |

### J-01-3 エージェントが抽出・構造化・検証する

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-03.E-12 実行する（確認中は S-03.E-19 で了承） | version | 状態・書類の数・同時実行数を確かめる → 実行を作り、読込状態を未読込で作る → 案件を実行中に → JOB-01 を起動 | run_id、version | API-11 | T-03 (R/W), T-04 (R), T-07 (W), T-08 (W), T-14 (W) |
| 2 | （背景）AG-01 の実行 | case_id, run_id | 03-agent.md の典型的な 1 実行。TOOL-01〜TOOL-12 で T-08〜T-12 に書く。上限（GR-06〜GR-10）を見張る | 成功・品目なし → 案件を確認中 ／ 失敗 → 案件を失敗 | JOB-01 | T-04, T-07〜T-12 (W), T-03 (W) |
| 3 | S-03 実行中の表示（2 秒ごと） | case_id | 実行の段階・件数を読む | 段階、件数、終わり方 | API-12 | T-07 (R), T-08 (R) |
| 4 | S-03.E-15 中止 | — | 実行中を確かめ、中止の印を付ける → JOB-01 が止めて破棄する | 実行（失敗: 利用者が中止） | API-13 | T-07 (W), T-03 (W), T-14 (W) |
| 5 | S-03.E-17 結果の表示 | case_id | API-06 で件数を読む | 品目・警告・要確認・自動修正・自己修正 | API-06 | T-07 (R) |

### J-01-4 内容を確かめ、怪しい箇所を直す

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-03.E-18 → S-04 表示 | case_id | 採用中の実行の行と項目を読む | 品目行・項目・残り件数・version | API-14 | T-09, T-10, T-11 (R) |
| 2 | S-04.E-11 セルを選ぶ | item_id, field_name | 引用元・候補・履歴を読む | 項目の詳細 | API-15 | T-10〜T-13 (R) |
| 3 | S-04.E-17 PDF の引用元 | document_id, page | 原本のページを画像にする | PNG | API-16 | T-04 (R) |
| 4 | S-04.E-30 反映 | version, value | R-10-4, R-10-5 → 値を書く → 規則の検証（R-10-1）→ 履歴 | 変わった項目・残り件数・version | API-17 | T-10 (W), T-13 (W), T-03 (W) |
| 5 | S-04.E-14 行の追加 | version | R-10-5 → 空の行と 11 項目を作る（必須は警告） | 行・残り件数・version | API-19 | T-09 (W), T-10 (W), T-14 (W) |
| 6 | S-04.E-15 行の削除 | version | R-10-5 → 中身を履歴に残して消す → No を詰める → 重複の判定をかけ直す | 変わった項目・残り件数・version | API-20 | T-09〜T-13 (W), T-14 (W) |

### J-01-5 特殊な規格・不自然な値を確認して反映する

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-04.E-06 次の未解消へ / S-04.E-07 未解消だけ | — | 画面内（API-14 の結果を使う） | — | なし | — |
| 2 | S-04.E-20 候補を選ぶ | version, candidate_id | R-10-6 → 候補の値と引用元を項目に移す → 規則の検証 → 履歴 | 変わった項目・残り件数・version | API-17 | T-10, T-11, T-13 (W), T-12 (R) |
| 3 | S-04.E-21 確認済みにする | version, comment | R-11-1 → 確認済みを書く → 履歴 | 変わった項目・残り件数・version | API-18 | T-10 (W), T-13 (W) |

### J-01-6 確定した Item List を Excel で出力する

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-04.E-08 → S-04.E-23 確定する | version | R-12-1〜R-12-3 → 13 列の全行を凍結して版を作る → 確定済みに → 初回なら初回確定日時 | 版、version | API-21 | T-15 (W), T-03 (W), T-14 (W) |
| 2 | S-04.E-24 Excel をダウンロード | — | R-13-3 → 最新の版の凍結した中身から .xlsx を作る | .xlsx | API-23 | T-15 (R) |
| 3 | S-04.E-25 → S-04.E-29 確定を解除 | version, reason | R-12-6 → 最新の版に解除を書く → 確認中に | version | API-22 | T-15 (W), T-03 (W), T-14 (W) |
| 4 | S-02 一覧の期限の判定 | — | 初回確定日時と回答期限で判定（R-04-7） | 期限内／期限超過 | API-04 | T-03 (R) |

### J-01-7 月次集計（作業時間と期限遵守）

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-05 表示 | — | 受領日の月ごとに数える（R-16-1〜R-16-5） | 月ごとの集計 | API-24 | T-03 (R) |

### 案件の削除（01-request.md §6 機密情報）

| # | 画面・操作 | Input | Process | Output | API | T- |
|---|-----------|-------|---------|--------|-----|----|
| 1 | S-02.E-18 / S-03.E-22 削除する | case_id | R-15-3 → 原本・トレースのファイルを消す → 案件を消す（CASCADE） | なし | API-07 | T-03〜T-15 (W) |

## 3. 操作の契約

### 共通の型

**CaseSummary**（API-04 の各行）

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| id | string (uuid) | 案件 ID | T-03.id |
| name | string | 案件名 | T-03.name |
| received_date | string (date) | 受領日 | T-03.received_date |
| due_date | string (date) | 回答期限 | T-03.due_date |
| status | "未実行" \| "実行中" \| "確認中" \| "失敗" \| "確定済み" | 状態 | T-03.status |
| no_items | boolean | 確認中（品目なし）か。status が確認中で採用中の実行の品目行が 0 件のとき true | T-03.current_run_id, T-09 |
| latest_version_no | integer \| null | 確定済みのときの最新の版番号 | T-15.version_no |
| elapsed_minutes | integer | 経過時間（分）。作成日時から初回確定日時まで、未確定なら現在まで（R-04-6） | T-03.created_at, T-03.first_confirmed_at |
| deadline_badge | "期限内" \| "期限超過" \| null | R-04-7 | T-03.first_confirmed_at, T-03.due_date |
| version | integer | 案件の版 | T-03.version |

**FieldCell**（API-14 の各項目、API-17〜API-20 の `affected_fields`）

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| item_id | string (uuid) | 品目行 | T-09.id |
| field_name | "desc" \| "std" \| "grade" \| "od" \| "wt" \| "len" \| "end" \| "qty" \| "unit" \| "deliv" \| "rem" | 項目 | T-10.field_name |
| value | string \| null | 値（空欄は null） | T-10.value |
| judgement | "ok" \| "check" \| "warn" | 判定 | T-10.judgement |
| confirmed | boolean | 確認済みか | T-10.confirmed_at |
| reason | string \| null | 判定の理由 | T-10.reason |
| auto_fixed | boolean | 自動修正の印 | T-10.auto_fixed_from |
| manually_edited | boolean | 手修正の印 | T-10.is_manually_edited |
| inch_original | string \| null | 原本の inch 表記 | T-10.inch_original |

**Counters**（API-14 と、API-17〜API-20 の `unresolved_count`）

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| warn | integer | 未解消の警告の数（確認済みを除く） | T-10 |
| check | integer | 未解消の要確認の数（確認済みを除く） | T-10 |

### API-01 ログイン

- **メソッド / パス**: POST /api/v1/sessions
- **目的**: 利用者を特定し、セッションを作る
- **認証 / 権限**: 不要（Origin の確認はする）
- **呼び出し元**: S-01.E-03
- **由来**: F-01（AC-01-1, AC-01-2, AC-01-5）
- **冪等性**: 不要（呼ぶたびに新しいセッション）
- **レート・サイズ**: 共通のみ（ロックはかけない。R-01-4）

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| login_name | body | string | Yes | 1〜50 文字 | ユーザー名 | S-01.E-01 |
| password | body | string | Yes | 1〜200 文字 | パスワード | S-01.E-02 |

**Process**

1. Origin を確かめる（失敗 → E-FORBIDDEN）
2. 入力を検証する（失敗 → E-VALIDATION）
3. T-02 から期限切れの行をまとめて物理削除する（06-data-model.md §6）
4. T-01 から login_name の行を読み、password をハッシュと照合する（無い・違う → E-LOGIN-FAILED。R-01-3。どちらが違うかは示さない）
5. ランダムなトークンを作り、そのハッシュと expires_at（現在 + 8 時間）で T-02 に書く（R-01-5）
6. Cookie `session` にトークンを入れる

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| user.id | string (uuid) | 利用者 | T-01.id |
| user.display_name | string | 氏名 | T-01.display_name |
| expires_at | string (datetime) | ログインの期限 | T-02.expires_at |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | 空・長すぎる | S-01.E-04 の位置に「ユーザー名とパスワードを入力してください」 |
| 401 | E-LOGIN-FAILED | ユーザー名かパスワードが違う | S-01.E-04 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 500 | E-INTERNAL | 予期しない失敗 | S-01.E-04 の位置に「ログインできませんでした。もう一度お試しください」 |

**例**

```
POST /api/v1/sessions
{ "login_name": "yamada", "password": "••••••••" }
→ 200 { "user": { "id": "3f0c…", "display_name": "山田 太郎" }, "expires_at": "2026-11-12T09:00:00Z" }
```

### API-02 ログアウト

- **メソッド / パス**: DELETE /api/v1/sessions/current
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-00.E-05
- **由来**: F-01
- **冪等性**: 自然（セッションが既に無くても 204）

**Input**: Cookie `session` だけ

**Process**

1. Origin を確かめる（失敗 → E-FORBIDDEN）
2. Cookie のトークンのハッシュで T-02 の行を物理削除する（無ければ何もしない）
3. Cookie を消す

**Output（成功）** — 204（本文なし）

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 500 | E-INTERNAL | 予期しない失敗 | S-01 へ移る（Cookie は消す） |

### API-03 ログイン中の利用者

- **メソッド / パス**: GET /api/v1/sessions/current
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-00.E-04（S-02〜S-05 の表示時）
- **由来**: F-01（AC-01-3, AC-01-4）
- **冪等性**: 読み取り

**Input**: Cookie `session` だけ

**Process**

1. Cookie のトークンのハッシュで T-02 を読む（無い・expires_at を過ぎた → E-UNAUTHORIZED。R-01-5, R-01-6）
2. T-01 から利用者を読む

**Output（成功）** — 200: API-01 の Output と同じ形

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | ログインしていない・期限切れ | S-01 へ移り S-01.E-06（期限切れのとき） |
| 500 | E-INTERNAL | 予期しない失敗 | 各画面のエラー状態 |

ログインを要する全操作（API-02 以降）は、Process の最初にこの 1 の確認を行い、失敗すれば E-UNAUTHORIZED を返す。以降の操作の Process ではこの確認を「認証」と書く。

### API-04 案件一覧

- **メソッド / パス**: GET /api/v1/cases
- **認証 / 権限**: 要 / U-01（全案件）
- **呼び出し元**: S-02（表示時、実行中の案件があるあいだ 10 秒ごと）
- **由来**: F-04（AC-04-1〜AC-04-5）
- **冪等性**: 読み取り

**Input**: なし（状態の絞り込みと案件名の検索は画面内で行う。04-screens.md S-02）

**Process**

1. 認証
2. T-03 を due_date の昇順で全件読む（R-04-1）
3. 確認中の案件について、current_run_id の T-09 の件数を数え、0 なら no_items を true にする（R-04-2）
4. 確定済みの案件について、T-15 の最大の version_no を読む
5. elapsed_minutes と deadline_badge を計算する（R-04-6, R-04-7。「今日」は日本時間）

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| cases | CaseSummary[] | 期限の近い順の全案件 | T-03 ほか |
| has_running | boolean | 実行中の案件があるか（画面の 10 秒ごとの取り直しの要否） | T-03.status |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 500 | E-INTERNAL | 予期しない失敗 | S-02 エラー状態（S-02.E-22） |

### API-05 案件の登録

- **メソッド / パス**: POST /api/v1/cases
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-02.E-16
- **由来**: F-02（AC-02-1〜AC-02-3）
- **冪等性**: 自然（同じ案件名の 2 回目は E-DUPLICATE-NAME）

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| name | body | string | Yes | 1〜100 文字、`\ / : * ? " < > \|` を含まない（前後の空白は除く） | 案件名 | S-02.E-12, R-02-1, R-02-2 |
| received_date | body | string (date) | Yes | 正しい日付 | 受領日 | S-02.E-13, R-02-4 |
| customer_names | body | string[] | No | 0〜5 件、各 1〜100 文字（前後の空白は除き、空の要素は捨てる）。省略は 0 件 | 顧客名（順番どおり） | S-02.E-24, R-02-6 |

**Process**

1. 認証・Origin を確かめる
2. 入力を検証する（R-02-1, R-02-2, R-02-4, R-02-6；失敗 → E-VALIDATION。R-02-6 の文言は「顧客名は 5 社までです」／「顧客名は 1 社 100 文字までです」、details の field は customer_names）
3. T-03 に同じ name があるか確かめる（ある → E-DUPLICATE-NAME。R-02-3）
4. due_date を計算する（R-02-5）
5. T-03 に書く（status 未実行、version 1、created_by は操作者）。T-18 に顧客名を順番 1 から書く
6. T-14 に case_created を書く（after_data: 名前・受領日・回答期限・顧客名）

**Output（成功）** — 201

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| case | CaseSummary | 作った案件 | T-03 |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | R-02-1, R-02-2, R-02-4, R-02-6 に反する | S-02.E-17（顧客名は S-02.E-25）に details の文言 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 409 | E-DUPLICATE-NAME | 同じ案件名がある | S-02.E-17「既に存在する案件名です」 |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い（ダイアログは開いたまま） |

**例**

```
POST /api/v1/cases
{ "name": "EPC-F 社 プラント配管 2026-11", "received_date": "2026-11-12" }
→ 201 { "case": { "id": "9a1e…", "name": "EPC-F 社 プラント配管 2026-11", "received_date": "2026-11-12", "due_date": "2026-11-17", "status": "未実行", "no_items": false, "latest_version_no": null, "elapsed_minutes": 0, "deadline_badge": null, "version": 1 } }
```

### API-06 案件の詳細

- **メソッド / パス**: GET /api/v1/cases/{case_id}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03（表示時、実行の終わりを API-12 で知ったとき）、S-04（表示時の見出しと版）
- **由来**: F-02, F-03, F-08, F-12, F-14
- **冪等性**: 読み取り

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-02.E-05 |

**Process**

1. 認証
2. T-03 を読む（無い → E-NOT-FOUND）
3. T-04 の書類を読む。表示する実行（その案件の最新の実行。実行中ならその実行）の T-08 の読込状態を付ける。その実行に T-08 が無い書類は「未読込」（ADR-005）
4. T-07 のその案件の実行を新しい順に全件読む
5. T-15 の版を古い順に全件読む（T-01 で確定者・解除者の氏名を付ける）
6. T-18 の顧客名を順番どおりに読む
6. 表示する実行の件数（品目・警告・要確認・自動修正・自己修正の巡回数）と失敗の理由を T-07 から読む

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| case | CaseSummary ＋ `needs_rerun: boolean` | 案件 | T-03 |
| documents | `[{id, file_name, kind, parent_document_id, size_bytes, page_count, is_scanned, read_status: "未読込" \| "読込中" \| "読込済" \| "スキップ" \| "読込失敗", skip_reason}]` | 書類（S-03.E-08, E-23） | T-04, T-08 |
| current_run | `{id, status, phase, docs_done, docs_total, line_count, warn_count, check_count, auto_fixed_count, refine_rounds, failure_code, failure_detail, started_at, finished_at}` \| null | 表示する実行 = その案件の最新の実行（S-03.E-13〜E-17）。名前は current_run だが、採用中の実行（T-03.current_run_id）とは限らない | T-07 |
| runs | `[{id, status, phase, started_at, finished_at, failure_code, failure_detail}]` | 実行の履歴（S-03.E-21） | T-07 |
| customer_names | string[] | 顧客名（順番どおり。S-03.E-27） | T-18 |
| versions | `[{version_no, confirmed_at, confirmed_by_name, unconfirmed_at, unconfirmed_by_name, unconfirm_reason}]` | 確定の履歴（S-03.E-20） | T-15, T-01 |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 500 | E-INTERNAL | 予期しない失敗 | S-03 の読込中のあと、トースト「保存できませんでした。もう一度お試しください」は出さず、S-02 へ戻りトースト「案件を読み込めませんでした」 |

### API-07 案件の削除

- **メソッド / パス**: DELETE /api/v1/cases/{case_id}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-02.E-18, S-03.E-22（確認ダイアログの「削除する」）
- **由来**: F-15（AC-15-1〜AC-15-3）
- **冪等性**: 自然（2 回目は E-NOT-FOUND）。楽観ロックは求めない（削除は確認ダイアログを経る。段 7 ラウンド 2 の 10 操作に含めない）

**Input**: case_id（path、uuid、必須）

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）
3. status が実行中なら拒む（E-STATE「実行中の案件は削除できません」。R-15-3）
4. その案件の T-04 の storage_path のファイルと、T-07 の trace_path のファイルを物理削除する
5. T-03 の行を物理削除する（T-04〜T-15・T-17・T-18 は CASCADE。R-15-2）

**Output（成功）** — 204（本文なし）

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STATE | 実行中 | トースト「実行中の案件は削除できません」 |
| 500 | E-INTERNAL | 予期しない失敗（ファイルの削除の失敗を含む） | 共通の扱い。データベースの行は消さず、もう一度の削除で続きを行う |

### API-08 案件情報の変更

- **メソッド / パス**: PATCH /api/v1/cases/{case_id}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03.E-06
- **由来**: F-02（AC-02-4, AC-02-5）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-03 |
| version | body | integer | Yes | >= 1 | 画面が読んだ案件の版 | 楽観ロック |
| name | body | string | Yes | API-05 と同じ | 案件名 | S-03.E-02 |
| received_date | body | string (date) | Yes | 正しい日付 | 受領日 | S-03.E-03 |
| customer_names | body | string[] | Yes | 0〜5 件、各 1〜100 文字（前後の空白は除き、空の要素は捨てる） | 顧客名（順番どおり） | S-03.E-27, R-02-6 |

**Process**

1. 認証・Origin を確かめる
2. 入力を検証する（R-02-1, R-02-2, R-02-4, R-02-6；失敗 → E-VALIDATION。R-02-6 の文言は API-05 と同じ）
3. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE
4. status が未実行・確認中・失敗でなければ拒む（E-STATE「実行中・確定済みの案件は案件情報を変更できません」。R-02-7）
5. 自分以外に同じ name があれば拒む（E-DUPLICATE-NAME。R-02-3）
6. due_date を計算し直す（R-02-5）
7. T-03 を更新し、version を 1 増やす。T-18 のその案件の行を消し、顧客名を順番 1 から書き直す（再実行は要らない。R-02-6）
8. T-14 に case_updated を書く（before_data / after_data: 名前・受領日・回答期限・顧客名。R-02-8）

**Output（成功）** — 200: `{ case: CaseSummary }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | R-02-1, R-02-2, R-02-4, R-02-6 | S-03.E-24（顧客名は S-03.E-28）に details の文言 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 実行中・確定済み | トースト（message） |
| 409 | E-DUPLICATE-NAME | 同じ案件名がある | S-03.E-24「既に存在する案件名です」 |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-09 書類の追加

- **メソッド / パス**: POST /api/v1/cases/{case_id}/documents（multipart/form-data）
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-02.E-16（登録の直後。ドロップした書類があるとき）、S-03.E-07
- **由来**: F-03（AC-03-1〜AC-03-5）
- **冪等性**: 楽観ロック
- **レート・サイズ**: 1 ファイル 20MB まで（R-03-3）。1 回のリクエストで 20 ファイルまで

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-03 |
| version | form | integer | Yes | >= 1 | 案件の版 | 楽観ロック |
| files | form | file[] | Yes | 1 個以上。拡張子 .xlsx / .pdf / .eml | 書類 | S-02.E-15, S-03.E-07 |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE
3. status が未実行・確認中・失敗でなければ拒む（E-STATE「実行中・確定済みの案件の書類は変更できません」。R-03-7）
4. ファイルごとに拡張子と中身の形式を確かめる（違う → E-UNSUPPORTED-FILE。R-03-1, R-03-2）、サイズを確かめる（超える → E-FILE-TOO-LARGE。R-03-3）。1 つでも違えば、どれも保存しない
5. 利用者が上げた書類（parent_document_id が null）の数 + 今回の数が 20 を超えれば拒む（E-TOO-MANY-FILES。R-03-4）
6. ファイルを原本の置き場所に保存し、sha256 を計算し、PDF ならページ数を数え、どのページにも文字が無ければスキャンとする（is_scanned。ADR-007）
7. T-04 に書く（uploaded_by は操作者）
8. status が確認中か失敗なら、T-03.needs_rerun を true にする（R-03-6）
9. T-03.version を 1 増やし、T-14 に document_added を書く（after_data: ファイル名・形式・サイズ）

**Output（成功）** — 201: `{ documents: (API-06 の documents と同じ形)[], case: CaseSummary ＋ needs_rerun }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | files が空 | S-03.E-10「書類を選んでください」 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 実行中・確定済み | トースト（message） |
| 409 | E-TOO-MANY-FILES | 20 ファイルを超える | S-03.E-10 |
| 413 | E-FILE-TOO-LARGE | 20MB を超える | S-03.E-10（ファイル名つき） |
| 415 | E-UNSUPPORTED-FILE | 対応しない形式 | S-03.E-10（ファイル名つき） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-10 書類を外す

- **メソッド / パス**: DELETE /api/v1/cases/{case_id}/documents/{document_id}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03.E-09
- **由来**: F-03
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-03 |
| document_id | path | string (uuid) | Yes | UUID、その案件の書類で parent_document_id が null | 書類 | S-03.E-09 |
| version | query | integer | Yes | >= 1 | 案件の版 | 楽観ロック |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE
3. T-04 を読む（無い・別の案件・添付 → E-NOT-FOUND。添付は .eml を外したときだけ一緒に外れる）
4. status が未実行・確認中・失敗でなければ拒む（E-STATE「実行中・確定済みの案件の書類は変更できません」。R-03-7）
5. その書類と、その添付のファイルを物理削除する
6. T-04 の行を物理削除する（添付・T-08・T-11・T-12 は CASCADE）
7. status が確認中か失敗なら、T-03.needs_rerun を true にする（R-03-6）
8. T-03.version を 1 増やし、T-14 に document_removed を書く（before_data: ファイル名・形式・サイズ）

**Output（成功）** — 200: `{ case: CaseSummary ＋ needs_rerun }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件・書類が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 実行中・確定済み | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-11 実行の開始

- **メソッド / パス**: POST /api/v1/cases/{case_id}/runs
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03.E-12（未実行・失敗）、S-03.E-19（確認中で了承したとき）
- **由来**: F-08（AC-08-1, AC-08-3, AC-08-6）
- **冪等性**: 楽観ロック＋状態（実行中の 2 回目は E-STATE）

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-03 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |
| discard_edits | body | boolean | Yes | 確認中のときは true が必須 | 手修正の破棄を了承したか（R-08-3） | S-03.E-19 |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE
3. status が未実行・確認中・失敗でなければ拒む（実行中 → E-STATE「この案件は実行中です」、確定済み → E-STATE「確定を解除すると再実行できます」。R-08-7）
4. status が確認中で discard_edits が true でなければ拒む（E-VALIDATION、details「再実行すると手修正の内容が破棄されます。了承してください」。R-08-3）
5. 利用者が上げた書類が 0 なら拒む（E-STATE「書類を 1 つ以上上げてください」）
6. T-07 の実行中の件数を数え、3 以上なら拒む（E-RUN-LIMIT。R-08-6）
7. run_id を作り、T-07 に書く（status 実行中、phase 読み込み、trace_path、started_by）
8. その時点の T-04 の全書類（添付を含む）について、T-08 を未読込で書く
9. T-03.status を実行中にし、version を 1 増やす。T-14 に run_started を書く（after_data: run_id）
10. JOB-01 を背景の処理として起動する

2〜9 は 1 つのトランザクションで行い、6 の数えと 7 の書き込みのあいだに他の開始が割り込まないようにする（R-08-6）。

**Output（成功）** — 202

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| run_id | string | 実行 | T-07.id |
| case | CaseSummary ＋ needs_rerun | 案件（status 実行中） | T-03 |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | 確認中で discard_edits が true でない | S-03.E-19 を出し直す |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 実行中・確定済み・書類が 0 | トースト（message） |
| 409 | E-RUN-LIMIT | 実行中が 3 案件 | 共通の扱い |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-12 実行の状態

- **メソッド / パス**: GET /api/v1/cases/{case_id}/execution-status
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03（status が実行中のあいだ 2 秒ごと）
- **由来**: F-08（AC-08-1）
- **冪等性**: 読み取り

**Input**: case_id（path、uuid、必須）

**Process**

1. 認証
2. T-03 を読む（無い → E-NOT-FOUND）
3. 実行中ならその実行、そうでなければ最新の実行の T-07 を読み、T-08 の書類の数を状態ごとに数える

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| case_status | CaseSummary.status | 案件の状態。実行中でなくなったら、画面は 2 秒ごとの問い合わせをやめて API-06 を取り直す | T-03.status |
| run | API-06 の current_run と同じ形 \| null | 実行の段階と件数（S-03.E-13, E-14） | T-07 |
| version | integer | 案件の版 | T-03.version |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 案件が無い（実行中に別の人が削除した場合は起きない。R-15-3） | 共通の扱い |
| 500 | E-INTERNAL | 予期しない失敗 | 表示はそのまま、次の 2 秒後にもう一度 |

### API-13 実行の中止

- **メソッド / パス**: POST /api/v1/cases/{case_id}/runs/current/cancel
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-03.E-15
- **由来**: F-08（AC-08-4）
- **冪等性**: 状態（実行中でなければ E-STATE）

**Input**: case_id（path、uuid、必須）。本文なし

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。status が実行中でなければ拒む（E-STATE「実行中ではありません」）
3. 実行中の T-07 に中止の要求を書く（JOB-01 は次のツール呼び出しの前と LLM の応答のたびにこれを見て止まる）
4. T-14 に run_cancelled を書く（after_data: run_id）
5. JOB-01 が止まり、T-07 を失敗（CANCELLED）、T-03 を失敗にするまで最大 10 秒待つ（R-08-5）

**Output（成功）** — 200: `{ case: CaseSummary, run: API-06 の current_run と同じ形 }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STATE | 実行中ではない（中止の前に終わった） | トーストを出さず API-06 を取り直す |
| 500 | E-INTERNAL | 予期しない失敗（10 秒以内に止まらないときを含む） | 共通の扱い。止まったかは API-12 で確かめる |

### API-14 品目の表

- **メソッド / パス**: GET /api/v1/cases/{case_id}/items
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04（表示時）
- **由来**: F-05, F-06, F-07, F-10（AC-05-1〜AC-05-7 の表示、R-06-4）
- **冪等性**: 読み取り

**Input**: case_id（path、uuid、必須）

**Process**

1. 認証
2. T-03 を読む（無い → E-NOT-FOUND）。status が確認中か確定済みでなければ拒む（E-STATE「この案件にはまだ結果がありません」）
3. current_run_id の T-09 を line_no の順に読み、各行の T-10 を 11 項目読む
4. 各行の最初の引用元のファイル名を T-11（sort_order が最小のもの。同じなら項目の並び（FieldCell.field_name の順）が先のもの）と T-04 から付ける。手で追加した行は「手入力（{氏名}、{日時}）」（R-09-5。日時は日本時間の YYYY-MM-DD HH:mm）
5. 未解消の警告・要確認を数える（R-06-4）
6. 確定済みなら最新の版の番号・確定日時・確定者を付ける（S-04.E-02）

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| case | CaseSummary ＋ needs_rerun | 案件（確定できない理由の判定に使う） | T-03 |
| lines | `[{item_id, line_no, is_manually_added, source_label: string, fields: FieldCell[11]}]` | 全品目行（S-04.E-10） | T-09, T-10, T-11, T-04 |
| unresolved_count | Counters | 確定までの残り（S-04.E-03〜E-05） | T-10 |
| latest_version | `{version_no, confirmed_at, confirmed_by_name}` \| null | 確定済みの版（S-04.E-02） | T-15, T-01 |
| last_run_finished_at | string (datetime) \| null | 最後の実行の終了（S-04.E-02） | T-07 |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STATE | 確認中・確定済みでない | S-03 へ戻りトースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | S-04 の表の位置に「品目を読み込めませんでした。再読み込みしてください」 |

### API-15 項目の詳細

- **メソッド / パス**: GET /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name}/detail
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-11（選んだとき）
- **由来**: F-09, F-10, F-11（AC-09-1〜AC-09-4、AC-10-2）
- **冪等性**: 読み取り

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-04 |
| item_id | path | string (uuid) | Yes | その案件の採用中の実行の品目行 | 品目行 | S-04.E-11 |
| field_name | path | FieldCell.field_name | Yes | 11 項目のどれか | 項目 | S-04.E-11 |

**Process**

1. 認証
2. T-09 を読み、案件の current_run_id のものか確かめる（違う・無い → E-NOT-FOUND）
3. T-10 の項目を読む
4. T-11 の引用元を sort_order の順に、T-04 のファイル名・形式とともに読む。.xlsx はセルの値（text_snippet）、.eml は本文の該当行（text_snippet）をそのまま返す。PDF はページ番号を返す（画像は API-16）
5. T-12 の候補を、T-04 のファイル名とともに読む
6. T-13 の履歴を古い順に、T-01 の氏名とともに読む

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| field | FieldCell ＋ `{auto_fixed_from, auto_fix_reason, confirmed_comment, confirmed_by_name, confirmed_at}` | 項目（S-04.E-16, E-18, E-19, E-28, E-31） | T-10, T-01 |
| citations | `[{document_id, file_name, kind, location, page, text_snippet}]` | 引用元（S-04.E-17）。手で追加した行は空の配列 | T-11, T-04 |
| conflicts | `[{candidate_id, candidate_value, document_id, file_name, location, page, text_snippet}]` | 食い違いの候補（S-04.E-20） | T-12, T-04 |
| histories | `[{action_type, before_value, after_value, comment, user_name, created_at}]` | 項目の履歴（S-04.E-22） | T-13, T-01 |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | field_name が 11 項目のどれでもない | 起きない（画面は 11 項目だけを送る） |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 品目行が無い（他の人が削除した） | トースト「対象が見つかりません（削除された可能性があります）」を出し、API-14 を取り直す |
| 500 | E-INTERNAL | 予期しない失敗 | サイドパネルに「詳細を読み込めませんでした」 |

### API-16 PDF のページ画像

- **メソッド / パス**: GET /api/v1/documents/{document_id}/pages/{page}.png
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-17（PDF の引用元を表示するとき）
- **由来**: F-09（AC-09-1, R-09-1）
- **冪等性**: 読み取り
- **レート・サイズ**: 応答 1 秒以内（N-02）

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| document_id | path | string (uuid) | Yes | kind が pdf の書類 | 書類 | T-11.document_id |
| page | path | integer | Yes | 1〜page_count | ページ | T-11.page |

**Process**

1. 認証
2. T-04 を読む（無い・PDF でない → E-NOT-FOUND）。page が範囲外 → E-NOT-FOUND
3. 原本の PDF のそのページを、長辺 1600px の PNG にする（保存しない。06-data-model.md）

**Output（成功）** — 200、image/png（本文はページの画像）。該当テキストの強調は画面が text_snippet で行う

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 書類・ページが無い | S-04.E-17 の位置に「原本のページを表示できません」 |
| 500 | E-INTERNAL | 画像にできない | S-04.E-17 の位置に「原本のページを表示できません」 |

### API-17 項目の手修正

- **メソッド / パス**: PATCH /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-30（反映）、S-04.E-20（候補を選ぶ）
- **由来**: F-10（AC-10-1, AC-10-2, AC-10-4, AC-10-5、AC-11-3 相当の R-11-3）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id, item_id, field_name | path | API-15 と同じ | Yes | API-15 と同じ | 対象の項目 | S-04.E-11 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |
| value | body | string \| null | value と candidate_id のどちらか 1 つ | 200 文字まで。null は空欄にする。field_name が od・wt なら mm の数字（`^\d{1,5}(\.\d{1,2})?$`）。len は mm の数字、`SRL`、`DRL`、それ以外の文字列のどれか（それ以外は要確認になる。R-05-3） | 新しい値 | S-04.E-30, R-10-4 |
| candidate_id | body | string (uuid) | 同上 | その項目の T-12 の候補 | 選んだ候補 | S-04.E-20, R-10-6 |
| reason | body | string \| null | No | 前後の空白を除いて 0〜500 文字（空は null） | 修正理由（任意） | S-04.E-34, R-10-2 |

**Process**

1. 認証・Origin を確かめる
2. 入力を検証する（value と candidate_id の両方・どちらも無い、長さ、od・wt の形式、reason の長さ；失敗 → E-VALIDATION。od・wt の形式の文言は「外径・肉厚は mm の数字で入力してください（小数第 2 位まで）」。R-10-4）
3. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確認中でなければ拒む（E-STATE「確定済みの版は変更できません。確定を解除してください」。R-10-5, R-12-5）
4. T-09 が current_run_id のものか確かめる（違う・無い → E-NOT-FOUND）
5. candidate_id のとき、T-12 を読み（無い → E-NOT-FOUND）、その値を value にし、その候補の書類・位置を T-11 の引用元にする（R-10-6）
6. T-10 の value を書き、is_manually_edited を true にし、確認済みの 3 カラムを null に戻す（R-11-3）
7. T-13 に edit（candidate_id のときは pick_candidate）を書く（before_value / after_value、comment に修正理由、操作者。R-10-2）。T-17 に修正の例を書く（案件・項目名・元の値・直した値・修正理由・その行の規格（T-10 の std）・その項目の最初の引用元の書類の形式（.eml の添付は添付の形式）・操作者。R-17-1, R-17-2）
8. その実行の全品目行に、規則の検証 R-06-1 の (a)(b)(c)(e)(f) と R-05-3 の長さの判定をかけ直し、判定が変わった T-10 を更新する（(d) はかけ直さない。R-10-1）。(b)(c) は T-05・T-06・T-16 を引く
9. T-03.version を 1 増やす

**Output（成功）** — 200

| フィールド | 型 | 意味 | 元 (T-) |
|-----------|-----|------|---------|
| affected_fields | FieldCell[] | 判定・値・印が変わったすべての項目（他の行を含む） | T-10 |
| unresolved_count | Counters | 確定までの残り | T-10 |
| new_version | integer | 案件の新しい版 | T-03.version |

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | 入力の規則に反する | S-04.E-30 の直下に details の文言 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 品目行・候補が無い | 共通の扱い（S-04 にとどまり API-14 を取り直す） |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 確認中でない | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い。値は保存前に戻す |

**例**

```
PATCH /api/v1/cases/9a1e…/items/41c2…/fields/wt
{ "version": 12, "value": "5.54" }
→ 200 { "affected_fields": [ { "item_id": "41c2…", "field_name": "wt", "value": "5.54", "judgement": "ok", "confirmed": false, "reason": null, "auto_fixed": false, "manually_edited": true, "inch_original": null },
                             { "item_id": "41c2…", "field_name": "od", "value": "60.3", "judgement": "ok", "confirmed": false, "reason": null, "auto_fixed": false, "manually_edited": false, "inch_original": null } ],
        "unresolved_count": { "warn": 3, "check": 4 }, "new_version": 13 }
```

### API-18 確認済みにする

- **メソッド / パス**: POST /api/v1/cases/{case_id}/items/{item_id}/fields/{field_name}/confirmations
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-21
- **由来**: F-11（AC-11-1, AC-11-2）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id, item_id, field_name | path | API-15 と同じ | Yes | API-15 と同じ | 対象の項目 | S-04.E-11 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |
| comment | body | string \| null | No | 前後の空白を除いて 0〜500 文字（空・省略は null） | 確かめた内容（任意。ADR-012） | S-04.E-21, R-11-1 |

**Process**

1. 認証・Origin を確かめる
2. 入力を検証する（comment が 501 文字以上 → E-VALIDATION「入力の内容を確かめてください」。空は受け付ける。R-11-1、ADR-012）
3. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確認中でなければ拒む（E-STATE「確定済みの版は変更できません。確定を解除してください」）
4. T-10 を読む（無い・採用中の実行でない → E-NOT-FOUND）。judgement が ok か、既に確認済みなら拒む（E-STATE「この項目は確認済みにする対象ではありません」）
5. T-10 に confirmed_by・confirmed_at と、コメントがあれば confirmed_comment を書く
6. T-13 に confirm を書く（comment（無ければ null）、操作者。R-11-2）
7. T-03.version を 1 増やす

**Output（成功）** — 200: API-17 と同じ形（affected_fields はこの 1 項目）

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | コメントが長すぎる | S-04.E-21 の直下に details の文言 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 項目が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 確認中でない・対象でない | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-19 行の追加

- **メソッド / パス**: POST /api/v1/cases/{case_id}/items
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-14
- **由来**: F-10（AC-10-2, AC-10-3）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-04 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確認中でなければ拒む（E-STATE「確定済みの版は変更できません。確定を解除してください」。R-10-5）
3. current_run_id の T-09 の件数が 200 なら拒む（E-STATE「品目は 200 行までです」。R-05-9）
4. T-09 に末尾の line_no で書く（is_manually_added true、added_by・added_at。R-10-3）
5. T-10 に 11 項目を空欄で書く。必須項目（外径・肉厚・グレード・数量・納期）は judgement warn、rule a、reason「必須項目「{列名}」が空欄です」
6. T-14 に line_added を書く（after_data: line_no）
7. T-03.version を 1 増やす

**Output（成功）** — 201: `{ line: API-14 の lines の 1 要素, unresolved_count: Counters, new_version: integer }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 確認中でない・200 行に達している | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-20 行の削除

- **メソッド / パス**: DELETE /api/v1/cases/{case_id}/items/{item_id}
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-15
- **由来**: F-10（AC-10-2）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-04 |
| item_id | path | string (uuid) | Yes | 採用中の実行の品目行 | 品目行 | S-04.E-15 |
| version | query | integer | Yes | >= 1 | 案件の版 | 楽観ロック |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確認中でなければ拒む（E-STATE「確定済みの版は変更できません。確定を解除してください」。R-10-5）
3. T-09 を読む（無い・採用中の実行でない → E-NOT-FOUND）
4. T-14 に line_deleted を書く（before_data: 行の No・11 項目の値と判定・引用元。R-10-2）
5. T-09 の行を物理削除する（T-10〜T-13 は CASCADE）
6. 残りの行の line_no を 1 から詰めて振り直す
7. その実行の全品目行に、規則の検証 (e) 重複をかけ直し、判定が変わった T-10 を更新する（R-10-1）
8. T-03.version を 1 増やす

**Output（成功）** — 200: `{ deleted_item_id, affected_fields: FieldCell[], renumbered: [{item_id, line_no}], unresolved_count: Counters, new_version: integer }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 品目行が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 確認中でない | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-21 確定

- **メソッド / パス**: POST /api/v1/cases/{case_id}/confirm
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-23（確定の確認ダイアログの「確定する」）
- **由来**: F-12（AC-12-1〜AC-12-3, AC-12-5）、R-13-5
- **冪等性**: 楽観ロック（2 回押しても 2 回目は E-STALE）

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-04 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |

**Process**

1. 認証・Origin を確かめる
2. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確認中でなければ拒む（E-STATE「確認中の案件だけ確定できます」）
3. needs_rerun が true なら拒む（E-STATE「書類が変更されたため、再実行が完了するまで確定できません」。R-12-2）
4. current_run_id の T-09 が 0 行なら拒む（E-STATE「品目が 0 行のままでは確定できません」。R-12-3）
5. 未解消の項目（R-06-4）が 1 つでもあれば拒む（E-STATE「要確認・警告が {n} 件残っています。値を直すか「確認済み」にすると確定できます」。R-12-1）
6. 全品目行を line_no の順に、13 列（No・11 項目の値・引用元列）に組み立てる。引用元列は、原本から読んだ行は T-11 の「ファイル名 位置」を重複なく `; ` でつなぎ、手で追加した行は「手入力」（R-13-5）
7. T-15 に書く（version_no はその案件の最大 + 1、snapshot_data、line_count、confirmed_by。R-12-4）
8. T-03.status を確定済みにし、first_confirmed_at が null なら現在を書く（R-04-6）。version を 1 増やす
9. T-14 に confirmed を書く（after_data: 版番号）

**Output（成功）** — 200: `{ case: CaseSummary, version_no: integer }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い（他の人の変更・二度押し） | 共通の扱い |
| 409 | E-STATE | 確認中でない・再実行が要る・0 行・未解消あり | ダイアログを閉じ、S-04.E-09 に message |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-22 確定解除

- **メソッド / パス**: POST /api/v1/cases/{case_id}/unconfirm
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-29
- **由来**: F-12（AC-12-4, AC-12-5）
- **冪等性**: 楽観ロック

**Input**

| パラメータ | 位置 | 型 | 必須 | 制約 | 意味 | 由来 |
|-----------|------|-----|------|------|------|------|
| case_id | path | string (uuid) | Yes | UUID | 案件 | S-04 |
| version | body | integer | Yes | >= 1 | 案件の版 | 楽観ロック |
| reason | body | string | Yes | 前後の空白を除いて 1〜500 文字 | 解除の理由 | S-04.E-29, R-12-6 |

**Process**

1. 認証・Origin を確かめる
2. 入力を検証する（reason が空 → E-VALIDATION「理由を入力してください」。R-12-6）
3. T-03 を読む（無い → E-NOT-FOUND）。version が違う → E-STALE。status が確定済みでなければ拒む（E-STATE「確定済みの案件だけ確定を解除できます」）
4. 最新の T-15 に unconfirmed_by・unconfirmed_at・unconfirm_reason を書く（版の中身は変えない。R-12-7）
5. T-03.status を確認中にし、version を 1 増やす
6. T-14 に unconfirmed を書く（before_data: 版番号と理由）

**Output（成功）** — 200: `{ case: CaseSummary }`

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 400 | E-VALIDATION | 理由が空・長すぎる | S-04.E-29 の理由の欄の直下 |
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 403 | E-FORBIDDEN | Origin が違う | 共通の扱い |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STALE | 版が古い | 共通の扱い |
| 409 | E-STATE | 確定済みでない | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | 共通の扱い |

### API-23 確定版 Excel

- **メソッド / パス**: GET /api/v1/cases/{case_id}/versions/latest/excel
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-04.E-24
- **由来**: F-13（AC-13-1〜AC-13-5）
- **冪等性**: 読み取り

**Input**: case_id（path、uuid、必須）

**Process**

1. 認証
2. T-03 を読む（無い → E-NOT-FOUND）。status が確定済みでなければ拒む（E-STATE「確定済みの案件だけ出力できます」。R-13-3、N-11）
3. 最新の T-15 の snapshot_data から、1 シート・13 列（見出し行: No / Description / Standard / Grade / OD / WT / Length / End Condition / Qty / Unit / Delivery / Remarks / Source Reference）の .xlsx を作る。判定は入れない（R-13-1）
4. ファイル名を `{案件名}_ItemList_v{版番号}.xlsx` にする（R-13-2）

**Output（成功）** — 200、Content-Type は .xlsx、Content-Disposition は attachment と RFC 5987 形式の UTF-8 のファイル名

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 404 | E-NOT-FOUND | 案件が無い | 共通の扱い |
| 409 | E-STATE | 確定済みでない | トースト（message） |
| 500 | E-INTERNAL | 予期しない失敗 | トースト「Excel を作れませんでした。もう一度お試しください」 |

### API-24 月次集計

- **メソッド / パス**: GET /api/v1/stats/monthly
- **認証 / 権限**: 要 / U-01
- **呼び出し元**: S-05（表示時）
- **由来**: F-16（AC-16-1〜AC-16-3）
- **冪等性**: 読み取り

**Input**: なし

**Process**

1. 認証
2. T-03 を received_date の月ごとに数える（R-16-1, R-16-2）
3. 月ごとに、first_confirmed_at がある案件の (first_confirmed_at − created_at) の平均（R-16-3）と、そのうち期限内（R-04-7）の割合（R-16-4、整数に四捨五入）を出す
4. 新しい月から並べる

**Output（成功）** — 200: `{ months: [{ month: "YYYY-MM", case_count, confirmed_count, avg_minutes: integer | null, on_time_rate: integer | null, target_met: boolean | null }] }`（確定が 0 件の月は avg_minutes・on_time_rate・target_met を null。target_met は on_time_rate >= 95）

**Output（エラー）**

| ステータス | コード | 条件 | 画面での扱い (S-) |
|-----------|--------|------|------------------|
| 401 | E-UNAUTHORIZED | 認証の失敗 | S-01 |
| 500 | E-INTERNAL | 予期しない失敗 | S-05 エラー状態（S-05.E-06） |

## 4. 非同期・バッチ・イベント

| ID | 起動 | 処理 | 読む / 書く (T-) | 失敗時 | 再実行 | 由来 |
|----|------|------|-----------------|--------|--------|------|
| JOB-01 | API-11 が FastAPI の中の背景の処理として起動。1 実行に 1 つ | 下の手順 | 読む: T-03〜T-06, T-16 ／ 書く: T-04（添付）, T-07〜T-12, T-03、トレースファイル、添付のファイル | 下の手順の 6 | 新しい実行（API-11）としてだけ行う。同じ run_id で 2 回動かさない | F-05〜F-08, F-14 |
| JOB-02 | FastAPI の起動時に 1 回 | T-07 の status が実行中の行をすべて失敗（failure_code INTERRUPTED）にし、finished_at を書き、その実行の T-09〜T-12 の行を消す（T-08 は残す。ADR-005）。その案件の status を失敗にする（current_run_id は変えない） | T-07, T-03, T-09〜T-12 | 起動のログに残し、起動は続ける | 起動のたび | F-08（段 7 ラウンド 1） |

**JOB-01 の手順**

1. Claude Agent SDK を 03-agent.md Part 2 の設定（GR-01〜GR-11）で用意し、AG-01 を `claude-sonnet-5-5` で動かす。対象の case_id と run_id はハーネスが持ち、ツールに渡す（GR-02）
2. トレース `backend/traces/{run_id}.jsonl` を開き、ツールの呼び出しの前後・思考の要約・ツール呼び出しのあいだのテキスト・サブエージェントの開始と終了を 1 行ずつ書く（N-09, R-14-2）
3. サブエージェントは、オーケストレーターの TOOL-13（抽出）・TOOL-14（自己修正の 1 巡）の中で、ハーネスが独立したクエリとして起動する（組み込みの Agent ツールは使わない。GR-01、ADR-008）。抽出・再読とも同時に 4 つまで（GR-11）、TOOL-14 は 2 回まで（3 回目は REFINE_LIMIT。GR-10）。抽出サブエージェントに書類を割り当てるとき、その書類の T-08 を読込中にする。サブエージェントの中のツール呼び出し・トークン・時間・費用も、下の上限に合算し、同じトレースに書く。TOOL-02 / TOOL-03 / TOOL-04 が FILE_UNREADABLE を返したら、その書類の T-08 を読込失敗にしてから手順 6 で止める（ADR-005）。ツールの呼び出しのたびに T-07.tool_calls を、LLM の応答のたびに T-07.tokens_total を足す。上限（300 回、200 万、10 分、$20）に達したら止める（GR-06〜GR-09）。中止の要求（API-13）があれば止める
4. TOOL-11 の呼び出しで T-07 の phase と件数を書く（API-12 がこれを読む）
4b. 実行の始めに、T-18 から伏せ字の対応表を作り、T-17 からすべての案件の修正の例を新しい順に 30 件まで読む（03-agent.md Part 2「伏せ字と修正の例」、R-17-3）。ツールの戻り値・サブエージェントへの入力・トレースは伏せ字にし、TOOL-10 は保存の前に元の値に戻す（R-18-3, R-18-4, R-18-7）。伏せる処理がエラーになったら手順 6 で MASKING_FAILED として止める（R-18-6）。PreToolUse で、引数に伏せる前の顧客名・通貨の記号つきの数値があれば、その呼び出しを拒む（GR-13）
5. TOOL-12 が ok を返したら、1 つのトランザクションで: T-07 を成功か品目なしにし、finished_at・件数を書く → T-03.current_run_id を付け替え、status を確認中、needs_rerun を false、version を 1 増やす → 前の current_run_id の T-09〜T-12 の行を消す（T-07・T-08 は残す。R-08-3、ADR-005）
6. 止まったとき（FILE_UNREADABLE、ROW_LIMIT、LLM_API_ERROR、TIMEOUT、TOOL_CALL_LIMIT、TOKEN_LIMIT、BUDGET_LIMIT、CANCELLED、MASKING_FAILED）は、1 つのトランザクションで: T-07 を失敗にし、failure_code・failure_detail・finished_at を書く → その実行の T-09〜T-12 の行を消す（T-08 は残す。R-08-2、ADR-005）→ T-03.status を失敗にし、version を 1 増やす（current_run_id は変えない）。トレースは残す（R-14-4）

**JOB-01 の決まり（実装で明示した）**

- JOB-01 は実行ごとに専用のスレッドで動く。API-11 の応答のあとに起動するので、実行の行が見えるまで最大 5 秒待ってから始める
- エージェントが TOOL-12 の ok に至らずに終わったとき、予期しない失敗で止まったときは LLM_API_ERROR の失敗にする（failure_detail は null。理由はトレースに残す）
- ツール呼び出しは、300 回目を数えたところで止める（その呼び出しは行わない。GR-06）
- トークンは LLM の応答ごと（同じ応答のブロックは 1 回）に T-07.tokens_total に足す。費用は実行の中のすべてのクエリ（オーケストレーターとサブエージェント）で合算し、各クエリには残りの費用を SDK の費用上限として渡す
- トレースには、エラーを返したツール呼び出しの戻り値も書く（SDK はエラーのとき PostToolUse ではなく PostToolUseFailure を通知するので、両方を受ける。N-09、ADR-009）
- 抽出サブエージェントには、担当の書類の file_name・kind・pages・sheets と、.eml なら本文、.eml の添付なら親の .eml の doc_id と本文を渡す（ADR-009）
- ツールの中で起きた停止（FILE_UNREADABLE、ROW_LIMIT、上限、中止）は、SDK がツールのエラーとしてモデルに返すため、ハーネスが預かり、次のメッセージで実行を止める
- サーバーの停止のときは、動いている JOB-01 に止まるよう伝えて待つ。このとき実行には何も書かず、次の起動の JOB-02 が失敗（INTERRUPTED）にする

## 5. 外部サービス呼び出し

| 呼ぶ先 | 何を | どの操作から | 失敗時 | タイムアウト | 由来 |
|--------|------|-------------|--------|------------|------|
| Anthropic Claude API（`claude-sonnet-5-5`、Claude Agent SDK 経由） | AG-01 とサブエージェントの推論（テキストと PDF のページ画像） | JOB-01 | SDK の再試行のあとも失敗すれば LLM_API_ERROR で失敗にする | 実行全体で 10 分（GR-08） | F-05〜F-07、01-request.md §6、N-08 |

外への通信はこの 1 つだけ（GR-04、N-14）。
