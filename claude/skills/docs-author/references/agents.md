# agent の作り方

## Contents

- そもそも agent にすべきか
- 最初に確認: ツールが消える
- フロントマター
- description は委譲判断の唯一の材料
- 本文の書き方
- 作った後

**検査項目の網羅版は `/agents-audit` の `references/checklist.md` にある。**ここは作る側の判断だけを書く。

一次ソース: <https://code.claude.com/docs/en/sub-agents>、<https://code.claude.com/docs/en/claude-directory>

## そもそも agent にすべきか

**まず「エージェントにしない」を検討する。**

| 状況 | 使うもの |
|---|---|
| 副次的な調査でメイン会話がログや検索結果で埋まる | **agent**（自分のコンテキストで動き、結果だけ返す） |
| 同じ種類の作業を同じ指示で繰り返し起動している | **agent**（定義して再利用） |
| 独立した作業を並列に走らせたい | **agent** |
| 手順が決まっていて分岐が少ない | **skill**（起動コストが低く、経過が見える） |
| 結果をメイン会話に含める必要がある | **skill**（agent は結果だけ返すので経過が見えない） |
| 決定論的に毎回実行したい | **hook** |

**agent は結果だけを返す。**途中の判断や中間成果物をユーザーに見せたいなら skill のほうがよい。

## 最初に確認: ツールが消える

**agent 定義で最も多い失敗。**書いたのに効かず、エラーも出ない。作る前に確認する。

### 背景実行で削られる

サブエージェントは**既定で背景実行**される。背景で残る組み込みツールはこれだけ。

```
Read Grep Glob Bash PowerShell Edit Write NotebookEdit
WebFetch WebSearch TodoWrite Skill ToolSearch
EnterWorktree ExitWorktree Monitor TaskStop SendMessage Artifact
＋ MCP ツール
```

**`LSP` や `Task*` 系は一覧に無い。**`tools` に書いても取り上げられる。
シンボルの調査を agent に渡すと、その時点で grep へ落ちる。

### 前景にしても戻らない

前景・背景を問わず、**どの agent からも**除去される。

```
AskUserQuestion  EndConversation  EnterPlanMode
ScheduleWakeup   TaskOutput       WaitForMcpServers  Workflow
```

**`AskUserQuestion` を使う手順は agent に置けない。**ユーザーへの確認が要る作業は
メイン会話に残す。

### 削られた結果ゼロになると起動しない

列挙したどれもツールに解決されないと、**起動に失敗する**。上の2つで全部削られるケースがある。

```yaml
tools: LSP, TaskOutput    # 両方削られて空集合 → 起動失敗
```

### プラグイン由来では無視される

プラグインから読まれた agent は `hooks` `mcpServers` `permissionMode` を**無視する**。
必要なら `.claude/agents/` へコピーする。

## フロントマター

必須は2つ。

```yaml
---
name: kebab-case-name     # lowercase + ハイフン。: は使えない
description: いつ委譲するか
---
```

**`name` に `:` を入れるとロードされない。**プラグイン用の予約構文と衝突し、
デバッグログにエラーが出るだけで、agent は存在しないものとして扱われる。

ファイル名と `name` は一致しなくてよい。同一性は `name` だけで決まる。

任意フィールドは17個ある。よく使うものと、見落とされやすいもの。

| フィールド | いつ使うか |
|---|---|
| `tools` | **必ず指定する。**省略すると全継承 |
| `model` | `sonnet` / `opus` / `haiku` / `fable` / フルID / `inherit`。既定は `inherit` |
| `effort` | 固定したいとき。**測らずに固定しない** |
| `background` | 前景にしたいとき。ツールの解決結果が変わる |
| **`skills`** | **Skill をプリロードする正しい手段。**`tools: Skill` とは別物 |
| **`memory`** | agent 自身の auto memory。親のものは継承されない |
| **`disallowedTools`** | 継承リストから個別に除去 |
| **`isolation: worktree`** | 並列でファイルを書き換えるとき。それ以外は不要（コストがかかる） |
| `maxTurns` | 無限ループの防止 |
| `permissionMode` | **`bypassPermissions` は正当化が要る** |

太字は見落とされやすいもの。

## description は委譲判断の唯一の材料

**Claude はこれだけを見て委譲するか決める。**本文は委譲された後にしか読まれない。

| 要素 | 例 |
|---|---|
| **いつ委譲するか** | 「〜の時に使用」。「このエージェントは〜」ではない |
| **具体性** | どの状況で呼ぶかが読み取れるか。典型的な依頼のしかたを複数挙げる |
| **積極性** | 自発的に呼ばせたいなら "use proactively" を入れる（公式が明示している効果） |
| **境界** | 似た agent があるなら振り分けを書く |

**特定の件数を要求しない。**「3例以上」に一次ソースの裏付けはない。

## 本文の書き方

本文が agent のシステムプロンプトになる。

**agent はフルの Claude Code システムプロンプトを受け取らない。**本文と、作業ディレクトリなどの
基本的な環境情報だけ。

したがって:

- **メイン会話の CLAUDE.md / rules を前提にした指示を書かない。**届いていない
- **必要な規約は本文に書くか、参照させる**
- **auto memory も継承されない**（`memory` フィールドで agent 自身のものを持たせることはできる）

出力形式を決めておく。agent は結果だけを返すので、**返す形が曖昧だと使う側が困る**。

```markdown
## 返す形

| 項目 | 内容 |
|---|---|
| 結論 | 1行 |
| 根拠 | file:line |
| 未確認 | 確かめられなかったこと |
```

## 作った後

1. `/agents-audit <path>` を回す
2. **新しく `agents/` ディレクトリを作った場合は再起動が要る。**ディレクトリの監視は
   セッション開始時に存在したものだけをカバーする。既存ディレクトリへの追加なら数秒で反映される
3. 実際に委譲が起きるかを試す。description を直すのはここから
