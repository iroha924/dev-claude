# エージェント監査ベースラインチェックリスト

`/agents-audit` が評価する項目の実体。SKILL.md は手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/sub-agents>、<https://code.claude.com/docs/en/claude-directory>

## Contents

- フロントマターの全フィールド（未活用の検出に使う）
- 必須フィールド
- description 品質
- ツール制限
- ツールが消える 3 経路
- モデル・権限・実行形態
- スコープと優先順位
- プラグイン由来の制約
- 反映タイミング
- セキュリティ
- 静的監査では測れないもの

## フロントマターの全フィールド（未活用の検出に使う）

公式が列挙する全フィールド。**使えるのに使っていないものは能動的に探さないと見つからない**ので、監査では「未活用フィールド」として列挙する。

| フィールド | 必須 | 監査での扱い |
|---|---|---|
| `name` | ○ | R1-R2 |
| `description` | ○ | R3、DQ1-DQ4 |
| `tools` | | T1-T7 |
| `disallowedTools` | | 継承・指定リストから除去する。`tools` と併用時の解決順を確認 |
| `model` | | MP1 |
| `effort` | | MP5 |
| `permissionMode` | | MP2-MP3 |
| `maxTurns` | | MP4 |
| `mcpServers` | | 指定した MCP サーバーだけを渡せる。**プラグイン由来では無視される** |
| `hooks` | | サブエージェント固有のフック。**プラグイン由来では無視される** |
| `skills` | | **Skill をプリロードする正しい手段。**`tools` に `Skill` を列挙するのとは別物 |
| `initialPrompt` | | 起動時に渡す最初のプロンプト |
| `memory` | | サブエージェント自身の auto memory を有効化。親の auto memory は継承されない |
| `background` | | `true` で常に背景実行。未設定なら Claude が選ぶ。**`false` の効果は公式に記述がない**。`CLAUDE_CODE_FORK_SUBAGENT=1` では無効化される |
| `isolation` | | `worktree` で独立した git worktree を与える |
| `color` | | 表示色 |
| `prompt` | | プログラマティック定義でのシステムプロンプト。ファイル定義では本文がこれに当たる |

**`skills` と `tools: Skill` の混同は頻出。** 公式は "To preload Skills into context, use the `skills` field rather than listing `Skill` here" と明記している。

## 必須フィールド（CRITICAL）

| # | チェック | ルール |
|---|---|---|
| R1 | `name` がある | 必須 |
| R2 | `name` が lowercase + hyphen | スペース・大文字・アンダースコア不可 |
| R2b | **`name` に `:` が入っていない** | プラグイン用の予約構文と衝突し、**ファイルがロードされずデバッグログにエラーが出るだけ**。v2.1.218 より前は受け入れられていた |
| R3 | `description` がある | Claude が委譲判断に使う |
| R4 | YAML フロントマターが有効 | `---` で開閉 |

**ファイル名と `name` は一致しなくてよい**（"The filename doesn't have to match"）。同一性は `name` だけで決まる。

`name` は hooks が `agent_type` として受け取る値でもある（`SubagentStart`）。

## description 品質（HIGH）

| # | チェック | ルール |
|---|---|---|
| DQ1 | いつ委譲するかが書かれている | 何をするかだけでは足りない |
| DQ2 | 委譲判断に足る具体性 | 公式が求めるのは "detailed descriptions"。どの状況で呼ぶかが読み取れるか。**特定の件数を要求しない** — 「3例以上」に一次ソースの裏付けはない |
| DQ3 | アクション指向 | 「〜の時に使用」であって「このエージェントは〜」ではない |
| DQ4 | 積極的な委譲が要るなら明示 | 公式は "use proactively" を入れると自発的な委譲が増えると述べている。逆に呼ばれすぎているなら、この語を持っていないか確認する |

## ツール制限（HIGH）

| # | チェック | ルール |
|---|---|---|
| T1 | `tools` を指定している | 省略 = サブエージェントが使える全ツールを継承（警告） |
| T2 | 最小権限 | 実際に必要なものだけ |
| T3 | MCP ツールはフルネーム | `mcp__server__tool` 形式 |
| T4 | `Agent(name)` 構文が正しい | サブエージェント制限の書式 |
| T5 | 背景実行で消えるツールに依存していない | 下記「ツールが消える3経路」 |
| T6 | 常に除去されるツールを列挙していない | 同上 |
| T7 | **空集合に解決されない** | 列挙したどれもツールに解決されないと**起動に失敗する**（"fails to launch with an error naming the entries"）。T5/T6 で削られた結果ゼロになる場合を含む |
| T8 | `Skill` を `tools` で渡していない | Skill のプリロードは `skills` フィールドの仕事 |

## ツールが消える 3 経路

**同じ定義が実行形態で違うツールに解決される。**書いたのに効かず、エラーも出ない。

### 経路1: 背景実行で削られる（T5）

サブエージェントは**既定で背景実行**される。背景で残る組み込みツールは次に限られる。

```
Read Grep Glob Bash PowerShell Edit Write NotebookEdit
WebFetch WebSearch TodoWrite Skill ToolSearch
EnterWorktree ExitWorktree Monitor TaskStop SendMessage Artifact
＋ MCP ツール
```

一覧に無いもの（`LSP`、`Task*` 系など）は `tools` に書いても取り上げられる。

`Agent` と `ExitPlanMode` は例外で経路2の条件に従う（**`Agent` は背景でも使える**）。

**会話をフォークするサブエージェントだけ**はこのフィルタを免除され、メイン会話と同じツールプールを受け取る。

