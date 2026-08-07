---
name: TODO-kebab-case
description: TODO 何をするか。TODO いつ使うか。TODO 何に使わないか（似たスキルがあるなら振り分け）。
argument-hint: [TODO 引数の説明]
---

<!--
自動発火させるか、明示起動だけにするかを決める。

自動発火させる（既定）:
  上のまま。description のトリガー語彙が唯一の判定材料になるので投資する。

明示起動だけにする:
  disable-model-invocation: true を足す。
  そのとき description はモデルのコンテキストに載らないので、
  トリガー語彙への投資はやめて「何をするか」だけを簡潔に書く。
  副作用のあるワークフロー（コミット・デプロイ・外部への送信）向け。

context: fork を足す場合:
  fork したスキルは通常の agent type として走るため、
  AskUserQuestion / Workflow / TaskOutput などが除去される。
  下の Phase 0 が AskUserQuestion を使うなら、fork にしない。

このコメントは公開前に消す。
-->

# TODO name — TODO 一行で何をするか

対象: **$ARGUMENTS**（空なら Phase 0 で確認する）

## このskillが防ぐ失敗

TODO なぜこの skill が要るか。手動でやると何が落ちるか

| 失敗 | 起きること | 防ぎ方 |
|---|---|---|
| | | Phase N で〜する |

## 使わない場面

| やりたいこと | 使うもの |
|---|---|
| | `/other-skill` |

## Phase 0 — TODO 準備

TODO 対象の確定。曖昧なときだけ AskUserQuestion で聞く。会話履歴から埋められることは聞かない

## Phase 1 — TODO 最初の実作業

TODO 命令形で書く。壊れやすい手順は正確なコマンドを1つ、判断が要る手順は方針だけ

```bash
TODO 実行するコマンド
```

## Phase 2 — TODO 次の作業

## Phase 3 — 検証する

TODO 実行可能なコマンドか、観測できる条件で書く

```bash
TODO 検証コマンド
```

TODO 失敗したら Phase N に戻る、という feedback loop を明示する

## 参照ファイル

| ファイル | 内容 | 読むタイミング |
|---|---|---|
| `references/TODO.md` | | Phase N |
| `assets/TODO` | | Phase N |

## スクリプト

TODO 実行するのか読むのかを明示する。ほとんどは実行

| スクリプト | 何をするか |
|---|---|
| `scripts/TODO.py` | |

## 原則

- **TODO 守るべきこと。**TODO なぜか
