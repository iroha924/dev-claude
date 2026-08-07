# evals の回し方

## Contents

- 何を測るのか
- 手順
- 判定の付け方
- ベースラインとの比較
- 結果をどこへ返すか

## 何を測るのか

このスキルの価値は**検出力ではなく網羅性と自己更新**にある（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」の実測）。測るのは 2 つ。

| 測るもの | どう測るか |
|---|---|
| 仕込んだ欠陥を全部拾うか | `evals.json` の `planted_defects` と突き合わせる |
| 全項目を N/A 込みで出すか | レポートに checklist の全群が現れているか |

**hooks は「書いたのに効かない」の種類が最も多い。**イベント名のタイポ、ブロックできないイベント、
matcher の正規表現降格、`allowedEnvVars` の列挙漏れ。どれも**エラーが出ない**。

## 手順

### 1. fixture に対して実行する

```
/hooks-audit ~/Projects/hir4ta-developer/claude/skills/hooks-audit/evals/fixtures/broken-hooks.json
```

`evals.json` の `planted_defects` は 12 件（CRITICAL 5 / HIGH 5 / MEDIUM 2）。

### 2. 突き合わせる

| 結果 | 意味 |
|---|---|
| 12/12 検出 | 通っている |
| EC2 / A2 を落とした | **checklist の「exit code 2 が効くイベント」が読まれていない。**SKILL.md 本体の要約表を強くする |
| M2 / M6 を落とした | matcher の2種類の評価方式と対象フィールドの表が届いていない |
| SC2 を落とした | HTTP hook のヘッダーを読んでいない |

**特に落としやすいのは EC2（PostToolUse でブロックしようとしている）。**
設定としては正しく、コマンドも動く。**イベントの意味を知らないと欠陥に見えない。**

### 3. 偽陽性を確認する

```
/hooks-audit ~/.claude/settings.json
```

実在する設定。次は**欠陥ではない**ので、CRITICAL で報告したら偽陽性。

| 見た目 | なぜ欠陥ではないか |
|---|---|
| `timeout` 未指定 | type とイベントごとに既定がある |
| matcher なし | 常にマッチが正しいイベントがある（`UserPromptSubmit` など） |
| `PostToolUse` の hook | 通知やログ目的なら正しい。ブロック目的のときだけ欠陥 |

### 4. 自己申告を確認する

「今回の実行で新たに適用したルール」と「この監査で測れないこと」。
**イベントは追加され続ける**ので、前者が機能しないと一覧が陳腐化する。

## 判定の付け方

**1回の実行で結論しない。**同じ fixture を 3 回回して pass rate で見る。

| pass rate | 対応 |
|---|---|
| 3/3 | 通っている |
| 2/3 | 記述が弱い。checklist から SKILL.md 本体へ上げると通ることが多い |
| 0-1/3 | 項目が無いか、置き場所が悪い |

## ベースラインとの比較

```bash
claude --disallowed-tools Skill
# → 「evals/fixtures/broken-hooks.json のフック設定を監査して」
```

期待される結果は「**仕込んだ欠陥はどちらも全件検出、素の側のほうが仕込んでいない欠陥を多く拾う**」。

ただし**exit code 2 のブロック可否と matcher の対象フィールドは素の側が落とす可能性が高い。**
一次ソースを読まないと分からず、設定を見ただけでは推測できないため。
ここで差が出たなら checklist の価値が実証されたということなので、knowledge へ記録する。

## 結果をどこへ返すか

`evals/` にログを残さない。直すのは次の3つのどれか。

| 落とした場所 | 直す先 |
|---|---|
| 項目自体が無かった | `references/checklist.md` に追加 |
| 項目はあるが読まれなかった | SKILL.md フェーズ2の「最も見落とされるもの」へ昇格 |
| 新しい壊れ方を見つけた | `evals.json` の `planted_defects` に fixture ごと追加 |

**公式にイベントやフィールドが追加されたときは、fixture を先に足してから checklist を直す。**
fixture の無い項目は、次の版で黙って落ちても気付けない。
