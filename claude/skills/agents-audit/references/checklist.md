# エージェント監査ベースラインチェックリスト

`/agents-audit`が評価する項目の実体。SKILL.mdは手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/sub-agents>、<https://code.claude.com/docs/en/claude-directory>

## Contents

- フロントマターの全フィールド（未活用の検出に使う）
- 必須フィールド
- description品質
- ツール制限
- ツールが消える3経路
- モデル・権限・実行形態
- スコープと優先順位
- ネスト深さと同時実行の上限
- 反映タイミング
- セキュリティ
- 静的監査では測れないもの
- 何が届き、何が届かないか

## フロントマターの全フィールド（未活用の検出に使う）

公式が列挙する全フィールド。**使えるのに使っていないものは能動的に探さないと見つからない**ので、監査では「未活用フィールド」として列挙する。

| フィールド | 必須 | 監査での扱い |
|---|---|---|
| `name` | ○ | R1-R2 |
| `description` | ○ | R3、DQ1-DQ4 |
| `tools` | | T1-T7 |
| `disallowedTools` | | 継承・指定リストから除去する。**`tools`より先に適用される**（T9） |
| `model` | | MP1。**フロントマターより強いものが2つある**: `CLAUDE_CODE_SUBAGENT_MODEL`と呼び出しごとの`model`パラメータ。「定義に書いたモデルで走る」と断定しない |
| `effort` | | MP5 |
| `permissionMode` | | MP2-MP3 |
| `maxTurns` | | MP4 |
| `mcpServers` | | 指定したMCPサーバーだけを渡せる。**プラグイン由来では無視される** |
| `hooks` | | サブエージェント固有のフック。**プラグイン由来では無視される** |
| `skills` | | **Skillをプリロードする正しい手段。**`tools`に`Skill`を列挙するのとは別物。**プリロードできるのはClaudeが呼べるスキルだけ**で、`disable-model-invocation: true`のスキル（同梱の`/verify` `/code-review`を含む）は指定しても載らない。存在しない・無効なスキルは黙ってスキップされdebug logに警告が出るだけ |
| `initialPrompt` | | **メインセッションエージェントとして走るときだけ有効**（`--agent`か`agent`設定）。Agentツールや @-mentionで**サブエージェントとして呼ばれたときは何も起きない**。コマンドとスキルは展開され、ユーザーのプロンプトの前に付く |
| `memory` | | 値は`user` / `project` / `local`。親のauto memoryは継承されない。**有効にするとRead / Write / Editが自動で有効化される**（"Read, Write, and Edit tools are automatically enabled so the subagent can manage its memory files"）。`autoMemoryEnabled`を切るか`CLAUDE_CODE_DISABLE_AUTO_MEMORY`を立てると**このフィールドごと無効**になり、メモリ指示もツール追加も起きない |
| `omitClaudeMd` | | `true`でuser / project / localのCLAUDE.md（**プロジェクト指示として読まれる`AGENTS.md`も含む**）を載せずに起動する。managed policyのCLAUDE.mdは残り、managed設定由来のagentではそれも載らない。**`--agent`か`agent`設定でメインセッションのagentとして走るときは無視される**（v2.1.271以降）。公式は「委譲プロンプトだけで必要なものが揃うagent」を用途に挙げている。**`Write` / `Edit` / `Bash`との同居それ自体は指摘しない** — 外すと、信頼できないリポジトリの`CLAUDE.md` / `AGENTS.md`が書き込み権限を持つagentへ載ることになる |
| `background` | | `true`で常に背景実行。未設定ならClaudeが選ぶ。**`false`の効果は公式に記述がない**。`CLAUDE_CODE_FORK_SUBAGENT=1`では無効化される |
| `isolation` | | `worktree`で独立したgit worktreeを与える |
| `color` | | 表示色。MP8 |
| `experimental` | | `cacheTtl`に`5m`か`1h`でプロンプトキャッシュの寿命を選ぶ。**サブエージェントのファイルからしか読まれず**、他のキーは無視される（v2.1.248以降） |
| `prompt` | | プログラマティック定義でのシステムプロンプト。ファイル定義では本文がこれに当たる |

