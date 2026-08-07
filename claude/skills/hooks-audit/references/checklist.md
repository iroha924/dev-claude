# フック監査ベースラインチェックリスト

`/hooks-audit` が評価する項目の実体。SKILL.md は手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/hooks>

## Contents

- イベント名
- ハンドラータイプと必須フィールド
- **exit code 2 が効くイベント / 効かないイベント**
- matcher の評価方式は2種類
- matcher の対象フィールドはイベントごとに違う
- timeout
- async / asyncRewake
- セキュリティ
- 定義できる場所とマージ
- 出力の制約
- 静的監査では測れないもの

## イベント名

**EV1**: 下記以外の名前は無効。PascalCase で大文字小文字を区別する。

| 群 | イベント |
|---|---|
| Session | `SessionStart` `SessionEnd` |
| Per-turn | `UserPromptSubmit` `Stop` `StopFailure` |
| Tool loop | `PreToolUse` `PostToolUse` `PostToolUseFailure` **`PostToolBatch`** `PermissionRequest` `PermissionDenied` |
| Command 展開 | **`UserPromptExpansion`** |
| Agent | `SubagentStart` `SubagentStop` `TaskCreated` `TaskCompleted` |
| Context / config | `InstructionsLoaded` `ConfigChange` `CwdChanged` `DirectoryAdded` `FileChanged` |
| Maintenance | **`Setup`** `WorktreeCreate` `WorktreeRemove` `PreCompact` `PostCompact` |
| MCP / 表示 | `Elicitation` `ElicitationResult` `Notification` **`MessageDisplay`** |
| Idle | `TeammateIdle` |

**件数はここに書かない。**数えるのは常にこの表そのもので、本文へ書き写した数値は
公式に 1 つ足された瞬間に誤りになる（実測: 「36個」と書いてあったが表も公式も31個だった）。

**EV2**: この表に無い名前を **INVALID と断定しない**。イベントは追加され続ける。
一次ソースを取得できなかった実行では「この表に無いが未確認」と報告し、判断を委ねる。

## ハンドラータイプと必須フィールド

| type | 必須 | 備考 |
|---|---|---|
| `command` | `command` | `args` があれば exec 形式 |
| `http` | `url` | POST |
| **`mcp_tool`** | `server`, `tool` | MCP サーバー上のツールを呼ぶ |
| `prompt` | `prompt` | モデルへの単一ターン |
| `agent` | `prompt` | サブエージェント実行（実験的） |

全タイプ共通の任意フィールド: `if`（permission rule syntax でツール呼び出しをフィルタ。**tool events のみ有効**）、`timeout`、`statusMessage`、`once`（**スキル frontmatter 内のみ有効**）。

`once` の有効範囲は公式が名指ししている: "Only honored for hooks declared in skill frontmatter;
ignored in settings files **and agent frontmatter**"。**エージェント frontmatter も無視側**であり、
settings だけを見て判定すると `.claude/agents/*.md` の `once` を素通しする。

| # | チェック |
|---|---|
| H1 | `type` がある |
| H2-H5 | type ごとの必須フィールドがある（上表） |
| H6 | `once` を**スキル frontmatter 以外**に書いていない（settings 3種 / plugin / **agent frontmatter** すべて無視される） |
| H7 | `if` を tool events 以外に書いていない |

## exit code 2 が効くイベント / 効かないイベント

**最も見落とされる。**ブロックのつもりで書いた hook が、後の祭りにしかならない。

| code | 意味 |
|---|---|
| `0` | 成功。stdout を JSON としてパースする |
| `2` | **ブロッキングエラー。**stdout は無視され、stderr が利用者に返る |
| その他 | 非ブロッキングエラー。実行は継続し、stderr がログに残る |

### ブロックできる

```
PreToolUse          ツール呼び出しを止める
PermissionRequest   許可を拒否する
UserPromptSubmit    プロンプト処理を止める
UserPromptExpansion コマンド展開を止める
Stop                応答完了を防ぎ、会話を続ける
SubagentStop        サブエージェントの停止を防ぐ
TeammateIdle        アイドルにさせない
TaskCreated         タスク作成をロールバック
TaskCompleted       完了マークを防ぐ
ConfigChange        設定変更を無効化（policy_settings は除く）
PreCompact          コンパクションを止める
PostToolBatch       次のモデル呼び出し前に agentic loop を止める
Elicitation         MCP elicitation を拒否
ElicitationResult   MCP レスポンスを拒否
```

### ブロックできない（書いても止まらない）

| イベント | 何が起きるか |
|---|---|
| `PostToolUse` | ツールは**既に実行済み**。stderr は Claude に見えるだけ |
| `PostToolUseFailure` | 同上（既に失敗している） |
| `PermissionDenied` | 既に拒否済み。JSON の `retry: true` だけが効く |
| **`StopFailure`** | **出力も exit code も完全に無視される** |
| `Notification` / `SessionEnd` / `FileChanged` ほか | stderr は表示されるがブロックはしない |

**`WorktreeCreate` は特殊**: 任意の非ゼロ exit code で worktree 作成が失敗する。

