# Spec: 引合書整理エージェント

> 設計はウォーターフォールモデルで凍結済み（タグ `design-frozen`、2026-11-12）。この文書は設計書を **引く** だけで、画面・テーブル・契約・テストケースを書き写さない。何を作るかの正は `docs/design/`、この文書の正は「どう作り・どう確かめ・何をしないか」。

## Objective

形式がばらばらな鋼管の引合書類一式（.xlsx / .pdf / .eml）をエージェントが読んで構造化・検証し、引合担当（U-01）が引用元と検証結果を画面で確かめ・直して確定し、確定版の標準 Item List（Excel）を出力するローカル完結の Web アプリを作る。

- 誰の・なぜ: [01-request.md](docs/design/01-request.md) §0〜§4（U-01、J-01、P-01〜P-05）
- 作るもの: [02-requirements.md](docs/design/02-requirements.md) §1 の **F-01〜F-16 のすべて**（F-16 月次集計は Scope 2 だが凍結した設計の範囲に含むので作る）
- 受入基準: 02-requirements.md §2 の全 AC-、§4 の N-01〜N-14
- 範囲外: 01-request.md §0 Out of scope（価格計算・メーカーへの自動送信・メールボックスの監視・過去案件の検索）

## Design Documents

| 文書 | 決めていること | 持つ ID |
|------|--------------|--------|
| [docs/design/README.md](docs/design/README.md) | 索引、ラダー、ID 体系、トレーサビリティ表、ゲートの記録 | — |
| [01-request.md](docs/design/01-request.md) | 課題・ペルソナ・ジャーニー・制約・技術前提（§6） | P-, U-, J- |
| [02-requirements.md](docs/design/02-requirements.md) | 機能一覧・業務ルール・受入基準・非機能要件 | F-, R-, AC-, N- |
| [03-agent.md](docs/design/03-agent.md) | エージェントのミッション・完了条件（Part 1）、ツール・サブエージェント・ガードレール・評価シナリオ・実行の記録（Part 2） | AG-, TOOL-, GR-, EVAL- |
| [04-screens.md](docs/design/04-screens.md) + [mocks/screens.html](docs/design/mocks/screens.html) | 画面・要素・状態・文言・デザイントークン。見た目の正はモック（タグ `mock-agreed`） | S-, E-（要素） |
| [06-data-model.md](docs/design/06-data-model.md) | テーブル・カラム・制約・状態遷移・初期データ・削除 | T- |
| [07-api-ipo.md](docs/design/07-api-ipo.md) | 操作の Input / Process / Output、エラーコード、背景の処理 | API-, JOB-, E-…（コード） |
| [08-infrastructure.md](docs/design/08-infrastructure.md) | コンテナ構成・ネットワーク・設定名・起動と更新・疎通確認 | ENV- |
| [09-verification.md](docs/design/09-verification.md) | テストケース TC-001〜TC-163、レベル、テストデータ、一致率の数え方 | TC- |
| [docs/decisions/](docs/decisions/) | ADR-001〜ADR-005 | ADR- |

実装中に設計と食い違う・設計に無いことが要ると分かったら、コードより先に `/bootcamp-design` で設計書と ADR を直す（手戻りとして記録する）。

## Tech Stack

技術前提は [01-request.md §6](docs/design/01-request.md) と [08-infrastructure.md](docs/design/08-infrastructure.md) の冒頭が正。ここではそれに加えて、実装で使うライブラリを名前で決める。**版はどれも書かない**: 土台のタスクで、レジストリと公式のリリース情報から互換性のある最新の安定版を選び、ロックファイル（`backend/uv.lock`、`frontend/package-lock.json`）に残し、01-request.md §6 の「選定した版」の行に書く（`source-driven-development`）。

