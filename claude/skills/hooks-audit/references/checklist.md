# フック監査ベースラインチェックリスト

`/hooks-audit`が評価する項目の実体。SKILL.mdは手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/hooks>

## Contents

- イベント名
- ハンドラータイプと必須フィールド
- **exit code 2が効くイベント / 効かないイベント**
- matcherの評価方式は2種類
- matcherの対象フィールドはイベントごとに違う
- timeout
- async / asyncRewake
- セキュリティ
- 定義できる場所とマージ
- 出力の制約
- JSON出力のスキーマ
- 静的監査では測れないもの

## イベント名

**EV1**: 下記以外の名前は無効。PascalCaseで大文字小文字を区別する。

| 群 | イベント |
|---|---|
| Session | `SessionStart` `SessionEnd` |
| Per-turn | `UserPromptSubmit` `Stop` `StopFailure` |
| Tool loop | `PreToolUse` `PostToolUse` `PostToolUseFailure` **`PostToolBatch`** `PermissionRequest` `PermissionDenied` |
| Command展開 | **`UserPromptExpansion`** |
| Agent | `SubagentStart` `SubagentStop` `TaskCreated` `TaskCompleted` |
| Context / config | `InstructionsLoaded` `ConfigChange` `CwdChanged` `DirectoryAdded` `FileChanged` |
| Maintenance | **`Setup`** `WorktreeCreate` `WorktreeRemove` `PreCompact` `PostCompact` |
| MCP / 表示 | `Elicitation` `ElicitationResult` `Notification` **`MessageDisplay`** |
| Idle | `TeammateIdle` |

**件数はここに書かない。**数えるのは常にこの表そのもので、本文へ書き写した数値は
公式に1つ足された瞬間に誤りになる（実測: 「36個」と書いてあったが表も公式も31個だった）。

**EV2**: この表に無い名前を **INVALIDと断定しない**。イベントは追加され続ける。
一次ソースを取得できなかった実行では「この表に無いが未確認」と報告し、判断を委ねる。

## ハンドラータイプと必須フィールド

| type | 必須 | 備考 |
|---|---|---|
| `command` | `command` | `args`があればexec形式 |
| `http` | `url` | POST |
| **`mcp_tool`** | `server`, `tool` | MCPサーバー上のツールを呼ぶ |
| `prompt` | `prompt` | モデルへの単一ターン |
| `agent` | `prompt` | サブエージェント実行（実験的） |

全タイプ共通の任意フィールド: `if`（permission rule syntaxでツール呼び出しをフィルタ。**tool eventsのみ有効**）、`timeout`、`statusMessage`、`once`（**スキルfrontmatter内のみ有効**）。

`once`の有効範囲は公式が名指ししている: "Only honored for hooks declared in skill frontmatter;
ignored in settings files **and agent frontmatter**"。**エージェントfrontmatterも無視側**であり、
settingsだけを見て判定すると`.claude/agents/*.md`の`once`を素通しする。

| # | チェック |
|---|---|
| H1 | `type`がある |
| H2-H5 | typeごとの必須フィールドがある（上表） |
| H6 | `once`を**スキルfrontmatter以外**に書いていない（settings 3種 / plugin / **agent frontmatter** すべて無視される） |
| H7 | `if`をtool events以外に書いていない（`PreToolUse` / `PostToolUse` / `PostToolUseFailure` / `PermissionRequest` / `PermissionDenied`以外では**一度も走らない**） |
| H8 | `if`に**ルールを1つだけ**書いている（`&&` `\|\|`もリスト構文も無い。条件を重ねるならハンドラーを分ける） |

**`if`は保証にならない。**公式は "the `if` filter is best-effort" と書いており、
**Bashコマンドをパースできないときはpatternを無視してhookを走らせる**（fail open）。
硬い許可・拒否が要るならhookではなくpermission systemを使う。