**`memory`の自動有効化が`tools`の明示リストを上書きするかは公式に記述が無い（未検証）。**
`tools`からWrite / Editを外したエージェントに`memory`が付いているとき、
「書き込めない」とも「書き込める」とも断定しない。指摘するなら両方の可能性を書く。

**`skills`と`tools: Skill`の混同は頻出。** 公式は "To preload Skills into context, use the `skills` field rather than listing `Skill` here" と明記している。

## 必須フィールド（CRITICAL）

| # | チェック | ルール |
|---|---|---|
| R1 | `name`がある | 必須 |
| R2 | `name`がlowercase + hyphen | スペース・大文字・アンダースコア不可 |
| R2b | **`name`に`:`が入っていない** | プラグイン用の予約構文と衝突し、**ファイルがロードされずデバッグログにエラーが出るだけ**。v2.1.218より前は受け入れられていた |
| R3 | `description`がある | Claudeが委譲判断に使う |
| R4 | YAMLフロントマターが有効 | `---`で開閉 |

**ファイル名と`name`は一致しなくてよい**（"The filename doesn't have to match"）。同一性は`name`だけで決まる。

`name`はhooksが`agent_type`として受け取る値でもある（`SubagentStart`）。

## description品質（HIGH）

| # | チェック | ルール |
|---|---|---|
| DQ1 | いつ委譲するかが書かれている | 何をするかだけでは足りない |
| DQ2 | 委譲判断に足る具体性 | 公式が求めるのは "detailed descriptions"。どの状況で呼ぶかが読み取れるか。**特定の件数を要求しない** — 「3例以上」に一次ソースの裏付けはない |
| DQ3 | アクション指向 | 「〜の時に使用」であって「このエージェントは〜」ではない |
| DQ4 | 積極的な委譲が要るなら明示 | 公式は "use proactively" を入れると自発的な委譲が増えると述べている。逆に呼ばれすぎているなら、この語を持っていないか確認する |

## ツール制限（HIGH）

| # | チェック | ルール |
|---|---|---|
| T1 | `tools`を指定している | 省略 = サブエージェントが使える全ツールを継承（警告） |
| T2 | 最小権限 | 実際に必要なものだけ |
| T3 | MCPツールはフルネーム | `mcp__server__tool`形式 |
| T4 | **`Agent(型リスト)`をサブエージェント定義に書いていない** | `tools: Agent(worker, researcher)`のallowlist構文が効くのは**`claude --agent`でメインスレッドとして走るエージェントだけ**。サブエージェント定義では`Agent`自体は効くが**括弧の中の型リストは無視される**。特定のエージェントを封じるなら`permissions.deny`の`Agent(名前)`を使う |
| T5 | 背景実行で消えるツールに依存していない | 下記「ツールが消える3経路」 |
| T6 | 常に除去されるツールを列挙していない | 同上 |
| T7 | **空集合に解決されない** | 列挙したどれもツールに解決されないと**起動に失敗する**（"fails to launch with an error naming the entries"）。T5/T6で削られた結果ゼロになる場合を含む。v2.1.208より前は無ツールで起動して空の結果を返していた |
| T8 | `Skill`を`tools`で渡していない | Skillのプリロードは`skills`フィールドの仕事 |
| T9 | `tools`と`disallowedTools`の**適用順**を織り込んでいる | **`disallowedTools`が先に適用され、残ったプールに対して`tools`が解決される**。両方に書かれたツールは除去される。「`tools`に書いたから残る」と読むと誤り |
| T10 | MCPのサーバー単位パターンを使えることを見落としていない | どちらのフィールドも`mcp__<server>` / `mcp__<server>__*`を受け付ける。`disallowedTools`でだけ`mcp__*`が**全サーバーの全MCPツール**を除去する |

## ツールが消える3経路

**同じ定義が実行形態で違うツールに解決される。**書いたのに効かず、エラーも出ない。