| 層 | 名前 | 用途 | 出どころ |
|----|------|------|---------|
| frontend | Next.js（App Router）、TypeScript、Tailwind CSS、shadcn/ui | 画面 S-00〜S-05、`/api/*` の中継 | 01 §6 |
| frontend | npm | パッケージ管理 | この SPEC |
| frontend テスト | Vitest + Testing Library、Playwright | 部品テスト（TC-138 など）、E2E と見た目の一致（TC-098, TC-109, TC-139〜TC-144） | 09 冒頭 |
| frontend 検査 | ESLint、Prettier、`tsc` | lint・整形・型 | この SPEC |
| backend | Python、FastAPI、Pydantic、uv | API-01〜API-24、JOB-01・JOB-02 | 01 §6 |
| backend | SQLAlchemy、Alembic、psycopg | PostgreSQL へのアクセスとマイグレーション | 08 §5（Alembic）、この SPEC |
| backend | argon2-cffi | パスワードのハッシュ（AC-01-5） | この SPEC |
| backend | openpyxl | .xlsx の読み取り（TOOL-02）と確定版 Excel の出力（API-23） | この SPEC |
| backend | pypdfium2 | PDF のテキスト（TOOL-03）とページ画像（TOOL-04、API-16） | この SPEC |
| backend | 標準ライブラリ `email` | .eml の展開（TOOL-05） | この SPEC |
| agent | Claude Agent SDK（Python、`claude-agent-sdk`）、モデル `claude-sonnet-5-5` | AG-01 とサブエージェント 2 種 | 01 §6 |
| backend テスト | pytest、pytest-asyncio、httpx | 単体・結合・評価 | 09 冒頭（pytest） |
| backend 検査 | Ruff、mypy | lint・整形・型 | この SPEC |
| data | PostgreSQL | T-01〜T-16 | 01 §6 |
| 実行 | Docker Compose | frontend / backend / db の 3 コンテナ | 08 §1 |

## Commands

すべてリポジトリの根で実行する。backend の検査とテストは backend のコンテナの中で動かす（db はホストに開けていないため。08 §3、N-14）。先に `docker compose up -d --build` で起動しておく。

```
# 起動・停止
Dev (起動):         docker compose up --build
Dev (背景で起動):   docker compose up -d --build
停止:               docker compose down            # ボリュームは消さない。-v は付けない

# backend（every-commit の検査）
Format check:       docker compose exec backend uv run ruff format --check .
Lint:               docker compose exec backend uv run ruff check .
Typecheck:          docker compose exec backend uv run mypy app
Test (単体):        docker compose exec backend uv run pytest tests/unit
Test (結合):        docker compose exec backend uv run pytest tests/integration
Test (評価・スタブ): docker compose exec backend uv run pytest tests/eval -m stub

# frontend（every-commit の検査）
Format check:       npm --prefix frontend run format:check     # prettier --check .
Lint:               npm --prefix frontend run lint             # eslint .（--fix なし）
Typecheck:          npm --prefix frontend run typecheck        # tsc --noEmit
Test (部品):        npm --prefix frontend run test             # vitest run
Build:              npm --prefix frontend run build

# 手で流す（every-commit には入れない）
評価・実API:        docker compose exec backend uv run pytest tests/eval -m real_api   # 実際の Claude API。費用がかかる。流す前に利用者に聞く
E2E・見た目:        docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml up -d --build
                    E2E_BASE_URL=http://localhost:3100 npm --prefix frontend run e2e   # playwright test e2e/（LLM はスタブ。ADR-010）
                    docker compose -p salt2-e2e -f docker-compose.yml -f docker-compose.e2e.yml down -v
マイグレーション戻し: docker compose exec backend uv run alembic downgrade -1
```

- 検査は check モードだけで書いた。整形をかけるとき（`ruff format`、`prettier --write`）は、変更したファイルに限って意図して流す。
- **凍結したモック `docs/design/mocks/screens.html` はすべての整形・lint の対象外**。`frontend/.prettierignore` と ESLint の ignore に入れる（Prettier と ESLint は `frontend/` の中だけを見る設定にし、`docs/` は対象にしない）。
- 上の npm スクリプトと `uv run` の各ツールは、土台のタスク（T-scaffold、`tasks/plan.md` で番号を振る）で入る。それまでは動かない。
- CI は作らない（08 §5）。上の every-commit の検査を、コミットの前に開発者が手で流す。

## Project Structure

