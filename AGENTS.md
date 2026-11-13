<!-- salt2-bootcamp:conventions -->
## Session conventions (salt2-bootcamp)

**ユーザーとの会話は必ず日本語で行なう。** 説明・質問・指摘・判定・次の一手の案内に加え、作業中の進捗の報告や作業の合間の一言も含め、ユーザーに見える文章はすべて日本語で書く。ユーザーが英語で書いてきた場合も日本語で返す。

コードそのものは対象外。識別子・コメント・コミットメッセージ・ファイルの中身は、そのプロジェクトの既存の慣習に従い、途中で変えない。技術用語とコード上の識別子は訳さず原語のまま使う。

**コミット先は、このリポジトリのそれまでの運用に合わせる。** これまで main に直接コミットしてきたなら main にコミットする。新しいブランチを切るときは、切る前にユーザーに聞く。

**ライブラリ・フレームワーク・クラウドの設定や API は、記憶で書かない。** 書く前に公式ドキュメント（WebFetch / WebSearch）で現行の書き方を確かめ、確かめた URL を ADR かコミットメッセージに残す（`source-driven-development`）。

**ライブラリ・フレームワーク・ツールの版は、利用者に聞かず、記憶や例からも書かない。** 利用者や教材がメジャーバージョンを名指ししたときは、それに従う。それ以外は、入れる時点でレジストリと公式のリリース情報を確かめ、互換性のある中でいちばん新しい安定版を選ぶ。選んだ版はロックファイルに残し、設計書があれば要求定義書 §6 に「土台作成時に選定」として書く。最新から下げたときは理由を ADR に残す（`source-driven-development`）。

**`git add` と `git commit` は、別々の素のコマンドとして実行する。** `git -C` を付けず、リダイレクト・`$(...)`・変数と一緒につながない。そうしないとハーネスの許可ルールに合わず、コミットのたびに確認で止まる。
**利用者が打つのは `bootcamp-` で始まる入口スキルだけ。** 次の一手として案内するときは、利用者のハーネスでの打ち方で書く。Claude Code と OpenCode は `/bootcamp-design`、Codex は `$bootcamp:bootcamp-design`（スキルの本文は Claude Code の形で書いてあるので、Codex では読み替える）。それ以外のスキルを打つよう案内しない。
**`tasks/handoff.md` があれば、作業を始める前に知らせる。** 前のセッションや別のツールが途中で止めて残したもの。利用者に `/bootcamp-handoff resume`（Codex は `$bootcamp:bootcamp-handoff resume`）で受け取れると伝え、受け取るまで中身に沿って動かない。
<!-- /salt2-bootcamp:conventions -->

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->