`if`はpermission rule構文なので、**単一セグメントの相対パターンの深さもそちらの規則に従う**。
`"Edit(src/**)"`は作業ディレクトリ直下の`src`だけに当たる。任意の深さなら`"Edit(**/src/**)"`
（v2.1.214より前は`"Edit(src/**)"`が任意の深さに当たっていた）。

## exit code 2が効くイベント / 効かないイベント

**最も見落とされる。**ブロックのつもりで書いたhookが、後の祭りにしかならない。

| code | 意味 |
|---|---|
| `0` | 成功。stdoutをJSONとしてパースする |
| `2` | **ブロッキングエラー。**stdoutは無視され、stderrが利用者に返る |
| その他 | 非ブロッキングエラー。実行は継続し、stderrがログに残る |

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
| `PostToolUse` | ツールは**既に実行済み**。stderrはClaudeに見えるだけ |
| `PostToolUseFailure` | 同上（既に失敗している） |
| `PermissionDenied` | 既に拒否済み。JSONの`retry: true`だけが効く |
| **`StopFailure`** | **出力もexit codeも完全に無視される** |
| `Notification` / `SessionEnd` / `FileChanged`ほか | stderrは表示されるがブロックはしない |

**`WorktreeCreate`は特殊**: 任意の非ゼロexit codeでworktree作成が失敗する。

| # | チェック |
|---|---|
| **EC1** | **ブロック目的のhookが、ブロックできるイベントに置かれているか** |
| EC2 | `PostToolUse`で「防ぐ」意図の記述をしていないか（防げない） |
| EC3 | `StopFailure`の出力に意味を持たせていないか（完全に無視される） |

## matcherの評価方式は2種類

**同じ文字列が、含まれる文字によって完全一致にも正規表現にもなる。**

| matcherの中身 | 評価 |
|---|---|
| `"*"` / `""` / 省略 | 常にマッチ |
| 英数字・`_`・`-`・space・`,`・`\|` **のみ** | **完全一致**（リスト可）。例: `Bash`、`Edit\|Write` |
| それ以外の文字を含む | **JavaScript正規表現**（アンカーなし、`RegExp.test()`） |

正規表現側はアンカーが無いので**部分一致**する。完全一致が要るなら`^Edit$`と書く。

ハイフンが完全一致セットに入ったのはv2.1.195以降。それ以前は正規表現に降格していた。

**`FileChanged`と`StopFailure`だけは完全一致セットが狭い**: 英数字・`_`・`|`のみ。
ハイフン・space・カンマがあると正規表現へ強制降格する。区切りは`|`のみで`,`は使えない。

| # | チェック |
|---|---|
| M1 | 正規表現として解釈されるmatcherがコンパイルできるか |
| **M2** | **完全一致のつもりが正規表現になっていないか**（`.` `*` `(`などを含む） |
| **M3** | **部分一致で意図より広く当たっていないか**（アンカーなしのため） |
| M4 | `.*`のような過度に広いmatcherに正当性があるか |
| M5 | MCPは`mcp__<server>__<tool>`。サーバー全体は`mcp__<server>__.*`（`.*`が必須） |

プラグイン同梱のMCPサーバーは`mcp__plugin_<plugin>_<server>__<tool>`。

**M3はmatcherだけの問題ではない。**hookが呼ぶスクリプト側の正規表現も同じ形で外れる。
`PreToolUse(Bash)`のhookは`tool_input.command`を**文字列として**受け取るので、
コマンドを判定する正規表現が広すぎると、**そのコマンドが書き込もうとしている中身**に
反応してしまう。

実測: git安全hookが「コマンド位置の`git`」を`(^|[;&|(\`])[[:space:]]*git` で判定していた。
分離子クラスに`(`が入っているため、`Bash(git push *)`という**権限ルールの文字列**を
ファイルへ書くコマンドが「mainへのpush」としてブロックされた。設定ファイルや
ドキュメントにpermission ruleを書くリポジトリでは常に踏む。

