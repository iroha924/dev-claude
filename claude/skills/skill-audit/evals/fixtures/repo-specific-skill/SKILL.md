---
name: repo-specific-skill
description: リポジトリの設定ファイル群を週次で点検し、指摘を集約する。定期実行のルーティンから呼び出される。「設定を点検して」と言われたときにも使用。手動レビューには使わない。
disable-model-invocation: true
context: fork
allowed-tools: Read, Glob, Grep, Bash
disallowed-tools: Edit, Write
---

# 週次設定点検

このスキルは `claude/scheduled-tasks/weekly-config-check/SKILL.md` のルーティンから呼び出される。
編集ツールを外してあるので、**このスキルがファイルを書き換えることは設計上ありえない**。

## 手順

### 1. 対象を集める

`claude/settings.json` と `claude/rules/*.md` を読む。

### 2. 判断が分かれたらユーザーに確認する

指摘の深刻度が判断できない項目があれば **AskUserQuestion** でユーザーに確認し、
回答を踏まえて深刻度を確定させる。

### 3. 観点ごとに並列で調べる

観点が 3 つ以上あるときは、観点ごとに **Agent ツールでサブエージェントを起動**して
並列に調べさせ、結果を集約する。

### 4. 報告

深刻度別に件数を出し、件数の内訳を述べる。

## トラブルシューティング

- **対象ファイルが見つからない**: リポジトリルートから実行しているか確認する
- **ルーティンから呼ばれない**: 呼び出し元の手順書に名前が載っているか確認する
