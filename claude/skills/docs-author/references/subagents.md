# agentの作り方

## Contents

- そもそもagentにすべきか
- 最初に確認: ツールが消える
- フロントマター
- descriptionは委譲判断の唯一の材料
- 本文の書き方
- 作った後

**監査で見る項目は`/docs-audit`の`references/subagents.md`にある。**ここは作る側の判断だけを書く。

一次ソース: <https://code.claude.com/docs/en/sub-agents>、<https://code.claude.com/docs/en/claude-directory>

## そもそもagentにすべきか

**まず「エージェントにしない」を検討する。**

| 状況 | 使うもの |
|---|---|
| 副次的な調査でメイン会話がログや検索結果で埋まる | **agent**（自分のコンテキストで動き、結果だけ返す） |
| 同じ種類の作業を同じ指示で繰り返し起動している | **agent**（定義して再利用） |
| 独立した作業を並列に走らせたい | **agent** |
| 手順が決まっていて分岐が少ない | **skill**（起動コストが低く、経過が見える） |
| 結果をメイン会話に含める必要がある | **skill**（agentは結果だけ返すので経過が見えない） |
| 決定論的に毎回実行したい | **hook** |

**agentは結果だけを返す。**途中の判断や中間成果物をユーザーに見せたいならskillのほうがよい。

## 最初に確認: ツールが消える

**agent定義で最も多い失敗。**書いたのに効かず、エラーも出ない。作る前に確認する。

### 背景実行で削られる

