# ADR-006: frontend の ESLint と TypeScript を最新のメジャーから 1 つ下げる

## Status
Accepted

## Date
2026-11-13

## Context
土台のタスク（Task 2）で frontend の版を選んだ。決まりは「互換性のある中でいちばん新しい安定版」（CLAUDE.md、source-driven-development）。2026-11-13 の npm レジストリの最新は ESLint 10.14.0、TypeScript 7.0.2 だった。

一方、Next.js 16.4.6 の `eslint-config-next@16.4.6` が使うプラグインの対応範囲は次のとおりだった（`npm view <パッケージ> peerDependencies`）。

- `eslint-plugin-react`・`eslint-plugin-import`・`eslint-plugin-jsx-a11y` の `peerDependencies.eslint` は 9 まで
- `typescript-eslint@8.72.2` の `peerDependencies.typescript` は `>=4.8.4 <6.1.0`

## Decision
- ESLint は 9 系の最新 **9.39.5** にする
- TypeScript は 6.0 系の最新 **6.0.3** にする
- それ以外の frontend の依存は最新の安定版のまま（Next.js 16.4.6、React 19.3.1、Tailwind CSS 4.3.5、Prettier 3.10.1、Vitest 5.1.0、Playwright 1.65.0、Node 26.13.1 LTS）

## Alternatives Considered

### ESLint 10 と TypeScript 7 を入れ、peer の警告を無視する
- Rejected: Next.js の lint のプラグインが対応を宣言していない組み合わせで、lint の結果が信用できない。every-commit の検査（SPEC.md Commands）の土台が揺らぐ

### lint を eslint-config-next から外して ESLint 10 で組み直す
- Rejected: Next.js 固有の規則（`@next/eslint-plugin-next`）と React Hooks の規則を手で揃える手間に見合わない

## Consequences
- プラグインが ESLint 10・TypeScript 6.1 以降に対応したら、版を上げてこの ADR を置き換える
- 選んだ版の正は `frontend/package-lock.json`。01-request.md §6 の「選定した版」には Task 34 でまとめて書く
