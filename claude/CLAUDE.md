@../AGENTS.md

# Claude Code 固有の指示

共通ルールは上で取り込んだ `AGENTS.md` にある。**このファイルには Claude Code でしか成立しないものだけを置く。**両方に効く規範を足したくなったら `AGENTS.md` 側に書く。

## Contents

- 一般形の指示に対応する実体
- 委任（subagent）
- コードの調べ方（Serena）
- Codex への委任とレビュー
- Claude Code のドキュメント参照
- 知見をどこに書くか

## 一般形の指示に対応する実体

`AGENTS.md` はツール非依存に書いてあるので、参照先をここで具体化する。

| `AGENTS.md` の記述 | Claude 側の実体 |
|---|---|
| 停止条件の一覧（絶対のルール 4） | プロジェクトの `.claude/rules/autonomous-loop.md` |
| セキュリティに関する規定（適用範囲の例外） | `rules/security.md`、`rules/ai-agent-security.md` |
| 過剰実装の典型例 | `rules/code-quality.md`（自動ロード） |
| 前提の明示・マルチステップ計画（出力の量の例外） | `rules/think-before-coding.md`、`rules/goal-driven-execution.md` |
| Code Review Rules の判定規律 | `rules/code-review-triage.md` |
| Codex が使えないときの反論役（絶対のルール 4） | `design-critic` エージェント |

`rules/` は `paths` フロントマターで対象ファイルを絞れる。**Codex にこの機構は無い**ので、両方に効かせたい規範を `rules/` だけに書かない。

## 委任（subagent）

一般則は `AGENTS.md`「委任（サブエージェント）」にある。Claude 固有の補足:

- セッションの親は manager エージェントである（`settings.json` の `"agent": "manager"`）。構成と、採らなかった機構（エージェントチームなど）の理由は設定リポジトリの `README.md`「マネージャー構成」にある
- レビュアーは mitos プラグインが `plugin/agents/` で配る（manager の許可リストの `mitos:review-*`）。**個人設定側の `claude/agents/` に同名で置かない** — user 定義がプラグイン定義を上書きする

## コードの調べ方（Serena）

**シンボルの定義・参照・実装・型エラーは、grep より先に Serena（`mcp__plugin_serena_serena__*`）で引く。**manager もサブエージェントも同じで、サブエージェントには組み込みの `LSP` が無いので Serena が唯一の手段になる。使い方と落とし穴の正本は `rules/lsp-over-grep.md`。

## Codex への委任とレビュー

`codex@openai-codex` プラグインは **MCP サーバーではない**。`node scripts/codex-companion.mjs` 経由で Codex CLI を Bash で叩く wrapper であり、`claude mcp list` に codex は出ない。MCP を使っているのは Codex 側（`~/.codex/config.toml` の `mcp_servers`）で、向きが逆である。**「プラグインが繋がっている」を「MCP で呼べる」と読み替えない。**

誰が何を決めるか、Codex の呼び方と落とし穴の正本は `rules/codex-collaboration.md`（`paths` なしで常時ロードされる）、流れの正本は `agents/manager.md` と `grill-with-codex` スキルである。ここには重複して書かない。

## Claude Code のドキュメント参照

Claude Code / Claude API について答えるときは**記憶から答えない**。学習時点より後の変更があり、古い事実を自信ありげに述べるのが最悪の失敗になる。

- manager は `researcher` に調べさせる。サブエージェントは手元のツールで公式ドキュメントを引き、引けなければ未検証と書く（全ページ索引: <https://code.claude.com/docs/llms.txt>）

外部のライブラリ・サービスについての一般則は `AGENTS.md`「ドキュメント参照」にある。

## 知見をどこに書くか

auto memory（Claude が自動保存するメモ）は**そのマシンにしか残らない**。複数 PC で同じ設定を使っているので、置き場所を意識的に選ぶ:

| 内容 | 置き場所 |
|---|---|
| Claude と Codex の両方に効く恒久的な規範 | リポジトリ直下の `AGENTS.md`（git 管理） |
| Claude Code でしか成立しない規範 | `claude/rules/` または `claude/CLAUDE.md`（git 管理） |
| そのリポジトリ固有の事実（ビルドコマンド、環境の癖、デバッグの勘所） | auto memory または そのプロジェクトの `CLAUDE.md` |
| そのマシン固有の事情 | auto memory または `CLAUDE.local.md` |

**「他の PC でも成り立ってほしい」と思ったものを auto memory に保存しない。**そこに書くと同期されず、後から探せない。git 管理下のどれかに書く。
