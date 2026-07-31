---
name: permissions-audit
description: >
  全 settings ファイルの Claude Code 権限をセキュリティ観点で監査する。
  プロジェクト・ユーザーレベルの settings.json と settings.local.json を
  チェック: allow/deny 矛盾、過剰な許可パターン（Bash(*), スコープなし Read）、
  ファイル間の矛盾、危険な機能フラグ、サンドボックス設定。gitignore パターン
  （Read/Edit 用）と glob パターン（Bash 用）の公式権限ルール構文に対して検証。
  セキュリティ態勢のレビュー時、設定変更後、チームへのデプロイ前に使用。
  フックには使わない（/hooks-audit を使用）。コードレビューには使わない。
when_to_use: >
  「権限設定を見て」「settings.json のセキュリティチェック」「allow が緩すぎないか」と言われたとき。permissions を編集した直後、設定を他人に配る前。
argument-hint: "[settings-path] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch
disallowed-tools: Edit, Write, NotebookEdit
context: fork
effort: low
---

# /permissions-audit — 権限・設定セキュリティ監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/permissions` プロンプト:
   「権限ルール構文を抽出: allow/deny/ask 評価順序、ツールパターン（Bash glob、
   Read/Edit gitignore、WebFetch domain）、ワイルドカード、絶対/相対パス、
   危険なパターン」

2. **WebFetch** `https://code.claude.com/docs/en/settings` プロンプト:
   「設定ファイル配置場所、優先順序、配列マージ動作、managed-only 設定、
   サンドボックス設定、セキュリティ関連フィールドを抽出」

## フェーズ 1: 設定検出

- パス指定 → そのファイルを読み込み
- `--all` または引数なし → 全てスキャン:
  - `~/.claude/settings.json`（ユーザー）
  - `.claude/settings.json`（プロジェクト共有）
  - `.claude/settings.local.json`（プロジェクトローカル）

## フェーズ 2: 評価

### 権限矛盾（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| PC1 | allow と deny に同パターンなし | 同一ファイル内: deny が勝つが、混乱を示唆 |
| PC2 | ファイル間矛盾なし | プロジェクトがユーザーの deny を allow（deny が常に勝つ） |
| PC3 | 評価順序の理解 | deny > ask > allow（最初のマッチ） |

### 過剰な許可（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| OP1 | allow に Bash(*) なし | 全シェルコマンドを許可 |
| OP2 | スコープなし Read なし | 無制限のファイルアクセス |
| OP3 | スコープなし Edit なし | 無制限のファイル変更 |
| OP4 | mcp__*__* ワイルドカードなし | 全サーバーの全 MCP ツールを許可 |

### パス構文（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| PS1 | Read/Edit が正しいプレフィックス使用 | `//` 絶対、`~/` ホーム、`/` プロジェクトルート、裸 = cwd |
| PS2 | よくある間違い: `/Users/x` | プロジェクトルート相対であり、絶対パスではない。`//Users/x` を使用 |
| PS3 | Bash パターンのスペース認識 | `Bash(ls *)` ≠ `Bash(ls*)`（語境界） |

### 危険な機能（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| DF1 | bypassPermissions モード | 全チェックをスキップ — 本番環境で危険。**`defaultMode: auto` と混同しないこと** — auto は分類器モデルがコマンドを審査してスコープ逸脱・未知のインフラ・敵対的コンテンツ由来の操作だけを止める仕組みで、公式が提示する承認削減手段の 1 つである。auto を bypassPermissions 相当として指摘するのは誤り |
| DF2 | enableAllProjectMcpServers | 信頼されていない MCP サーバーを自動承認 |
| DF3 | disableAllHooks | セーフティフックの無効化 |
| DF4 | sandbox 無効 | ファイルシステム/ネットワーク分離なし |

### サンドボックス設定（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| SB1 | allowWrite パスが妥当 | 過度に広くない |
| SB2 | denyRead がシークレットをカバー | ~/.ssh、認証情報ファイル |
| SB3 | allowedDomains がスコープ付き | 全ドメインに `*` ではない |

## フェーズ 3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit` のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2 つの点数が付く。出し終えたら `claude/rules/code-review-triage.md` の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## 権限監査

**スキャンファイル数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

### 設定優先順序
| スコープ | ファイル | 存在 |
|---------|--------|------|
| ユーザー | ~/.claude/settings.json | はい/いいえ |
| プロジェクト | .claude/settings.json | はい/いいえ |
| ローカル | .claude/settings.local.json | はい/いいえ |

### 検出結果
| # | チェック | スコープ | 結果 | 詳細 |
...
```

## 使用例

ユーザー: `/permissions-audit`

```
## 権限監査

**ファイル数: 2** | **指摘: CRITICAL 2 / HIGH 1 / MEDIUM 1 / LOW 0**

**CRITICAL: `Bash(*)` の allow と `enableAllProjectMcpServers: true`**

### 検出結果
- [CRITICAL] OP1: `.claude/settings.json` allow に `Bash(*)` — 全コマンドを許可
- [HIGH] PC1: `.claude/settings.json` の allow と deny 両方に `Bash(npm *)`
- [CRITICAL] DF2: `enableAllProjectMcpServers: true` — 信頼されていないサーバーを自動承認
- [MEDIUM] SB2: `~/.ssh` や認証情報ファイルの denyRead なし
```

## トラブルシューティング

- **設定が見つからない**: Claude Code は複数の場所から設定を読む。`--all` で全スキャン
- **deny が効かない**: managed settings がオーバーライドしていないか確認。managed は上書き不可
- **WebFetch 失敗**: 埋め込みルール（フェーズ 2 テーブル）で評価
