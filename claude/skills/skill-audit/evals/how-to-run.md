# evalの回し方

静的監査は「発火するか」「出力が期待どおりか」を証明しない。それを測るのがここ。
[evals.json](evals.json) の`expectations`が採点の分母で、fixtureに仕込んだ既知の欠陥に対応している。

## Contents

- 2つのarmを同一ターンで起動する
- 踏んだ罠（同じ順で踏むので先に読む）
- 2026-08-01の測定結果

## 2つのarmを同一ターンで起動する

ケースごとに **with-skill** と **baseline** を同時に起動する。片方を先に済ませて後から対照群を取ると、条件が揃わない。

- **with-skill**: `/skill-audit evals/fixtures/<name>`
- **baseline**: 同じ内容を自然言語で依頼し、**スキルを使わせない**

```bash
claude -p "$PROMPT" --settings '{"agent":""}' --disallowed-tools Skill --output-format json < /dev/null > baseline.json
```

`--settings '{"agent":""}'` は、`settings.json` の `"agent": "lead"` を外して素の Claude で走らせるためのもの。付けないと baseline が lead（Claude Code の既定のシステムプロンプトを置き換え、許可リストのエージェントしか起動できない）として走り、対照群にならない。

採点は`expectations`を1件ずつ本文と突き合わせる。`NEGATIVE:`で始まる項目は**指摘していたら失点**。

## 踏んだ罠（同じ順で踏むので先に読む）

- **baselineに`Skill`を残すと汚染される。** `general-purpose`サブエージェントに「このSKILL.mdをレビューして」と投げるとskill-auditを自分で発火させ、対照群にならない。`--disallowed-tools Skill`か、`tools`に`Skill`を含めないエージェントを使う
- **一時的なエージェント定義はその場では使えない。** `.claude/agents/`に置いてもセッション開始時にしか読まれず`not found`になる。`~/.claude/agents`がリポジトリへのsymlinkなら、置いた瞬間にgit管理下に入る点にも注意
- **`claude -p`は`< /dev/null`が必要。** stdinを待って空振りする
- **`subagent_tokens` / `duration_ms`はタスク完了通知でしか取れない。** 通知が来たその場で記録する。後から復元できない
- **トークン数はarm間で単位が揃わない。** forkの`subagent_tokens`と`claude -p --output-format json`の`usage`は別物。比較するなら**ツール呼び出し回数・ターン数・検出件数**で見る
- **探索的な判断作業はばらつきが大きい。** 同じeffortでも「引数未使用を検出するか」「一次ソースを2本取るか3本取るか」が試行ごとに変わる。1回の比較でeffortやモデルの優劣を結論しないこと（決まった作業のトークン計測はばらつき0.1% 未満だが、監査は桁が違う）
- **fixtureの`SKILL.md`はスキルとして認識されない**（`evals/fixtures/`の深さでは読まれない。2026-08-01実測）

## 2026-08-01の測定結果

**この表の分母は当時の8件版。**その後`evals.json`の`expectations`に2件追加した（引数未消費のLOW判定、
時限情報と本文の矛盾）ので、broken-skillの現行の分母は **10** である。下の`8/8`を`10/10`と読み替えないこと。
次に測定したら表ごと置き換える。

| fixture | arm | 真の欠陥 | negative | 仕込んでいない欠陥の発見 |
|---|---|---|---|---|
| broken-skill | with (medium) #1 | 8/8 | — | 3 |
| broken-skill | with (medium) #2 | 8/8 | — | 1 |
| broken-skill | with (xhigh) | 8/8 | — | 2 |
| broken-skill | baseline | 8/8 | — | 6 |
| repo-specific | with (xhigh) | 3/3 | 回避 | 2 |
| repo-specific | baseline | 3/3 | 回避 | 7 |

読み取れたこと:

- **真の欠陥はどのarmでも全件検出された。** 差が出たのは「仕込んでいない欠陥をどれだけ拾うか」だけ
- **baseline（スキルなし・一次ソースを自力で読む）が追加発見で一貫して上。** ただしbaselineは14〜16ターン働いており、探索時間の差か、項目表の有無の差かは**切り分けられていない**
- **effortの差（medium / xhigh）は3試行では判定できなかった。** 群内のばらつきに埋もれる。この結果を受けて監査スキルの`effort`指定は削除した（下げる根拠も上げる根拠も測れていないため、セッション設定に委ねる）
- **skill-audit側にしかない価値が2つある**: N/A込みで全項目を出すので「何を見ていないか」が読み手に分かる。「今回の実行で新たに適用したルール」の報告機構が、4実行でchecklist.mdの実在の不足を計7件見つけた
