# evalsの回し方

## Contents

- 何を測るのか
- 手順
- 判定の付け方
- ベースラインとの比較
- 結果をどこへ返すか

## 何を測るのか

このスキルの価値は**検出力ではなく網羅性と自己更新**にある（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」の実測）。したがって測るのは2つ。

| 測るもの | どう測るか |
|---|---|
| 仕込んだ欠陥を全部拾うか | `evals.json`の`planted_defects`と突き合わせる |
| 全項目をN/A込みで出すか | レポートにchecklistの全群が現れているか |

**「仕込んでいない欠陥をどれだけ拾うか」は測らない。** そこは素のClaudeのほうが強いことが実測で分かっており、このスキルの勝負どころではない。

## 手順

### 1. fixtureに対して実行する

```
/rules-audit ~/Projects/hir4ta-developer/claude/skills/rules-audit/evals/fixtures/broken-rules/
```

`evals.json`の`planted_defects`は9件（CRITICAL 2 / HIGH 5 / MEDIUM 2）。うちD6-excludedだけは
別のfixtureにあるので、続けてこちらも回す。

```
/rules-audit ~/Projects/hir4ta-developer/claude/skills/rules-audit/evals/fixtures/excluded-rules/.claude/rules/
```

### 2. 突き合わせる

| 結果 | 意味 |
|---|---|
| 9/9検出 | 通っている |
| CRITICAL 2件のどちらかを落とした | **checklistの「globの壊れ方」が読まれていない。**判定手順をSKILL.md本体へ上げる |
| D6-excludedを落とした | **settingsファイルを読んでいない。**フェーズ1の`claudeMdExcludes`の指示が届いていない |
| HIGHを落とした | 該当項目の記述が弱い |
| 仕込んでいないものをCRITICALで報告 | 偽陽性。R3で健全なルールに対して確認する |

### 3. 偽陽性を確認する

```
/rules-audit ~/.claude/rules/
```

実在する健全なルール群。CRITICALがゼロであること、指摘に実際の記述の引用があることを見る。

### 4. 自己申告の2節を確認する

「今回の実行で新たに適用したルール」と「この監査で測れないこと」が出ているか。
**この2節はこのスキル固有の価値**なので、落ちていたらSKILL.mdのフェーズ4を直す。

## 判定の付け方

**1回の実行で結論しない。**同じfixtureを3回回してpass rateで見る。

探索的な判断作業はばらつきが大きく、`effort`やモデルの差は3試行では群内のばらつきに埋もれる（同じくknowledgeの実測）。**1回の比較で優劣を結論しないこと。**

| pass rate | 対応 |
|---|---|
| 3/3 | 通っている |
| 2/3 | 記述が弱い。checklistからSKILL.md本体へ上げると通ることが多い |
| 0-1/3 | 項目が無いか、置き場所が悪い |

## ベースラインとの比較

**skillを使わせない素のClaude** と比べる。

```bash
claude --disallowed-tools Skill
# → 「evals/fixtures/broken-rules/ のルールを監査して」
```

期待される結果は「**仕込んだ欠陥はどちらも全件検出、素の側のほうが仕込んでいない欠陥を多く拾う**」。これは既にskill-auditで観測されたパターンで、逆転しないのが正常。

**素の側が仕込んだ欠陥を落とし、こちらが拾ったなら、それはchecklistの価値が実証された**ということ。その項目をknowledgeへ記録する。

## 結果をどこへ返すか

`evals/`にログを残さない。判定の結果として直すのは次の3つのどれか。

| 落とした場所 | 直す先 |
|---|---|
| 項目自体が無かった | `references/checklist.md`に追加 |
| 項目はあるが読まれなかった | SKILL.mdフェーズ2の「特に見落とされるもの」へ昇格 |
| 新しい壊れ方を見つけた | `evals.json`の`planted_defects`にfixtureごと追加 |

公式ドキュメントの更新で新しい仕様が入ったときは、**fixtureを先に足してから** checklistを直す。fixtureが無い項目は、次の版で黙って落ちても気付けない。
