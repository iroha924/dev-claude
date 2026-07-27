---
name: agents-audit
description: >
  .claude/agents/*.md ファイルの正確性とセキュリティを監査する。必須フィールド
  （name, description）、ツール制限、モデル有効性、bypassPermissions 警告、
  description 品質（3つ以上の使用例推奨）、YAML 構文を検証。プロジェクト
  (.claude/agents/) とユーザー (~/.claude/agents/) の両方をチェック。エージェント
  作成時、セキュリティ監査時、エージェント委譲の失敗デバッグに使用。スキルレビュー
  には使わない（/skill-audit を使用）。フックには使わない（/hooks-audit を使用）。
when_to_use: >
  「エージェント定義を見て」「サブエージェントがうまく呼ばれない」「agents/ をチェック」と言われたとき。.claude/agents/ 配下の .md を追加・編集した直後。委譲が期待通りに起きないときの原因切り分け。
argument-hint: "[agents-dir or file] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch
context: fork
model: sonnet
---

# /agents-audit — カスタムエージェント監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/sub-agents` プロンプト:
   「カスタムエージェントのフロントマターフィールド（必須・任意）、name フォーマット、
   ツール許可リスト、モデルオプション、permissionMode 値、bypassPermissions の影響、
   ベストプラクティスを抽出」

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
| DQ2 | 3つ以上の使用例 | Claude が委譲機会を認識しやすくなる |
| DQ3 | アクション指向の言語 | 「〜の時に使用...」であって「このエージェントは...」ではない |

### ツール制限（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| T1 | tools フィールド指定 | 省略 = 全ツール継承（警告） |
| T2 | 最小権限 | 実際に必要なツールのみ |
| T3 | MCP ツールはフルネーム | `mcp__server__tool` 形式 |
| T4 | Agent() 構文が正しい | サブエージェント制限の `Agent(name)` |

### モデルと権限（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| MP1 | model が有効値 | sonnet, opus, haiku, フルモデル ID, inherit |
| MP2 | bypassPermissions = 警告 | CRITICAL なセキュリティリスク |
| MP3 | permissionMode が文書化されている | 設定時は description で理由を説明 |
| MP4 | maxTurns が妥当 | 無限ループの防止 |

### セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| S1 | bypassPermissions: true なし | 明示的な正当化がない限り |
| S2 | コンテンツにシークレットなし | API キー、トークン |

## フェーズ 3: スコアリングとレポート

```
## エージェント監査: .claude/agents/

**エージェント数: {N}** | **スコア: {X}/100**

| エージェント | モデル | ツール | 問題 |
|-------------|--------|-------|------|
| explorer | haiku | Read, Glob, Grep | OK |
| deployer | sonnet | ALL (継承) | [HIGH] T1: ツール制限なし |
```

## 使用例

ユーザー: `/agents-audit`

```
## エージェント監査: .claude/agents/

**エージェント数: 3** | **スコア: 75/100**

| エージェント | モデル | 問題 |
|-------------|--------|------|
| explorer | haiku | OK |
| reviewer | sonnet | [MEDIUM] DQ2: 使用例が1つのみ（3つ以上推奨） |
| admin | opus | [CRITICAL] S1: bypassPermissions: true |
```

## トラブルシューティング

- **エージェントがロードされない**: ファイル名が name フィールドと一致するか確認。`.claude/agents/` 内の `.md` ファイルであること
- **ツールの継承が多すぎる**: 明示的な `tools` フィールドで制限を追加
- **WebFetch 失敗**: 埋め込みチェックリスト（フェーズ 2 テーブル）で評価
