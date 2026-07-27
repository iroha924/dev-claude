---
name: skill-audit
description: >
  SKILL.md ファイルを Anthropic 公式ガイドラインと Agent Skills オープン標準に
  基づいて監査する。21 項目をチェック: フロントマター準拠（name 1-64文字 kebab-case
  連続ハイフン禁止、description 1-1024文字 WHAT+WHEN 含む、XML ブラケット禁止、
  予約プレフィックス禁止）、構造（SKILL.md 正確な命名、フォルダ kebab-case、
  500行以内、README.md 不要）、段階的開示（200行超はサポートファイル活用）、
  ベストプラクティス（実行可能な指示、エラーハンドリング、例示、否定トリガー）、
  セキュリティ（事前承認の範囲、埋め込みシークレット禁止）。スコア付きレポート
  出力、--fix で修正案を提示。スキル公開前の監査、プラグイン品質チェック、ガイドライン
  更新後の確認に使用。コードレビューには使わない（コードレビューツールを使用）。
  CLAUDE.md レビューには使わない（/claude-md-audit を使用）。
when_to_use: >
  「スキルをレビューして」「SKILL.md をチェック」「スキルが発火しない」と言われたとき。SKILL.md を書いた直後、スキルを配布・公開する前。
argument-hint: "[skill-path or --all] [--fix]"
allowed-tools: Read, Glob, Grep, WebFetch
context: fork
model: sonnet
---

# /skill-audit — スキル品質監査ツール

公式ガイドラインに基づいてスキルを監査する。自己更新型: 毎回最新のベストプラクティスを取得する。

## フェーズ 0: 知識更新（必ず最初に実行）

最新のスキルガイドラインを以下の公式ソースから取得:

1. **WebFetch** `https://code.claude.com/docs/en/skills` プロンプト:
   「全スキルフロントマターフィールド、制約（必須/任意、文字数制限、フォーマットルール）、
   禁止項目、description のベストプラクティスを抽出」

2. **WebFetch** `https://code.claude.com/docs/en/best-practices` プロンプト:
   「スキル関連のベストプラクティス: description 構造、段階的開示ルール、
   行数制限、コンテンツガイドラインを抽出」

3. 取得したルールをベースライン [checklist.md](checklist.md) とマージ。
   取得ドキュメントにチェックリストにない新ルールがあれば**新しい方を使用**。

## フェーズ 1: スキル検出

`$ARGUMENTS` を解析:
- パス指定 → そのスキルのみレビュー
- `--all` → スキャン: `.claude/skills/*/SKILL.md`, `~/.claude/skills/*/SKILL.md`
- 引数なし → カレントプロジェクトの `.claude/skills/`

## フェーズ 2: 各スキルの評価

[checklist.md](checklist.md) のチェックリストを読み込み、全項目を評価。

### A. フロントマター準拠（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| A1 | name があれば kebab-case | `^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`、`--` 禁止、1-64文字。**name の欠落を CRITICAL 扱いしない** — Claude Code では任意で、省略時はディレクトリ名が使われる。personal/project skill では表示ラベルにしか効かず、コマンド名はディレクトリ名から決まるので「フォルダ名と一致」も要求しない（plugin skill と Agent Skills 仕様での扱いは [checklist.md](checklist.md) を参照） |
| A2 | description 存在 | 空でない、string 型（YAML リストではない） |
| A3 | 全フロントマターフィールドに XML アングルブラケットなし | `<` `>` 禁止（セキュリティ: フロントマターはシステムプロンプトに注入される） |
| A4 | 予約プレフィックスなし | name に "claude" または "anthropic" = 予約済み |

### B. Description 品質（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| B1 | WHAT を含む | 最初の文がアクションを説明 |
| B2 | WHEN を含む | トリガーフレーズ: 「〜の時に使用」、ユーザーが言いそうなタスク |
| B3 | 1024文字以内 | Agent Skills 仕様の上限（Claude Code の listing は description + when_to_use 合算 1,536 文字で切り詰め） |
| B4 | 具体的かつ実行可能 | 曖昧な表現は不可（「プロジェクトを支援」= 不合格） |

### C. 構造（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| C1 | SKILL.md 正確なファイル名 | CRITICAL | 大文字小文字区別 |
| C2 | フォルダ名 kebab-case | CRITICAL | A1 と同形式 |
| C3 | 500行以内 | MEDIUM | 詳細ドキュメントは references/ へ |
| C4 | スキルフォルダ内に README.md なし | LOW | ドキュメントは SKILL.md or references/ |

### D. 段階的開示（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| D1 | 200行超のスキルはサポートファイルを使用 | scripts/, references/, examples/ |
| D2 | サポートファイルが SKILL.md から参照されている | 相対パスのリンク |
| D3 | SKILL.md はコア指示に集中 | リファレンス資料は別ファイル |

### E. ベストプラクティス（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| E1 | 実行可能な指示 | MEDIUM | 「X を実行」であって「検証してください」ではない |
| E2 | エラーハンドリングの記載 | MEDIUM | トラブルシューティングセクション（2項目以上） |
| E3 | 例の提供 | LOW | 1つ以上の使用例セクション |
| E4 | 否定トリガー | LOW | description に「X には使わない — Y を使用」 |

### F. セキュリティ（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| F1 | allowed-tools の事前承認が広すぎない | MEDIUM | `allowed-tools` は**制限ではない**（公式: "It does not restrict which tools are available: every tool remains callable"）。起動ターン中だけ承認を省く指定なので、範囲は手順が実際に使うものに絞る。ツールをプールから外したいなら `disallowed-tools` |
| F2 | コンテンツにシークレットなし | CRITICAL | API キー、トークン、パスワード禁止 |

## フェーズ 3: スコアリングとレポート

スコアリング:
- CRITICAL: ゲート（1つでも不合格 = 要修正）
- HIGH: 合格につき 2 ポイント
- MEDIUM: 合格につき 1 ポイント
- LOW: 合格につき 0.5 ポイント
- N/A: 分母から除外

### 出力形式

```
## スキル監査: {name}

**スコア: {X}/{max} ({pct}%)**
**ステータス: {完璧 | 合格 | 要修正}**

| # | チェック | 結果 | 根拠 |
|---|---------|------|------|
| A1 | name kebab-case | OK/NG | "my-skill" |
...

### 必要な修正
1. [CRITICAL] description (行 N)

### サマリー (--all)
| スキル | スコア | ステータス | 問題 |
|--------|--------|----------|------|
```

## フェーズ 4: 修正案の提示 (--fix)

フロントマターの問題について**修正案の提示のみ**行う（fork 実行のためこの skill 内では適用しない。適用はユーザーが別途指示）:
- A3: argument-hint から `<` `>` を除去する案
- B2: 追加するトリガーフレーズの案
- C4: README.md の削除を提案

指示やセマンティックコンテンツの変更は提案に含めない。

## 使用例

ユーザー: `/skill-audit --all`

```
## スキル監査サマリー

| スキル | スコア | ステータス |
|--------|--------|----------|
| deploy | 100% | 完璧 |
| review | 96% | 合格 |
| my-tool | 72% | 要修正 |

my-tool の問題:
1. [CRITICAL] A3: argument-hint に "<url>" — アングルブラケットを除去
2. [HIGH] B2: description に「〜の時に使用」トリガーフレーズなし
```

## トラブルシューティング

- **WebFetch 失敗**: checklist.md ベースラインを使用（全必須ルール含む）
- **スキルが見つからない**: パスを確認。`--all` でプロジェクトとユーザーの両方をスキャン