| # | チェック |
|---|---|
| **EC1** | **ブロック目的の hook が、ブロックできるイベントに置かれているか** |
| EC2 | `PostToolUse` で「防ぐ」意図の記述をしていないか（防げない） |
| EC3 | `StopFailure` の出力に意味を持たせていないか（完全に無視される） |

## matcher の評価方式は2種類

**同じ文字列が、含まれる文字によって完全一致にも正規表現にもなる。**

| matcher の中身 | 評価 |
|---|---|
| `"*"` / `""` / 省略 | 常にマッチ |
| 英数字・`_`・`-`・space・`,`・`\|` **のみ** | **完全一致**（リスト可）。例: `Bash`、`Edit\|Write` |
| それ以外の文字を含む | **JavaScript 正規表現**（アンカーなし、`RegExp.test()`） |

正規表現側はアンカーが無いので**部分一致**する。完全一致が要るなら `^Edit$` と書く。

ハイフンが完全一致セットに入ったのは v2.1.195 以降。それ以前は正規表現に降格していた。

**`FileChanged` と `StopFailure` だけは完全一致セットが狭い**: 英数字・`_`・`|` のみ。
ハイフン・space・カンマがあると正規表現へ強制降格する。区切りは `|` のみで `,` は使えない。

| # | チェック |
|---|---|
| M1 | 正規表現として解釈される matcher がコンパイルできるか |
| **M2** | **完全一致のつもりが正規表現になっていないか**（`.` `*` `(` などを含む） |
| **M3** | **部分一致で意図より広く当たっていないか**（アンカーなしのため） |
| M4 | `.*` のような過度に広い matcher に正当性があるか |
| M5 | MCP は `mcp__<server>__<tool>`。サーバー全体は `mcp__<server>__.*`（`.*` が必須） |

プラグイン同梱の MCP サーバーは `mcp__plugin_<plugin>_<server>__<tool>`。

**M3 は matcher だけの問題ではない。**hook が呼ぶスクリプト側の正規表現も同じ形で外れる。
`PreToolUse(Bash)` の hook は `tool_input.command` を**文字列として**受け取るので、
コマンドを判定する正規表現が広すぎると、**そのコマンドが書き込もうとしている中身**に
反応してしまう。

実測: git 安全 hook が「コマンド位置の `git`」を `(^|[;&|(\`])[[:space:]]*git` で判定していた。
分離子クラスに `(` が入っているため、`Bash(git push *)` という**権限ルールの文字列**を
ファイルへ書くコマンドが「main への push」としてブロックされた。設定ファイルや
ドキュメントに permission rule を書くリポジトリでは常に踏む。

| 見るところ | 問い |
|---|---|
| hook スクリプトの正規表現 | **実行されるコマンド**と**コマンドが運ぶデータ**を区別しているか |
| 分離子・アンカーの文字クラス | その文字が識別子の一部としても現れないか（`(` は `Bash(` にも出る） |
| テスト | 「その文字列を含むファイルを書くコマンド」のケースがあるか |

**この観点は静的検査だけでは届かない。**hook スクリプトを読み、判定対象の入力を
実際に流して確かめる（`printf '%s' "$json" | ./hook.sh; echo $?`）。

## matcher の対象フィールドはイベントごとに違う

**ツール名だと思って書くと当たらない。**

| イベント | matcher が当たる対象 | 例 |
|---|---|---|
| `PreToolUse` / `PostToolUse` / `PostToolUseFailure` / `PermissionRequest` / `PermissionDenied` | ツール名 | `Bash`、`Edit\|Write` |
| `SessionStart` | 開始理由 | `startup` `resume` `clear` `compact` `fork` |
| `Setup` | CLI フラグ | `init` `maintenance` |
| `SessionEnd` | 終了理由 | `clear` `resume` `logout` `prompt_input_exit` ほか |
| `Notification` | 通知種別 | `permission_prompt` `idle_prompt` ほか |
| `SubagentStart` / `SubagentStop` | agent type | `Explore` `^my-plugin:reviewer$` |
| `PreCompact` / `PostCompact` | 契機 | `manual` `auto` |
| `ConfigChange` | 設定ソース | `user_settings` `project_settings` `local_settings` `policy_settings` `skills` |
| `DirectoryAdded` | 追加方法 | `slash_command` `register_repo_root` |
| `FileChanged` | ファイル名 | `.envrc\|.env` |
| `StopFailure` | エラー種別 | `rate_limit` `overloaded` ほか |
| `InstructionsLoaded` | ロード理由 | `session_start` `nested_traversal` `path_glob_match` `include` `compact` |
| `UserPromptExpansion` | コマンド名 | skill 名 |
| `Elicitation` / `ElicitationResult` | MCP サーバー名 | — |
| `UserPromptSubmit` / `Stop` ほか | **matcher 非対応**。常に発火 |

**M6**: matcher を書いたイベントが、そもそも matcher を受け付けるか確認する。

## timeout

| type | 既定 | `UserPromptSubmit` では | `MessageDisplay` では |
|---|---|---|---|
| `command` / `http` / `mcp_tool` | 600s | 30s | 10s |
| `prompt` | 30s | — | — |
| `agent` | 60s | — | — |

