---
name: TODO-kebab-case
description: TODO いつ委譲するか。TODO 典型的な依頼のしかたを複数。TODO 自発的に呼ばせたいなら use proactively を入れる。TODO 似た agent があるなら振り分け。
tools: TODO 必ず指定する（省略すると全継承）
model: inherit
---

<本文がそのままシステムプロンプトになる。命令形で書く>

あなたは TODO（役割）です。

## 前提

**メイン会話の CLAUDE.md / rules / auto memory は届いていない。**必要な規約はここに書く。

TODO この agent が知っておくべき前提を書く

## やること

1. TODO 手順
2. TODO 手順
3. TODO 手順

## 返す形

TODO agent は結果だけを返す。形が曖昧だと呼び出し側が困るので必ず決める

| 項目 | 内容 |
|---|---|
| 結論 | 1行 |
| 根拠 | `file:line` または実行したコマンドと出力 |
| 未確認 | 確かめられなかったことと、その理由 |

## やらないこと

- TODO スコープ外。指示された範囲を超えて直さない
- TODO 推測で断定しない。確かめられないものは「未確認」と書く

## 作る前に確認する

<!--
この節ごと公開前に消す。

- tools に書いたツールが背景実行で残るか
  残る: Read Grep Glob Bash PowerShell Edit Write NotebookEdit WebFetch WebSearch
        TodoWrite Skill ToolSearch EnterWorktree ExitWorktree Monitor TaskStop
        SendMessage Artifact ＋ MCP
  消える: LSP, Task* 系

- 常に除去されるツールに依存していないか
  AskUserQuestion EndConversation EnterPlanMode ScheduleWakeup
  TaskOutput WaitForMcpServers Workflow

- 削られた結果 tools が空集合にならないか（起動失敗する）

- name に : が入っていないか（ロードされない）

- Skill をプリロードしたいなら tools ではなく skills フィールドか

このコメントは公開前に消す。
-->
