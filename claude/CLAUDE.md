@../AGENTS.md

# Claude Code 固有の指示

共通ルールは上で取り込んだ `AGENTS.md` にある。**このファイルには Claude Code でしか成立しないものだけを置く。**両方に効く規範を足したくなったら `AGENTS.md` 側に書く。

## 一般形の指示に対応する実体

`AGENTS.md` はツール非依存に書いてあるので、参照先をここで具体化する。

| `AGENTS.md` の記述 | Claude 側の実体 |
|---|---|
| 停止条件の一覧（絶対のルール 4） | プロジェクトの `.claude/rules/autonomous-loop.md` |
| セキュリティに関する規定（適用範囲の例外） | `rules/security.md`、`rules/ai-agent-security.md` |
| 過剰実装の典型例 | `rules/code-quality.md`（自動ロード） |
| 前提の明示・マルチステップ計画（出力の量の例外） | `rules/think-before-coding.md`、`rules/goal-driven-execution.md` |

`rules/` は `paths` フロントマターで対象ファイルを絞れる。**Codex にこの機構は無い**ので、両方に効かせたい規範を `rules/` だけに書かない。

## 委任（subagent）

一般則は `AGENTS.md`「委任（サブエージェント）」にある。Claude 固有の補足:

- セッションの親は既定のエージェントである。専用の親を `settings.json` の `agent` で強制しない —— **どのプロジェクトでも素の Claude で始められる状態を保つ**
- レビューの観点をプラグインが本文として配っているなら、**個人設定側で同じ名前の役を定義しない** —— user 定義がプラグイン定義を上書きするので、配られた側が黙って使われなくなる

## コードの調べ方（Serena）

**シンボルの定義・参照・実装・型エラーは Serena（`mcp__plugin_serena_serena__*`）で引く。**手順と落とし穴は `symbol-search` スキル。サブエージェントの定義の `tools` へ `LSP` を足さない —— **書いても取り除かれ、エラーも出ない**（公式の背景実行の許可リストに無い）。Serena のツールを名前で列挙する。

## Claude Code のドキュメント参照

- 数回で引けるなら自分で公式ドキュメントを引き、読む量が多ければ `researcher` に振る。サブエージェントは手元のツールで引き、引けなければ未検証と書く（全ページ索引: <https://code.claude.com/docs/llms.txt>）

## 知見をどこに書くか

auto memory（Claude が自動保存するメモ）は**そのマシンにしか残らない**。複数 PC で同じ設定を使っているので、置き場所を意識的に選ぶ:

| 内容 | 置き場所 |
|---|---|
| Claude と Codex の両方に効く恒久的な規範 | リポジトリ直下の `AGENTS.md`（git 管理） |
| Claude Code でしか成立しない規範 | `claude/rules/` または `claude/CLAUDE.md`（git 管理） |
| そのリポジトリ固有の事実（ビルドコマンド、環境の癖、デバッグの勘所） | auto memory または そのプロジェクトの `CLAUDE.md` |
| そのマシン固有の事情 | auto memory または `CLAUDE.local.md` |

**「他の PC でも成り立ってほしい」と思ったものを auto memory に保存しない。**そこに書くと同期されず、後から探せない。git 管理下のどれかに書く。
