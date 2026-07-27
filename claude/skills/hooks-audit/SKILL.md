---
name: hooks-audit
description: >
  フック設定の正確性とセキュリティを監査する。イベント名（有効イベント一覧と照合）、
  ハンドラータイプ（command/http/prompt/agent）、タイプ別必須フィールド、タイム
  アウト範囲、マッチャー正規表現コンパイル、async 制限、セキュリティ（コマンド内
  シークレット禁止、HTTP は allowedEnvVars 使用）を検証。プロジェクトとユーザーの
  フックをチェック。フック編集時、フック失敗のデバッグ時、セキュリティ監査に使用。
  CLAUDE.md レビューには使わない（/claude-md-audit を使用）。コードレビューには
  使わない。
when_to_use: >
  「フック設定を見て」「フックが動かない」「hooks の設定が正しいか」と言われたとき。settings.json の hooks を編集した直後。
argument-hint: "[hooks.json path]"
allowed-tools: Read, Glob, Grep, Bash(jq *), WebFetch
context: fork
model: sonnet
---

# /hooks-audit — フック設定監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/hooks` プロンプト:
   「全有効フックイベント名、ハンドラータイプと必須フィールド、タイムアウトデフォルト、
   マッチャー構文ルール、async 制限、終了コードの意味、セキュリティ制約を抽出」

## フェーズ 1: フック検出

- パス指定 → そのファイルを読み込み
- 引数なし → スキャン:
  - `.claude/settings.json`（hooks セクション）
  - `.claude/settings.local.json`（hooks セクション）
  - `~/.claude/settings.json`（hooks セクション）
  - プラグインフック

## フェーズ 2: 評価

### イベント有効性（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| EV1 | イベント名が有効 | 有効値: SessionStart, InstructionsLoaded, UserPromptSubmit, PreToolUse, PermissionRequest, PermissionDenied, PostToolUse, PostToolUseFailure, Notification, SubagentStart, SubagentStop, Stop, StopFailure, TeammateIdle, TaskCreated, TaskCompleted, ConfigChange, CwdChanged, DirectoryAdded, FileChanged, WorktreeCreate, WorktreeRemove, PreCompact, PostCompact, Elicitation, ElicitationResult, SessionEnd |
| EV2 | イベント名にタイポなし | 大文字小文字区別チェック |

### ハンドラー準拠（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| H1 | type フィールドあり | 必須: "command", "http", "prompt", "agent" |
| H2 | command タイプに command フィールド | 空でない文字列 |
| H3 | http タイプに url フィールド | 有効な URL |
| H4 | prompt/agent タイプに prompt フィールド | 空でない文字列 |
| H5 | async は command タイプのみ | async: true は http/prompt/agent では無効 |
| H6 | once はスキル/エージェントフックのみ | グローバルフックでは無効 |

### タイムアウト検証（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| T1 | タイムアウトが妥当な範囲 | command: デフォルト 600s; prompt: 30s; agent: 60s |
| T2 | SessionEnd フックは高速 | グローバル 1.5s 制限 |
| T3 | ゼロタイムアウトなし | timeout: 0 = 即座に kill |

### マッチャー検証（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| M1 | マッチャー正規表現がコンパイル可能 | 無効な正規表現 = フックが発火しない |
| M2 | マッチャーが過度に広くない | `.*` は全てにマッチ — 警告 |
| M3 | ツールマッチャーが正しい形式 | MCP: `mcp__server__tool` |

### セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| SC1 | コマンド文字列にシークレットなし | API キー、トークン、パスワード |
| SC2 | HTTP フックは allowedEnvVars を使用 | ヘッダーに生のシークレットなし |
| SC3 | eval/curl-pipe-sh パターンなし | コマンドインジェクションリスク |
| SC4 | prompt フックが有効な JSON を返す | スキーマ: `{"ok": bool, "reason": string}` |

### ベストプラクティス（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| BP1 | 遅いフックに statusMessage | 長時間操作中のユーザーフィードバック |
| BP2 | 重複イベントハンドラーなし | 同じイベント + マッチャーが2回登録 |
| BP3 | ブロッキングフックの正当性 | Stop/PreToolUse フックは軽量であるべき |

## フェーズ 3: スコアリングとレポート

```
## フック監査: {path}

**イベント数: {N}** | **ハンドラー数: {N}** | **スコア: {X}/100** | **ステータス: {合格|要修正}**

| イベント | タイプ | タイムアウト | マッチャー | 問題 |
|---------|--------|-----------|----------|------|
| PreToolUse | command | 10s | Edit | OK |
| Stop | prompt | 30s | — | SC4: JSON レスポンスが不確実 |
```

## 使用例

ユーザー: `/hooks-audit`

```
## フック監査: .claude/settings.json

**イベント数: 4** | **ハンドラー数: 5** | **スコア: 85/100** | **ステータス: 警告あり合格**

| イベント | タイプ | タイムアウト | 問題 |
|---------|--------|-----------|------|
| SessionStart | command | 5s | OK |
| PreToolUse | command | 600s | [HIGH] T1: デフォルト 600s — 短縮を検討 |
| Stop | prompt | 30s | [MEDIUM] BP1: statusMessage なし |
| SessionEnd | command | 10s | [HIGH] T2: SessionEnd の 1.5s 制限を超過 |
```

## トラブルシューティング

- **JSON パースエラー**: まず `jq . < hooks.json` で JSON 構文を検証
- **イベント名が見つからない**: 大文字小文字を確認 — イベントは PascalCase
- **WebFetch 失敗**: 埋め込みイベントリスト（EV1）にフォールバックする。ただし EV1 は**書いた時点のスナップショット**であって公式の現行仕様ではない。イベントは追加され続けるので、EV1 に載っていない名前を **INVALID と断定しない** — 「EV1 に無いが一次ソース未確認」として報告し、判断をユーザーに委ねる。断定してよいのは公式ドキュメントを取得できたときだけ