| 見るところ | 問い |
|---|---|
| hookスクリプトの正規表現 | **実行されるコマンド**と**コマンドが運ぶデータ**を区別しているか |
| 分離子・アンカーの文字クラス | その文字が識別子の一部としても現れないか（`(`は`Bash(`にも出る） |
| テスト | 「その文字列を含むファイルを書くコマンド」のケースがあるか |

**この観点は静的検査だけでは届かない。**hookスクリプトを読み、判定対象の入力を
実際に流して確かめる（`printf '%s' "$json" | ./hook.sh; echo $?`）。

## matcherの対象フィールドはイベントごとに違う

**ツール名だと思って書くと当たらない。**

| イベント | matcherが当たる対象 | 例 |
|---|---|---|
| `PreToolUse` / `PostToolUse` / `PostToolUseFailure` / `PermissionRequest` / `PermissionDenied` | ツール名 | `Bash`、`Edit\|Write` |
| `SessionStart` | 開始理由 | `startup` `resume` `clear` `compact` `fork` |
| `Setup` | CLIフラグ | `init` `maintenance` |
| `SessionEnd` | 終了理由 | `clear` `resume` `logout` `prompt_input_exit`ほか |
| `Notification` | 通知種別 | `permission_prompt` `idle_prompt`ほか |
| `SubagentStart` / `SubagentStop` | agent type | `Explore` `^my-plugin:reviewer$` |
| `PreCompact` / `PostCompact` | 契機 | `manual` `auto` |
| `ConfigChange` | 設定ソース | `user_settings` `project_settings` `local_settings` `policy_settings` `skills` |
| `DirectoryAdded` | 追加方法 | `slash_command` `register_repo_root` |
| `FileChanged` | ファイル名 | `.envrc\|.env` |
| `StopFailure` | エラー種別 | `rate_limit` `overloaded`ほか |
| `InstructionsLoaded` | ロード理由 | `session_start` `nested_traversal` `path_glob_match` `include` `compact` |
| `UserPromptExpansion` | コマンド名 | skill名 |
| `Elicitation` / `ElicitationResult` | MCPサーバー名 | — |
| `UserPromptSubmit` / `Stop`ほか | **matcher非対応**。常に発火 |

**M6**: matcherを書いたイベントが、そもそもmatcherを受け付けるか確認する。

## timeout

| type | 既定 | `UserPromptSubmit`では | `MessageDisplay`では |
|---|---|---|---|
| `command` / `http` / `mcp_tool` | 600s | 30s | 10s |
| `prompt` | 30s | — | — |
| `agent` | 60s | — | — |

**`SessionEnd`は複数hookの合計で1.5秒の予算**。ただし`timeout`を明示すると
Claude Codeが予算を引き上げ、**最大60秒まで**対応する。

| # | チェック |
|---|---|
| T1 | timeoutがtypeとイベントに対して妥当か |
| **T2** | `SessionEnd`のhookが合計1.5秒を超えるなら、`timeout`を明示しているか（明示すれば上げられる） |
| T3 | `timeout: 0`を書いていないか（即座にkillされる） |

## async / asyncRewake

| フィールド | 動作 |
|---|---|
| `async: true` | 背景実行。ブロックしない |
| **`asyncRewake: true`** | 背景実行 + exit code 2でClaudeを起こし、stderr/stdoutをsystem reminderとして見せる。`async`を暗黙に有効化する |

**どちらも`command`タイプ専用。**http / mcp_tool / prompt / agentでは効かない。

| # | チェック |
|---|---|
| A1 | `async` / `asyncRewake`を`command`以外に書いていないか |
| A2 | ブロックしたいhookを`async`にしていないか（背景実行はブロックしない） |

## セキュリティ