### 経路1: 背景実行で削られる（T5）

サブエージェントは**既定で背景実行**される。背景で残る組み込みツールは次に限られる。

```
Read Grep Glob Bash PowerShell Edit Write NotebookEdit
WebFetch WebSearch TodoWrite Skill ToolSearch
EnterWorktree ExitWorktree Monitor TaskStop SendMessage Artifact
＋ MCP ツール
```

一覧に無いもの（`LSP`、`Task*`系など）は`tools`に書いても取り上げられる。

`Agent`と`ExitPlanMode`は例外で経路2の条件に従う（**`Agent`は背景でも使える**）。

**会話をフォークするサブエージェントだけ**はこのフィルタを免除され、メイン会話と同じツールプールを受け取る。

### 経路2: 常に除去される（T6）

前景・背景を問わず、**どのサブエージェントからも**除去される。

```
AskUserQuestion  EndConversation  EnterPlanMode
ScheduleWakeup   TaskOutput       WaitForMcpServers  Workflow
```

`ExitPlanMode`は`permissionMode: plan`のときだけ残り、`Agent`は深さ上限に達したときだけ除去される。

**`tools`に書いても効かず、前景実行にしても戻らない。** 特に`AskUserQuestion`を使う手順はサブエージェントに置けない。

### 経路3: プラグイン由来で無視される

プラグインから読まれたサブエージェントは、セキュリティ上の理由で次のフィールドを**無視する**。

```
hooks  mcpServers  permissionMode
```

必要なら`.claude/agents/`か`~/.claude/agents/`へファイルをコピーする。

## モデル・権限・実行形態（HIGH）

| # | チェック | ルール |
|---|---|---|
| MP1 | `model`が有効値 | ティア別名（`sonnet` / `opus` / `haiku` / `fable`）、フルモデルID、`inherit`。**既定は`inherit`** |
| MP2 | `bypassPermissions`は警告 | CRITICALなセキュリティリスク |
| MP3 | `permissionMode`が文書化されている | 設定時はdescriptionか本文で理由を書く |
| MP4 | `maxTurns`が妥当 | 無限ループの防止 |
| MP5 | `effort`が有効値で、指定意図が説明できる | 有効値は`low` / `medium` / `high` / `xhigh` / `max`（使える段はモデル依存）。未指定ならセッション継承。**レビュー・検証系は継承させるとその日の設定で深さが変わる**。固定するなら理由を本文に書く |
| MP8 | `color`が有効値 | `red` / `blue` / `green` / `yellow` / `purple` / `orange` / `pink` / `cyan`のいずれか |
| MP6 | `background`の指定が手順と噛み合う | 背景で消えるツールを手順が要求するなら**手順を変える**。公式が文書化しているのは`background: true`だけで、`false`を書いて前景に固定できるかは**確認できていない**（未設定ならClaudeが選ぶ）。さらに`CLAUDE_CODE_FORK_SUBAGENT=1`のとき`background`は無効化される |
| MP7 | `isolation: worktree`の必要性 | 並列でファイルを書き換えるとき以外は不要（セットアップコストがかかる） |

**`effort`を測らずに固定しない。** 実測ではmediumとxhighの差は3試行では判定できず、群内のばらつきに埋もれた（自リポジトリでの実測）。

### `permissionMode`は親が勝つことがある

有効値は`default` / `acceptEdits` / `auto` / `dontAsk` / `bypassPermissions` / `plan`、
および`default`の別名`manual`（v2.1.200+）。サブエージェントは親の権限コンテキストを継承し、
モードを上書きできる — **ただし親のモード次第で上書きが通らない**。

| 親のモード | 子の`permissionMode` |
|---|---|
| `bypassPermissions` / `acceptEdits` | **親が優先し、上書きできない** |
| `auto` | **子の指定は完全に無視される。**子はautoを継承し、分類器が親と同じblock / allowルールで子のツール呼び出しを審査する |
| それ以外 | 子の指定が効く |

**したがって「子に`permissionMode: default`を書いたから安全」は成立しない。**
指摘するときは、それが親のモードに依存する条件付きの効果であることまで書く。

