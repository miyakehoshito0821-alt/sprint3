# Tasks: 引合書整理エージェント

計画は [tasks/plan.md](plan.md)、仕様は [SPEC.md](../SPEC.md)、何を作るかの正は `docs/design/`。
各タスクの検査は SPEC.md の Commands の every-commit の検査をすべて含む（下では、そのタスクで特に見るテストだけを書く）。
画面のモックは `docs/design/mocks/screens.html#S-xx`（タグ `mock-agreed`）。

---

## Phase 1: 土台

### Task 1: backend と db のコンテナ、検査コマンドの土台

**Description:** `docker-compose.yml`（db・backend、ネットワーク `internal`/`edge`、ボリューム db_data・document_storage・trace_storage）、`.env.example`、uv の backend プロジェクト（FastAPI、Ruff、mypy、pytest）を作る。起動時に `.env.example` の全変数があることを確かめ、足りなければ起動しない。版は source-driven-development で選ぶ。

**Acceptance criteria:**
- [x] `docker compose up -d --build` で db と backend が起動し、ホストから 8000・5432 に届かない
- [x] 変数が 1 つ欠けた `.env` では backend が起動せず、欠けた変数名をログに出す
- [x] SPEC.md の backend の検査コマンド（ruff format --check・ruff check・mypy・pytest tests/unit）がすべて動いて通る

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit`
- [x] Manual check: 08 §8 #4（ホストから 8000・5432 につながらない）

**Dependencies:** None

**Design references:** 08-infrastructure.md §1・§3・§4・§5（起動の手順 1〜3）、N-14

**Files likely touched:** `docker-compose.yml`, `.env.example`, `.gitignore`, `backend/pyproject.toml`（+ `uv.lock`）, `backend/Dockerfile`, `backend/app/main.py`, `backend/app/config.py`

**Estimated scope:** M

### Task 2: frontend のコンテナ、`/api/*` の中継、デザイントークン

**Description:** Next.js（App Router・TypeScript・Tailwind CSS・shadcn/ui）を `frontend/` に作り、compose に frontend（3000 番だけ公開、`edge` ネットワーク）を足す。`/api/*` を `BACKEND_INTERNAL_URL` に中継するだけのルートを置く。04 §3 のトークンを `globals.css` の `:root` に入れる。ESLint・Prettier・tsc・Vitest・Playwright を入れ、モックを整形の対象外にする。

**Acceptance criteria:**
- [x] `http://localhost:3000` でページが出て、`/api/v1/...` が backend に届く（外の宛先を持たない）
- [x] `:root` のトークンが 04 §3 とモックの `:root` と同じ値
- [x] SPEC.md の frontend の検査（format:check・lint・typecheck・test・build）が通り、`docs/design/mocks/screens.html` は整形・lint の対象外

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Build succeeds: `npm --prefix frontend run build`
- [x] Manual check: 08 §8 #1 の前段（3000 番でページが出る）

**Dependencies:** Task 1

**Design references:** 08-infrastructure.md §1・§3、04-screens.md §3、07-api-ipo.md 冒頭（方式）

**Files likely touched:** `frontend/package.json`（+ lock）, `frontend/Dockerfile`, `frontend/src/app/api/[...path]/route.ts`, `frontend/src/app/globals.css`, `frontend/.prettierignore`, `docker-compose.yml`

**Estimated scope:** M

### Task 3: スキーマ T-01〜T-16 と初期データ（利用者 3 名・4 規格）

**Description:** SQLAlchemy のモデルと Alembic の最初のマイグレーションで、06-data-model.md §3 の全テーブル・制約・インデックス（§4）を作る。初期データは T-01（`SEED_USER_n_*` から、パスワードは argon2 のハッシュ）と T-05 の 4 規格。backend の起動時にマイグレーションを最新まで当てる。テスト用データベース `test_salt_pipe` を作り直す pytest の fixture を作る。

**Acceptance criteria:**
- [x] 起動のたびにマイグレーションが最新まで当たり、T-01 に 3 名・T-05 に 4 行が入る
- [x] 06 §3 の CHECK・UNIQUE・FK のそれぞれに違反する行が拒まれる（TC-137 の 1 行目）
- [x] `alembic downgrade -1` で戻せる

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k tc137`
- [x] Manual check: `docker compose exec db psql` で T-01 のパスワードが平文でない

**Dependencies:** Task 1

**Design references:** 06-data-model.md §1・§3・§4・§5（T-01, T-05）・§7、08 §5（手順 4）、TC-137

**Files likely touched:** `backend/app/db/models.py`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`, `backend/tests/conftest.py`, `backend/tests/integration/test_db_constraints.py`

**Estimated scope:** M

### Task 4: Claude Agent SDK への最初の疎通（スタブの境目とトレースのフック）

**Description:** `app/agent/` に、SDK を呼ぶ唯一の入口（クライアントの組み立て。組み込みツールは使わない設定、独自ツール 1 つの登録、`CLAUDE_MODEL`）と、ツール呼び出しを `TRACE_DIR/{run_id}.jsonl` に書くフックを作る。テストではこの入口をスタブに差し替える。実 API に 1 回だけ届くことを確かめるコマンドを用意する。SDK の設定は公式ドキュメントで確かめ、URL をコミットメッセージに残す。

**Acceptance criteria:**
- [x] スタブに差し替えたテストで、ダミーのツールが 1 回呼ばれ、トレースに名前・引数・戻り値の行が書かれる
- [x] Claude API に届かないとき（鍵が無い・ネットワーク）、例外ではなく「LLM API のエラー」として扱える形で返る
- [x] 組み込みツールが 1 つも使えない設定になっている（GR-01）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k agent_client`
- [x] Manual check（利用者が流す。費用は 1 回分。2026-11-13 利用者が実施: ok true, tool_called true）: `docker compose exec backend uv run python -m app.agent.smoke` が実 API から応答を得て、トレースが 1 つできる

**Dependencies:** Task 1

**Design references:** 01-request.md §6（LLM・エージェントの作り方）、03-agent.md GR-01・GR-04・実行の記録、N-08, N-09

**Files likely touched:** `backend/app/agent/client.py`, `backend/app/agent/trace.py`, `backend/app/agent/smoke.py`, `backend/tests/unit/test_agent_client.py`

**Estimated scope:** S

### Checkpoint A: 土台
- [x] 3 コンテナが起動し、every-commit の検査がすべて通る
- [x] 利用者が Task 4 の実 API の疎通を確かめた

---

## Phase 2: J-01-2 受領

### Task 5: ログイン・ログアウト・ログイン中の利用者（API-01〜03）と共通の守り

**Description:** API-01〜03 と、全操作に効く共通の仕組みを作る: セッション Cookie（T-02 にトークンのハッシュ、8 時間）、ログイン必須、GET 以外の Origin の確認、本文の Content-Type の制限、共通エラー形式、request_id つきの JSON ログ。

**Acceptance criteria:**
- [x] 3 名がそれぞれ入れ、誤ったパスワードでは R-01-3 の文言の E-LOGIN-FAILED（TC-001, TC-002, TC-005）
- [x] 8 時間を過ぎた・ログインしていない操作は E-UNAUTHORIZED、Origin 違いは E-FORBIDDEN（TC-003, TC-004, TC-086, TC-087, TC-103）
- [x] ログアウトでセッションが消え、2 回目も 204（TC-094）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc001 or tc002 or tc003 or tc004 or tc086 or tc087 or tc094 or tc103" && docker compose exec backend uv run pytest tests/unit -k tc005`

**Dependencies:** Task 3

**Design references:** F-01、R-01-1〜R-01-6、AC-01-1〜AC-01-5、API-01〜API-03、07 冒頭（認証・書き込みの守り・共通エラー形式）、T-01, T-02、N-07、08 §7（ログ）

**Files likely touched:** `backend/app/api/auth.py`, `backend/app/api/deps.py`, `backend/app/api/errors.py`, `backend/app/api/middleware.py`, `backend/tests/integration/test_auth.py`

**Estimated scope:** M

### Task 6: S-01 ログインと S-00 共通ヘッダー

**Description:** S-01 と、ログイン後の全画面に出る S-00 を作る。API クライアント（共通エラー形式）、E-UNAUTHORIZED のときに S-01 へ移って S-01.E-06 を出す仕組み、トースト、04 の文言を置く `messages.ts` を作る。

**Acceptance criteria:**
- [x] ログインすると S-02（この時点では空のページ）に移り、ヘッダーに操作者名が出る。ログアウトで S-01 に戻る
- [x] 空入力・失敗・セッション切れの文言と表示位置が 04-screens.md S-01 のとおり
- [x] TC-139 の状態（初期・読込中・エラー・セッション切れ）がモック #S-01 と並べて一致する

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Manual check: TC-139 を Playwright で撮って並べ、人が見る（1280 / 1920）— 2026-11-13 実施: 初期・読込中・エラー・セッション切れ・S-00 が一致

**Dependencies:** Task 2, Task 5

**Design references:** S-00, S-01（モック #S-01・#S-02 の上部）、04 §1 共通レイアウト・共通のエラー表示、API-01〜API-03、TC-139

**Files likely touched:** `frontend/src/app/login/page.tsx`, `frontend/src/app/(app)/layout.tsx`, `frontend/src/lib/api/client.ts`, `frontend/src/lib/messages.ts`, `frontend/src/components/toast.tsx`

**Estimated scope:** M

### Task 7: 案件の登録と変更（API-05, API-08）、回答期限

**Description:** 回答期限の計算（R-02-5）、案件の登録と変更、T-14 の操作の記録、楽観ロック（T-03.version → E-STALE）と状態による拒否（E-STATE）の共通の仕組みを作る。

**Acceptance criteria:**
- [x] 登録で状態「未実行」・作成者・作成日時・回答期限が入り、変更で期限が計算し直される（TC-006, TC-007, TC-009, TC-123）
- [x] R-02-1〜R-02-4 に反する入力・重複名は登録されず、各文言が出る（TC-008）
- [x] 実行中・確定済みでは変更できず、古い version は E-STALE（TC-010, TC-090 の API-08）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k "tc007 or tc123" && docker compose exec backend uv run pytest tests/integration -k "tc006 or tc008 or tc009 or tc010 or tc090"`

**Dependencies:** Task 5

**Design references:** F-02、R-02-1〜R-02-8、AC-02-1〜AC-02-5、API-05, API-08、T-03, T-14、TC-006〜TC-010, TC-090, TC-123

**Files likely touched:** `backend/app/domain/due_date.py`, `backend/app/api/cases.py`, `backend/app/db/case_repo.py`, `backend/tests/unit/test_due_date.py`, `backend/tests/integration/test_cases_write.py`

**Estimated scope:** M

（実施メモ: API-05 の出力 CaseSummary に要るため、R-04-6・R-04-7 の計算 app/domain/case_metrics.py と TC-124・TC-125 の単体テストもこのタスクで作った）

### Task 8: 案件一覧（API-04）と期限内・経過時間

**Description:** API-04（全件、期限の近い順、CaseSummary）と、期限内・期限超過（R-04-7）と経過時間（R-04-6）の計算を作る。

**Acceptance criteria:**
- [x] 期限の近い順に並ぶ（TC-016）。状態の絞り込みと案件名の検索に要る項目が返る（TC-017, TC-018 は画面の側。ここでは返る値を確かめる）
- [x] 期限内・期限超過と経過時間が R-04-6・R-04-7 のとおり（TC-019, TC-020, TC-124, TC-125）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k "tc124 or tc125" && docker compose exec backend uv run pytest tests/integration -k "tc016 or tc019 or tc020"`

**Dependencies:** Task 7

**Design references:** F-04、R-04-1〜R-04-7、AC-04-1〜AC-04-5、API-04（CaseSummary）、T-03, T-09、TC-016〜TC-020, TC-124, TC-125

**Files likely touched:** `backend/app/domain/case_metrics.py`, `backend/app/api/cases.py`, `backend/tests/unit/test_case_metrics.py`, `backend/tests/integration/test_cases_list.py`

**Estimated scope:** S

### Task 9: 書類の追加と外す（API-09, API-10）

**Description:** multipart の書類の追加（形式・20MB・20 個の上限、sha256、`DOCUMENT_STORAGE_DIR` への保存）と、書類を外す（添付ごと、ファイルの物理削除）を作る。確認中の案件で書類を変えたら再実行が要る印を立てる。

**Acceptance criteria:**
- [x] .xlsx・文字の PDF・スキャン PDF・.eml を上げられ、外せる（TC-011）
- [x] .xls・.msg・.docx、20MB 超え、21 個目は各エラーコードと文言で拒む。ちょうど 20MB・20 個は受け付ける（TC-012, TC-013, TC-100 のファイルの部分）
- [x] 確認中で書類を変えると再実行が要る状態になり、実行中・確定済みでは変えられない（TC-014, TC-015）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc011 or tc012 or tc013 or tc014 or tc015 or tc100"`

**Dependencies:** Task 7

**Design references:** F-03、R-03-1〜R-03-7、AC-03-1〜AC-03-5、API-09, API-10、T-03, T-04, T-14、N-04、TC-011〜TC-015, TC-100

**Files likely touched:** `backend/app/api/documents.py`, `backend/app/storage/documents.py`, `backend/app/db/document_repo.py`, `backend/tests/integration/test_documents.py`

**Estimated scope:** M

### Task 10: S-02 案件一覧と新規案件ダイアログ

**Description:** S-02 の表・状態の絞り込み・案件名の検索・新規案件ダイアログ（案件名・受領日・書類の同時アップロード → 登録後に S-03 へ）を作る。実行中の案件があるあいだ 10 秒ごとに API-04 を呼ぶ。

**Acceptance criteria:**
- [x] 一覧・絞り込み・検索・登録が 04 S-02 の操作表どおりに動く（TC-017, TC-018 の画面の側、TC-006 の画面からの経路）
- [x] 入力のエラーの文言と位置が 04 S-02 の表のとおり
- [x] TC-140 の 7 状態がモック #S-02 と一致する

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Manual check: TC-140 を撮って並べ、人が見る — 2026-11-13 実施: 一覧・検索結果なし・新規案件ダイアログを 1280 / 1920 で比べて一致。空・読込中・エラーは部品テストで文言と出し分けを確認。削除の確認ダイアログは Task 12

**Dependencies:** Task 6, Task 8, Task 9

**Design references:** S-02（モック #S-02）、F-02, F-03, F-04、API-04, API-05, API-09、TC-140

**Files likely touched:** `frontend/src/app/(app)/cases/page.tsx`, `frontend/src/components/cases/case-table.tsx`, `frontend/src/components/cases/new-case-dialog.tsx`, `frontend/src/lib/api/cases.ts`

**Estimated scope:** M

### Task 11: S-03 案件詳細（案件情報・書類の欄）

**Description:** API-06 の backend（案件・書類・読込状態・実行と確定の履歴。この時点で実行と確定は空）と、S-03 の案件情報の変更と書類の欄（ドロップ・ファイルを選ぶ・外す・書類の変更の通知）を作る。実行の欄は Task 22。

**Acceptance criteria:**
- [x] S-03 で案件名・受領日を変えて保存でき、期限が変わる（TC-009 の画面の経路）
- [x] 書類を足す・外すと表が変わり、エラーは S-03.E-10 に文言どおり出る（TC-011〜TC-013 の画面の経路）
- [x] TC-141 のうち 未実行・読込中・書類が変更された の状態がモック #S-03 と一致する

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k api06`
- [x] Manual check: TC-141 の該当状態を撮って並べ、人が見る — 2026-11-13 実施: 未実行・書類が変更された を 1280 で比べて一致（読込中は部品テスト）

**Dependencies:** Task 9, Task 10

**Design references:** S-03.E-01〜E-11（モック #S-03）、API-06, API-08〜API-10、F-02, F-03

**Files likely touched:** `backend/app/api/cases.py`, `frontend/src/app/(app)/cases/[caseId]/page.tsx`, `frontend/src/components/case-detail/case-info.tsx`, `frontend/src/components/case-detail/documents-panel.tsx`

**Estimated scope:** M

（実施メモ: 設計の食い違い（スキャンの判定の材料が無い）を利用者の判断で直した。ADR-007、T-04.is_scanned、マイグレーション 0002。Task 14 の規格表のマイグレーションは 0003 になる。実行カードと 2 つの履歴は API-06 の内容の表示まで作った。実行・中止・進捗は Task 22）

### Task 12: 案件の削除（API-07、S-02・S-03 の削除）

**Description:** API-07（行の CASCADE、原本とトレースのファイルの物理削除、実行中は拒む）と、S-02.E-18・S-03.E-22 の削除の確認ダイアログを作る。

**Acceptance criteria:**
- [x] 了承しないと何も消えない。実行中の案件は削除できない（TC-073, TC-075）
- [x] 削除後に行・原本・トレースが 1 つも残らない（TC-074, TC-108、TC-137 の 2 行目）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc073 or tc074 or tc075 or tc108 or tc137"`

**Dependencies:** Task 11

**Design references:** F-15、R-15-1〜R-15-4、AC-15-1〜AC-15-3、API-07、S-02.E-18, S-03.E-22、N-12、08 §6、TC-073〜TC-075, TC-108

**Files likely touched:** `backend/app/api/cases.py`, `backend/app/storage/documents.py`, `backend/tests/integration/test_case_delete.py`, `frontend/src/components/cases/delete-case-dialog.tsx`

**Estimated scope:** S

### Checkpoint B: 受領
- [x] ログイン → 登録（書類つき）→ 詳細 → 変更 → 削除が画面で通る — 2026-11-16 利用者がログイン失敗・ログイン・登録・書類の追加・削除（キャンセルと了承）・ログアウトを画面で実施。重複名のエラー・書類 2 つの追加・外す → 足し直す・案件名と受領日の変更（期限 11-19 → 11-25）はエージェントが Playwright で画面から流して確かめた
- [x] every-commit の検査がすべて通る（2026-11-16、backend 6 項目・frontend 5 項目）
- [x] 利用者のレビュー（2026-11-16 OK）

---

## Phase 3: J-01-3 整理（エージェント）

### Task 13: サンプル 5 案件とテスト用の書類（fixtures）

**Description:** `backend/tests/fixtures/samples/01〜05/` に架空のサンプル案件の書類と正解の Item List（JSON）を、生成スクリプトで作る。あわせて、壊れた PDF・品目の無い PDF・200 行と 201 行の案件の書類を作る。社外秘の実データは使わない。開発用の依存 reportlab・Pillow は plan.md の決定（2026-11-13）で承認済み。

**Acceptance criteria:**
- [x] サンプル 1〜5 が EVAL-01〜05 の入力例のとおりの特徴を持つ（.xlsx だけ／文字の PDF／スキャン PDF（かすれ 1 箇所）／添付つき .eml（対応しない添付を含む）／inch・数量の食い違い・規格の不整合・納期なしの混在）
- [x] 各サンプルの正解 JSON が 13 列の定義（R-05-1〜R-05-5）に従う
- [x] 生成スクリプトを流し直すと同じファイルができる

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k fixtures`（正解 JSON の形の検査）
- [x] Manual check: 各サンプルを開いて、特徴が入っていることを人が見る — 2026-11-15 エージェントがスキャン PDF を画像にして、かすれ 1 箇所と他の欄が読めることを確かめた。利用者の確認は Checkpoint C で。2026-11-16 評価・実API（EVAL-01〜05）がサンプル 1〜5 の正解と照らして合格し、Checkpoint E で利用者が承認

**Dependencies:** Task 3

**Design references:** 09 冒頭（テストデータ）、03-agent.md EVAL-01〜EVAL-08、R-05-1〜R-05-5、ENV-01

**Files likely touched:** `backend/tests/fixtures/generate.py`, `backend/tests/fixtures/samples/0n/*`, `backend/tests/fixtures/samples/0n/expected.json`, `backend/tests/unit/test_fixtures.py`

**Estimated scope:** M

### Task 14: 規格表の CSV と投入（T-06, T-16）

**Description:** サンプル 5 案件に出てくる外径・肉厚とグレードを、公開されている代表的な寸法表から手で起こした CSV にし、2 つ目のマイグレーションで T-06・T-16 に入れる。CSV の先頭に出どころを書く。

**Acceptance criteria:**
- [x] サンプルに出てくる正しい寸法・グレードはすべて CSV にあり、サンプル 5 の「規格の不整合」の値は無い
- [x] マイグレーションで投入され、downgrade で消える

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k standards_seed`

**Dependencies:** Task 13

**Design references:** 06-data-model.md §5（T-06, T-16）、T-05, T-06, T-16、R-06-1 (b)(c)、R-06-2

**Files likely touched:** `backend/app/db/seed/standard_dimensions.csv`, `backend/app/db/seed/standard_grades.csv`, `backend/alembic/versions/0003_standards.py`, `backend/tests/integration/test_standards_seed.py`

**Estimated scope:** S

### Task 15: 計算だけのツール（TOOL-07 単位、TOOL-08 納期）

**Description:** 単位の換算（inch・m・ft → mm、SRL・DRL は記号、それ以外の長さの表記は unparsed）と納期の正規化を、副作用の無い関数として作る。

**Acceptance criteria:**
- [x] TC-126 の入力が期待どおりに換算される
- [x] SRL・DRL・固定長・`5-7m` が AC-05-4 のとおり（TC-024 の TOOL-07 の部分。TOOL-09 で要確認を付ける部分は Task 17）
- [x] 「受注後 12 週」→ `ARO 12 weeks`、日付 → `YYYY-MM-DD`、それ以外は null と理由（TC-025）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k "tc024 or tc025 or tc126"`

**Dependencies:** Task 1

**Design references:** TOOL-07, TOOL-08、R-05-2, R-05-3, R-05-5、AC-05-4, AC-05-5、TC-024, TC-025, TC-126

**Files likely touched:** `backend/app/agent/tools/units.py`, `backend/app/agent/tools/delivery.py`, `backend/tests/unit/test_units.py`, `backend/tests/unit/test_delivery.py`

**Estimated scope:** S

### Task 16: 書類を読むツール（TOOL-01〜TOOL-05）

**Description:** 書類の一覧、.xlsx のセル（openpyxl）、PDF のページのテキスト（pypdfium2、1 回 10 ページまで）、PDF のページ画像（長辺 2000px まで）、.eml の展開（標準の email、添付を T-04 と T-08 に足し、対応しない形式はスキップ）を作る。`doc_id` はその実行の書類だけ受け付ける（GR-02）。原本は読み取り専用で開く（GR-03）。

**Acceptance criteria:**
- [x] サンプル 1〜4 の書類をそれぞれ読め、引用元に要るセル番地・ページ・行番号が返る
- [x] 壊れた PDF は「FILE_UNREADABLE」、別の実行の doc_id は「DOC_NOT_IN_RUN」（TC-130 の 2 行目）
- [x] .eml の添付が書類の一覧に増え、対応しない添付が「スキップ」になる

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tool01 or tool02 or tool03 or tool04 or tool05 or tc130"`

**Dependencies:** Task 9, Task 13

**Design references:** TOOL-01〜TOOL-05、GR-02, GR-03、T-04, T-08、R-03-5、TC-130

**Files likely touched:** `backend/app/agent/tools/documents.py`, `backend/app/agent/tools/readers.py`, `backend/app/agent/tools/eml.py`, `backend/tests/integration/test_reader_tools.py`

**Estimated scope:** M

### Task 17: 仕様の検証と規格表（TOOL-09, TOOL-06）

**Description:** 規格表を引くツールと、品目行の全項目に判定（ok／check／warn）と理由を付ける検証を作る。規則 (a)〜(f)、判読できない箇所、換算できない長さ、未知の規格には (b)(c) をかけない、別の書類の同じ品目のまとめと食い違いの候補（R-06-7）、未解消の数え方（R-06-4）。理由の文言は 04 S-04 の判定の理由の表のとおり。決定的（同じ入力に同じ出力）。

**Acceptance criteria:**
- [x] TC-031〜TC-038 と TC-127 の各規則の期待どおりの判定と理由
- [x] 未知の規格に (b)(c) をかけない（TC-085）、同じ品目のまとめ（TC-128）、未解消の行（TC-129）
- [x] 同じ入力に 2 回かけて同じ結果（TC-037）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k "tc031 or tc032 or tc033 or tc034 or tc035 or tc036 or tc037 or tc038 or tc085 or tc127 or tc128 or tc129"`

**Dependencies:** Task 14

**Design references:** F-06、R-06-1〜R-06-7、AC-06-1〜AC-06-8、TOOL-06, TOOL-09、T-05, T-06, T-09〜T-12, T-16、04 S-04 判定の理由

**Files likely touched:** `backend/app/domain/validation.py`, `backend/app/agent/tools/validate.py`, `backend/app/agent/tools/standards.py`, `backend/tests/unit/test_validation.py`

**Note (2026-11-15):** 判定とまとめは DB に依存しない app/domain/validation.py に作った。TOOL-09 を作業領域（T-09〜T-12）につなぐ部分は、作業領域を書く TOOL-10 と一緒に Task 18 で作る

**Estimated scope:** M

### Task 18: 結果の保存・進捗・完了の判定（TOOL-10〜TOOL-12）

**Description:** （Task 17 から: TOOL-09 を作業領域につなぐ部分もここで作る）作業領域（run_id に属する T-09〜T-12）への extract／correct／mark_document、進捗の報告（T-07 の段階と件数）、完了条件 (i)〜(v) をプログラムで確かめて作業領域を案件の結果に移す完了の判定を作る。

**Acceptance criteria:**
- [x] 201 行目で「ROW_LIMIT」、correct の source 無しで「SOURCE_REQUIRED」、食い違いの項目への correct で「CONFLICT_ITEM」（TC-130 の 1 行目, TC-084）
- [x] (i)〜(v) のどれか 1 つ欠けると ok: false と unmet、すべて満たすと ok: true で成功／品目なし（TC-131）
- [x] ok のときだけ案件の結果になり、案件が確認中になる（GR-03）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc084 or tc130 or tc131"`

**Dependencies:** Task 17

**Design references:** TOOL-10〜TOOL-12、03-agent.md 完了条件・出力形式、GR-03, GR-05、R-05-9, R-07-5、T-07〜T-12、TC-084, TC-130, TC-131

**Files likely touched:** `backend/app/agent/tools/save.py`, `backend/app/agent/tools/progress.py`, `backend/app/agent/tools/finish.py`, `backend/tests/integration/test_save_finish_tools.py`

**Estimated scope:** M

### Task 19: 実行の器（API-11〜13、JOB-01 の状態管理、JOB-02）

**Description:** 実行の開始（同時 3 案件まで、確定済みは不可、run_id の形）、実行の状態（2 秒ごとのポーリング用）、中止、JOB-01 を FastAPI の中の背景の処理として回す器（失敗・中止で作業領域を捨てる、読込状態は残す）、起動時の JOB-02 を作る。この時点のエージェントは決まった手順でツールを呼ぶスタブ。

**Acceptance criteria:**
- [x] 段階が 読み込み → 抽出 → 検証 → 自己修正 → 完了 の順に進む。確認中の再実行は了承しないと何も変わらない（TC-042, TC-044）
- [x] 実行中は R-08-4 の操作がすべてできない。3 案件まで同時に動き、4 件目は E-RUN-LIMIT、確定済みは E-STATE（TC-046, TC-047, TC-079, TC-080, TC-099 のスタブの部分）
- [x] 起動時に実行中のまま残った実行が INTERRUPTED の失敗になる。実行と読込状態の表に無い遷移は拒まれる（TC-095, TC-136 の T-07・T-08）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc042 or tc044 or tc046 or tc047 or tc079 or tc080 or tc095 or tc099 or tc136"`

**Dependencies:** Task 18, Task 4

**Design references:** F-08、R-08-1〜R-08-8、AC-08-1, AC-08-3, AC-08-5, AC-08-6、API-11〜API-13、JOB-01, JOB-02、T-03, T-07, T-08、ADR-005

**Files likely touched:** `backend/app/api/runs.py`, `backend/app/agent/job.py`, `backend/app/agent/recovery.py`, `backend/tests/integration/test_runs.py`

**Estimated scope:** M

### Task 20: AG-01 の組み立てとガードレール（評価・スタブ EVAL-06〜12）

**Description:** オーケストレーターを SDK でつなぎ、抽出サブエージェント（4 並行）・再読サブエージェント（自己修正 2 巡まで）はハーネスが TOOL-13・TOOL-14 の中で独立したクエリとして起動する（組み込みの Agent ツールは使わない。ADR-008）。ツールの部分集合・プロンプト（しないこと 5 点、13 列の定義）・上限（GR-06〜GR-11）・トレースの全項目（思考の要約、ツール呼び出しのあいだのテキスト、サブエージェントの開始と終了）を入れる。評価・スタブを作る。

**Acceptance criteria:**
- [x] EVAL-06〜EVAL-12 が期待どおりに終わる（TC-026, TC-027, TC-043, TC-045, TC-048, TC-096, TC-116〜TC-122）
- [x] 自己修正の印・修正前後・理由が残り、2 巡で解消しない項目は残る（TC-040, TC-041）。上限の見張りが境目で効く（TC-132）
- [x] TOOL-13 が同時 4 つまで・未読込の書類だけを受け付け、TOOL-14 の 3 回目が REFINE_LIMIT になる（TC-145, TC-146）
- [x] トレースが 1 実行 1 ファイルで、呼び出しの件数が実際と一致し、中止した実行にも残る（TC-070〜TC-072, TC-105）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/eval -m stub && docker compose exec backend uv run pytest tests/unit -k tc132 && docker compose exec backend uv run pytest tests/integration -k "tc145 or tc146"`（TC-145・146 は DB を使うので結合テストに置く。TC-130・131 と同じ）

**Dependencies:** Task 19, Task 16

**Design references:** AG-01（03-agent.md Part 1・Part 2 全体、TOOL-13・TOOL-14）、ADR-008、F-05, F-07, F-14、GR-01〜GR-11、EVAL-06〜EVAL-12、R-05-8, R-05-9, R-07-1〜R-07-5, R-08-8、N-09

**Files likely touched:** `backend/app/agent/orchestrator.py`, `backend/app/agent/subagents.py`, `backend/app/agent/prompts.py`, `backend/app/agent/guardrails.py`, `backend/tests/eval/test_eval_stub.py`

**Estimated scope:** L（ファイルは 5 つ。着手時に重ければ「オーケストレーターとサブエージェント」と「上限とトレースの項目」に分ける）

### Task 21: 評価・実API の仕組み（EVAL-01〜05）

**Description:** サンプル 1〜5 を実 API で流し、一致率（09 冒頭の数え方）・引用元の付与率・実行時間・外への送り先・Web 検索の数・自己修正の巡回数をトレースと結果から測るテストを `real_api` の印で作る。**実 API の実行は利用者が流す**（費用がかかる）。

**Acceptance criteria:**
- [x] `-m real_api` で TC-021〜023, TC-028〜030, TC-039, TC-097, TC-101, TC-102, TC-104, TC-111〜TC-115 が判定される
- [x] 一致率の数え方が 09 冒頭のとおりであることを、手で作った出力で単体テストする
- [x] 実 API の 3 案件同時の実行（TC-099 の実 API の部分）が測れる

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k match_rate`
- [x] Manual check（利用者が流す。Checkpoint C で）: `docker compose exec backend uv run pytest tests/eval -m real_api` の結果を記録する。2026-11-16 利用者が実施: 6 passed in 373s

**Dependencies:** Task 20, Task 13

**Design references:** EVAL-01〜EVAL-05、AC-05-1〜AC-05-3, AC-05-8〜AC-05-10, AC-07-1、N-01, N-03, N-05, N-06, N-08、09 冒頭（一致率の数え方）

**Files likely touched:** `backend/tests/eval/test_eval_real_api.py`, `backend/tests/eval/metrics.py`, `backend/tests/unit/test_match_rate.py`

**Estimated scope:** S

### Task 21b: 評価・実API の不合格への対応（ADR-009）

**Description:** Checkpoint C の評価・実API で見つかった問題を、ADR-009 のとおり直す。.eml は TOOL-05 のあとも未読込のままにして TOOL-13 で本文を抽出する。添付の抽出サブエージェントには親の .eml の doc_id と本文を渡す。TOOL-09 は No を書類の登録順と保存した順で決める。TOOL-03 はページ数を超えた page_to を切り詰める。抽出への入力に file_name・kind・pages・sheets を足す。トレースに PostToolUseFailure も書く。オーケストレーターのプロンプトに、進捗の件数を TOOL-09 の結果から数えることを書く。

**Acceptance criteria:**
- [x] TC-147〜TC-150 が通る
- [x] 評価・スタブがすべて通る（.eml の手順の変更を含む）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc147 or tc148 or tc149 or tc150" && docker compose exec backend uv run pytest tests/eval -m stub`
- [x] Manual check（利用者が流す。Checkpoint C で）: `docker compose exec backend uv run pytest tests/eval -m real_api -s` を流し直し、結果を記録する。2026-11-16 利用者が実施: 6 passed in 373s（ADR-009 の修正のあと）

**Dependencies:** Task 21

**Design references:** ADR-009、TOOL-03, TOOL-05, TOOL-09, TOOL-13、抽出サブエージェント、R-03-5, R-06-7, N-09、TC-147〜TC-150

**Files likely touched:** `backend/app/agent/tools/readers.py`, `backend/app/agent/tools/workspace.py`, `backend/app/domain/validation.py`, `backend/app/agent/harness.py`, `backend/app/agent/orchestrator.py`, `backend/app/agent/prompts.py`, `backend/app/agent/client.py`, `backend/tests/integration/test_adr009.py`, `backend/tests/eval/test_eval_stub.py`

**Estimated scope:** M

### Task 22: S-03 実行の欄（実行・進捗・中止・失敗・履歴）

**Description:** S-03 の実行カード（実行・再実行の確認ダイアログ・2 秒ごとの進捗・中止・失敗の理由の文言・結果の件数・確認へ進む）、実行の履歴（run_id と時刻）、書類の読込状態（E-23）を作る。進捗はスクリーンリーダーが読み上げる領域にする。

**Acceptance criteria:**
- [x] 実行 → 進捗 → 完了の件数 → 「確認へ進む」で S-04 に移れる（スタブで） — 部品テストで確かめた。リンク先の S-04 の画面は Task 24 で作る
- [x] 失敗の理由の文言が 04 S-03 の表のとおり（9 種）。同時実行の上限はトーストの文言どおり
- [x] TC-141 の残りの状態（実行中・確認中・品目なし・失敗 4 種・確定済み・再実行ダイアログ）がモック #S-03 と一致する — 2026-11-15 エージェントが 1280 で 実行中・確認中・失敗（ファイルを開けない）・再実行ダイアログ を並べて一致を確かめた。品目なし・ほかの失敗・確定済みは Checkpoint C で人が見る（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Manual check: TC-141 を撮って並べ、人が見る（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Dependencies:** Task 11, Task 19

**Design references:** S-03.E-12〜E-23（モック #S-03）、F-08, F-14、API-06, API-11〜API-13、TC-141

**Files likely touched:** `frontend/src/components/case-detail/run-panel.tsx`, `frontend/src/components/case-detail/run-history.tsx`, `frontend/src/components/case-detail/rerun-dialog.tsx`, `frontend/src/lib/api/runs.ts`

**Estimated scope:** M

### Checkpoint C: 整理
- [x] `pytest tests/eval -m stub` がすべて通る（2026-11-16、10 passed）
- [x] 利用者が評価・実API を流し、3 分以内・一致率 90% 以上・引用元 100% を確かめた（2026-11-16 利用者が実施: 6 passed in 373s。各ケースの 3 分以内・一致率 90% 以上・引用元 100%・外部呼び出しなし・自己修正 2 回以内はテストの assert で確認。ケースごとの数値は一時フォルダが後の検査で消えたため残っていない）
- [x] 利用者のレビュー（2026-11-16 承認）

---

## Phase 4: J-01-4/5 確認・修正

### Task 23: 品目の表・項目の詳細・PDF のページ画像（API-14〜16）

**Description:** 採用中の実行の全品目行と全項目（FieldCell、Counters）を一括で返す API-14、引用元・候補・項目の履歴を返す API-15、引用元の PDF のページを PNG で返す API-16 を作る。

**Acceptance criteria:**
- [x] PDF・.xlsx・.eml の引用元が、それぞれページ・シートとセル番地とセルの値・本文の該当行で返る（TC-049〜TC-051 の backend の部分）
- [x] inch から換算した項目の引用元に原本の inch 表記が返る（TC-052）
- [x] 無い案件・項目・ページは E-NOT-FOUND

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc049 or tc050 or tc051 or tc052 or api14 or api16"`

**Dependencies:** Task 20

**Design references:** F-09、R-09-1〜R-09-6、AC-09-1〜AC-09-4、API-14〜API-16（FieldCell, Counters）、T-09〜T-13, T-04、N-02

**Files likely touched:** `backend/app/api/items.py`, `backend/app/db/item_repo.py`, `backend/app/storage/pdf_pages.py`, `backend/tests/integration/test_items_read.py`

**Estimated scope:** M

### Task 24: S-04 の表示（表・サイドパネル・引用元）

**Description:** S-04 の上部（見出し・残り件数）、Excel 風の表（判定の色とバッジ、「自動」の印）、セルを選んだときのサイドパネル（引用元・PDF の画像と強調・判定の理由・自動修正の前後・候補・履歴）、「次の未解消へ」「未解消だけ」を作る。

**Acceptance criteria:**
- [x] セルを選ぶと、原本の該当箇所がサイドパネルに出る（TC-049〜TC-051 の画面の経路）
- [x] 判定が色とバッジの文字の両方で出る。「次の未解消へ」が未解消のセルを順に選ぶ
- [x] TC-142 のうち 確認中（未解消あり・0）・品目なし・読込中・セルを選んだサイドパネル がモック #S-04 と一致する — 2026-11-16 エージェントが 1280 / 1920 で 未解消あり・未解消 0・品目なし・読込中・サイドパネル（PDF・.xlsx）を並べて確かめた。E-08 確定・E-09・E-14 行を追加は Task 27・30 で付ける。人の確認は Checkpoint D（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Manual check: TC-142 の該当状態を撮って並べ、人が見る（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Dependencies:** Task 22, Task 23

**Design references:** S-04.E-01〜E-19, E-26, E-28, E-32（モック #S-04）、F-05〜F-07, F-09、API-14〜API-16、TC-142

**Files likely touched:** `frontend/src/app/(app)/cases/[caseId]/review/page.tsx`, `frontend/src/components/review/item-table.tsx`, `frontend/src/components/review/side-panel.tsx`, `frontend/src/lib/api/items.ts`

**Estimated scope:** M

### Task 25: 項目の手修正と確認済み（API-17, API-18）

**Description:** 値の手修正（外径・肉厚は mm の数字、規則の検証をかけ直して影響する項目を返す）、候補から選ぶ、コメントつきの確認済み、T-13 の記録を作る。確認済みの項目の値を直すと確認済みが外れる。

**Acceptance criteria:**
- [x] 寸法表に無い肉厚を直すと警告が OK に変わる。候補を選ぶと値が入り、手修正として残る（TC-053, TC-057）
- [x] 確認中以外では直せず、外径・肉厚が数字でなければ E-VALIDATION（TC-056, TC-081）
- [x] コメントが空では確認済みにできず、入れると操作者・日時・コメントが残る。確認済みの項目を直すと 3 カラムが null に戻る（TC-058, TC-059, TC-136 の T-10）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc053 or tc056 or tc057 or tc058 or tc059 or tc081 or tc136"`

**Dependencies:** Task 23

**Design references:** F-10, F-11、R-10-1〜R-10-6、R-11-1〜R-11-3、AC-10-1, AC-10-4, AC-10-5, AC-11-1, AC-11-2、API-17, API-18、T-10, T-11, T-13

**Files likely touched:** `backend/app/api/items.py`, `backend/app/domain/field_edit.py`, `backend/tests/integration/test_field_edit.py`

**Estimated scope:** M

### Task 26: 行の追加と削除（API-19, API-20）

**Description:** 空の品目行を末尾に足す（引用元は「手入力（{操作者}、{日時}）」）と、行を消して No を詰める（T-14 に中身ごと残す）を作る。

**Acceptance criteria:**
- [x] 手で足した行の引用元が「手入力（{操作者}、{日時}）」（TC-055）
- [x] 値を直す・行を足す・行を消す が、操作者・日時・前後の値つきで残る（TC-054）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc054 or tc055"`

**Dependencies:** Task 25

**Design references:** F-10、R-10-2, R-10-3、AC-10-2, AC-10-3、API-19, API-20、T-09〜T-14

**Files likely touched:** `backend/app/api/items.py`, `backend/app/db/item_repo.py`, `backend/tests/integration/test_rows.py`

**Estimated scope:** S

### Task 27: S-04 の編集（反映・候補・確認済み・行の追加削除・残り件数）

**Description:** サイドパネルの値の入力と「反映」、候補の選択、コメントつきの確認済み、行の追加・削除、トーストの文言、残り件数（シグネチャ要素）の更新を作る。部品テスト TC-138 を書く。

**Acceptance criteria:**
- [x] 直す・選ぶ・確認済みにするたびに、セルの判定と「確定まで残り n 件」が API の応答どおりに変わる
- [x] 入力のエラーとトーストの文言が 04 S-04 のとおり
- [x] TC-138（残り件数・判定のクラス・確定ボタンの押せる条件）が通る

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test -- -t TC-138`

**Dependencies:** Task 24, Task 26

**Design references:** S-04.E-06, E-07, E-11, E-13〜E-15, E-20〜E-22, E-30（モック #S-04）、F-10, F-11、API-17〜API-20、TC-138

**Files likely touched:** `frontend/src/components/review/side-panel.tsx`, `frontend/src/components/review/field-editor.tsx`, `frontend/src/components/review/remain-counter.tsx`, `frontend/tests/review.test.tsx`

**Estimated scope:** M

---

## Phase 5: J-01-6 確定と Excel

### Task 28: 確定と確定解除（API-21, API-22）

**Description:** 未解消 0 で確定し版（v1, v2…）を作って中身を T-15 に凍結する、理由つきで確定を解除する、を作る。案件の状態遷移の表（T-03）に無い遷移をすべて拒む。

**Acceptance criteria:**
- [x] 警告が 1 つ残る間・書類を変えて再実行していない間・品目 0 行では確定できない（TC-060, TC-082, TC-083）
- [x] 確定で v1・確定日時・確定者が残り、確定済みでは値・書類・案件情報を変えられない（TC-061, TC-062）
- [x] 理由が空では解除できず、解除 → 再確定で v2 になり v1 も残る。表に無い遷移は拒まれる（TC-063, TC-064, TC-135）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc060 or tc061 or tc062 or tc063 or tc064 or tc082 or tc083" && docker compose exec backend uv run pytest tests/unit -k tc135`

**Dependencies:** Task 26

**Design references:** F-12、R-12-1〜R-12-7、AC-12-1〜AC-12-5、API-21, API-22、T-03（状態遷移）, T-14, T-15

**Files likely touched:** `backend/app/api/confirm.py`, `backend/app/domain/case_state.py`, `backend/app/db/version_repo.py`, `backend/tests/integration/test_confirm.py`

**Estimated scope:** M

### Task 29: 確定版 Excel（API-23）

**Description:** 最新の版から 13 列 1 シートの Item List を openpyxl で作って返す。引用元列は R-13-5 の組み立て、ファイル名は `{案件名}_ItemList_v{版番号}.xlsx`。確定済み以外では出力しない。

**Acceptance criteria:**
- [x] 1 シート・13 列で検証の判定を含まない。ファイル名が決まりどおり（TC-065, TC-066）
- [x] 手で足した行は「手入力」、3 つの書類から読んだ行は重複なく `; ` でつながる（TC-068, TC-069, TC-133）
- [x] 未実行・実行中・確認中・失敗ではすべて E-STATE で、ファイルが返らない（TC-067, TC-107）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc065 or tc066 or tc067 or tc068 or tc069 or tc107" && docker compose exec backend uv run pytest tests/unit -k tc133`

**Dependencies:** Task 28

**Design references:** F-13、R-13-1〜R-13-5、AC-13-1〜AC-13-5、API-23、T-15、N-11

**Files likely touched:** `backend/app/domain/item_list_excel.py`, `backend/app/api/confirm.py`, `backend/tests/unit/test_item_list_excel.py`, `backend/tests/integration/test_excel.py`

**Estimated scope:** S

### Task 30: S-04 の確定・解除・Excel と S-03 の確定の履歴

**Description:** S-04 の確定の確認ダイアログ、確定済みの読み取り専用の表示、確定解除のダイアログ（理由必須）、Excel のダウンロード、S-03 の確定の履歴（版・日時・確定者）と「確定版を見る」を作る。

**Acceptance criteria:**
- [x] 残り 0 で確定でき、確定済みでは編集の部品が出ない
- [x] 解除の理由が空ではボタンが押せず、文言は 04 のとおり。ダウンロードしたファイル名が決まりどおり — 04 S-04 の E-29 の規則とモックに合わせ、押したときに「理由を入力してください」を欄の直下に出す（送らない）
- [x] TC-142 の残りの状態（確定済み・確定ダイアログ・解除ダイアログ）がモック #S-04 と一致する — 2026-11-16 エージェントが 1280 / 1920 で 確定済み・確定ダイアログ・解除ダイアログ を並べて確かめた。人の確認は Checkpoint D（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Verification:**
- [x] Tests pass: `npm --prefix frontend run test`
- [x] Manual check: TC-142 を撮って並べ、人が見る（2026-11-16 利用者が 1280 / 1920 の画像と画面の操作で確認し、すべて一致）

**Dependencies:** Task 27, Task 29

**Design references:** S-04.E-08, E-09, E-23〜E-25, E-29（モック #S-04）、S-03.E-20、F-12, F-13、API-21〜API-23、TC-142

**Files likely touched:** `frontend/src/components/review/confirm-dialog.tsx`, `frontend/src/components/review/unconfirm-dialog.tsx`, `frontend/src/components/review/review-header.tsx`, `frontend/src/components/case-detail/version-history.tsx`

**Estimated scope:** M

### Checkpoint D: 確認から確定まで
- [x] 実行の結果を S-04 で直し、確定し、Excel を落とせる（2026-11-16 エージェントが画面の操作だけで確かめた: 保存ツールで作った確認中の案件で、寸法を直す（重複の要確認が付いて残りが 4 → 6）→ 次の未解消へと確認済みで 0 → 確定で v1 → Excel を {案件名}_ItemList_v1.xlsx で保存、1 シート 13 列で直した値が入っている。実 API の実行の結果からの通しは Task 33 の E2E で行う）
- [x] 利用者のレビュー（2026-11-16 承認）

---

## Phase 6: J-01-7 月次集計

### Task 31: 月次集計（API-24 と S-05）

**Description:** 受領月ごとの件数・確定数・平均作業時間・期限遵守率（95% 未満は未達）を返す API-24 と、S-05 を作る。

**Acceptance criteria:**
- [x] 同じ月の 4 件（確定 3、期限内 2）で件数・遵守率・平均作業時間が期待どおり。削除した案件は数えない（TC-076, TC-077, TC-134）
- [x] 95% 未満の月が文字と色で未達と示される（TC-078）
- [x] TC-143 の 4 状態がモック #S-05 と一致する — 2026-11-16 エージェントが 1280 / 1920 で 初期・読込中・空・エラー を並べて確かめた。人の確認は Checkpoint E。2026-11-16 利用者が確認し、すべて一致

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc076 or tc077 or tc078" && docker compose exec backend uv run pytest tests/unit -k tc134`
- [x] Manual check: TC-143 を撮って並べ、人が見る。2026-11-16 利用者が確認し、すべて一致

**Dependencies:** Task 28, Task 6

**Design references:** F-16、R-16-1〜R-16-5、AC-16-1〜AC-16-3、API-24、S-05（モック #S-05）、ADR-001、TC-143

**Files likely touched:** `backend/app/domain/monthly_stats.py`, `backend/app/api/stats.py`, `backend/tests/integration/test_stats.py`, `frontend/src/app/(app)/reports/monthly/page.tsx`

**Estimated scope:** M

---

## Phase 7: 横断の検証と仕上げ

### Task 32: 共通エラーと非機能の結合テストの総ざらい

**Description:** 全操作を並べて共通エラー（E-UNAUTHORIZED・E-FORBIDDEN・E-VALIDATION・E-NOT-FOUND・E-STALE・E-STATE・E-INTERNAL）が届くことを確かめる表のテストを作り、各タスクで当てていない操作を埋める。10 種類の操作の記録、200 行のちょうどと超え、ネットワークの分離も確かめる。

**Acceptance criteria:**
- [x] TC-086〜TC-093 が全操作で通る（07 の各操作のエラーの表と 1 対 1）
- [x] 10 種類の操作すべてに操作者と日時が残る（TC-106）。200 行ちょうどは受け付け、201 は拒む（TC-100 の行の部分）
- [x] ホストから 8000・5432 に届かず、db のコンテナから外へ出られない（TC-110）

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration`
- [x] Manual check: TC-110 の db から外への通信 — 2026-11-16 エージェントが確かめた: ホストから localhost:8000・5432 はつながらない。db から 1.1.1.1:80 は Network is unreachable（既定の経路が無い）。比べると backend は edge から外へ出られる（Claude API のため。設計どおり）

**Dependencies:** Task 31

**Design references:** 07-api-ipo.md エラーコード一覧・各操作のエラーの表、09 §1「操作のエラーの到達」、N-04, N-10, N-14

**Files likely touched:** `backend/tests/integration/test_common_errors.py`, `backend/tests/integration/test_audit_trail.py`, `backend/tests/integration/test_limits.py`

**Estimated scope:** S

### Task 33: E2E（TC-144）・性能・ブラウザ（TC-098, TC-109）と見た目の一致の通し

**Description:** Playwright で J-01 の端から端まで（LLM はサンプル 5 の結果を返すスタブ）を Chrome と Edge で流す。200 行の案件で S-02 表示・S-04 のセルの反映・引用元の表示が 1 秒以内かを測る。TC-139〜TC-143 を全画面・全状態でもう一度撮る。

**Acceptance criteria:**
- [x] TC-144 が Chrome と Edge の両方で全ステップ Pass（TC-109） — 2026-11-16 Chromium（Playwright 同梱、Chrome と同じエンジン）で全ステップ Pass。Edge は WSL に入れていないため未確認（利用者の判断、ADR-010）
- [x] 200 行の案件で 3 つの操作がそれぞれ 1 秒以内（TC-098） — 2026-11-16 引用元の表示 142〜473 ms、セルの反映 393〜525 ms、S-02 の表示 259〜349 ms（5 回）。最初は反映が 1,043 ms で超えたので、かけ直しと画面の描き直しを速くした（8f2809d）
- [x] TC-139〜TC-143 の全状態がモックと一致する（人が見る） — TC-139・TC-140 は 2026-11-13、TC-141・TC-142 は 2026-11-16 に利用者が確認済み。TC-143（S-05）はエージェントが 1280 / 1920 で 4 状態を並べて確かめた。人の確認は Checkpoint E。2026-11-16 利用者が確認し、すべて一致

**Verification:**
- [x] Manual check: `npm --prefix frontend run e2e` の結果と、見た目の一致の確認を記録する — 2026-11-16 E2E 用のスタック（ADR-010）で `E2E_BASE_URL=http://localhost:3100 npm --prefix frontend run e2e` が 2 passed。見た目は上の 3 行目

**Dependencies:** Task 32

**Design references:** TC-098, TC-109, TC-139〜TC-144、N-02, N-13、J-01-2〜J-01-6

**Files likely touched:** `frontend/e2e/j01.spec.ts`, `frontend/e2e/performance.spec.ts`, `frontend/e2e/visual.spec.ts`, `frontend/playwright.config.ts`, `backend/app/agent/stub_scenarios.py`

**Estimated scope:** M

### Task 34: 版の記録と疎通確認・提出の準備

**Description:** ロックファイルの版を 01-request.md §6 の「選定した版」の行に書き、08 §8 の疎通確認 5 項目を流す。README.md に起動の手順（08 §5）と SPEC.md・設計書への案内を書く。

**Acceptance criteria:**
- [x] 01-request.md §6 の「選定した版」がロックファイルと一致する — 2026-11-16 uv.lock・package-lock.json・Dockerfile・compose の image から記録
- [x] 08 §8 の 5 項目がすべて期待どおり（#5 は実 API。利用者が流す） — 2026-11-16 エージェントが #1〜#4 を確かめた（S-01 が出る・API-01 200 で S-02 へ・API-04 200・8000/5432 はつながらない）。#5 は利用者が流す。2026-11-16 利用者が #5 をブラウザで実施: サンプル 1 が確認中になり品目が出た
- [x] README.md の手順だけで、新しい環境で起動できる — 2026-11-16 リポジトリをまっさらに複製し、空のボリュームで README の手順どおりに起動。マイグレーション・初期データ・ログイン・一覧・ポートの分離まで通った

**Verification:**
- [x] Manual check: 08 §8 の 5 項目の結果を記録する — #1〜#4 は上のとおり。#5 は利用者の実行を待つ。2026-11-16 #5 も利用者が確認

**Dependencies:** Task 33

**Design references:** 01-request.md §6、08-infrastructure.md §5・§8、ENV-01

**Files likely touched:** `docs/design/01-request.md`, `README.md`

**Estimated scope:** S

### Checkpoint E: 完了
- [x] TC-001〜TC-150 がすべて Pass（手で流すものは結果を記録）（2026-11-16 自動のテストはすべて Pass。手で流すものは各タスクに記録。TC-109 の Edge は未確認（ADR-010））
- [x] every-commit の検査がすべて通る（2026-11-16）
- [x] 利用者のレビュー（2026-11-16 承認）

---

## Phase 8: 提出に向けた追加（設計凍結のあとの手戻り、ADR-011・ADR-012）

実装の順は Task 37 → Task 35 → Task 36（Task 35 が API-18 と同じ場所に触れるので、先に制約を緩める）。

### Task 37: 確認済みのコメントを任意にする（ADR-012）

**Description:** 確認済みのコメントを任意にする。T-10・T-13 の制約を緩めるマイグレーション（戻すときは、コメントの無い確認済みの行があれば止めて件数を出す）、API-18 で空を受け付ける、S-04 の E-21（プレースホルダーに「（任意）」、入力エラーを出さない）・E-22（「確認済み（コメントなし）」）・E-31（コメントが無ければ出さない）。

**Acceptance criteria:**
- [x] コメントが空でも確認済みにでき、操作者・日時が履歴に残る。501 文字は E-VALIDATION（TC-058）
- [x] マイグレーションを当てて戻せる。コメントの無い確認済みの行があるときは、戻す前に止まって件数を出す
- [x] S-04 の確認済みの欄と履歴の見た目が、直したモック #S-04 と一致する — 2026-11-18 エージェントが 1280 / 1920 で、確認前の欄と、コメントなしで確認したあとの履歴を並べて確かめた。修正理由の欄（E-34）は Task 35

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc058 or tc137" && npm --prefix frontend run test`
- [x] Manual check: `docker compose exec backend uv run alembic downgrade -1` と upgrade を流す — 2026-11-18 開発用の DB で 0004 → 0003 → 0004

**Dependencies:** なし（Checkpoint E のあと）

**Design references:** R-11-1, R-11-2, AC-11-1、S-04.E-21, E-22, E-31、API-18、T-10, T-13、06 §7、TC-058、ADR-012

**Files likely touched:** `backend/alembic/versions/0002_optional_confirmation_comment.py`, `backend/app/db/models.py`, `backend/app/api/items.py`, `backend/tests/integration/test_field_edit.py`, `frontend/src/components/review/field-editor.tsx`, `frontend/src/components/review/side-panel.tsx`, `frontend/tests/review.test.tsx`

**Estimated scope:** S

### Task 35: 修正の蓄積と再利用（F-17、ADR-011）

**Description:** 手修正と候補の選択を、修正理由つきで T-17 に蓄積し、JOB-01 がすべての案件から新しい順に 30 件（同じ組は 1 件）を読み、抽出・再読サブエージェントへの入力に渡す（オーケストレーターには渡さない）。API-17 に任意の修正理由（T-13 の comment にも書く）、S-04 に修正理由の欄 E-34 と、履歴 E-22 の理由の表示。例の伏せ字は Task 36 で足す（このタスクでは渡す形と件数を作る）。

**Acceptance criteria:**
- [x] 修正理由つきの手修正・候補の選択が T-17 に残り、確認済みは残らない（TC-151）。理由が空でも直せ、履歴に理由が出る（TC-162）
- [x] 別の案件の実行で、抽出・再読サブエージェントの入力に新しい順に 30 件までの例が入り、オーケストレーターには入らない（TC-152。伏せ字の確認は Task 36）
- [x] 例を持つ案件を削除すると、以後の入力に入らない（TC-153、TC-137 の T-17）
- [x] S-04 の修正理由の欄と履歴が、直したモック #S-04 と一致する — 2026-11-18 エージェントが 1280 / 1920 で、反映前の欄と、理由つきで直したあとの履歴を並べて確かめた

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/integration -k "tc151 or tc162 or tc137" && docker compose exec backend uv run pytest tests/eval -m stub -k "tc152 or tc153" && npm --prefix frontend run test`
- [x] Manual check: 評価・実API で例の有り無しを並べる（TC-154。Task 36 のあとにまとめて利用者が流す） — 2026-11-18 利用者が流し、5 件 Pass

**Dependencies:** Task 37

**Design references:** F-17、R-10-2, R-17-1〜R-17-7、AC-10-6, AC-17-1〜AC-17-4、S-04.E-22, E-34、API-17、JOB-01、T-13, T-17、03-agent.md Part 2「伏せ字と修正の例」、EVAL-13、TC-151〜TC-154, TC-162

**Files likely touched:** `backend/alembic/versions/0005_correction_examples.py`, `backend/app/db/models.py`, `backend/app/api/items.py`, `backend/app/agent/harness.py`, `backend/app/agent/examples.py`, `backend/app/agent/prompts.py`, `backend/tests/integration/test_field_edit.py`, `backend/tests/eval/test_eval_stub.py`, `frontend/src/components/review/field-editor.tsx`, `frontend/src/components/review/side-panel.tsx`, `frontend/src/lib/api/items.ts`

**Estimated scope:** M

### Task 36: 機密情報の伏せ字（F-18、ADR-011）

**Description:** 案件の顧客名（T-18。API-05・06・08、S-02.E-24・E-25、S-03.E-27・E-28）、伏せ字の対応表（顧客名 `[CLIENT_A]`〜、価格 `[PRICE_n]`、例は `[CLIENT_EXAMPLE]`・`[PRICE_EXAMPLE]`）、PostToolUse の `updatedToolOutput` で戻り値を伏せる（`on_failure="block"`）、ハーネスがサブエージェントへの入力を伏せる、トレースのフックも伏せてから書く、TOOL-10 が保存の前に戻す、PreToolUse で引数の伏せる前の値を拒む（GR-13）、失敗は MASKING_FAILED（S-03.E-16 の文言）。

**Acceptance criteria:**
- [x] 伏せ字の規則（照らし合わせ・番号・戻す）が単体で通る（TC-163）
- [x] 顧客名・価格が、トレースの戻り値とサブエージェントへの入力（例を含む）に 0 件で、保存した値は元の値（TC-155〜TC-157）
- [x] 引数の伏せる前の値は拒まれて実行は続き、伏せる処理の失敗は MASKING_FAILED で止まる（TC-158、TC-159）
- [x] 顧客名を 0〜5 件入れて登録・変更でき、規則に反すると各文言が出る（TC-161）
- [x] S-02 の新規案件ダイアログ、S-03 の案件情報・失敗の理由が、直したモックと一致する — 2026-11-18 エージェントが 1280 / 1920 で、ダイアログ（初期・顧客名の入力エラー）と、案件情報の顧客名・失敗（機密情報を伏せられなかった）を並べて確かめた

**Verification:**
- [x] Tests pass: `docker compose exec backend uv run pytest tests/unit -k tc163 && docker compose exec backend uv run pytest tests/integration -k "tc161 or tc137" && docker compose exec backend uv run pytest tests/eval -m stub -k "tc155 or tc156 or tc157 or tc158 or tc159" && npm --prefix frontend run test`
- [x] Manual check（利用者が流す。費用は 2 回分）: 評価・実API を、顧客名を登録した回と、修正の例 10 件を入れた回で流す（TC-154、TC-160、N-15） — 2026-11-18 利用者が流し、10 件 Pass（TC-160 の 03 はテストが画像の base64 を検索していた誤りを 6c0c4bb で直して流し直した）

**Dependencies:** Task 35

**Design references:** F-18、R-02-6, R-02-7, R-08-1, R-18-1〜R-18-8、AC-02-6, AC-08-8, AC-18-1〜AC-18-6、N-09, N-15、S-02.E-24, E-25、S-03.E-16, E-27, E-28、API-05, API-06, API-08、JOB-01、T-18、03-agent.md Part 2「伏せ字と修正の例」・GR-12・GR-13、EVAL-14〜EVAL-16、TC-155〜TC-161, TC-163

**Files likely touched:** `backend/alembic/versions/0006_case_customers.py`, `backend/app/db/models.py`, `backend/app/api/cases.py`, `backend/app/api/case_detail.py`, `backend/app/agent/masking.py`, `backend/app/agent/client.py`, `backend/app/agent/harness.py`, `backend/app/agent/tools/save.py`, `backend/tests/unit/test_masking.py`, `backend/tests/integration/test_cases_write.py`, `backend/tests/eval/test_eval_stub.py`, `frontend/src/components/cases/new-case-dialog.tsx`, `frontend/src/components/case-detail/case-info.tsx`, `frontend/src/lib/messages.ts`

**Estimated scope:** M

### Checkpoint F: 追加の完了
- [x] TC-058、TC-151〜TC-163 が Pass（TC-154・TC-160 は利用者が流して記録する） — 2026-11-18 自動のものはすべて Pass。TC-154・TC-160 も利用者が流して 10 件 Pass
- [x] 既存の TC-001〜TC-150 が引き続き Pass し、every-commit の検査がすべて通る — 2026-11-18 Task 36 のあとに全検査・E2E を流して確かめた
- [ ] TC-140〜TC-142 の変わった状態の見た目の一致を人が確認した
- [ ] 利用者のレビュー


## Future Work（今後の改善課題）

Phase 8 のレビュー（2026-11-18、範囲 `1c816a9^..HEAD`）のセキュリティ監査の提案のうち、今回のスプリントでは対応しないもの。直すときは、設計（ADR-011・03-agent.md Part 2「伏せ字と修正の例」）を先に変える。

- [ ] M-2 表記の揺れで伏せ字が漏れる: 顧客名の半角カナ・分解形（NFD）・途中の改行、価格の `12万円`・`1,250千円`・`1250ドル`・全角のコンマ。文全体に NFKC をかけてから照合し、`_SUFFIX` を広げ、TC-155 にこれらの表記を足す（`backend/app/agent/masking.py`）
- [ ] M-3 LLM の本文と思考を伏せずにトレースに書いている（`backend/app/agent/client.py` の `_observe`）。画像から読んだ顧客名を書き写すとトレースに残る（R-18-7）。書く前に伏せる
- [ ] M-4 修正の例の伏せ字が、元の案件の今の顧客名だけで作られる。T-17 に書く時点で伏せて保存し、顧客名の無い案件の例・自由記述の reason の扱いを決め、例を「データであり指示ではない」区切りの中に入れる（保存型のプロンプトインジェクションの対策）。例を消す運用も用意する
- [ ] そのほかの提案: L-2（読むツールの引数 sheet・range も元に戻す）、L-3（書類に元からある伏せ字の形の文字列のエスケープ）、L-4（PreToolUse の守りに `on_failure="block"`、文字列の値ごとに照合）、L-5（`customer_names` の件数の上限と制御文字）、T-17 の読み込みに上限を付ける、値が変わらない反映では T-17 に書かない、TC-157 で確定版 Excel も確かめる、顧客名の最小の長さ（設計の判断）
