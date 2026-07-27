# スキル監査ベースラインチェックリスト

公式ソース（実行時に最新版を取得）:
- https://code.claude.com/docs/en/skills
- https://agentskills.io/specification
- https://github.com/anthropics/skills （公式サンプル）

## Name ルール
- Claude Code では任意（listing に出る表示名。コマンド名はディレクトリ名から決まり、plugin skill のみ `name` がコマンド末尾セグメントを上書き）。Agent Skills 仕様では必須
- 1-64 文字
- 小文字、数字、ハイフンのみ
- 親ディレクトリ名と一致
- 先頭/末尾のハイフン禁止
- 連続ハイフン (`--`) 禁止
- 予約プレフィックス禁止: "claude", "anthropic"

## Description ルール
- 必須フィールド（Claude Code では推奨、Agent Skills 仕様では必須）
- 1-1024 文字（Agent Skills 仕様の上限）。Claude Code の listing では `description` + `when_to_use` の合算が 1,536 文字で切り詰め（`skillListingMaxDescChars` 設定で変更可）
- string 型であること（YAML リストではない — 既知のパースバグ）
- 構造: [何をするか] + [いつ使うか] + [主要機能]
- ユーザーが実際に言いそうなトリガーフレーズを含む
- XML アングルブラケット (< >) 禁止

### 良い例
```
# 具体的 + トリガーフレーズ
description: Figma デザインファイルを分析し、開発者向けハンドオフ
  ドキュメントを生成。.fig ファイルのアップロード時、「デザイン仕様」
  「コンポーネントドキュメント」「デザインからコードへの引き継ぎ」を
  求められた時に使用。
```

### 悪い例
```
# 曖昧すぎる
description: プロジェクトを支援します。

# トリガーなし
description: 洗練されたマルチページドキュメントシステムを作成。

# 技術的すぎる
description: 階層関係を持つ Project エンティティモデルを実装。
```

## その他のフロントマターフィールド（Claude Code）
- `when_to_use`: いつ使うかの追加コンテキスト（トリガーフレーズ・依頼例）。listing で `description` に連結され、1,536 文字上限に合算
- `paths`: glob パターン。一致するファイルを扱う時のみ自動ロード
- `disallowed-tools`: skill 有効中に使用プールから除外するツール（次のユーザーメッセージで解除）

## フロントマターセキュリティ
- 全フィールドに XML アングルブラケット (< >) 禁止（システムプロンプトに注入される）
- YAML 内でのコード実行禁止
- `allowed-tools` は**アクセス制限ではない**。公式は "It does not restrict which tools are available: every tool remains callable" と明記しており、スキルを起動したターンの間だけ承認プロンプトを省く事前承認にすぎない（次のユーザーメッセージで解除）。範囲は手順が実際に使うものに絞る
- ツールを実際に使用プールから外すのは `disallowed-tools`。「このスキルの間は絶対に呼ばせない」を実現したいならこちらを使う

## 構造ルール
- ファイル名は厳密に `SKILL.md`（大文字小文字区別）
- フォルダは kebab-case
- 500 行以内（詳細ドキュメントは references/ へ）
- 5000 語以内推奨
- スキルフォルダ内に README.md 不要
- サポートファイルは相対リンクで参照

## 段階的開示
- レベル 1（フロントマター）: ~100 トークン、起動時にロード
- レベル 2（SKILL.md 本文）: < 5000 トークン、アクティベーション時にロード
- レベル 3（references/scripts/assets）: オンデマンドでロード

## Description 予算
- 全スキルの description はコンテキストウィンドウの ~2% を共有（~16,000 文字フォールバック）
- `SLASH_COMMAND_TOOL_CHAR_BUDGET` 環境変数でオーバーライド可能
- 平均 250 文字: ~64 スキルが予算内
- 130 文字に圧縮: 120+ スキルが収まる
- `disable-model-invocation: true` = 予算コスト 0（リストから除外）

## 文字列置換
- `$ARGUMENTS`, `$ARGUMENTS[N]`, `$N`
- `${CLAUDE_SESSION_ID}`, `${CLAUDE_SKILL_DIR}`
- `` !`command` `` で動的コンテキスト注入