## スコープと優先順位

| 順 | スコープ | 場所 |
|---|---|---|
| 1 | Managed | managed settingsディレクトリ内の`.claude/agents/` |
| 2 | **`--agents` CLI flag** | 起動時に渡した定義。**Projectより優先** |
| 3 | Project | `.claude/agents/` |
| 4 | User | `~/.claude/agents/` |
| 5 | Plugin | プラグイン由来。スコープ名付きで @-mentionに出る |

ネストした`.claude/agents/`は **cwdに近い定義が勝つ**（v2.1.178以降）。`--add-dir`配下も走査対象。

`.claude/agents/`と`~/.claude/agents/`は**再帰的に走査される**。サブフォルダに置いても
識別子は変わらない — 同一性は`name`だけで決まる。プラグインだけは例外で、
`agents/review/security.md`はサブフォルダ名込みの`my-plugin:review:security`になる。

### 同名衝突は2種類あり、片方は勝者が決まらない

| 衝突の型 | 勝者 |
|---|---|
| **スコープをまたぐ**（projectとuser、managedとproject等） | 上の優先順位表のとおり決まる |
| ネストしたプロジェクトディレクトリ間 | 作業ディレクトリに近い方 |
| **同一の`.claude/agents/`ツリー内**（サブフォルダ含む） | **決まらない。**公式は "chosen by filesystem read order rather than a documented precedence" と書いており、**片方しかロードされない** |

3つ目を「優先順位で解決される」と説明したら誤り。**どちらが有効かは実行してみないと分からない**ので、
監査では「どちらが勝つか」ではなく**「衝突自体が欠陥である」**と報告し、リネームか削除を促す。
`/doctor`が同一ディレクトリ内の重複を検出して、1つを残す提案を出す。

## ネスト深さと同時実行の上限

**2つの独立した上限があり、変数も別**。セッション全体で起動できる総数に上限は無い。

| 上限 | 既定 | 変える手段 |
|---|---|---|
| ネスト深さ | **メイン会話の3層下まで** | `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`（`settings.json`の`env`に置ける）。**`1`で入れ子を無効化** |
| 同時実行数 | **20**。超えるとAgentツールが`Concurrent subagent limit reached`で失敗し、リトライしないよう指示される（v2.1.217+） | `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` |

**どちらも「変えられない上限」ではない。**「3層で頭打ちだから設計を変えろ」と指摘する前に、
`env`で引き上げる選択肢を併記する。個別のエージェントだけ入れ子を止めたいなら、
上限をいじらず`tools`から`Agent`を外すか`disallowedTools`に入れる。

深さ上限に達すると`Agent`ツールが取り上げられる（forkだけは一覧に残るがエラーを返す）。
**手順が「サブエージェントを起動して」と書いているなら、そのエージェントが何層目に置かれるかで成立しなくなる。**

同時実行の枠はAgentツール以外も消費する: `/subtask`のin-session forkは枠を取るが**上限で止まらない**、
再開したサブエージェントは**上限を確認せずに新しい枠を取る**ので、実行数が上限を超えうる。
ultracodeが有効なセッションは上限を適用しない。workflowエージェントとagent teamのチームメイトは別の上限に従う。

## 反映タイミング

`~/.claude/agents/`と`.claude/agents/`は監視されており、**追加・編集は数秒で反映され再起動は不要**。

ただし2つの例外がある。

| 例外 | 対応 |
|---|---|
| watcherはセッション開始時に存在したディレクトリだけをカバー | **新しい`agents`ディレクトリに最初のファイルを作った後は再起動が要る** |
| `--disable-slash-commands`で起動したセッション | 監視しない |

「エージェントがロードされない」の切り分けで最初に見る。

## セキュリティ（CRITICAL）

