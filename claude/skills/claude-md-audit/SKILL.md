---
name: claude-md-audit
description: >
  CLAUDE.mdファイル（CLAUDE.mdを持たないプロジェクトでプロジェクト指示として読まれるAGENTS.mdを含む）の
  サイズ、構造、具体性、矛盾、@importの有効性を監査する。
  全階層をチェック: プロジェクトルート、.claude/、親ディレクトリ、ユーザーレベル
  (~/.claude/CLAUDE.md)。公式ガイドラインに基づく検証: 削ってもClaudeが間違えない
  行の検出、Markdownヘッダーと箇条書き、具体的で検証可能な指示、自明なルールの排除、
  skillsへ移すべき記述、.claude/rules/ との矛盾なし。CLAUDE.md編集時、プロジェクト指示の品質チェック、
  Claudeのルール遵守率向上に使用。rules/ ファイルには使わない（/rules-auditを
  使用）。コードレビューには使わない。
when_to_use: >
  「CLAUDE.mdを見直して」「AGENTS.mdを見直して」「メモリファイルが長すぎる」と言われたとき。CLAUDE.mdやAGENTS.mdを編集した直後や、**そこに書いた**指示が守られないとき。`.claude/rules/`配下のルールが効かない場合はこれではなく /rules-auditを使う。
argument-hint: "[path] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch(domain:code.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /claude-md-audit — CLAUDE.md品質監査ツール

## フェーズ0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/memory`プロンプト:
   「CLAUDE.mdの仕様を抽出: ファイル配置場所、優先順序、@import構文と深さ制限、
   auto memoryとの関係、contextに載らない記法」

2. **WebFetch** `https://code.claude.com/docs/en/best-practices`プロンプト:
   「Write an effective CLAUDE.mdの節をそのまま抽出: 含めるべき内容と除外すべき内容の表、
   簡潔さの判定テスト、肥大化したときの症状、skillsへ移す判断基準。加えて
   'The over-specified CLAUDE.md' の失敗パターン」

   含む/除外の表と「この行を削ったらClaudeは間違えるか」という判定テストは
   `/memory`ではなく**こちら側にある**。片方だけでは基準が揃わない。

3. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   チェックリストに無い項目があれば**新しい方を使用**し、レポートに「今回の実行で新たに
   適用したルール」として列挙する。

## フェーズ1: ファイル検出

**まず`$ARGUMENTS`を解析する。**空でなければそれが対象パスであり、既定スキャンは行わない。

- `$ARGUMENTS`がパス → そのファイルだけを監査
- `--all` → 全CLAUDE.md配置場所をスキャン:
  - `./CLAUDE.md`, `./.claude/CLAUDE.md`, **`./CLAUDE.local.md`**, `./claude/CLAUDE.md`
  - gitルートまでの親ディレクトリ（各階層で上の4種）
  - `~/.claude/CLAUDE.md`
  - **`./AGENTS.md`と`./.claude/AGENTS.md`**、および**gitルートまでの親ディレクトリの同じ2種**
    （作業ディレクトリと親階層にCLAUDE.md / `.claude/CLAUDE.md` / `CLAUDE.local.md`が1つも無いときだけ
    プロジェクト指示として読まれる。v2.1.277以降）
- 引数なし → `./CLAUDE.md`, `./.claude/CLAUDE.md`, `./CLAUDE.local.md`, `./claude/CLAUDE.md`のうち存在するもの。
  **最初の3つがどれも無ければ`./AGENTS.md`と`./.claude/AGENTS.md`も見る**（`./claude/CLAUDE.md`はドットなしで
  ロード対象ではないため、この判定には数えない）

※ `claude/`（ドットなし）も見るのは、設定の実体を`claude/`に置いて`~/.claude/`からsymlinkする
構成があるため。片側だけだと、呼び出し元が明示パスを渡し損ねた実行が黙って0件で終わる。

**`CLAUDE.local.md`を外さない。**起動時に全文ロードされる対象で、読み込み順では
同じディレクトリの`CLAUDE.md`の**後**に来る。gitignoreされる性質上、環境固有の
絶対パスやシークレット（F1 / F2）が最も入りやすい場所であり、ここを外すと
CRITICALの主戦場を丸ごと素通りする。

矛盾チェック用に`.claude/rules/*.md`も検出。

**1ファイルも見つからなかったら、監査結果を出さない。**探索したパスを列挙したうえで
「対象が見つからなかった」と報告する。「指摘0件」は健全なファイルと区別が付かない。

## フェーズ2: 評価

[references/checklist.md](references/checklist.md) を読み込み、**全項目を評価する**。