```
docker-compose.yml        → 3 コンテナ・2 ネットワーク・3 ボリューム（08 §1・§3）
.env.example              → 08 §4 の変数名とダミー値。.env は Git に入れない
frontend/                 → Next.js（コンテナ frontend）
  src/app/login/                    → S-01
  src/app/(app)/layout.tsx          → S-00 共通ヘッダー
  src/app/(app)/cases/              → S-02
  src/app/(app)/cases/[caseId]/     → S-03
  src/app/(app)/cases/[caseId]/review/ → S-04
  src/app/(app)/reports/monthly/    → S-05
  src/app/api/[...path]/route.ts    → /api/* を BACKEND_INTERNAL_URL に中継するだけ（外の宛先を持たない。08 §3）
  src/components/ui/                → shadcn/ui の部品（04 §3 のトークンを globals.css の :root に置く）
  src/components/<画面>/            → 画面ごとの部品
  src/lib/api/                      → API-01〜API-24 の型つきクライアント、共通エラー形式の扱い
  src/lib/messages.ts               → 04-screens.md の文言（トースト・エラー）
  tests/                            → Vitest
  e2e/                              → Playwright（E2E・見た目の一致）
backend/                  → FastAPI（コンテナ backend）
  pyproject.toml, uv.lock
  alembic/                          → マイグレーション（T-01〜T-16、初期データ 06 §5）
  app/main.py                       → 起動: 設定の確認 → マイグレーション → JOB-02 → 受付（08 §5）
  app/api/                          → ルーター（API-01〜API-24）、認証・Origin の確認・共通エラー
  app/domain/                       → 業務ルール（期限計算・判定・確定・Excel の 13 列など。R-）
  app/db/                           → SQLAlchemy のモデルとリポジトリ
  app/storage/                      → 原本（DOCUMENT_STORAGE_DIR）とトレース（TRACE_DIR）のファイル
  app/agent/                        → AG-01: ハーネス（JOB-01、GR-01〜GR-11）、tools/（TOOL-01〜TOOL-12）、サブエージェントの定義、プロンプト、トレースのフック
  traces/                           → {run_id}.jsonl（ボリューム trace_storage。Git に入れない）
  tests/unit/  tests/integration/  tests/eval/
  tests/fixtures/samples/01〜05/    → 架空のサンプル 5 案件と正解の JSON（09 冒頭）
docs/design/              → 設計書（凍結）。mocks/screens.html は見た目の正
docs/decisions/           → ADR
tasks/                    → plan.md, todo.md
```

モックは単一 HTML なので、実装はモックを作り直さず、`frontend/` に本物の画面を作る。モックの要素の `data-id` を実装の要素にも付ける（TC-139〜TC-143）。

## Code Style

**設計の ID をコードに残す。** 業務ルール・ツール・ガードレールを実装した箇所には、その ID をコメントか docstring に書く。画面に出す文言は 04-screens.md・07-api-ipo.md の文言を一字一句そのまま使う。

```python
# backend/app/domain/due_date.py
from datetime import date, timedelta


def compute_due_date(received_on: date) -> date:
    """R-02-5: 受領日の翌日から数えて、土日を除いた 3 日目。祝日は考えない。"""
    day, counted = received_on, 0
    while counted < 3:
        day += timedelta(days=1)
        if day.weekday() < 5:  # 月〜金
            counted += 1
    return day
```

