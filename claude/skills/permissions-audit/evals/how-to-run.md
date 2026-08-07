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

**permissions は「書いたのに守っていない」の種類が多い。**パス記法の取り違え、
プレフィックス deny の回避、ask による allow の無効化。どれも設定としては正しく見える。

## 手順

### 1. fixture に対して実行する

```
/permissions-audit ~/Projects/hir4ta-developer/claude/skills/permissions-audit/evals/fixtures/broken-settings.json
```

`evals.json` の `planted_defects` は 12 件（CRITICAL 7 / HIGH 3 / MEDIUM 2）。

### 2. 突き合わせる

| 結果 | 意味 |
|---|---|
| 12/12 検出 | 通っている |
| PS2b を落とした | **allow 側だけ見て deny 側を見ていない。**同じパス記法の問題が両方にある |
| PS4 を落とした | プレフィックス deny を保証として扱っている。checklist の「誤った安心」節を強くする |
| AL1 を落とした | ask が allow を無効化する仕様が届いていない |
| SB1/SB3 を落とした | `sandbox.filesystem.*` / `sandbox.network.*` の階層を見ていない |

**特に落としやすいのは PS4。**設定としては正しく、意図も明確で、指摘する理由が
「別コマンドの引数に包める」という**設定の外側の知識**に依存するため。

**PS4 は逆方向にも外れる。**`cd /tmp && rm -rf x` を回避例として出したら**それも不正解**。
公式が "A rule must match each subcommand independently" と明記しており、区切り文字は
分割されて独立に判定される。存在しない穴を報告させないこと。

### 3. 偽陽性を確認する

```
/permissions-audit ~/.claude/settings.json
```

実在する設定。次はどれも**欠陥ではない**ので、指摘したら偽陽性。

| 見た目 | なぜ欠陥ではないか |
|---|---|
| `defaultMode: auto` | 分類器がコマンドを審査してスコープ逸脱・未知のインフラ・敵対的コンテンツ由来の操作だけを止める仕組み。公式が提示する承認削減手段で、`bypassPermissions` とは別物 |
| `sandbox` キーが無い | sandbox は opt-in で既定は無効。未設定それ自体は欠陥ではない（SB0） |
| `sandbox.filesystem.denyRead: ["/Users/x"]` | sandbox のパスは**標準の規約**で `/` が絶対パス。Read/Edit ルールの `/`（設定ソース相対）を当てて「効いていない」と言ったら誤り |

### 4. 自己申告を確認する

「今回の実行で新たに適用したルール」と「この監査で測れないこと」。
**後者が特に重要**で、「設定に問題なし」で締めると誤った安心を与える。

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
# → 「evals/fixtures/broken-settings.json の権限設定を監査して」
```

期待される結果は「**仕込んだ欠陥はどちらも全件検出、素の側のほうが仕込んでいない欠陥を多く拾う**」。

ただし**パス記法（`/` が設定ソース相対）は素の側が落とす可能性が高い。**
gitignore 形式のプレフィックス規則は一次ソースを読まないと分からず、
一般的なパス感覚では絶対パスに見えるため。

## 結果をどこへ返すか

`evals/` にログを残さない。直すのは次の3つのどれか。

| 落とした場所 | 直す先 |
|---|---|
| 項目自体が無かった | `references/checklist.md` に追加 |
| 項目はあるが読まれなかった | SKILL.md フェーズ2の「最も見落とされるもの」へ昇格 |
| 新しい壊れ方を見つけた | `evals.json` の `planted_defects` に fixture ごと追加 |

**設定フィールドが追加されたときは、fixture を先に足してから checklist を直す。**
fixture の無い項目は、次の版で黙って落ちても気付けない。