### 経路2: 常に除去される（T6）

前景・背景を問わず、**どのサブエージェントからも**除去される。

```
AskUserQuestion  EndConversation  EnterPlanMode
ScheduleWakeup   TaskOutput       WaitForMcpServers  Workflow
```

`ExitPlanMode` は `permissionMode: plan` のときだけ残り、`Agent` は深さ上限に達したときだけ除去される。

**`tools` に書いても効かず、前景実行にしても戻らない。** 特に `AskUserQuestion` を使う手順はサブエージェントに置けない。

### 経路3: プラグイン由来で無視される

プラグインから読まれたサブエージェントは、セキュリティ上の理由で次のフィールドを**無視する**。

```
hooks  mcpServers  permissionMode
```

必要なら `.claude/agents/` か `~/.claude/agents/` へファイルをコピーする。

## モデル・権限・実行形態（HIGH）

| # | チェック | ルール |
|---|---|---|
| MP1 | `model` が有効値 | ティア別名（`sonnet` / `opus` / `haiku` / `fable`）、フルモデル ID、`inherit`。**既定は `inherit`** |
| MP2 | `bypassPermissions` は警告 | CRITICAL なセキュリティリスク |
| MP3 | `permissionMode` が文書化されている | 設定時は description か本文で理由を書く |
| MP4 | `maxTurns` が妥当 | 無限ループの防止 |
| MP5 | `effort` の指定意図が説明できる | 未指定ならセッション継承。**レビュー・検証系は継承させるとその日の設定で深さが変わる**。固定するなら理由を本文に書く |
| MP6 | `background` の指定が手順と噛み合う | 背景で消えるツールを手順が要求するなら**手順を変える**。公式が文書化しているのは `background: true` だけで、`false` を書いて前景に固定できるかは**確認できていない**（未設定なら Claude が選ぶ）。さらに `CLAUDE_CODE_FORK_SUBAGENT=1` のとき `background` は無効化される |
| MP7 | `isolation: worktree` の必要性 | 並列でファイルを書き換えるとき以外は不要（セットアップコストがかかる） |

**`effort` を測らずに固定しない。** 実測では medium と xhigh の差は3試行では判定できず、群内のばらつきに埋もれた（`~/.claude/knowledge/agent-design.md`）。

## スコープと優先順位

| 順 | スコープ | 場所 |
|---|---|---|
| 1 | Managed | managed settings ディレクトリ内の `.claude/agents/` |
| 2 | **`--agents` CLI flag** | 起動時に渡した定義。**Project より優先** |
| 3 | Project | `.claude/agents/` |
| 4 | User | `~/.claude/agents/` |
| 5 | Plugin | プラグイン由来。スコープ名付きで @-mention に出る |

ネストした `.claude/agents/` は **cwd に近い定義が勝つ**（v2.1.178 以降）。`--add-dir` 配下も走査対象。

同名の衝突があれば、どれが勝つかを監査で明示する。

## 反映タイミング

`~/.claude/agents/` と `.claude/agents/` は監視されており、**追加・編集は数秒で反映され再起動は不要**。

ただし2つの例外がある。

| 例外 | 対応 |
|---|---|
| watcher はセッション開始時に存在したディレクトリだけをカバー | **新しい `agents` ディレクトリに最初のファイルを作った後は再起動が要る** |
| `--disable-slash-commands` で起動したセッション | 監視しない |

「エージェントがロードされない」の切り分けで最初に見る。

## セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---|---|
| S1 | `bypassPermissions: true` がない | 明示的な正当化がない限り |
| S2 | 本文にシークレットがない | API キー、トークン |
| S3 | `hooks` の内容が安全 | サブエージェント固有のフックはシェルを実行する。プラグイン由来では無視されるが、ローカル定義では効く |

## 静的監査では測れないもの

フロントマターと構造の検査は、**エージェントが意図どおり委譲され、働くことを証明しない**。

| 測れない | 測るには |
|---|---|
| 委譲されるべき場面で委譲されるか | 該当する依頼を実際に投げて観察する |
| 委譲された後に手順どおり働くか | transcript を読む |
| `tools` が実行時に何に解決されるか | 実際に起動して使えたツールを見る（背景・前景で変わる） |

## 何が届き、何が届かないか

**フルの Claude Code システムプロンプトは届かない**が、**ルール類は届く**。ここを取り違えると、
正しく書かれた本文を欠陥として指摘する。

| 非 fork サブエージェントに | 内訳 |
|---|---|
| **届く** | 自分のシステムプロンプト（本文 / `prompt`）+ 環境情報、委譲メッセージ、**CLAUDE.md 階層全体**（`~/.claude/CLAUDE.md` / project rules / `CLAUDE.local.md` / managed policy）、git status のスナップショット、`skills` でプリロードしたスキルの全文、兄弟エージェントの名簿 |
| **届かない** | 会話履歴、**メイン会話が既に読んだファイル**、既に起動したスキル、output style、**親の auto memory**、フルの Claude Code システムプロンプト |

**組み込みの Explore と Plan だけ**が CLAUDE.md と git status をスキップする。
これを変えるフロントマターフィールドも設定も無い。

したがって:

- 「CLAUDE.md のルールに従え」「`.claude/rules/` の規約どおりに」は**成立する**。指摘しない
- 「さっき読んだファイル」「前のターンの結論」「先ほどの方針」は**成立しない**。指摘する
- 親の auto memory を当てにした手順も成立しない。持たせたいなら `memory` フィールド

fork（`context: fork`）は例外で、親の会話をそのまま引き継ぐ。