| # | チェック | ルール |
|---|---|---|
| SC1 | コマンド文字列にシークレットがない | APIキー・トークン・パスワード |
| SC2 | HTTP hookのヘッダーに生のシークレットがない | `$VAR`を使い、**ハンドラーの`allowedEnvVars`に列挙する**。列挙しない変数は**空文字列に置換される**（書いたのに効かない） |
| SC3 | `eval` / `curl \| sh`パターンがない | コマンドインジェクション |
| SC4 | `prompt` hookが有効なJSONを返す | 返さないとdebug logに検証失敗が残るだけ。**形が正しいかはOUT群で見る** |
| **SC5** | プラグインhookの`${user_config.*}`がexec形式か | **shell形式で参照するとエラー**（v2.1.207以降）。代案は`$CLAUDE_PLUGIN_OPTION_<KEY>`か`args` |

**環境変数の許可は2層あり、役割が違う。**混同すると指摘が逆になる。

| 層 | 場所 | 未定義のときの挙動 |
|---|---|---|
| **ハンドラーの`allowedEnvVars`** | 個々のHTTP hook | **展開そのものが起きない。**「Required for any env var interpolation to work」。列挙しない変数は空文字列 |
| **設定の`httpHookAllowedEnvVars`** | settingsファイル | **制限が掛からない。**定義したときだけ「そのリストの変数だけ」に絞る |

つまり**ハンドラー側が必須で、設定側は任意の追加フィルタ**。「`httpHookAllowedEnvVars`が未定義だから展開されない」は誤り。

設定で使えるもの（監査では存在を確認して報告する）:

| 設定 | 効果 |
|---|---|
| `allowedHttpHookUrls` | 全HTTP hookのURLを許可制にする。**未定義ならチェックなし**（どのURLへも飛ぶ） |
| `httpHookAllowedEnvVars` | 上表のとおり。**未定義は「制限なし」であって「全部禁止」ではない** |
| `allowManagedHooksOnly` | user / project / pluginのhookをブロック（managed settingsのみ） |
| `disableAllHooks` | そのレベル以下の全hookを一時無効化。**managed階層を尊重する** — user / project / localに書いても **managed hookは止まらない**。止められるのはmanaged settingsに書いたときだけ |

## 定義できる場所とマージ

| 場所 | スコープ |
|---|---|
| `~/.claude/settings.json` | 全プロジェクト（**cloud sessionでは読まれない**） |
| `.claude/settings.json` | プロジェクト（コミット可） |
| `.claude/settings.local.json` | プロジェクト（gitignore） |
| managed policy settings | 組織 |
| プラグインの`hooks/hooks.json` | プラグイン有効時 |
| **skillのfrontmatter** | 呼び出し以降そのセッションの間ずっと |
| **agentのfrontmatter** | そのサブエージェントが動いている間だけ |

**サブエージェントのfrontmatterに書いた`Stop`は`SubagentStop`へ自動変換される。**
サブエージェント完了時に発火するのはそちらのため。`Stop`と書いたまま
「メイン会話の応答完了で走る」と読まないこと。

**設定ファイル間はmerge**（上書きではない）。同じハンドラーが複数に定義されていれば**1回だけ実行**される。
ただしplugin / skill由来の同一ハンドラーは**独立して実行**される（マージされない）。

**`settings.json`のhookはサブエージェント内でも発火する。**`PreToolUse` / `PostToolUse`は
サブエージェントのツール呼び出しに対しても走り、JSON inputに`agent_id` / `agent_type`が付く。
「メイン会話でしか動かない」前提で評価しない。

project subagent frontmatterのhookは、**workspace trustダイアログを受け入れたフォルダからのみ**実行される（v2.1.218以降）。

## 出力の制約

| 制約 | 値 |
|---|---|
| hook出力文字列の上限 | **10,000文字**。超えるとファイルに保存され、preview + pathが返る |
| exit 0のstdout | ほとんどのイベントでdebug logのみ。**例外**: `UserPromptSubmit` `UserPromptExpansion` `SessionStart`はClaudeが見えるコンテキストとして追加される |
| exit 0のstderr | debug logのみ |
| exit 2以外のstderr | debug log + transcriptに1行目が`<hook name> hook error`として出る |
| `OTEL_*`環境変数 | **hookからは削除される** |

