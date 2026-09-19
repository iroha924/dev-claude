---
name: TODO-kebab-case
description: TODOいつ委譲するか。TODO典型的な依頼のしかたを複数。TODO自発的に呼ばせたいならuse proactivelyを入れる。TODO似たagentがあるなら振り分け。
tools: TODO必ず指定する（省略すると全継承）
model: inherit
---

<本文がそのままシステムプロンプトになる。命令形で書く>

あなたはTODO（役割）です。

## 前提

**メイン会話のauto memoryは届いていない。**CLAUDE.md階層と`rules/`は届くので、そこにある規約をここへ写さない（写すと版がずれる）。`omitClaudeMd: true`を付けるときだけ、必要な規約をここに書く。

TODOこのagentが知っておくべき前提を書く

## やること

1. TODO手順
2. TODO手順
3. TODO手順

## 返す形

TODO agentは結果だけを返す。形が曖昧だと呼び出し側が困るので必ず決める

| 項目 | 内容 |
|---|---|
| 結論 | 1行 |
| 根拠 | `file:line`または実行したコマンドと出力 |
| 未確認 | 確かめられなかったことと、その理由 |

## やらないこと

- TODOスコープ外。指示された範囲を超えて直さない
- TODO推測で断定しない。確かめられないものは「未確認」と書く

## 作る前に確認する

<!--
この節ごと公開前に消す。

- toolsに書いたツールが背景実行で残るか
  残る: Read Grep Glob Bash PowerShell Edit Write NotebookEdit WebFetch WebSearch
        TodoWrite Skill ToolSearch EnterWorktree ExitWorktree Monitor TaskStop
        SendMessage Artifact ＋ MCP
  消える: LSP, Task* 系

- 常に除去されるツールに依存していないか
  AskUserQuestion EndConversation EnterPlanMode ScheduleWakeup
  TaskOutput WaitForMcpServers Workflow

- 削られた結果toolsが空集合にならないか（起動失敗する）

- nameに : が入っていないか（ロードされない）

- Skillをプリロードしたいならtoolsではなくskillsフィールドか

このコメントは公開前に消す。
-->