| 群 | 項目 | 何を見るか |
|---|---|---|
| サイズ・構造 | S1-S5 | **200行以内（公式の目標値）**、分割先が正しいか |
| コンテンツ | C1-C9 | 具体性・検証可能性・**強制を期待していないか** |
| @import | I1-I6 | 存在・**4ホップ**・循環・相対の基準・外部importの承認 |
| 矛盾 | X1-X3 | 自己 / rules / 親子 |
| コンパクション | CP1 | 戻らない場所に常設の指示を置いていないか |
| セキュリティ | F1-F2 | シークレット・絶対ユーザーパス |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す
（自リポジトリでの実測）。

### 最も見落とされるもの

| 見落とし | なぜ起きるか |
|---|---|
| **強制を期待した記述** | 「絶対に〜するな」は一見すると良いルール。**CLAUDE.mdはシステムプロンプトの後のユーザーメッセージ**として届くだけで保証されない。hook / permissionsの仕事 |
| **行数だけの指摘** | 「200行超え」だけでは直せない。**削れる行を名指しする**（判定テスト: この行を削ったらClaudeは間違えるか） |
| **`@import`で減ると思っている** | 起動時に全部展開される。**減らしたいなら`paths`付きruleかskill** |
| **`/compact`後に戻らない場所** | ネストしたCLAUDE.mdと`paths`付きruleは自動で再注入されない |
| import深度を5と覚えている | 公式は **4ホップ** |

## フェーズ3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 合計点は指摘の中身を隠し、
呼び出し元（`deep-audit`）が指摘を横断して裁定するときに邪魔になる。出し終えたら`claude/rules/code-review-triage.md`の基準で「直す」と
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

### 直す
1. [CRITICAL] F1 (行 N) — <何が壊れるか>

### 見送り
1. [MEDIUM] S4 — <棄却理由>

### 今回の実行で新たに適用したルール
### この監査で測れないこと
```

**この5節はすべて必須。**末尾の2節はフェーズ4で中身を定める。
使用例は紙面の都合で一部を省いているので、**使用例を出力の契約として写さないこと**。

## フェーズ4: 自己申告

レポート末尾の2節に何を書くか。

### 今回の実行で新たに適用したルール

フェーズ0で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

### この監査で測れないこと

**静的検査のみ。実際にロードされ、守られているかは未検証。**

| 測れない | 測るには |
|---|---|
| ロードされているか | `/context`の **Memory files**。**直接読まれた`AGENTS.md`はここに出ない**ので、対話セッションの開始時に出る`no CLAUDE.md found; AGENTS.md loaded: <path>`の行を見る |
| 守られているか | 該当する作業を実際に回す |
| どのファイルがいつ・なぜロードされたか | **`InstructionsLoaded`フック**。**直接読まれた`AGENTS.md`では発火しない** |
| 削れる行はどれか | `/doctor`のtrim提案（v2.1.206以降） |

## 使用例

ユーザー: `/claude-md-audit`

```
## CLAUDE.md 監査: ./CLAUDE.md

**行数: 87** | **指摘: CRITICAL 0 / HIGH 1 / MEDIUM 1 / LOW 0**

### 検出結果
| # | チェック | 結果 | 詳細 |
| S1 | 200行以内 | OK | 87行 |
| C4 | 自明なルールがない | NG | 23行目 |
| I2 | import 深度4以内 | N-A | import なし |

### 含むべき内容の分析
| 含むべき内容 | 存在? |
|-------------|-------|
| ビルドコマンド | いいえ — `## コマンド` を追加 |
| テストコマンド | はい（45行目） |
| コードスタイルルール | はい（12-18行目） |

### 直す
1. [HIGH] C4: 23行目「きれいなコードを書く」— 自明で遵守率を下げる。削除

### 見送り
1. [MEDIUM] S4: 「## コマンド」セクションなし — このリポジトリにビルド手順がなく、
   追加しても書く内容がない

### 今回の実行で新たに適用したルール
なし

### この監査で測れないこと
静的検査のみ。ロードされているかは `/context` の Memory files、
どのファイルがいつロードされたかは `InstructionsLoaded` フックで確かめる。
```

## トラブルシューティング

- **複数のCLAUDE.md**: `--all`で全階層を監査し、矛盾をチェック
- **@import解決失敗**: パスは含むファイルからの相対（cwdではない）
- **WebFetch失敗**: このスキルに埋め込まれたルール（フェーズ2テーブル）で評価

## このskillを直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/bloated/CLAUDE.md`に
CRITICAL 1 / HIGH 6 / MEDIUM 1 / LOW 1の計9件を仕込んである（内訳は [evals/evals.json](evals/evals.json)）。
同ファイルの`negative_checks`は**指摘したら偽陽性**になるもの。
