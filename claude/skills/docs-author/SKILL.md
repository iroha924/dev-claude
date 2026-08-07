---
name: docs-author
description: Claude Code の振る舞いを定義するドキュメント（skill / agent / rule）を、公式ガイドラインと一次ソースに沿って新規作成する。どの機構で書くべきか（skill か rule か hook か）の判断から入り、対象別の作り方に従って骨格を埋め、最後に対応する audit スキルで検証するところまで通す。「スキルを作りたい」「サブエージェントを追加したい」「このルールをどこに書くべきか」と言われたとき、または CLAUDE.md が肥大して分割したいときに `/docs-author [対象]` で起動。既存の定義を監査するだけなら使わない（/skill-audit /agents-audit /rules-audit を使う）。
argument-hint: [作りたいもの（自然文で可）]
disable-model-invocation: true
---

# docs-author — skill / agent / rule を作る

対象: **$ARGUMENTS**（空なら Phase 0 で聞く）

## このskillが防ぐ失敗

**設定の失敗は静かに起きる。**[Authoring Agent Skills: A Software-Engineering Approach](https://arxiv.org/abs/2607.25032) はこう書いている。

> a poorly named or poorly scoped skill fails quietly, either by not being selected or by being selected and then ignored

| 失敗 | 起きること |
|---|---|
| **機構を間違える** | rule に「絶対に〜するな」と書いても守られない。hook か permissions が要る |
| **description が弱い** | 発火しない。または発火しすぎる。どちらもエラーは出ない |
| **ツールが消える** | agent の `tools` に書いたのに背景実行で削られ、起動すら失敗する |
| **glob が壊れる** | rule の `paths` が予算超過や `[` で無効化され、一度も適用されない |

**どれもエラーが出ない。**だから作る時点で潰す。

## Phase 0 — 何を作るか決める

**まず機構を選ぶ。**ここを間違えると、後の全部が無駄になる。

| 作りたいもの | 機構 | 根拠 |
|---|---|---|
| 手順（複数ステップ、判断が要る） | **skill** | 呼ばれたときだけロードされる |
| 常に効かせたい事実・規約 | **rule**（`paths` なし）または CLAUDE.md | セッション開始時にロード |
| 特定のファイルを触るときだけ効かせたい規約 | **rule**（`paths` あり） | マッチするファイルを読んだときにロード |
| 独立した調査・並列作業 | **agent** | 自分のコンテキストで動き、結果だけ返す |
| **毎回必ず実行すること・絶対に止めること** | **hook / permissions**（このskillの対象外） | rule や CLAUDE.md では**保証されない** |

論文の判断ルール: **判断が要る手順はスキル、毎回実行が必須ならフック。**
（同論文の図4。スキルは「モデル決定・助言的」、フックは「ランタイム決定・ブロッキング」に置かれる）

公式も同じことを言っている。

> Claude treats them as context, not enforced configuration. To block an action regardless of what Claude decides, use a PreToolUse hook instead.
> — <https://code.claude.com/docs/en/memory>

**「絶対に」「必ず」を含む要求が来たら、まず hook / permissions で機構化できないかを問う。**
できるなら、このskillの対象外だと伝えて `/hooks-audit` か settings.json へ誘導する。

判断がつかないときだけ `AskUserQuestion` で聞く。**会話履歴から埋められることは聞かない。**

## Phase 1 — 要件を固める

公式 skill-creator の Capture Intent に相当する。4点を確定させる。

1. **何ができるようになるか**（成果物・出力形式）
2. **いつ使うか**（トリガーとなる状況・語彙）
3. **何をしないか**（スコープ外。境界が曖昧な description は発火判定を狂わせる）
4. **評価を作るか**（客観的に検証できる出力なら作る。文体やデザインなど主観的なら不要）

**会話履歴を先に読む。** 「これをスキルにして」と言われた場合、使ったツール・手順の順序・ユーザーが入れた訂正・観測した入出力が既に会話にある。埋まらない部分だけを聞く。

論文の Single Responsibility: **1つのタスククラスに絞る。**

> a skill scoped to one class of task is selected more reliably

複数の関心事が出てきたら分割する。範囲が広いほど選択されにくくなる。

## Phase 2 — 作る

対象別の作り方を読む。**自分が作るものの1つだけ**を読めばよい。

| 対象 | 読むもの | 骨格 |
|---|---|---|
| skill | [references/skills.md](references/skills.md) | [assets/skill-skeleton.md](assets/skill-skeleton.md) |
| agent | [references/agents.md](references/agents.md) | [assets/agent-skeleton.md](assets/agent-skeleton.md) |
| rule | [references/rules.md](references/rules.md) | [assets/rule-skeleton.md](assets/rule-skeleton.md) |

置き場所を決める。

| スコープ | skill | agent | rule |
|---|---|---|---|
| 個人（全プロジェクト） | `~/.claude/skills/` | `~/.claude/agents/` | `~/.claude/rules/` |
| プロジェクト（チーム共有） | `.claude/skills/` | `.claude/agents/` | `.claude/rules/` |

**個人の好みをチーム共有の場所に置かない。** 文体・記法・命名の趣味は個人スコープへ。
チームが困るものだけがプロジェクトスコープに入る。

このマシンでは個人用の実体を `~/Projects/hir4ta-developer/claude/` に置き、
`~/.claude/` から symlink する（`install.sh` が張る）。個人スキルを新規作成したら
`install.sh` を再実行するか、手で symlink を張る。

## Phase 3 — 検証する

**作った直後に対応する audit を回す。**

| 作ったもの | 回すもの |
|---|---|
| skill | `/skill-audit <path>` |
| agent | `/agents-audit <path>` |
| rule | `/rules-audit <path>` |

audit は一次ソースを毎回取得して自己更新する設計になっている。**このskillの記述が古くなっていても、audit 側が新しいルールを拾う。**

指摘は全件読む。ただし全件直すわけではない。

| 判定 | 条件 |
|---|---|
| **直す** | 起動しない・発火しない・保証されない・セキュリティ |
| **棄却** | 好みの問題・網羅性の不足。棄却理由を残す |

**audit の指摘も裏を取ってから受理する。** 誤った指摘があり、従うと正しかったものを壊す。

## Phase 4 — 評価を用意する（客観的な出力のときだけ）

Phase 1 の4点目で「作る」と決めた場合のみ。

**評価は後から足すのではなく、欠陥を仕込んだ fixture を先に置く。** fixture の無い項目は、
次の版で黙って落ちても気付けない。

既存の audit スキルの `evals/` が形の参考になる（`rules-audit/evals/` は8件、
`agents-audit/evals/` は11件の欠陥を仕込んである）。

**判定は1回では出さない。** 同じ入力を3回回して pass rate で見る。探索的な判断作業は
ばらつきが大きく、1回の比較では `effort` やモデルの差すら判定できない
（`~/.claude/knowledge/agent-design.md` の実測）。

## 参照ファイル

| ファイル | 内容 | 読むタイミング |
|---|---|---|
| [references/skills.md](references/skills.md) | skill の作り方（フロントマター・段階的開示・ディレクトリ構成） | skill を作るとき |
| [references/agents.md](references/agents.md) | agent の作り方（ツールが消える経路・スコープ・未活用フィールド） | agent を作るとき |
| [references/rules.md](references/rules.md) | rule の作り方（paths の書式・壊れ方・置き場所の判断） | rule を作るとき |
| [assets/skill-skeleton.md](assets/skill-skeleton.md) / [agent](assets/agent-skeleton.md) / [rule](assets/rule-skeleton.md) | 埋めれば形になる骨格 | Phase 2 |
| [examples/mechanism-decision.md](examples/mechanism-decision.md) | **機構選択の実例。**判断表で決まらなかった4ケースと、間違えたときの直し方 | Phase 0 で迷ったとき |

## 参照した一次ソース

このskillの記述はすべて次から取っている。**内容が古くなっていたら、まずここを取り直す。**

| ソース | 何が書かれているか |
|---|---|
| [Authoring Agent Skills: A Software-Engineering Approach](https://arxiv.org/abs/2607.25032) | スキルをソフトウェア成果物として扱う設計原則（Single Responsibility / インタフェースと実装の分離 / 低結合 / トークン経済性）、失敗が静かに起きること、skill と hook の決定ルール |
| [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) | description の書き方、段階的開示、自由度の設定、アンチパターン、評価駆動の開発、末尾のチェックリスト |
| [Extend Claude with skills](https://code.claude.com/docs/en/skills) | Claude Code のフロントマター全フィールド、`disable-model-invocation` の意味、スキルの探索順 |
| [Create custom subagents](https://code.claude.com/docs/en/sub-agents) | agent のフロントマター16フィールド、背景実行で残るツール、常に除去されるツール、スコープの優先順位 |
| [How Claude remembers your project](https://code.claude.com/docs/en/memory) | rules の `paths` 書式と評価タイミング、ブレース展開の予算、`[` の扱い、CLAUDE.md との使い分け |
| [Explore the .claude directory](https://code.claude.com/docs/en/claude-directory) | 各要素の置き場所とロードのタイミング |
| [Extend Claude Code](https://code.claude.com/docs/en/features-overview) | CLAUDE.md / Skills / subagents / hooks / MCP の使い分け |
| [anthropics/skills](https://github.com/anthropics/skills) | 公式スキル18本の実構成。`skills/skill-creator/` が作る側の公式実装 |
| `~/.claude/knowledge/agent-design.md` | 監査スキルの検出力に関する自リポジトリの実測6試行、評価のばらつき |

**公式 `skill-creator` は Claude.ai 向けの文脈が強く、Claude Code のプロジェクトスキルには追従できていない。**
実測（2026-08-07）: `scripts/quick_validate.py` の `ALLOWED_PROPERTIES` に `disable-model-invocation` /
`argument-hint` / `context` / `model` / `effort` が無く、Claude Code のスキルを `Unexpected key(s)` で弾く。
「参照ファイルは300行で目次」という記述も、公式ドキュメントの100行と食い違っている。
**設計思想は取り込み、スクリプトと数値は使わない。**

## 原則

- **機構を先に決める。** skill / rule / agent / hook を間違えると後が全部無駄になる
- **保証が要るものを skill や rule に書かない。** hook か permissions の仕事
- **1つのタスククラスに絞る。** 範囲が広いほど選択されにくい
- **description に全部を賭ける。** 発火判定はここだけを読む（`disable-model-invocation: true` なら別）
- **作ったら必ず audit を回す。** 一次ソースの追従は audit 側が持っている
- **評価は fixture を先に置く。** 後追いの評価は落ちたことに気付けない
- **会話履歴から埋められることを聞かない。** 知っていることを聞かれるのはコスト