| # | チェック | ルール |
|---|---|---|
| S1 | `bypassPermissions: true`がない | 明示的な正当化がない限り |
| S2 | 本文にシークレットがない | APIキー、トークン |
| S3 | `hooks`の内容が安全 | サブエージェント固有のフックはシェルを実行する。プラグイン由来では無視されるが、ローカル定義では効く |
| S4 | **projectスコープの`hooks`を「効いている」と断定していない** | `.claude/agents/`のフロントマターhooksは、そのフォルダの **workspace trustダイアログを受け入れるまで走らない**（v2.1.218+）。エージェント自体は動くのでフックだけが黙って落ち、debug logにエラーが出る。`~/.claude/agents/`と`--agents`由来は不要 |

`--add-dir`で信頼済みワークスペースのリポジトリ外からフォルダを足した場合、**そのフォルダを別途信頼する**必要がある。ワークスペースの承認は継承されない。

## 静的監査では測れないもの

フロントマターと構造の検査は、**エージェントが意図どおり委譲され、働くことを証明しない**。

| 測れない | 測るには |
|---|---|
| 委譲されるべき場面で委譲されるか | 該当する依頼を実際に投げて観察する |
| 委譲された後に手順どおり働くか | transcriptを読む |
| `tools`が実行時に何に解決されるか | 実際に起動して使えたツールを見る（背景・前景で変わる） |

## 何が届き、何が届かないか

**フルのClaude Codeシステムプロンプトは届かない**が、**ルール類は届く**。ここを取り違えると、
正しく書かれた本文を欠陥として指摘する。

| 非forkサブエージェントに | 内訳 |
|---|---|
| **届く** | 自分のシステムプロンプト（本文 / `prompt`）+ 環境情報、委譲メッセージ、**CLAUDE.md階層全体**（`~/.claude/CLAUDE.md` / project rules / `CLAUDE.local.md` / managed policy / **プロジェクト指示として読まれた`AGENTS.md`**）、git statusのスナップショット、`skills`でプリロードしたスキルの全文、兄弟エージェントの名簿 |
| **届かない** | 会話履歴、**メイン会話が既に読んだファイル**、既に起動したスキル、output style、**親のauto memory**、フルのClaude Codeシステムプロンプト |

**「届く」のうち3つは条件付きなので、無条件に当てにする本文は指摘する。**

| 条件付きのもの | 出ない条件 |
|---|---|
| **CLAUDE.md階層**（`AGENTS.md`を含む） | **`omitClaudeMd: true`のとき**（v2.1.271以降）。managed policyだけが残る |
| git statusのスナップショット | 作業ディレクトリがgitリポジトリでないとき、`includeGitInstructions: false`のとき。組み込みのExplore / Planは常に省く |
| **兄弟エージェントの名簿** | **`tools`に`SendMessage`が無いとき、または他に名前付きエージェントが1体も無いとき**（v2.1.206+）。**起動時のスナップショット**なので、後から名前が付いたエージェントは載らない |

extended thinkingはメイン会話の設定を**継承する**（v2.1.198+）。セッションでonなら子もon、offならoffで、
**per-subagentの設定項目は存在しない**。「このエージェントだけthinkingを固定したい」は実現できないので、
そう書かれた本文は指摘する。

**組み込みのExploreとPlanだけ**がCLAUDE.mdとgit statusを常にスキップする。
サブエージェントごとにこれを変える手段は無いが、CLAUDE.md階層は`omitClaudeMd: true`で外せる（上の表）。
git statusはセッション全体の`includeGitInstructions: false`で消える。

したがって:

- 「CLAUDE.mdのルールに従え」「`.claude/rules/`の規約どおりに」は、`omitClaudeMd`が無ければ**成立する**。指摘しない
- **`omitClaudeMd: true`を持つ定義が、起動時に載る前提でCLAUDE.mdや`rules/`の規約を参照していたら指摘する。**届かない。`Read`で開き直す手順があるなら成立するので指摘しない
- 「さっき読んだファイル」「前のターンの結論」「先ほどの方針」は**成立しない**。指摘する
- 親のauto memoryを当てにした手順も成立しない。持たせたいなら`memory`フィールド

fork（`context: fork`）は例外で、親の会話をそのまま引き継ぐ。
