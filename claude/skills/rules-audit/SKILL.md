---
name: rules-audit
description: >
  .claude/rules/*.mdファイルの品質・構造・有効性を監査する。1ファイル1トピック、
  paths glob構文、CLAUDE.mdとの重複、指示の具体性、ファイル構成を検証。
  プロジェクト (.claude/rules/) とユーザー (~/.claude/rules/) の両方をチェック。
  新しいルール追加時、ルール再編成時、Claudeが指示を無視する場合のルール品質
  チェックに使用。CLAUDE.md自体には使わない（/claude-md-auditを使用）。
  フック設定には使わない（/hooks-auditを使用）。
when_to_use: >
  「rulesを見直して」「ルールが重複している」「pathsが効いていない」と言われたとき。.claude/rules/ にファイルを追加・分割した直後や、**rules/ に書いた**ルールをClaudeが守らないとき。CLAUDE.md本体の指示が守られない場合はこれではなく /claude-md-auditを使う。
argument-hint: "[rules-dir or file] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch(domain:code.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /rules-audit — ルール品質監査ツール

## フェーズ0: 知識更新（必ず最初に実行）

1. **WebFetch** `https://code.claude.com/docs/en/memory`プロンプト:
   「`.claude/rules/`の節を抽出: `paths`フロントマターの書式と評価タイミング、
   `paths`なしのルールの優先度、サブディレクトリの探索、user-levelとproject-levelの
   優先順位、symlink対応、**ブレース展開の予算と超過時の挙動**、**globの`[`の扱い**、
   `/compact`後の再注入、CLAUDE.mdとの使い分けの基準（行数）」

2. **WebFetch** `https://code.claude.com/docs/en/claude-directory`プロンプト:
   「`.claude/rules/`の扱いと、rulesが強制ではなくガイダンスであることを述べた記述を
   そのまま抽出。hooks / permissionsとの役割の違いに触れた箇所も」

   **W1-W3の根拠はこちらにしかない。**rulesが強制ではなくガイダンスであることを述べた記述は
   `memory`ページには無いので、1本目だけではW群が自己更新の対象外になる。

3. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   取得ドキュメントにチェックリストにない新ルールがあれば**新しい方を使用**し、レポートに
   「今回の実行で新たに適用したルール」として列挙する（チェックリストの更新漏れが見える）。

   `paths`のglobは仕様が細かく、**壊れてもエラーが出ない**種類の欠陥を生む。予算超過と
   `[`の扱いはchecklistの「globの壊れ方」に判定手順まで書いてある。

## フェーズ1: ルール検出

**まず`$ARGUMENTS`を解析する。**空でなければそれが対象パスであり、既定スキャンは行わない。

- `$ARGUMENTS`がパス → そのファイル/ディレクトリだけを監査
- `--all` → スキャン: `.claude/rules/`, `claude/rules/`, `~/.claude/rules/`
- 引数なし → `.claude/rules/`と`claude/rules/`のうち存在する方

※ `claude/`（ドットなし）も見るのは、設定の実体を`claude/`に置いて`~/.claude/`からsymlinkする
構成があるため。片側だけだと、呼び出し元が明示パスを渡し損ねた実行が黙って0件で終わる。

重複チェック用に`./CLAUDE.md`も読み込む。

**併せてsettingsファイルの`claudeMdExcludes`を読む。**対象ルールが除外globに当たっていれば、
ファイルの中身が完璧でも一度もロードされない（D6）。**原因はルールファイル側に無いので、
ルールだけ眺めても見つからない。**読む先は対象ディレクトリから遡った`.claude/settings.json` /
`.claude/settings.local.json`と`~/.claude/settings.json`の全層。層ごとの扱いはフェーズ0で抽出する。

**ルールファイルが1つも見つからなかったら、監査結果を出さない。**探索したパスを全て
列挙したうえで「対象が見つからなかった」と報告する。「指摘0件」は健全なルール群と
区別が付かず、**実際にこれで空振りが「問題なし」として通過した**（既定スキャン先が
存在しない実行環境で発生。呼び出し元は明示パスを渡すようになっている）。

## フェーズ2: 各ルールファイルの評価

[references/checklist.md](references/checklist.md) を読み込み、**checklistの全項目を評価する**。
**項目の範囲はchecklist側が正本で、ここには書かない** — 書くと項目を足したときに追随せず、
狭い範囲で評価したまま「全項目」と報告することになる。

| 群 | 何を見るか |
|---|---|
| 構造 | 1ファイル1トピック、命名、`paths`なしの行数、サブディレクトリ |
| paths | globの妥当性、実ファイルとの一致、**ブレース予算**、**`[`の扱い**、**`**/*`は常時ロードではない** |
| コンテンツ | 実行可能性、検証可能性、`/compact`を跨いで成立するか |
| 重複・矛盾 | CLAUDE.md / ルール間 / user-project間、**`claudeMdExcludes`による除外** |
| 置き場所 | **強制が要るものをrulesに書いていないか**（hooks / permissionsの仕事） |
| セキュリティ | シークレット、外部import |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す。
実測では、項目表を持たない素のClaudeのほうが「仕込んでいない欠陥」を多く拾った
（自リポジトリでの実測）。このskillの
価値は全項目をN/A込みで出す網羅性の側にあるので、**表を埋めることを目的にしない**。

### 特に見落とされるもの

| 見落とし | なぜ起きるか |
|---|---|
| ブレース展開の予算超過 | 超えても**エラーが出ず**、未展開のまま何にもマッチしなくなる |
| 裸の`[` | ブラケット式として読めないと**そのパターンだけ**死ぬ。他は生きるので部分的に効いて見える |
| `paths`なしの肥大 | 常時ロードされるのでトークンを食い続ける。動作は正しいので気付けない |
| 強制のつもりの記述 | 「絶対に〜するな」はrulesでは保証されない。hooksかpermissionsが要る |

## フェーズ3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 合計点は指摘の中身を隠し、
呼び出し元（`deep-audit`）が指摘を横断して裁定するときに邪魔になる。出し終えたら`claude/rules/code-review-triage.md`の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## ルール監査: .claude/rules/

**ファイル数: {N}** | **パス指定: {N}** | **グローバル: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

| ファイル | 行数 | スコープ | 問題 |
|---------|------|---------|------|
| testing.md | 12 | あり (*.test.ts) | OK |
| misc.md | 45 | なし | [HIGH] S2: 曖昧なファイル名 |

（全項目の評価表 — N/A込みでchecklistの全項目を出す。**項目群の範囲を雛形へ書かない**）

### 直す
1. [HIGH] S1 (file:line) — <何が壊れるか>

### 見送り
1. [MEDIUM] D1 — <棄却理由>

### 今回の実行で新たに適用したルール
### この監査で測れないこと
```

**この4節はすべて必須。**末尾の2節はフェーズ4で中身を定める。

## 使用例

ユーザー: `/rules-audit`

```
## ルール監査: .claude/rules/

**ファイル数: 5** | **パス指定: 3** | **グローバル: 2** | **指摘: CRITICAL 0 / HIGH 2 / MEDIUM 2 / LOW 0**

| ファイル | 行数 | 問題 |
|---------|------|------|
| go-style.md | 28 | OK |
| testing.md | 15 | OK |
| general.md | 52 | [HIGH] S1: 複数トピック（スタイル + テスト + デプロイ） |
| api.md | 8 | [MEDIUM] P2: paths "src/api/**" — ディレクトリが存在しない |
| security.md | 12 | [HIGH] W1: 「絶対に .env をコミットしない」— rules では保証されない |
| naming.md | 9 | [MEDIUM] D1: 3行目が CLAUDE.md 45行目と重複 |

### 直す
1. [HIGH] S1: general.md — 1ファイル1トピックでないため `paths` を付けられず、
   常時ロードのまま肥大する
2. [HIGH] W1: security.md:3 — 機構化できる操作をガイダンスに書いている。
   `PreToolUse` フックか `Read`/`Edit` の deny に移す

### 見送り
1. [MEDIUM] P2: api.md — `src/api/` は未作成だが今後作る予定のディレクトリ。
   glob 自体は妥当で、作成時に自動でロードされる
2. [MEDIUM] D1: naming.md:3 — 重複しているが内容は一致しており、矛盾ではない

### 今回の実行で新たに適用したルール
なし

### この監査で測れないこと
静的検査のみ。実際にロードされたかは `/context` と `InstructionsLoaded` フックで確かめる。
```

## フェーズ4: 自己申告

レポートの末尾に次の2節を必ず付ける。どちらも**このskill固有の価値**であって、
素のClaudeによるレビューでは出てこない。

### 今回の実行で新たに適用したルール

フェーズ0で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

チェックリストの更新漏れはこの節でしか見えない。実測でも、この節を出した実行だけが
checklistの実在の不足を掘り当てている。

### この監査で測れないこと

**静的監査のみ。ルールが実際にロードされ、守られているかは未検証。**

| 測れない | 測るには |
|---|---|
| ルールがロードされているか | `/context`のMemory files、または`InstructionsLoaded`フック |
| ロードされたうえで守られているか | 該当ファイルを触るタスクを実際に回す |
| `paths`が意図どおりマッチするか | 該当ファイルをReadさせて効いた形跡を見る |

## トラブルシューティング

- **パスパターンがおかしい**: globは`*`（単一ディレクトリ）と`**`（再帰）。ブレース展開は`*.{ts,tsx}`。**`[`はブラケット式の開始**なので、リテラルの`[`は`\[`にエスケープしないとそのパターンが無効になる
- **ルールがロードされない**: `paths`の有無でロードのタイミングが変わる。フェーズ0で抽出したタイミングに照らし、`/compact`を挟んでいないか、`claudeMdExcludes`に当たっていないかを見る
- **一部のパターンだけ効かない**: ブレース展開の予算を超えている可能性。超えたパターンは未展開で使われ、リテラルの波括弧は何にもマッチしない。**予算の値はフェーズ0で抽出する**
- **WebFetch失敗**: [references/checklist.md](references/checklist.md) 単体で評価し、レポートに「一次ソース未取得」と明記する

## このskillを直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/broken-rules/`に
CRITICAL 2 / HIGH 4 / MEDIUM 2の計8件、`evals/fixtures/excluded-rules/`に
`claudeMdExcludes`による除外をHIGH 1件仕込んである（内訳は [evals/evals.json](evals/evals.json)）。

**公式ドキュメントの更新で新しい壊れ方が分かったときは、fixtureを先に足してから
checklistを直す。** fixtureの無い項目は、次の版で黙って落ちても気付けない。