**JSONパース失敗の典型**: シェルのprofileがテキストを出力している。`#!/bin/bash`の直後に
`set -e`を置くか、exec形式に切り替える。

## JSON出力のスキーマ

**`exit 0`のときだけパースされる。**exit 2で返したJSONは読まれない（stderrがClaudeへ渡るだけ）。

### 全イベント共通のトップレベル

| フィールド | 効果 |
|---|---|
| `continue: false` | Claudeの処理を丸ごと止める。**イベント固有のdecisionより優先する** |
| `stopReason` | `continue: false`のときユーザーへ出す文言。**Claudeには見えない** |
| `suppressOutput: true` | stdoutをtranscriptから隠す（debug logには残る） |
| `systemMessage` | ユーザーへの警告 |
| `terminalSequence` | OSC `0`/`1`/`2`/`9`/`99`/`777`とBELのみ |
| `decision: "block"` + `reason` | 下の一覧のイベントでのみ効く |
| `hookSpecificOutput` | **`hookEventName`にイベント名を入れること。入れないと中身ごと無視される** |

| # | チェック | ルール |
|---|---|---|
| OUT1 | `hookSpecificOutput`に`hookEventName`がある | 無いと**エラーも出ずに無視される** |
| OUT2 | そのイベントが受け付ける形で返している | 下の3表と照合。**受け付けないフィールドは黙って捨てられる** |
| OUT3 | `continue: false`とdecisionを併用していない | 前者が勝つ。両方書くと意図が読めない |
| OUT4 | ブロック目的のJSONをexit 2と併用していない | exit 2ではJSONがパースされない |

### 形がイベントごとに違う

| 形 | 使うイベント |
|---|---|
| `hookSpecificOutput.permissionDecision` = `allow` / `deny` / `ask` / `defer` | **`PreToolUse`のみ** |
| `hookSpecificOutput.decision.behavior` = `allow` / `deny`（+ `updatedInput` / `permissionRules`） | **`PermissionRequest`のみ。**`PreToolUse`と同じ形で書くと効かない |
| `hookSpecificOutput.retry: true` | **`PermissionDenied`のみ。**exit codeとstderrは無視される |
| トップレベル`decision: "block"` | `UserPromptSubmit` `UserPromptExpansion` `PostToolUse` `PostToolUseFailure` `PostToolBatch` `Stop` `SubagentStop` `ConfigChange` `PreCompact` `ElicitationResult` |

### 出力を一切処理しないイベント

```
Notification  WorktreeRemove  SessionEnd  PostCompact  InstructionsLoaded
StopFailure   CwdChanged      DirectoryAdded  FileChanged
```

`SessionStart` `Setup` `SubagentStart`は**コンテキスト専用**（`additionalContext`等は効くがdecisionは無い）。
`MessageDisplay`は`displayContent`による画面上の差し替えだけで、transcriptとClaudeが見る内容は元のまま。

**EC群と重ねて読むこと。**「ブロックできないイベント」に`decision: "block"`を書く欠陥は、
EC2 / EC3と同じものをJSON側から見ているだけである。二重に数えない。

## 静的監査では測れないもの

設定の検査は、**hookが意図どおり発火し、意図どおりブロックすることを証明しない**。

| 測れない | 測るには |
|---|---|
| 発火するか | `/hooks`メニューで登録状態を見る。実際にイベントを起こす |
| matcherが当たるか | 対象のツール／理由で実際に発火させる |
| ブロックが効くか | exit 2を返させて、操作が止まるか観察する |
| JSONが正しくパースされるか | debug logを見る |

`/hooks`は読み取り専用のブラウザで、全イベント・hook数・matcher・ハンドラー詳細・定義元が見える。
