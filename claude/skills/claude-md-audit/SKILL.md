---
name: claude-md-audit
description: >
  CLAUDE.md ファイルのサイズ、構造、具体性、矛盾、@import の有効性を監査する。
  全階層をチェック: プロジェクトルート、.claude/、親ディレクトリ、ユーザーレベル
  (~/.claude/CLAUDE.md)。公式ガイドラインに基づく検証: 削っても Claude が間違えない
  行の検出、Markdown ヘッダーと箇条書き、具体的で検証可能な指示、自明なルールの排除、
  skills へ移すべき記述、.claude/rules/ との矛盾なし。CLAUDE.md 編集時、プロジェクト指示の品質チェック、
  Claude のルール遵守率向上に使用。rules/ ファイルには使わない（/rules-audit を
  使用）。コードレビューには使わない。
when_to_use: >
  「CLAUDE.md を見直して」「メモリファイルが長すぎる」と言われたとき。CLAUDE.md を編集した直後や、**CLAUDE.md に書いた**指示が守られないとき。`.claude/rules/` 配下のルールが効かない場合はこれではなく /rules-audit を使う。
argument-hint: "[path] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /claude-md-audit — CLAUDE.md 品質監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/memory` プロンプト:
   「CLAUDE.md の仕様を抽出: ファイル配置場所、優先順序、@import 構文と深さ制限、
   auto memory との関係、context に載らない記法」

2. **WebFetch** `https://code.claude.com/docs/en/best-practices` プロンプト:
   「Write an effective CLAUDE.md の節をそのまま抽出: 含めるべき内容と除外すべき内容の表、
   簡潔さの判定テスト、肥大化したときの症状、skills へ移す判断基準。加えて
   'The over-specified CLAUDE.md' の失敗パターン」

   含む/除外の表と「この行を削ったら Claude は間違えるか」という判定テストは
   `/memory` ではなく**こちら側にある**。片方だけでは基準が揃わない。

3. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   チェックリストに無い項目があれば**新しい方を使用**し、レポートに「今回の実行で新たに
   適用したルール」として列挙する。

## フェーズ 1: ファイル検出

- パス指定 → そのファイルを監査
- `--all` → 全 CLAUDE.md 配置場所をスキャン:
  - `./CLAUDE.md`, `./.claude/CLAUDE.md`
  - git ルートまでの親ディレクトリ
  - `~/.claude/CLAUDE.md`
- 引数なし → `./CLAUDE.md`

矛盾チェック用に `.claude/rules/*.md` も検出。

## フェーズ 2: 評価

[references/checklist.md](references/checklist.md) を読み込み、**全項目を評価する**。

| 群 | 項目 | 何を見るか |
|---|---|---|
| サイズ・構造 | S1-S5 | **200行以内（公式の目標値）**、分割先が正しいか |
| コンテンツ | C1-C8 | 具体性・検証可能性・**強制を期待していないか** |
| @import | I1-I6 | 存在・**4ホップ**・循環・相対の基準・外部 import の承認 |
| 矛盾 | X1-X3 | 自己 / rules / 親子 |
| コンパクション | CP1 | 戻らない場所に常設の指示を置いていないか |
| セキュリティ | F1-F2 | シークレット・絶対ユーザーパス |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す
（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」）。

### 最も見落とされるもの

| 見落とし | なぜ起きるか |
|---|---|
| **強制を期待した記述** | 「絶対に〜するな」は一見すると良いルール。**CLAUDE.md はシステムプロンプトの後のユーザーメッセージ**として届くだけで保証されない。hook / permissions の仕事 |
| **行数だけの指摘** | 「200行超え」だけでは直せない。**削れる行を名指しする**（判定テスト: この行を削ったら Claude は間違えるか） |
| **`@import` で減ると思っている** | 起動時に全部展開される。**減らしたいなら `paths` 付き rule か skill** |
| **`/compact` 後に戻らない場所** | ネストした CLAUDE.md と `paths` 付き rule は自動で再注入されない |
| import 深度を 5 と覚えている | 公式は **4 ホップ** |

## フェーズ 3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit` のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2 つの点数が付く。出し終えたら `claude/rules/code-review-triage.md` の基準で「直す」と
「見送り（理由付き）」に分ける。棄却は黙って落とさず理由を残す。

```
## CLAUDE.md 監査: {path}

**行数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

### 検出結果
| # | チェック | 結果 | 詳細 |
...

### 含むべき内容の分析
| 含むべき内容 | 存在? |
|-------------|-------|
| ビルドコマンド | はい/いいえ |
| テストコマンド | はい/いいえ |
| コードスタイルルール | はい/いいえ |
```

## 使用例

ユーザー: `/claude-md-audit`

```
## CLAUDE.md 監査: ./CLAUDE.md

**行数: 87** | **指摘: CRITICAL 0 / HIGH 1 / MEDIUM 1 / LOW 0**

### 直す
- [HIGH] C4: 23行目「きれいなコードを書く」— 自明で遵守率を下げる。削除

### 見送り
- [MEDIUM] S4: 「## コマンド」セクションなし — このリポジトリにビルド手順がなく、
  追加しても書く内容がない

### 含むべき内容の分析
| 含むべき内容 | 存在? |
|-------------|-------|
| ビルドコマンド | いいえ — `## コマンド` を追加 |
| テストコマンド | はい（45行目） |
| コードスタイルルール | はい（12-18行目） |
```

## トラブルシューティング

- **複数の CLAUDE.md**: `--all` で全階層を監査し、矛盾をチェック
- **@import 解決失敗**: パスは含むファイルからの相対（cwd ではない）
- **WebFetch 失敗**: このスキルに埋め込まれたルール（フェーズ 2 テーブル）で評価

## フェーズ 4: 自己申告

レポートの末尾に次の 2 節を必ず付ける。

### 今回の実行で新たに適用したルール

フェーズ 0 で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

### この監査で測れないこと

**静的検査のみ。実際にロードされ、守られているかは未検証。**

| 測れない | 測るには |
|---|---|
| ロードされているか | `/context` の **Memory files** |
| 守られているか | 該当する作業を実際に回す |
| どのファイルがいつ・なぜロードされたか | **`InstructionsLoaded` フック** |
| 削れる行はどれか | `/doctor` の trim 提案（v2.1.206 以降） |

## この skill を直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/bloated/CLAUDE.md` に
CRITICAL 1 / HIGH 4 / MEDIUM 4 / LOW 1 の計 10 件を仕込んである（内訳は [evals/evals.json](evals/evals.json)）。
