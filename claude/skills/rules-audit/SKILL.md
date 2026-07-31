---
name: rules-audit
description: >
  .claude/rules/*.md ファイルの品質・構造・有効性を監査する。1ファイル1トピック、
  paths glob 構文、CLAUDE.md との重複、指示の具体性、ファイル構成を検証。
  プロジェクト (.claude/rules/) とユーザー (~/.claude/rules/) の両方をチェック。
  新しいルール追加時、ルール再編成時、Claude が指示を無視する場合のルール品質
  チェックに使用。CLAUDE.md 自体には使わない（/claude-md-audit を使用）。
  フック設定には使わない（/hooks-audit を使用）。
when_to_use: >
  「rules を見直して」「ルールが重複している」「paths が効いていない」と言われたとき。.claude/rules/ にファイルを追加・分割した直後や、**rules/ に書いた**ルールを Claude が守らないとき。CLAUDE.md 本体の指示が守られない場合はこれではなく /claude-md-audit を使う。
argument-hint: "[rules-dir or file] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch
disallowed-tools: Edit, Write, NotebookEdit
context: fork
effort: medium
---

# /rules-audit — ルール品質監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/memory` プロンプト:
   「.claude/rules/ のベストプラクティスを抽出: path-specific rules フロントマター、
   glob パターン、ファイル構成、優先順序、シンボリックリンク対応」

## フェーズ 1: ルール検出

- パス指定 → そのファイル/ディレクトリを監査
- `--all` → スキャン: `.claude/rules/`, `~/.claude/rules/`
- 引数なし → `.claude/rules/`

重複チェック用に `./CLAUDE.md` も読み込む。

## フェーズ 2: 各ルールファイルの評価

### 構造（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| S1 | 1ファイル1トピック | ファイル名が単一の関心事を表す |
| S2 | 説明的なファイル名 | `testing.md`, `api-design.md` — `rules.md` や `misc.md` は不可 |
| S3 | 簡潔 | ルールはコンテキストにロードされる — 全行がトークンコスト |
| S4 | Markdown 形式 | ヘッダー、箇条書きでスキャンしやすく |

### Path フロントマター（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| P1 | paths glob 構文が有効 | 各パターンがコンパイル可能 |
| P2 | paths パターンがファイルに一致 | `src/**/*.ts` — 実際にマッチするファイルが存在するか |
| P3 | ブレース展開が有効 | `*.{ts,tsx}` 形式が正しい |
| P4 | 過度に広いパターンなし | `**/*` は全てにマッチ — おそらく意図していない |

### コンテンツ品質（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| C1 | 指示が実行可能 | 「X を使用」であって「X を検討」ではない |
| C2 | 曖昧な指導なし | 「良いコードを書く」= 無意味 |
| C3 | ルールが検証可能 | Claude が従ったか確認できる |

### 重複（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| D1 | CLAUDE.md との重複なし | 同じ指示が両方にある |
| D2 | ルールファイル間の重複なし | 異なるファイルに同じルール |
| D3 | CLAUDE.md との矛盾なし | 相反する指示 |

### セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| F1 | ルール内容にシークレットなし | API キー、トークン、認証情報のパス |

## フェーズ 3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit` のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2 つの点数が付く。出し終えたら `claude/rules/code-review-triage.md` の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## ルール監査: .claude/rules/

**ファイル数: {N}** | **パス指定: {N}** | **グローバル: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

| ファイル | 行数 | スコープ | 問題 |
|---------|------|---------|------|
| testing.md | 12 | あり (*.test.ts) | OK |
| misc.md | 45 | なし | [HIGH] S2: 曖昧なファイル名 |
```

## 使用例

ユーザー: `/rules-audit`

```
## ルール監査: .claude/rules/

**ファイル数: 5** | **パス指定: 3** | **グローバル: 2** | **指摘: CRITICAL 0 / HIGH 1 / MEDIUM 2 / LOW 0**

| ファイル | 行数 | 問題 |
|---------|------|------|
| go-style.md | 28 | OK |
| testing.md | 15 | OK |
| general.md | 52 | [HIGH] S1: 複数トピック（スタイル + テスト + デプロイ） |
| api.md | 8 | [MEDIUM] P2: paths "src/api/**" — ディレクトリが存在しない |
| security.md | 12 | [MEDIUM] D1: 3行目が CLAUDE.md 45行目と重複 |
```

## トラブルシューティング

- **パスパターンがおかしい**: glob パターンは `*`（単一ディレクトリ）と `**`（再帰）を使用。ブレース展開: `*.{ts,tsx}`
- **ルールがロードされない**: `paths` フロントマターなしのルールは起動時にロード。パス指定ルールは Claude がマッチするファイルを読んだ時にロード
- **WebFetch 失敗**: 埋め込みチェックリスト（フェーズ 2 テーブル）で評価