サブエージェントは**既定で背景実行**される。背景で残る組み込みツールは限られていて、
**一覧はバージョンで変わる**（以前は無かった `LSP` が加わっているのを 2026-09-23 に確かめた）。写さずに、作るたびに公式の
[sub-agents](https://code.claude.com/docs/en/sub-agents) で確かめる。
一覧に無いツールは、`tools`に書いても黙って取り上げられる。

### 前景にしても戻らない

前景・背景を問わず、**どのagentからも**除去されるツールがある（`AskUserQuestion`、`Workflow` など。
一覧は同じく公式で確かめる）。

**`AskUserQuestion`を使う手順はagentに置けない。**ユーザーへの確認が要る作業は
メイン会話に残す。

### 削られた結果ゼロになると起動しない

列挙したどれもツールに解決されないと、**起動に失敗する**。上の2つで全部削られるケースがある。

```yaml
tools: CronCreate, Workflow    # 背景で前者が、常に後者が削られて空集合 → 起動失敗
```

### プラグイン由来では無視される

プラグインから読まれたagentは`hooks` `mcpServers` `permissionMode`を**無視する**。
必要なら`.claude/agents/`へコピーする。

## フロントマター

必須は2つ。

```yaml
---
name: kebab-case-name     # lowercase + ハイフン。: は使えない
description: いつ委譲するか
---
```

**`name`に`:`を入れるとロードされない。**プラグイン用の予約構文と衝突し、
デバッグログにエラーが出るだけで、agentは存在しないものとして扱われる。

ファイル名と`name`は一致しなくてよい。同一性は`name`だけで決まる。

ほかは任意で、全部の一覧は公式の[sub-agents](https://code.claude.com/docs/en/sub-agents)にある。よく使うものと、見落とされやすいもの。

| フィールド | いつ使うか |
|---|---|
| `tools` | **必ず指定する。**省略すると全継承 |
| `model` | `sonnet` / `opus` / `haiku` / `fable` / フルID / `inherit`。既定は`inherit` |
| `effort` | 固定したいとき。**測らずに固定しない** |
| `background` | `true` で、Claude が前景で走らせたいときも背景に固定する。背景では残るツールが減る |
| **`skills`** | **Skillをプリロードする正しい手段。**`tools: Skill`とは別物 |
| **`memory`** | agent自身のauto memory。親のものは継承されない。**付けると`tools`に無くても`Read` / `Write` / `Edit`が足され、memoryの外のファイルにも書ける。**読むだけのagentなら`memory`を付けないか、`disallowedTools`に`Write, Edit`を書く（memoryの更新もできなくなる） |
| **`disallowedTools`** | 継承リストから個別に除去 |
| **`isolation: worktree`** | 並列でファイルを書き換えるとき。それ以外は不要（コストがかかる） |
| `maxTurns` | 無限ループの防止 |
| `permissionMode` | **`bypassPermissions`は正当化が要る** |

太字は見落とされやすいもの。

## descriptionは委譲判断の唯一の材料

**Claudeはこれだけを見て委譲するか決める。**本文は委譲された後にしか読まれない。

| 要素 | 例 |
|---|---|
| **いつ委譲するか** | 「〜の時に使用」。「このエージェントは〜」ではない |
| **具体性** | どの状況で呼ぶかが読み取れるか。典型的な依頼のしかたを複数挙げる |
| **積極性** | 自発的に呼ばせたいなら "use proactively" を入れる（公式が明示している効果） |
| **境界** | 似たagentがあるなら振り分けを書く |

**特定の件数を要求しない。**「3例以上」に一次ソースの裏付けはない。

## 本文の書き方

本文がagentのシステムプロンプトになる。

**agentはClaude Codeのシステムプロンプトを受け取らない。**受け取るのは本文と、
Claude Codeが付け足す環境情報だけである。

**CLAUDE.mdは別で、これは届く。**公式ドキュメント（<https://code.claude.com/docs/en/sub-agents>）の
逐語:

> A non-fork subagent's initial context contains: ... **CLAUDE.md files**: every level of the
> CLAUDE.md hierarchy the main conversation loads, including `~/.claude/CLAUDE.md`, **project
> rules**, `CLAUDE.local.md`, managed policy files, and **any `AGENTS.md` files loaded as project
> instructions**. The built-in Explore and Plan agents skip this. A subagent whose definition sets
> `omitClaudeMd` loads only the managed policy files, or none at all when the definition comes from
> managed settings.

`@path`の取り込みも展開済みで入る（<https://code.claude.com/docs/en/memory>「Imported files are
expanded and loaded into context at launch」）。**`CLAUDE.md`が`@AGENTS.md`の1行だけでも、
`AGENTS.md`の本文がagentのコンテキストに入る**（実測: 非forkのsubagentが自分のコンテキストを
数え上げて確認。加えて、公式`/code-review`のConventions角度が`AGENTS.md`を名指しして規約を
逐語引用する対照実験でも確認）。

| 届く | 届かない |
|---|---|
| `~/.claude/CLAUDE.md`とその`@`取り込み | 親の会話履歴・親が読んだファイル |
| プロジェクトのCLAUDE.md階層とrules | **auto memory**（`memory`フィールドで自前のものは持てる） |
| `CLAUDE.local.md`、managed policy | output style |
| プロジェクト指示として読まれた`AGENTS.md` | |
| git status のスナップショット | 親のcontext window sizeの前提 |
| `skills`フィールドでプリロードしたskillの全文 | |

**ExploreとPlanは、CLAUDE.mdもgit statusも読まない。**組み込みの`web-fetch`もCLAUDE.mdを読まない。
サブエージェントごとにこれを変える手段は無いが、CLAUDE.md階層は`omitClaudeMd: true`（2026-09-19 に確認）で外せる。
外しても、作業中に触ったサブディレクトリの`CLAUDE.md`と、一致した`paths`付きのruleは載る。
git statusはセッション全体の`includeGitInstructions: false`で消える。

したがって:

- **CLAUDE.mdに書いた規約は前提にしてよい。**同じ内容をagent本文へ写さない — 写すと内容がずれる
- **`paths:`付きのrulesは、agent自身が該当ファイルをReadした時点でそのagentに載る。**
  起動時には載っていないので、最初の一手からそこに依存する判断をさせるなら、対象ファイルのパスを
  渡して先に読ませるか本文に書く（実測: 2026-09-14。Read以外の触れ方は未検証）
- **プラグインとして配るagentは自己完結にする。**プラグインのキャッシュには
  リポジトリ直下の`CLAUDE.md` / `AGENTS.md`が入らないので、**配布先の**規約は届くが、
  **作者側の**規約は届かない

出力形式を決めておく。agentは結果だけを返すので、**返す形が曖昧だと使う側が困る**。

```markdown
## 返す形

| 項目 | 内容 |
|---|---|
| 結論 | 1行 |
| 根拠 | file:line |
| 未確認 | 確かめられなかったこと |
```

## 作った後

1. `/docs-audit agents <path>`を回す
2. 足した・直した定義は、再起動しなくても数秒で反映される。`--add-dir`で足したディレクトリの中と、
   `--disable-slash-commands`で始めたセッションは監視されないので、再起動が要る
3. 実際に委譲が起きるかを試す。descriptionを直すのはここから