**`SessionEnd` は複数 hook の合計で 1.5 秒の予算**。ただし `timeout` を明示すると
Claude Code が予算を引き上げ、**最大60秒まで**対応する。

| # | チェック |
|---|---|
| T1 | timeout が type とイベントに対して妥当か |
| **T2** | `SessionEnd` の hook が合計1.5秒を超えるなら、`timeout` を明示しているか（明示すれば上げられる） |
| T3 | `timeout: 0` を書いていないか（即座に kill される） |

## async / asyncRewake

| フィールド | 動作 |
|---|---|
| `async: true` | 背景実行。ブロックしない |
| **`asyncRewake: true`** | 背景実行 + exit code 2 で Claude を起こし、stderr/stdout を system reminder として見せる。`async` を暗黙に有効化する |

**どちらも `command` タイプ専用。**http / mcp_tool / prompt / agent では効かない。

| # | チェック |
|---|---|
| A1 | `async` / `asyncRewake` を `command` 以外に書いていないか |
| A2 | ブロックしたい hook を `async` にしていないか（背景実行はブロックしない） |

## セキュリティ

| # | チェック | ルール |
|---|---|---|
| SC1 | コマンド文字列にシークレットがない | API キー・トークン・パスワード |
| SC2 | HTTP hook のヘッダーに生のシークレットがない | `$VAR` を使い、**`allowedEnvVars` に列挙する**。列挙しない変数は**空文字列に置換される**（書いたのに効かない） |
| SC3 | `eval` / `curl \| sh` パターンがない | コマンドインジェクション |
| SC4 | `prompt` hook が有効な JSON を返す | 返さないと debug log に検証失敗が残るだけ |
| **SC5** | プラグイン hook の `${user_config.*}` が exec 形式か | **shell 形式で参照するとエラー**（v2.1.207 以降）。代案は `$CLAUDE_PLUGIN_OPTION_<KEY>` か `args` |

組織設定で使えるもの（監査では存在を確認して報告する）:

| 設定 | 効果 |
|---|---|
| `allowedHttpHookUrls` | 全 HTTP hook の URL を許可制にする。**未定義ならチェックなし** |
| `httpHookAllowedEnvVars` | ヘッダーに展開できる環境変数を制限。**未定義ならどの変数も展開できない** |
| `allowManagedHooksOnly` | user / project / plugin の hook をブロック（managed settings のみ） |

## 定義できる場所とマージ

| 場所 | スコープ |
|---|---|
| `~/.claude/settings.json` | 全プロジェクト（**cloud session では読まれない**） |
| `.claude/settings.json` | プロジェクト（コミット可） |
| `.claude/settings.local.json` | プロジェクト（gitignore） |
| managed policy settings | 組織 |
| プラグインの `hooks/hooks.json` | プラグイン有効時 |
| **skill / agent の frontmatter** | そのコンポーネントが有効な間だけ |

**サブエージェントの frontmatter に書いた `Stop` は `SubagentStop` へ自動変換される。**
サブエージェント完了時に発火するのはそちらのため。`Stop` と書いたまま
「メイン会話の応答完了で走る」と読まないこと。

**設定ファイル間は merge**（上書きではない）。同じハンドラーが複数に定義されていれば**1回だけ実行**される。
ただし plugin / skill 由来の同一ハンドラーは**独立して実行**される（マージされない）。

**`settings.json` の hook はサブエージェント内でも発火する。**`PreToolUse` / `PostToolUse` は
サブエージェントのツール呼び出しに対しても走り、JSON input に `agent_id` / `agent_type` が付く。
「メイン会話でしか動かない」前提で評価しない。

project subagent frontmatter の hook は、**workspace trust ダイアログを受け入れたフォルダからのみ**実行される（v2.1.218 以降）。

## 出力の制約

| 制約 | 値 |
|---|---|
| hook 出力文字列の上限 | **10,000文字**。超えるとファイルに保存され、preview + path が返る |
| exit 0 の stdout | ほとんどのイベントで debug log のみ。**例外**: `UserPromptSubmit` `UserPromptExpansion` `SessionStart` は Claude が見えるコンテキストとして追加される |
| exit 0 の stderr | debug log のみ |
| exit 2 以外の stderr | debug log + transcript に1行目が `<hook name> hook error` として出る |
| `OTEL_*` 環境変数 | **hook からは削除される** |

**JSON パース失敗の典型**: シェルの profile がテキストを出力している。`#!/bin/bash` の直後に
`set -e` を置くか、exec 形式に切り替える。

## 静的監査では測れないもの

設定の検査は、**hook が意図どおり発火し、意図どおりブロックすることを証明しない**。

| 測れない | 測るには |
|---|---|
| 発火するか | `/hooks` メニューで登録状態を見る。実際にイベントを起こす |
| matcher が当たるか | 対象のツール／理由で実際に発火させる |
| ブロックが効くか | exit 2 を返させて、操作が止まるか観察する |
| JSON が正しくパースされるか | debug log を見る |

`/hooks` は読み取り専用のブラウザで、全イベント・hook 数・matcher・ハンドラー詳細・定義元が見える。
