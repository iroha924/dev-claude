# skillの作り方

## Contents

- 構成を決める
- フロントマター
- descriptionに全部を賭ける
- 本文の書き方
- 段階的開示
- 作った後

**監査で見る項目は`/docs-audit`の`references/skills.md`にある。**ここは作る側の判断だけを書く。

一次ソース: <https://code.claude.com/docs/en/skills>、<https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices>

## 構成を決める

公式のAnatomyは3つ。

```
skill-name/
├── SKILL.md (required)
└── Bundled Resources (optional)
    ├── scripts/    - 実行するコード（決定論的・反復的な処理）
    ├── references/ - 必要になったときに読むドキュメント
    └── assets/     - 出力に使うファイル（テンプレート・アイコン・フォント）
```

公式スキル群では`examples/`（実行可能なサンプル）と`evals/`（評価）も使われている。標準ではないが、実例がある。

**最初から全部作らない。**SKILL.md 1枚で始め、500行に近づいたら分ける。

| 分ける先 | いつ |
|---|---|
| `references/` | 手順ではない知識が増えたとき。対象別・ドメイン別に切る |
| `scripts/` | 同じ検査や変換を毎回書いているとき。**実行する**もので、読ませるものではない |
| `assets/` | 出力の雛形が要るとき |
| `evals/` | 出力が客観的に検証できるとき（ファイル変換・データ抽出・固定手順） |

**ドメイン別に切る**のが公式の推奨。汎用名（`docs/file1.md`）ではなく内容が分かる名前にする。

```
cloud-deploy/
├── SKILL.md（ワークフロー + 選択）
└── references/
    ├── aws.md
    ├── gcp.md
    └── azure.md
```

## フロントマター

必須は2つだけ。

```yaml
---
name: kebab-case-name        # 64文字以内、lowercase + 数字 + ハイフン
description: 何をするか。いつ使うか。  # 1024文字以内、三人称
---
```

Claude Code固有の任意フィールド。

| フィールド | いつ使うか |
|---|---|
| `argument-hint` | 引数を取るとき。`/`メニューに出る |
| `disable-model-invocation: true` | **明示起動だけにしたいとき。**descriptionがモデルのコンテキストに載らなくなる |
| `allowed-tools` | **起動ターン中の事前承認**。承認プロンプトを減らすためのもので、ツールは制限されない（列挙しなくても全部呼べる） |
| `disallowed-tools` | 指定したツールの呼び出しを拒否する。[公式](https://code.claude.com/docs/en/skills)では fork 先にも適用。別のツールからの同等操作まで止めるものではない |
| `context: fork` | 会話をフォークして実行したいとき。**ただし下記の警告を読む** |
| `model` / `effort` | 固定したいとき。**測らずに固定しない** |

### `context: fork`にはツールフィルタがかかる

**forkしたスキルは通常のagent typeとして走る。**したがってサブエージェントと同じ
ツールフィルタを受ける。

常に除去されるツールがある（`AskUserQuestion`、`Workflow` など。一覧はバージョンで変わるので公式の
[sub-agents](https://code.claude.com/docs/en/sub-agents) で確かめる）。

**`AskUserQuestion`でユーザーに聞く手順を持つスキルはforkにできない。**書いても除去され、
エラーも出ずに手順が空振りする。判断が要る箇所でユーザーに確認したいなら、forkにしない。

forkが向くのは「入力を受け取り、調べて、結果を返す」形のタスク（監査・レビュー・調査）。

**`disable-model-invocation: true`を付けたら、descriptionのトリガー語彙に投資しない。**
公式は「Description not in context, full skill loads when you invoke」と明記している。
発火判定に使われず、`/`メニューで人間が選ぶときにしか読まれない。

## descriptionに全部を賭ける

**自動発火させるなら、ここが唯一の判定材料。**本文は選ばれた後にしか読まれない。

満たすもの:

| 要素 | 例 |
|---|---|
| **何をするか** | "Extract text and tables from PDF files, fill forms, merge documents" |
| **いつ使うか** | "Use when working with PDF files or when the user mentions PDFs, forms, or document extraction" |
| **具体的な語彙** | タスクに実際に含まれるワードを入れる |
| **三人称** | 「〜する」。「I can help you」「You can use this」は発火判定を狂わせる |
| **境界** | 何に使わないか。似たスキルがあるなら振り分けを書く |

公式skill-creatorの指摘: **Claudeはスキルをundertriggerする傾向がある。**自動発火を狙うなら
少し押しの強い書き方にする。

> instead of "How to build a simple fast dashboard", you might write "... Make sure to use this skill whenever the user mentions dashboards, data visualization, internal metrics, or wants to display any kind of company data, even if they don't explicitly ask for a 'dashboard.'"

避けるもの: 「Helps with documents」「Processes data」のような、何にでも当てはまる記述。

## 本文の書き方

**命令形で書く。**「〜します」ではなく「〜する」。

| 原則 | 具体 |
|---|---|
| **Claudeが既に知っていることを書かない** | 「PDFとは」から始めない。プロジェクト固有の規約・非自明な手順・ファイルの場所・守るべきルールだけ |
| **選択肢を並べない** | デフォルトを1つ示し、逸脱条件を名指しする。「AかBかC」はモデルに根拠なく選ばせる |
| **自由度をtaskの脆さに合わせる** | 壊れやすい手順は正確なコマンドを1つ。判断が要る手順は方針だけ |
| **時限情報を書かない** | 「N月以前は旧API」は放置すると誤りになる。過去の経緯は「旧パターン」節に隔離する |
| **用語を一貫させる** | 同じ対象を複数の言葉で呼ばない |

**複数ステップならチェックリストを置く。**Claudeがコピーして進捗を管理できる。

```markdown
Task Progress:
- [ ] Step 1: 〜
- [ ] Step 2: 〜
```

**検証ループを組む。**「実行 → 検証 → 直す → 再検証」の形にすると出力品質が上がる。
検証はスクリプトでも、参照ドキュメントとの照合でもよい。

## 段階的開示

3層でロードされる。

| 層 | いつロードされるか | 予算 |
|---|---|---|
| メタデータ（name + description） | 常時 | 約100トークン/スキル |
| SKILL.md本文 | 起動時 | 500行以内 |
| バンドルファイル | 必要になったとき | 制限なし |

守ること:

- **本文は500行以内。**超えたら階層を1つ足し、どこを読むべきかのポインタを置く
- **参照はSKILL.mdから1階層まで。**参照ファイルがさらに別ファイルを参照すると、部分読みで不完全な情報のまま進む
- **100行超の参照ファイルには先頭に目次。**部分読みされても全体像が見える
- **参照されていないバンドルファイルを置かない。**不要か、案内が足りていない
- **スクリプトは「実行する」のか「読む」のかを明示する。**ほとんどは実行

**一度ロードした本文はターンを越えて残る。**一度きりの手順ではなく、タスク全体に効く常設の指示として書く。

## 作った後

1. `/docs-audit skills <path>`を回す
2. 個人スキルなら`install.py`を再実行してsymlinkを張る
3. 客観的に検証できる出力なら`evals/`を作る（fixtureを先に、判定は3回のpass rateで）
