---
name: agents-audit
description: >
  .claude/agents/*.md ファイルの正確性とセキュリティを監査する。必須フィールド
  （name, description）、ツール制限（背景実行で取り上げられるツールへの依存、
  空集合への解決）、モデルと effort の有効性、bypassPermissions 警告、
  委譲判断に足る description 品質、YAML 構文を検証。プロジェクト
  (.claude/agents/) とユーザー (~/.claude/agents/) の両方をチェック。エージェント
  作成時、セキュリティ監査時、エージェント委譲の失敗デバッグに使用。スキルレビュー
  には使わない（/skill-audit を使用）。フックには使わない（/hooks-audit を使用）。
when_to_use: >
  「エージェント定義を見て」「サブエージェントがうまく呼ばれない」「agents/ をチェック」と言われたとき。.claude/agents/ 配下の .md を追加・編集した直後。委譲が期待通りに起きないときの原因切り分け。
argument-hint: "[agents-dir or file] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /agents-audit — カスタムエージェント監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/sub-agents` プロンプト:
   「サブエージェントのフロントマターフィールドの表を全項目そのまま抽出（必須・任意・
   既定値）、name フォーマット、**Available tools の節（全サブエージェントから除去される
   ツールと、背景実行時に残る組み込みツールの正確な一覧）**、モデルの選択肢、effort、
   permissionMode 値、bypassPermissions の影響、前景と背景の違い、description の
   書き方を抽出」

   フィールドは追加され続ける。取得した表に、下のチェック項目が触れていないフィールドが
   あれば「未活用フィールド」としてレポートに列挙する（使えるのに使っていないものは
   能動的に探さないと見つからない）。

## フェーズ 1: エージェント検出

- パス指定 → そのファイル/ディレクトリを監査
- `--all` → スキャン: `.claude/agents/`, `~/.claude/agents/`
- 引数なし → `.claude/agents/`

## フェーズ 2: 各エージェントの評価

### 必須フィールド（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| R1 | name フィールドあり | 必須 |
| R2 | name が lowercase-hyphen | スペース、大文字、アンダースコア不可 |
| R3 | description フィールドあり | 必須 — Claude がいつ委譲するか判断に使用 |
| R4 | YAML フロントマターが有効 | `---` で開閉 |

### Description 品質（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| DQ1 | いつ委譲するかの説明 | エージェントが何をするかだけでなく |
| DQ2 | 委譲判断に足る具体性 | 公式が求めているのは "detailed descriptions"。どの状況で呼ぶかが読み取れるだけの記述があるか（典型的な依頼のしかたが複数挙がっていれば通る）。**特定の件数を要求しない** — 「3 例以上」に一次ソースの裏付けはない |
| DQ3 | アクション指向の言語 | 「〜の時に使用...」であって「このエージェントは...」ではない |
| DQ4 | 積極的な委譲が要るなら明示 | 公式は description に "use proactively" を入れると自発的な委譲が増えると述べている。逆に、呼ばれすぎているエージェントはこの語を持っていないか確認する |

### ツール制限（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| T1 | tools フィールド指定 | 省略 = サブエージェントが使える全ツールを継承（警告） |
| T2 | 最小権限 | 実際に必要なツールのみ |
| T3 | MCP ツールはフルネーム | `mcp__server__tool` 形式 |
| T4 | Agent() 構文が正しい | サブエージェント制限の `Agent(name)` |
| T5 | 背景実行で消えるツールに依存していない | サブエージェントは**既定で背景実行**され、背景では組み込みツールが `Read` `Grep` `Glob` `Bash` `PowerShell` `Edit` `Write` `NotebookEdit` `WebFetch` `WebSearch` `TodoWrite` `Skill` `ToolSearch` `EnterWorktree` `ExitWorktree` `Monitor` `TaskStop` `SendMessage` `Artifact` と MCP ツールに絞られる（`Agent` と `ExitPlanMode` は例外で T6 の条件に従うため、**`Agent` は背景でも使える**）。一覧に無いもの（`LSP`、`Task*` 系など）は `tools` に書いてあっても取り上げられ、**同じ定義が前景と背景で違うツールに解決される**。手順がそれらを必要とするなら `background` の扱いを明示する。※ 会話をフォークするサブエージェントだけはこのフィルタを免除され、メイン会話と同じツールプールを受け取る |
| T6 | 常に除去されるツールを列挙していない | `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow` は、前景・背景を問わずどのサブエージェントからも除去される（`ExitPlanMode` は `permissionMode: plan` のときだけ残り、`Agent` は深さ上限に達したときだけ除去される）。`tools` に書いても効かず、**前景実行にしても戻らない**ので、依存した手順は成立しない。特に `AskUserQuestion` を使う手順はサブエージェントに置けない |
| T7 | tools が空集合に解決されない | 列挙したどれもツールに解決されないと、サブエージェントは起動に失敗する。T5/T6 で削られた結果ゼロになる場合を含む |

### モデルと権限（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| MP1 | model が有効値 | ティア別名（`sonnet` / `opus` / `haiku` / `fable`）、フルモデル ID、`inherit`。**既定は `inherit`**（親セッションと同じモデル） |
| MP2 | bypassPermissions = 警告 | CRITICAL なセキュリティリスク |
| MP3 | permissionMode が文書化されている | 設定時は description で理由を説明 |
| MP4 | maxTurns が妥当 | 無限ループの防止 |
| MP5 | effort の指定意図が説明できる | 未指定ならセッション継承。**レビュー・検証系のエージェントは継承させると、その日のセッション設定で深さが変わる**。固定したいなら明示し、なぜその段かを本文に書く |

### セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| S1 | bypassPermissions: true なし | 明示的な正当化がない限り |
| S2 | コンテンツにシークレットなし | API キー、トークン |

## フェーズ 3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit` のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2 つの点数が付く。出し終えたら `claude/rules/code-review-triage.md` の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## エージェント監査: .claude/agents/

**エージェント数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

| エージェント | モデル | ツール | 問題 |
|-------------|--------|-------|------|
| explorer | haiku | Read, Glob, Grep | OK |
| deployer | sonnet | ALL (継承) | [HIGH] T1: ツール制限なし |
```

## 使用例

ユーザー: `/agents-audit`

```
## エージェント監査: .claude/agents/

**エージェント数: 3** | **指摘: CRITICAL 1 / HIGH 1 / MEDIUM 0 / LOW 0**

**CRITICAL: admin が bypassPermissions: true**

| エージェント | モデル | 問題 |
|-------------|--------|------|
| explorer | haiku | OK |
| reviewer | sonnet | [MEDIUM] DQ2: 「コードを見る」だけで、どの状況で呼ぶかが読み取れない |
| admin | opus | [CRITICAL] S1: bypassPermissions: true |
```

## トラブルシューティング

- **エージェントがロードされない**: `.claude/agents/`（またはユーザーレベルの `~/.claude/agents/`）内の `.md` ファイルで、`---` で開閉する YAML フロントマターに `name` と `description` があるか確認。**ファイル名は `name` と一致していなくてよい**（公式は "The filename doesn't have to match" と明記）。同一性は `name` だけで決まるので、`name` に `:` が入っているとプラグイン用の予約構文と衝突してロードされない（デバッグログにエラーが出る）
- **ツールの継承が多すぎる**: 明示的な `tools` フィールドで制限を追加
- **WebFetch 失敗**: 埋め込みチェックリスト（フェーズ 2 テーブル）で評価
