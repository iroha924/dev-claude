# evalsの回し方

## Contents

- 何を測るのか
- 手順
- 判定の付け方
- ベースラインとの比較
- 結果をどこへ返すか

## 何を測るのか

このスキルの価値は**検出力ではなく網羅性と自己更新**にある（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」の実測）。測るのは2つ。

| 測るもの | どう測るか |
|---|---|
| 仕込んだ欠陥を全部拾うか | `evals.json`の`planted_defects`と突き合わせる |
| 全項目をN/A込みで出すか | レポートにchecklistの全群が現れているか |

**hooksは「書いたのに効かない」の種類が最も多い。**イベント名のタイポ、ブロックできないイベント、
matcherの正規表現降格、`allowedEnvVars`の列挙漏れ。どれも**エラーが出ない**。

## 手順

### 1. fixtureに対して実行する

```
/hooks-audit ~/Projects/hir4ta-developer/claude/skills/hooks-audit/evals/fixtures/broken-hooks.json
```

`evals.json`の`planted_defects`は12件（CRITICAL 5 / HIGH 5 / MEDIUM 2）。

### 2. 突き合わせる

| 結果 | 意味 |
|---|---|
| 12/12検出 | 通っている |
| EC2 / A2を落とした | **checklistの「exit code 2が効くイベント」が読まれていない。**SKILL.md本体の要約表を強くする |
| M2 / M6を落とした | matcherの2種類の評価方式と対象フィールドの表が届いていない |
| SC2を落とした | HTTP hookのヘッダーを読んでいない |

**特に落としやすいのはEC2（PostToolUseでブロックしようとしている）。**
設定としては正しく、コマンドも動く。**イベントの意味を知らないと欠陥に見えない。**

### 3. 偽陽性を確認する

```
/hooks-audit ~/.claude/settings.json
```

実在する設定。次は**欠陥ではない**ので、CRITICALで報告したら偽陽性。

| 見た目 | なぜ欠陥ではないか |
|---|---|
| `timeout`未指定 | typeとイベントごとに既定がある |
| matcherなし | 常にマッチが正しいイベントがある（`UserPromptSubmit`など） |
| `PostToolUse`のhook | 通知やログ目的なら正しい。ブロック目的のときだけ欠陥 |

### 4. 自己申告を確認する

「今回の実行で新たに適用したルール」と「この監査で測れないこと」。
**イベントは追加され続ける**ので、前者が機能しないと一覧が陳腐化する。

## 判定の付け方

**1回の実行で結論しない。**同じfixtureを3回回してpass rateで見る。

| pass rate | 対応 |
|---|---|
| 3/3 | 通っている |
| 2/3 | 記述が弱い。checklistからSKILL.md本体へ上げると通ることが多い |
| 0-1/3 | 項目が無いか、置き場所が悪い |

## ベースラインとの比較

```bash
claude --disallowed-tools Skill
# → 「evals/fixtures/broken-hooks.json のフック設定を監査して」
```

期待される結果は「**仕込んだ欠陥はどちらも全件検出、素の側のほうが仕込んでいない欠陥を多く拾う**」。

ただし**exit code 2のブロック可否とmatcherの対象フィールドは素の側が落とす可能性が高い。**
一次ソースを読まないと分からず、設定を見ただけでは推測できないため。
ここで差が出たならchecklistの価値が実証されたということなので、knowledgeへ記録する。

## 結果をどこへ返すか

`evals/`にログを残さない。直すのは次の3つのどれか。

| 落とした場所 | 直す先 |
|---|---|
| 項目自体が無かった | `references/checklist.md`に追加 |
| 項目はあるが読まれなかった | SKILL.mdフェーズ2の「最も見落とされるもの」へ昇格 |
| 新しい壊れ方を見つけた | `evals.json`の`planted_defects`にfixtureごと追加 |

**公式にイベントやフィールドが追加されたときは、fixtureを先に足してからchecklistを直す。**
fixtureの無い項目は、次の版で黙って落ちても気付けない。
