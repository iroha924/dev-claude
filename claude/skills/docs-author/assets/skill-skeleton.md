---
name: TODO-kebab-case
description: TODO何をするか。TODOいつ使うか。TODO何に使わないか（似たスキルがあるなら振り分け）。
argument-hint: [TODO引数の説明]
---

<!--
自動発火させるか、明示起動だけにするかを決める。

自動発火させる（既定）:
  上のまま。descriptionのトリガー語彙が唯一の判定材料になるので投資する。

明示起動だけにする:
  disable-model-invocation: trueを足す。
  そのときdescriptionはモデルのコンテキストに載らないので、
  トリガー語彙への投資はやめて「何をするか」だけを簡潔に書く。
  副作用のあるワークフロー（コミット・デプロイ・外部への送信）向け。

context: forkを足す場合:
  forkしたスキルは通常のagent typeとして走るため、
  AskUserQuestion / Workflow / TaskOutputなどが除去される。
  下のPhase 0がAskUserQuestionを使うなら、forkにしない。

このコメントは公開前に消す。
-->

# TODO name — TODO一行で何をするか

対象: **$ARGUMENTS**（空ならPhase 0で確認する）

## このskillが防ぐ失敗

TODOなぜこのskillが要るか。手動でやると何が落ちるか

| 失敗 | 起きること | 防ぎ方 |
|---|---|---|
| | | Phase Nで〜する |

## 使わない場面

| やりたいこと | 使うもの |
|---|---|
| | `/other-skill` |

## Phase 0 — TODO準備

TODO対象の確定。曖昧なときだけAskUserQuestionで聞く。会話履歴から埋められることは聞かない

## Phase 1 — TODO最初の実作業

TODO命令形で書く。壊れやすい手順は正確なコマンドを1つ、判断が要る手順は方針だけ

```bash
TODO 実行するコマンド
```

## Phase 2 — TODO次の作業

## Phase 3 — 検証する

TODO実行可能なコマンドか、観測できる条件で書く

```bash
TODO 検証コマンド
```

TODO失敗したらPhase Nに戻る、というfeedback loopを明示する

## 参照ファイル

| ファイル | 内容 | 読むタイミング |
|---|---|---|
| `references/TODO.md` | | Phase N |
| `assets/TODO` | | Phase N |

## スクリプト

TODO実行するのか読むのかを明示する。ほとんどは実行

| スクリプト | 何をするか |
|---|---|
| `scripts/TODO.py` | |

## 原則

- **TODO守るべきこと。**TODOなぜか