```ts
// frontend/src/lib/api/client.ts — 07-api-ipo.md の共通エラー形式をそのまま画面に渡す
export type ApiError = {
  code: `E-${string}`;
  message: string; // 画面にそのまま出せる日本語（07 冒頭）
  details: { field: string; rule: string; message: string }[];
};

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/v1${path}`, { ...init, credentials: "same-origin" });
  if (!res.ok) throw ((await res.json()) as { error: ApiError }).error;
  return (res.status === 204 ? undefined : await res.json()) as T;
}
```

- Python: Ruff の既定 + 型注釈は必須（mypy）。モジュール・関数は snake_case、クラスは PascalCase。DB のテーブル・カラム名は 06-data-model.md のまま
- TypeScript: strict。部品は PascalCase のファイル名、それ以外は kebab-case。API の JSON のフィールド名は 07-api-ipo.md のまま（変換しない）
- 識別子とコメントは英語でも日本語でもよいが、設計の用語と ID は書き換えない
- ログは 1 行 1 件の JSON で標準出力へ。request_id / run_id を付け、書類の中身は書かない（08 §7）

## Testing Strategy

- **正は 09-verification.md**。TC-001〜TC-163 を、書かれたレベル（単体・結合・評価スタブ・評価実API・部品・E2E・見た目の一致）でそのまま作る。テストの名前に TC- を入れる（例 `test_tc007_due_date_monday_to_thursday`、Playwright は `test("TC-144 J-01 の端から端まで", …)`）
- LLM は、単体・結合・評価スタブでは Claude Agent SDK との境目でスタブに差し替える（09 冒頭）。実 API を呼ぶテストは `real_api` の印を付け、every-commit には入れない
- 結合テストは Docker Compose の db に作るテスト専用データベース `test_salt_pipe` を使い、テストのたびにマイグレーションと初期データを当て直す（09 冒頭）
- 見た目の一致（TC-139〜TC-143）は Playwright でモックと実装の両方を 1280 / 1920 で撮り、差分を人が見る
- 実装は `test-driven-development` の順（失敗するテスト → 実装 → 通す）で進める
- カバレッジの数値の閾値は置かない。完了の基準は「全 TC- がテストとして存在し、通る」こと（数値の閾値が要るなら `/bootcamp-constraints` で CONSTRAINTS.md に決める）

## Boundaries

- **Always**
  - コミットの前に Commands の every-commit の検査をすべて流し、通す
  - 設計書の ID・用語・文言・値（上限・期限・列）に合わせる。迷ったら設計書を読み直す
  - ライブラリの API・設定は公式ドキュメントで確かめてから書き、URL をコミットメッセージか ADR に残す
  - `main` に直接コミットする。`git add` と `git commit` は別々の素のコマンドで実行する
  - エージェントの行動はすべて `backend/traces/{run_id}.jsonl` に書く（N-09）
- **Ask first**
  - Tech Stack の表に無い依存を足す、表のライブラリを替える、最新の安定版から下げる
  - 設計書（`docs/design/`）・モック・ADR を変えること（`/bootcamp-design` を通す）
  - 評価・実API（`-m real_api`）を流す（費用がかかる）
  - `docker compose down -v` などボリュームを消す操作
- **Never**
  - `.env`・API キー・パスワードをコミットする、ログやトレース以外に書類の中身を書く
  - 実在の社外秘の書類をテストデータやリポジトリに入れる
  - Claude Agent SDK の組み込みツール（ファイル操作・コマンド・Web 検索・Web 取得）を使える設定にする、Claude API 以外へ通信する（GR-01, GR-04）
  - 確定の前に確定版を出力する経路を作る（N-11）
  - 凍結したモック `docs/design/mocks/screens.html` を整形・自動修正にかける
  - 失敗するテストを消す・skip する・期待値を弱めて通す

## Success Criteria

- 09-verification.md の TC-001〜TC-163 がすべて、指定のレベルで Pass する（評価・実API と E2E・見た目の一致は手で流して結果を記録する）
- 特に: N-01（各サンプル 3 分以内、TC-097）、N-05（一致率 90% 以上、TC-101）、N-06（引用元 100%、TC-102）、N-08（Claude API 以外への送り先 0 件、TC-104）、N-11（確定前に出力しない、TC-107）、N-12（削除後に記録・原本・トレースが 0 件、TC-108）
- 08-infrastructure.md §8 の疎通確認 5 項目がすべて期待どおり
- README.md のトレーサビリティ表のどの行も、コードとテストまでたどれる
- 01-request.md §6 の「選定した版」の行が、ロックファイルの版で埋まっている

## Open Questions

なし（設計は凍結済み。上の Tech Stack で「この SPEC」と書いたライブラリと、Project Structure の画面の URL は、このレビューで合意を取る）。
