# claude-code-features — Claude Code の機能

## plan mode は独自の Plan Workflow とターン終端規則を持ち、plan file はリポジトリ外にある(2026-08-20)

```yaml
added_on: 2026-08-20
status: 反映済み
status_detail: |-
  `claude/skills/blueprint/` の設計に反映した。段名を Phase から Step へ改名(組み込みの Phase 1/2 との語の衝突回避)、
  多案生成を組み込みの Phase 2: Design に乗せる形へ書き換え(自前の並列起動を撤去)、質問ラウンドを
  `AskUserQuestion` で閉じる規則を明記、plan file が git 管理外である前提で永続化手順を Step 6 に置いた
applied_to:
  - claude/skills/blueprint/SKILL.md
  - claude/skills/blueprint/references/questioning.md
source: |-
  インストール済み Claude Code 2.1.237 のバイナリ内システムプロンプト文字列。**公式ドキュメントには載っていない**
  (`permission-modes` は plan mode の外形しか書かない)。版が上がれば変わりうるので、plan mode を前提にする
  skill を触るときは取り直す。取り方は `perl -0777 -ne 's/\x00//g; print $1 if /(Plan File Info.{0,2000})/s'`
  を Claude Code のバイナリへ当てる
```

- **ターン終端規則**: `your turn should only end with either using the AskUserQuestion tool OR calling ExitPlanMode. Do not stop unless it's for these 2 reasons`。**テキストで質問を並べて止まる経路が無い。**番号付きの質問リストを出す手順は、同じターンを `AskUserQuestion` で閉じないと黙って空振りする
- `Never ask about plan approval via text or AskUserQuestion` — プラン承認そのものを聞くのは `ExitPlanMode` だけの役割
- **plan file**: `You should build your plan incrementally by writing to or editing this file. NOTE that this is the only file you are allowed to edit - other than this you are only allowed to take READ-ONLY actions`。既定の置き場所は `~/.claude/plans/` で **git 管理外**。設計書をリポジトリに残すには、承認後に別途書き出す手順が要る
- **組み込みの Plan Workflow は 2 段**: `Phase 1: Initial Understanding`(Explore サブエージェントのみを並列起動。上限は補間値で、プロンプトは「通常 1 体」を推奨) → `Phase 2: Design`(Plan エージェントを観点別に並列。例示は新機能なら simplicity vs performance vs maintainability、バグ修正なら root cause vs workaround vs prevention、リファクタなら minimal change vs clean architecture)。**skill 側が同じ並列起動を自前で書くと二重になる**うえ、`Phase N` という語がどちらを指すか曖昧になる
- **Interactive Workshop Option**: `workshop` skill が使えるセッションでは、実質的な決定点があるとき 1 回だけ提案するよう指示されている(無ければ言及もしない)。受け入れると workshop ドキュメントは plan file の隣に置かれ(skill 既定の scratchpad ではない)、plan file が正典のまま各決定を折り返す。**このドキュメントが存在するときだけターン終端の選択肢が 3 つになる**(publish が加わる)
- **Prototype Artifact Option**: `prototype` skill が使えるセッションでは、リポジトリに変更対象が無い新規プロダクト / UI のときだけ 1 回提案する

## v2.1.227〜233: SendMessage によるクロスセッションメッセージング、GitLab 統合、subagent fork 既定化、Todo/Task 系ツールの既定無効化(2026-08-16)

```yaml
added_on: 2026-08-16
status: 見送り
status_detail: |-
  Todo/Task 系ツールの既定無効化(v2.1.233)について、`claude/skills/agents-audit/references/checklist.md`・`claude/skills/docs-author/references/agents.md`・`claude/skills/docs-author/assets/agent-skeleton.md` の「背景実行で残るツール一覧」への注記追加を検討し、敵対的セルフレビューにかけたが棄却した(詳細は history.json の 2026-08-16 付 proposals を参照)。理由は主に、CHANGELOG 原文がモデル群(Opus 4.8 / Sonnet 5 / Fable 5 / Mythos 5 等)に紐づく条件付き挙動そのものであり、モデル名を避けてバージョン番号と環境変数名だけで書き換える案は `claude-docs-watch/SKILL.md` 手順6ゲート2「モデル非依存の維持」が禁じる実体を字面だけ回避する迂回になっていたこと。他の変更(`SendMessage` クロスセッションメッセージング・GitLab 統合・subagent fork 既定化・各種 sandbox/permission バグ修正)はいずれも本リポジトリの rules/skills/agents が参照・依存していない機能で反映先がない
source: |-
  [claude-code CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)(取得日 2026-08-16、v2.1.227〜v2.1.233。WebFetch の要約に不審な具体性があったため raw テキストを curl で直接確認した)
```

- v2.1.227: feature flag 評価のバグ修正、MCP OAuth 改善、sandbox の deny が作業ディレクトリを覆うとき Linux で起動失敗するバグを修正
- v2.1.228: クロスセッションメッセージング(`SendMessage`)を追加。`@` でプロンプト内から他セッションを名指しできる。workspace trust プロンプトを追加。claude.ai 同期スキルがローカルコマンド/MCP プロンプトを覆い隠さないよう強化。`Agent` ツールを subagent が読んだ内容経由の間接 prompt injection に対して強化
- v2.1.229: プラグインマーケットプレイスの `command` ソース対応、sandbox の IPv6 リテラルをブラケット化
- v2.1.231: MCP OAuth 認証のリダイレクト URI 不一致を修正
- v2.1.232: `subagent_type: "fork"` の subagent forking が既定で有効化(会話と prompt cache を継承)。GitLab トークン系のシークレット redaction と GitLab プラグインマーケットプレイス対応。PowerShell の `$PSDefaultParameterValues` 上書きバグ、Windows Git Bash の Cygwin シンボリックリンク経由の権限バイパス、ネストした git リポジトリが親から信頼を継承するバグ、Linux ファイルシステム sandbox の protected-path バイパスを修正
- v2.1.233: GitLab MR URL 対応、Windows の NT パスプレフィックス(`\??\`)による UNC パス検証迂回(NTLM 資格情報漏洩ベクタ)を修正。**Todo/task-tracking 系ツール(`TaskCreate`/`Get`/`Update`/`List`、`TodoWrite`)が特定モデル群で既定でツールプールから消え、`CLAUDE_CODE_ENABLE_TODO_TOOLS=1` でオプトインする仕様に変更**

## auto mode が Pro/Max/Team の既定に(2026-08-14〜)。分類器は git status・prompt injection・データ機微度で判断する(2026-08-09)

```yaml
added_on: 2026-08-09
status: 見送り
status_detail: |-
  `claude/settings.json` は既に `permissions.defaultMode: "auto"` を設定済みで、今回の既定化はこの選択を後追いするだけであり変更不要。`claude/rules/ai-agent-security.md`「2. エージェント実行CIにwrite資格情報を持たせない」の「`bypassPermissions` / auto承認モード」への言及は GitHub Actions 上の untrusted 入力を処理するエージェント実行に関する記述で、ローカルのインタラクティブセッションにおける auto mode 既定化とはスコープが異なり矛盾しない
source: |-
  [Auto mode is now the default in Claude Code for Pro, Max, and Team plans](https://claude.com/blog/auto-mode-default-in-claude-code)(2026-08-07)
unverified_note: |-
  claude.com 本文はプロキシ 403 のため未取得。以下は WebSearch のスニペット経由の情報で、一次ソースへの直接アクセスでは確認していない
```

- 2026-08-14 から Pro/Max/Team プランの新規セッションで auto mode が既定になる。Enterprise/API/Bedrock/Google Cloud/Microsoft Foundry は当面 opt-in のまま
- 分類器はツール呼び出しごとに動作し、破壊的行為の可能性・リスクの高い操作前の git status 確認・prompt injection の兆候・データ機微度のルールを検査する。データ持ち出しなどは「分類器が原則承認しない」カテゴリとされる
- 分類器がブロックした場合、Claude は安全な代替手段を探すか、ユーザーに直接許可を求める
- 既定を自分で設定済み(pin 済み)のユーザーは変更されない。未設定のユーザーは一度だけ切り替えの確認を求められることがある
- CLI では Shift+Tab、デスクトップではドロップダウンでモードを切り替えられる。管理者は managed settings で無効化や既定の固定ができる

## v2.1.224〜226: サンドボックス deny の末尾スラッシュ抜け穴を修正、subagent 200 体上限を撤廃(2026-08-09)

```yaml
added_on: 2026-08-09
status: 見送り
status_detail: |-
  sandbox filesystem deny の末尾スラッシュ抜け穴は既に修正済みの製品側バグで、`claude/rules/ai-agent-security.md`「5. 権限設定の限界を理解する」は末尾スラッシュの迂回手口を前提にした記述を持たない(アンカーを filesystem root にする話のみ)ため訂正不要。200-subagent 上限の撤廃・`self-hosted-runner` はいずれも本リポジトリの rules/skills/agents が参照・依存していない機能で反映先がない
source: |-
  [claude-code CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)(取得日 2026-08-09、v2.1.224〜v2.1.226)
```

- v2.1.224: sandbox filesystem deny のエントリが末尾スラッシュ付きだと迂回できてしまうバグを修正
- v2.1.224: 1 セッションあたりの subagent 起動上限 200 体を撤廃
- v2.1.224: `claude self-hosted-runner` で Team/Enterprise 向けの self-hosted 環境を追加(claude.com/blog/run-claude-code-sessions-on-your-own-compute で告知)
- v2.1.224: MCP tool がターン途中で接続したとき、通知なしに繰延されていたバグを修正
- v2.1.225: gateway の spend-limit を usage warning に反映、`claude agents` に workspace trust プロンプトを追加
- v2.1.226: バグ修正と信頼性改善(個別の変更点の記載なし)

## v2.1.221〜223: worktree 隔離の穴と背景タスクの hook バイパスを修正(2026-08-06)

```yaml
added_on: 2026-08-06
status: 見送り
status_detail: |-
  worktree 分離とバックグラウンドタスクの PreToolUse hook バイパスはいずれも Claude Code 製品側のバグ修正で、本リポジトリは PreToolUse フックを持たず(README「フックを置かない方針」)、`Workflow` の `isolation: 'worktree'` 利用時も対象操作(main checkout への破壊的 git 操作)を行っていないため、この 2 件は既存方針を裏付けるだけで反映先はない。背景セッションの既定コミット/PR 挙動は `claude/rules/git-commit.md` の規約をそのまま踏襲する形なので変更不要
source: |-
  [claude-code CHANGELOG.md](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md)(取得日 2026-08-06、v2.1.221〜v2.1.223)
```

- **v2.1.222**: worktree で隔離したセッションとその subagent が main checkout に対して破壊的な git 操作を実行できてしまうバグを修正。隔離はあらゆるセッション種別でファイル編集と Bash の双方に適用されるよう変更
- **v2.1.222**: バックグラウンドタスク(要約・コンパクション・リネーム)内で `PreToolUse` の auto-allow hook がツール制限を回避できてしまうバグを修正
- **v2.1.222**: `ultraplan` 機能を削除
- **v2.1.221**: 背景セッションの既定挙動を変更。作業を残すためコミット・push し、タスクが要求する場合のみ draft PR を開き、CLAUDE.md の git 指示に従い、作業の所在を必ず最後に報告するようになった
- **v2.1.223**: `/review` を `/code-review` のエイリアスに変更(PR 対象のレビューにも対応)。`/code-review` は effort 未指定時に直前の指定を再利用する
- **v2.1.223**: Bash 権限チェックのバイパス(コマンドの一部を承認ダイアログから隠す手口)とワークフロースクリプトの動的 `import()` によるサンドボックス脱出を修正

## v2.1.219: Opus 5 対応と新設定・新フックイベント(2026-07-24)

```yaml
added_on: 2026-07-27
status: 見送り
status_detail: |-
  2026-07-28 の週次監査で判断。`sandbox.network.strictAllowlist` は sandbox 未設定のため対象なし、`workflowSizeGuideline` は既定で足りており YAGNI。新フックイベント `DirectoryAdded` はフック廃止方針の対象外
source: |-
  [claude-code v2.1.219 release](https://github.com/anthropics/claude-code/releases/tag/v2.1.219)(2026-07-24)
```

- Claude Opus 5 がデフォルトの Opus モデルに
- 新設定: `sandbox.network.strictAllowlist`、`workflowSizeGuideline`
- 新フックイベント: `DirectoryAdded`
- ネストされたサブエージェントが深さ 3 まで可能に
- `/code-review` はバックグラウンドのサブエージェントとして実行される(v2.1.218)

## 「レビュアーは健全なコードにも指摘を出す」— 全件対応は過剰実装を生む(2026-07-27)

```yaml
added_on: 2026-07-27
status: 反映済み
status_detail: |-
  `claude/rules/code-review-triage.md`「直す基準を先に決める」
applied_to:
  - claude/rules/code-review-triage.md
source: |-
  [Best practices for Claude Code](https://code.claude.com/docs/en/best-practices)(取得日 2026-07-27)
```

- 指摘を探せと指示されたレビュアーは、対象が健全でも指摘を出す。それが依頼された仕事だから
- 全件を直そうとすると、余計な抽象レイヤー・防御的コード・起こりえないケースのテストが積み上がる
- 公式の推奨は「correctness か明示要件に効くものだけを finding として扱い、残りは optional とする」
- 「全 finding を漏れなく読む」規律と「読んだものを全部直す」は別物。前者は維持し、後者に基準を置く

## auto memory はマシンローカルで、複数 PC 間で同期されない(2026-07-27)

```yaml
added_on: 2026-07-27
status: 反映済み
status_detail: |-
  `claude/CLAUDE.md`「知見をどこに書くか」、`README.md`
applied_to:
  - claude/CLAUDE.md
  - README.md
source: |-
  [How Claude remembers your project](https://code.claude.com/docs/en/memory)(取得日 2026-07-27)
```

- auto memory はデフォルト有効。保存先は `~/.claude/projects/<project>/memory/`
- `<project>` は git リポジトリから導出され、同一リポジトリの全 worktree で共有される
- 公式に "not shared across machines or cloud environments" と明記。同じリポジトリでも PC ごとに内容が分岐する
- `MEMORY.md` は先頭 200 行または 25KB のみセッション開始時にロードされる。トピックファイルは必要時に読まれる
- サブエージェントは親の auto memory を継承しない(fork は例外)
- 設定で無効化 (`autoMemoryEnabled: false`) や保存先変更 (`autoMemoryDirectory`) が可能。ただし checked-in な `.claude/settings.json` に書いた `autoMemoryDirectory` はセキュリティ上無視される

## skills フロントマターのフィールドと、噛み合わせの落とし穴(2026-07-27)

```yaml
added_on: 2026-07-27
added_note: |-
  2026-08-01 に一次ソースを再取得し、背景 fork のツールセット・スキル内容のライフサイクル・description 切り詰めの順序を追記
status: 反映済み
status_detail: |-
  `when_to_use` を 8 スキルに追加(旧記述「9 スキル」は実測と不一致だったため訂正、2026-08-06)。2026-08-01 に `effort` を audit 6 スキル + docs-review へ、`disallowed-tools` を読み取り専用スキルへ適用したが、`effort` 指定は eval の実測結果に基づき同日中に `7e68646` で撤回済み(詳細は `knowledge/models.md`「Claude Code でのモデルとエフォートの選び分け」)。噛み合わせの落とし穴は `claude/skills/skill-audit/SKILL.md` のチェック項目 G と `claude/skills/skill-audit/checklist.md` に反映。`paths` は見送り、理由は下記
applied_to:
  - claude/skills/skill-audit/SKILL.md
  - claude/skills/skill-audit/checklist.md
source: |-
  [Extend Claude with skills](https://code.claude.com/docs/en/skills)(取得日 2026-08-01)
```

- `when_to_use`: トリガーフレーズや依頼例を書く欄。`description` に追記される形で扱われ、**両者の合計が 1,536 文字で切られる**
- `user-invocable: false`: `/` メニューから隠す。ユーザーが直接呼ぶべきでない背景知識向け
- `effort`: スキル有効時の effort (`low`〜`max`)。機械的な処理を安く回せる。**`context: fork` の fork 先にも伝播する**（2026-08-01 実測: 同一プロンプトの fork を `effort: low` と未指定〔セッション `xhigh`〕で各 2 回走らせ、low 側は 35,259 / 35,228 トークン・ツール呼び出し 1 回に固定、未指定側は 43,834 / 43,342 トークン・ツール呼び出し 3 回と 6 回。群内ばらつき 0.09% に対し群間差 23%、所要時間は 2.7〜3.4 倍）。`model` が伝播するかは未検証
- `paths`: glob に一致するファイルを扱っているときだけ自動ロードする。rules の `paths` と同形式
- `agent`: `context: fork` 時に使うサブエージェント種別
- `${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}` が展開されるのは **SKILL.md 本文と `allowed-tools` の Bash ルールのみ**。reference ファイル内では展開されない
- `background`: `context: fork` 時のみ有効。`false` で起動ターン内に結果を待つ(既定 `true` = バックグラウンド)
- ※ `disable-model-invocation: true` と `paths` は、スケジュールされたルーティンがスキルを呼び出す構成では使えない。前者は公式に「**スケジュールされたタスクがそのスキルをプロンプトとして発火したときも実行を止める**」と明記されている(v2.1.196 以降)。後者は自動ロード条件を絞る。空振りしてもエラーにならず静かに指摘ゼロになる
- ※ `allowed-tools` は**アクセス制限ではない**。公式に "It does not restrict which tools are available: every tool remains callable" と明記。起動ターン中の事前承認を与えるだけで、次のユーザーメッセージで解除される。ツールを実際に取り上げるのは `disallowed-tools` の側
- ※ **fork のツールセットは 2 段のフィルタで決まる。** スキルの `context: fork` は通常の agent type として走るため、公式が「会話をフォークする subagent」だけに与えているフィルタ免除の対象外である(skills doc に明記)。第 1 フィルタは前景・背景を問わず `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow` を除去する(`ExitPlanMode` は `permissionMode: plan` のときだけ残り、`Agent` は深さ上限のときだけ除去)。第 2 フィルタは背景実行時のみ組み込みツールを `Read` `Grep` `Glob` `Bash` `PowerShell` `Edit` `Write` `NotebookEdit` `WebFetch` `WebSearch` `TodoWrite` `Skill` `ToolSearch` `EnterWorktree` `ExitWorktree` `Monitor` `TaskStop` `SendMessage` `Artifact` と MCP ツールに絞る。**`Agent` は第 2 フィルタの例外なので背景 fork でも使えるが、`AskUserQuestion` は第 1 フィルタで消えるため `background: false` にしても戻らない**。除去はエラーを出さず、`tools` が空に解決されたときだけ起動に失敗する。背景 fork の編集はチェックポイント外なので `/rewind` では戻せない
- ※ **`disallowed-tools` は `context: fork` では機構の保証にならない(未検証)。** 公式は "Tools removed from Claude's available pool while this skill is active" と定義するだけで fork 先への伝播に触れていない。2026-08-01 の実測 1 件では、`disallowed-tools: Edit, Write, NotebookEdit` を持つ fork スキルのサブエージェントに `Edit` `Write` が渡っていた。読み取り専用を機構で担保したいなら `settings.json` の deny ルールが要る
- ※ 背景 fork でも**前景で待つケースが 4 つある**: 非対話モード(`-p` / Agent SDK)、`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`、同一スキルの多重起動、スケジュールされたタスクがそのスキルをプロンプトとして発火したとき
- ※ スキル内容のライフサイクル(ターンを越えて残る、後続ターンで読み直されない、コンパクション後の再アタッチ上限)は別項目「スキルは段階的開示だが、一度ロードした本文はターンを越えて残る」に集約してある。同内容の再起動時は「既にロード済み」と注記されるだけで全文は再追加されない(引数や動的コンテキストが変われば再追加される)
- ※ description の切り詰めは**呼び出し頻度の低いスキルから**起きる(名前は常に残る)。`description` + `when_to_use` は 1 エントリ 1,536 文字上限で、切り詰めは末尾から。主要ユースケースを先頭に置く。`/doctor` で listing のコンテキストコストと寄与の大きいスキルが分かる

## スキルの authoring ルールは Claude Code の best-practices には載っていない(2026-08-01)

```yaml
added_on: 2026-08-01
status: 反映済み
status_detail: |-
  `claude/skills/skill-audit/SKILL.md` のフェーズ 0 の取得先を差し替え、`checklist.md` に公式ルールと公式チェックリストを反映
applied_to:
  - claude/skills/skill-audit/SKILL.md
source: |-
  [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)(取得日 2026-08-01)
```

- **所在の取り違えが起きやすい。** description の書き方・段階的開示・行数制限・アンチパターン・末尾の "Checklist for effective Skills" は `platform.claude.com` 側のこのページにある。`code.claude.com/docs/en/best-practices` にあるのは「スキルを作れ」という 6 行の紹介だけで、authoring ルールは無い。後者を取得して「ベストプラクティスを取得した」と扱うと、中身が空のまま進む
- **description は三人称で書く**(公式 Warning)。システムプロンプトに注入されるため、一人称・二人称が混ざると発火判定が狂う
- **参照は SKILL.md から 1 階層まで。** 参照ファイルがさらに別ファイルを参照すると、Claude は `head` などで部分的に読んで不完全な情報で進む。100 行超の参照ファイルには先頭に目次を置く(部分読みされても全体像が見える)
- **時限情報を書かない。** 「N 月以前は旧 API」のような記述は放置すると誤りになる。過去の経緯は「旧パターン」節に隔離する
- 命名は gerund 形(`processing-pdfs`)が推奨。用語は 1 つに固定し、選択肢を並べず既定を 1 つ示して逸脱条件を添える
- **自由度を対象の壊れやすさに合わせる。** 壊れやすく順序が決まっている手順は正確なコマンドを 1 つだけ渡し、判断が要る手順は方針だけ渡す
- **eval を先に作る。** 「発火したこと」は「意図どおり動いたこと」の証明にならないと明記されており、発火率と出力品質を**別々に**測ることを求めている。測り方は現実的なプロンプトでの新規セッション with/without 比較。`skill-creator` プラグインがこのループ(テストケース保存・ケースごとの独立 subagent 実行・パス率とトークンの比較・版間 A/B・description のトリガー率測定)を自動化する
- ※ **Agent Skills 仕様側にしかない任意フィールドが 3 つある**: `license`(ライセンス名か同梱ファイル参照)、`compatibility`(1-500 文字。環境要件。ほとんどのスキルには不要)、`metadata`(任意の文字列マップ。**仕様の例がまさに `author` と `version`**)。Claude Code のフロントマター表には出てこないが書いても正当で、Claude Code 側は無視するだけ。「公式にないフィールド」として消さないこと。`metadata.version` は仕様が用意した欄なので時限情報の指摘対象にもしない
- ※ 仕様準拠は `skills-ref validate ./my-skill`(agentskills/agentskills の reference library)で機械検証できる。`name` の「親ディレクトリ名と一致」「連続ハイフン禁止」はこの仕様側の要件で、Claude Code 単体では `name` は表示ラベルにしか効かないため**コマンド呼び出しは壊れない**。仕様非準拠は移植性の問題として扱う

## skillOverrides で他人のスキルを触らずに可視性を制御できる(2026-07-27)

```yaml
added_on: 2026-07-27
status: 反映済み
status_detail: |-
  `claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md` の陳腐化スキャンに確認項目として追加
applied_to:
  - claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md
source: |-
  [Claude Code settings JSON schema](https://json.schemastore.org/claude-code-settings.json)(取得日 2026-07-27。2026-07-28 に `www.schemastore.org` からの 301 リダイレクト先へ更新)
```

- `skillOverrides` はスキルごとの可視性設定。値は `on` / `name-only` / `user-invocable-only` / `off`
- 外部インストールのスキルを、そのファイルを編集せずに Claude から隠せる
- **プラグイン由来のスキルには効かない**
- 関連: `skillListingBudgetFraction` はスキル一覧に割く context window の割合(デフォルト 0.01 = 1%)。超過分は description が短縮される

## プラグインの状態は 3 箇所に分散していて、食い違うと UI から復旧できなくなる(2026-08-01)

```yaml
added_on: 2026-08-01
status: 反映済み
status_detail: |-
  `claude/settings.json` の `enabledPlugins` に `skill-creator@claude-plugins-official` を**残す**運用にし、install は素の `claude` セッションで行うことにした。2026-08-02 の週次監査で訂正 — 旧記述「3 箇所すべてから除去し、導入は `claude plugin install` に委ねる方針にした」は `3b060b1` 時点の中間判断で、`ad5389f` で覆された後も書き換えられずに残っていた。下の「回避策」「運用方針」が最終判断であり、旧記述はそれとも settings.json の現状とも矛盾していた
applied_to:
  - claude/settings.json
source: |-
  自リポジトリでの実測(2026-08-01)。`claude plugin install skill-creator@claude-plugins-official` の実行と、その後の復旧作業
```

- プラグインの状態は **(1) `settings.json` の `enabledPlugins`、(2) `$CLAUDE_CONFIG_DIR/plugins/installed_plugins.json` の install 記録(scope・projectPath・installPath)、(3) `plugins/cache/` の本体** の 3 箇所に分かれている。3 つが揃っていないと動かない
- **`enabledPlugins` への直接追記だけでは足りない。** 実測では、本体が cache にあり `enabledPlugins` に書いてあっても、`installed_plugins.json` の記録と食い違うと `/plugin` UI が `Plugin "..." not cached at <installPath>` を出した。さらにその記録が**別プロジェクトの project scope**だったため、UI からの Uninstall が `not installed in project scope. Use --scope to specify the correct scope.` で拒否され、**UI では復旧できない**状態になった
- 古い install 記録は**別プロジェクトで入れたものが残り続ける**(実測では 4 か月前の別リポジトリの project scope エントリ)。これが衝突源になるので、入れ直す前に `installed_plugins.json` を確認する
- **`enabledPlugins` に無いプラグインを入れると、`settings.json` が symlink であっても通常ファイルに置き換わり、そこに追記される。** この構成(`~/.ccs/shared/settings.json` → `~/.claude/settings.json` → リポジトリの `claude/settings.json`)ではリポジトリとの連結が切れる。2026-08-01 の 3 例:

  | 事前に `enabledPlugins` にあるか | 実行 | `settings.json` |
  | --- | --- | --- |
  | なし | `claude plugin install`(CLI、ccs 経由) | 通常ファイル化 + 追記 |
  | なし | `/plugin` install(ccs 経由) | 通常ファイル化 + 追記 |
  | **あり** | `/plugin` install(素の `claude`) | **無変更・symlink 健全** |
  | なし | `/plugin` install(**素の `claude`**、`CLAUDE_CONFIG_DIR` 未設定) | **無変更・symlink 健全**(2026-08-04 実測) |

- **どのコマンドが書いたかは特定できていない。** 各回の間に `/reload-plugins` が挟まっており、1 回目は `/reload-plugins` 後に symlink が復元されて install の内容が巻き戻った(本体だけ cache に残り、`installed_plugins.json` には別プロジェクトの古い project scope 記録だけが残って `/plugin` UI が "not cached" かつ uninstall 不能になった)のに、2 回目は `/reload-plugins` 後に壊れていた。挙動が一貫しないので install 単体を原因と断定できない。3 例すべてに整合する読みは「**`enabledPlugins` に無いときだけ書き込みが起き、そのとき symlink が失われる**」
- **回避策: `enabledPlugins` を先にリポジトリ側へ追記してから install する。** install は `enabledPlugins` に既にあるプラグインについては `settings.json` を書き込まないので、symlink が壊れない。実測(2026-08-01)では、先に追記した状態で install したところ `installed_plugins.json` と cache だけが更新され、`settings.json` は無変更・symlink 3 段すべて健全のままだった。※ この 1 例では「素の `claude` で install した」ことも同時に変えているため、**症状が出なかった要因が『事前追記』か『config dir の違い』かは切り分けきれていない**。ただし `settings.json` が無変更だった事実は確認済み
- **※ 2026-08-04 時点で陳腐化: 事前追記は不要だった。** 上で切り分けきれていなかった点に、欠けていた 4 つ目の組み合わせ(事前追記**なし** + `/plugin` install + 素の `claude`)を実測で埋めたところ、symlink 健全のままだった。**「事前追記が要因」説は反証された**(反証は 1 例で成立する)。4 例すべてと整合するのは「**ccs 経由かどうか**」だけになる。機序は未解明で、ccs 側が何をしているかは見ていない。**運用方針「素の `claude` で入れる」はそのまま有効**であり、回避策としての事前追記は落としてよい
- **壊れてしまったときの修復手順**:
  1. `diff` で通常ファイル化した `settings.json` とリポジトリ側を比べる(差分は追加された `enabledPlugins` の行だけのはず)
  2. その行をリポジトリの `claude/settings.json` に反映する(git 管理下に入り複数 PC で共有される)
  3. 通常ファイルをバックアップして削除し、`ln -s ~/.claude/settings.json ~/.ccs/shared/settings.json` で張り直す
  4. `os.path.samefile` でチェーン全段がリポジトリのファイルを指していることを確認する
- ※ `enabledPlugins` への追記**だけ**では動かない。`installed_plugins.json` の記録と cache が揃っている必要があり、そこに古い記録(別プロジェクトの project scope など)が残っていると `/plugin` UI が "not cached" を出し、scope 不一致で UI からの uninstall も拒否される。記録と cache を作るのは install の仕事なので、**事前追記と install の両方**が必要

**運用方針(2026-08-01 決定)**: プラグインと MCP のインストールは、ccs のセッションではなく**素の `claude` で立ち上げたセッションで行う**。「事前追記が要因」説は 2026-08-04 の 4 例目で反証済みで、4 例すべてと整合するのは ccs 経由かどうかだけ。機序は未解明だが、症状が出たのは ccs 経由の回だけなので、実害を避ける回避策としてこれを採る。ccs セッション内から `claude plugin install` を実行しないこと。

## 自作プラグインを GitHub マーケットプレイスで配るときのカタログ配置(2026-08-04)

```yaml
added_on: 2026-08-04
status: 見送り
status_detail: |-
  構成そのものを撤去した。配っていた `typescript-native-lsp@ts7` を公式の `typescript-lsp` に置き換えたため配る対象が無くなった。再び自作プラグインを配るときの参照情報としてここに残す
source: |-
  自リポジトリでの実測(2026-07-28 に構築し、2026-08-04 に撤去)
```

- カタログ本体は**リポジトリ直下の `.claude-plugin/marketplace.json`** に置く。`source: github` の marketplace はそこしか見ないので、別の場所に置くと **clone は成功するのに cache-miss になる**
- `path` は `git-subdir` **プラグインソース用**のフィールドで、**marketplace ソースには効かない**。カタログの場所を移す用途には使えない
- プラグインの実体は任意のディレクトリでよく、カタログからは `./<dir>/<name>` と**リポジトリルート基準**で参照する
- `extraKnownMarketplaces` にリポジトリ自体を `source: github` で登録すると、Claude Code が clone して読むのでローカルのパスに依存しない。絶対パス直書き(`/Users/<ユーザー名>/...`)は**別 OS・別ユーザー名の PC で解決しない**
- **プラグインを編集しても push するまで反映されない**。ローカルのファイルを直接読む方式ではないため、手元の編集とセッションの挙動がずれる

## code intelligence (LSP) はプラグインを入れるまで存在しない(2026-07-27)

```yaml
added_on: 2026-07-27
status: 反映済み
status_detail: |-
  `claude/rules/lsp-over-grep.md` が使い分けの規範を持ち、導入手順と対応表はここを参照する。2026-08-01 に表を rules から移設 — 常駐ルールに置く必要がない参照情報で、必要になるのは「サーバーが無い」と判明したときだけ。2026-08-04 にロード手順 `ToolSearch({query: "select:LSP"})` を rules へ追記。下の失敗パターンを反映していた `claude/skills/rename-symbol/SKILL.md` は 2026-08-05 に削除した(未使用)ため、現在の反映先は rules のみ
applied_to:
  - claude/rules/lsp-over-grep.md
source: |-
  [Discover plugins](https://code.claude.com/docs/en/discover-plugins), [Tools reference](https://code.claude.com/docs/en/tools-reference)(取得日 2026-07-27)、自リポジトリでの実測(2026-08-04、下の「サーバーの選択で失敗の仕方が変わる」節)
```

- `LSP` ツールは設定項目ではなく、公式マーケットプレイスの言語別プラグインで有効化する
- プラグインとは別に**言語サーバーのバイナリが必要**。公式提供は 11 言語で、下表に無い言語は自作の LSP プラグインで対応できる

  | 言語 | プラグイン | 必要なバイナリ |
  |---|---|---|
  | C / C++ | `clangd-lsp` | `clangd` |
  | C# | `csharp-lsp` | `csharp-ls` |
  | Go | `gopls-lsp` | `gopls` |
  | Java | `jdtls-lsp` | `jdtls` |
  | Kotlin | `kotlin-lsp` | `kotlin-language-server` |
  | Lua | `lua-lsp` | `lua-language-server` |
  | PHP | `php-lsp` | `intelephense` |
  | Python | `pyright-lsp` | `pyright-langserver` |
  | Rust | `rust-analyzer-lsp` | `rust-analyzer` |
  | Swift | `swift-lsp` | `sourcekit-lsp` |
  | TypeScript | `typescript-lsp` | `typescript-language-server` |

- `/plugin install <name>@claude-plugins-official` で入れて `/reload-plugins`
- ナビゲーション(定義・参照・型・実装・呼び出し階層)に加え、**ファイル編集のたびに型エラーと警告を自動で返す**。ビルドを回さずに検証を 1 段速く回せる
- `rust-analyzer` と `pyright` は大規模リポジトリでメモリを大量に消費する。重ければ `/plugin disable` で切れる

**サーバーの選択で失敗の仕方が変わる**(2026-08-04 実測、TypeScript で両方を試した):

- **ワークスペースから自分の実体を探すサーバーがある。** `typescript-language-server` は tsserver を**セッションのワークスペース**から探し、TypeScript が依存に入っていないディレクトリでセッションを開くと `Could not find a valid TypeScript installation` で起動に失敗して LSP 操作が全部エラーになる。**`cd` では変わらない**(ワークスペースはセッション開始時に決まる)。対象プロジェクトのディレクトリでセッションを開く必要がある
- **PATH のグローバル実行ファイルを使うサーバーはどこからでも動くが、プロジェクトのバージョンを無視する。** 自作の `tsc --lsp`(TypeScript 7)は別ワークスペースのファイルも解決できた代わりに、TypeScript 5.7.3 のプロジェクトに対して `Option 'baseUrl' has been removed` `Option 'moduleResolution=node10' has been removed` を出して tsconfig ごと無効化し、**`findReferences` が定義行 1 件しか返さなくなった**(grep では同一パッケージ内だけで 63 箇所あるシンボル)
- **どちらの失敗もツールは成功として応答する。** 参照 0 件が「参照がない」のか「解析できていない」のかは区別が付かない。**設定ファイル自体の診断を先に見ること**
- 部分的に動くのが厄介で、上の例では `paths` によるエイリアス解決は正常だった(`@/lib` → `src/lib/tenant.ts`)。動いている操作だけを見ると健全に見える
- **編集ツール以外の書き換えを言語サーバーは検知しない。** `sed`・フォーマッタ・`git checkout` の後は参照グラフが古いまま残る(実測: `sed` 置換後に `findReferences` が 7 件 → 1 件)。**定義ファイル自身**を `Edit` で触ると更新される(参照側を触っても回復しない)

## CLAUDE.md のブロックレベル HTML コメントは context に載らない(2026-07-27)

```yaml
added_on: 2026-07-27
status: 見送り
status_detail: |-
  ルールの「なぜ」は本文に書くべきで、コメントに回すと重複するか、本文で書けていない言い訳になる。経緯や出典はこの knowledge/ が担当する
source: |-
  [How Claude remembers your project](https://code.claude.com/docs/en/memory)(取得日 2026-07-27)
```

- CLAUDE.md 内の `<!-- ... -->` は context に注入される前に除去される。トークンを消費しない
- コードブロック内のコメントは保持される。Read ツールで直接開けば人間には見える
- ルール本文を短く保ったまま、由来・出典・過去の失敗を残せる
- auto memory の `MEMORY.md` でも、frontmatter と HTML コメントは 200 行 / 25KB の上限計算から除外される(v2.1.211 以降)

## セッションを回し続ける 3 機構(`/goal` / `/loop` / Stop フック)は「次のターンを何が起動するか」で選ぶ(2026-07-29)

```yaml
added_on: 2026-07-29
status: 見送り
status_detail: |-
  いずれもセッション内の対話機構で、本リポジトリが持つ cloud Routines 由来の日次/週次タスクとは別レイヤー。反映先となるルール・設定がない
source: |-
  [Loop engineering: Getting started with loops](https://claude.com/blog/getting-started-with-loops)(2026-07-07)、[Keep Claude working toward a goal](https://code.claude.com/docs/en/goal)(取得日 2026-07-29)、[Run prompts on a schedule](https://code.claude.com/docs/en/scheduled-tasks)(取得日 2026-07-29)
unverified_note: |-
  ブログ本文は claude.com がプロキシ 403 のため未取得。以下の要点は WebFetch できた code.claude.com の一次ドキュメントから書いている。ブログ側にしかない主張は含めていない
```

- 3 機構の違いは**次のターンの起動条件**にある。`/goal` は前のターンが終わったとき、`/loop` は時間間隔が経過したとき、Stop フックは前のターンが終わったとき。停止条件は順に「評価モデルが条件成立と判定」「人が止めるか Claude が完了と判断」「自前のスクリプトまたはプロンプトの判断」
- `/goal` はセッションスコープのプロンプトベース Stop フックのラッパー。毎ターン後に **small fast model(既定 Haiku)**が条件成立を yes/no と一行理由で返す。評価器は**ツールを呼ばない**ので、会話に現れていない事実は判定できない。条件は「Claude 自身の出力で証明できる形」で書く必要がある(例: `npm test` が exit 0)
- 良い完了条件の要素は「測定可能な終状態が 1 つ」「証明方法の明記」「途中で変えてはいけない制約」。条件は 4,000 文字まで。暴走を止めるには `or stop after 20 turns` のようにターン/時間の節を条件に含める
- `/goal` は権限を変えない。無人で回すなら auto mode と組み合わせる。`disableAllHooks` / `allowManagedHooksOnly` の環境では使えない(理由が表示される)
- `/loop` は間隔を省くと Claude が毎回 1 分〜1 時間の範囲で次の遅延を選ぶ。`.claude/loop.md`(プロジェクト)または `~/.claude/loop.md`(ユーザー)で既定プロンプトを差し替えられる。上限 25,000 バイト
- セッションスコープのスケジュールタスクは**作成から 7 日で自動失効**し、新しい会話を始めると消える。取りこぼした発火の catch-up はない。永続的な自動実行が要るなら Routines(Anthropic 管理基盤、最小間隔 1 時間、ローカルファイルなし)/ Desktop scheduled tasks(自マシン、最小 1 分)/ GitHub Actions を使う
- 発火時刻には**ジッタ**が入る。定期タスクは最大 30 分遅れ(1 時間未満の間隔なら間隔の半分まで)、`:00` `:30` の単発は最大 90 秒早い。オフセットはタスク ID から決まるので同じタスクは常に同じずれ方をする。正確さが要るなら `:00` `:30` を避けた分を選ぶ
- v2.1.196 以降、スケジュール発火が実行できるのは **Claude が自分で呼べるスキルだけ**。`disable-model-invocation: true` のスキル(`/verify` `/code-review` を含む)、組み込みコマンド、`skillOverrides` や deny ルールで隠されたスキル、MCP プロンプトはプレーンテキストとして届くだけで実行されない

## Artifacts はバックエンドを持たない 1 ページで、CSP と 16 MiB の制約下で全再生成する(2026-07-29)

```yaml
added_on: 2026-07-29
status: 見送り
status_detail: |-
  反映先だった `claude/scheduled-tasks/claude-docs-watch/references/dashboard.md` のダッシュボード仕様を 2026-08-06 に撤去した(`713f5d1`)。ルーティンは帳簿の書き込みまでに絞り、閲覧は別リポジトリの Web アプリが担う。Artifact を再び作る段になったら開く
source: |-
  [Claude Code now supports artifacts](https://claude.com/blog/artifacts-in-claude-code)(2026-06-21)、[Share session output as artifacts](https://code.claude.com/docs/en/artifacts)(取得日 2026-07-29)
unverified_note: |-
  ブログ本文は claude.com がプロキシ 403 のため未取得。公開日 2026-06-21 は二次情報(WinBuzzer / VentureBeat)による。要点は WebFetch できた code.claude.com の一次ドキュメントから書いている
```

- Artifact は claude.ai 上のプライベート URL に公開される**自己完結した 1 ページ**。同じ URL に再 publish すると版が積まれ、開いている人の画面がその場で更新される
- 制約は 4 つ: (1) 厳格な CSP により**外部ホストへの一切のリクエストが不可**(スクリプト・CSS・フォント・画像・fetch/XHR/WebSocket)。CSS と JS はインライン、画像は data URI にする、(2) バックエンドなし。フォーム入力を保存できず、閲覧者を認証できない、(3) 単一ページ。相対リンクは解決しないのでページ内アンカーを使う、(4) レンダリング後 **16 MiB 以下**。publish がサイズで失敗する原因はたいてい埋め込みラスタ画像
- 別セッションから既存 Artifact を更新するには **URL を渡す必要がある**。URL なしだと必ず新しい Artifact が作られる
- 例外的に外部データを取れるのは **MCP コネクタ呼び出し**のみ(v2.1.209 以降)。呼び出しは**閲覧者のアカウント**で走るため、同じページでも人によって見えるデータが違う。コネクタを使う Artifact は**どのプランでも公開リンクにできない**。ローカル MCP サーバー(`.mcp.json` 等)はページ構築時にしか使えない
- トークン費用は通常の応答と同じく出力トークン。インライン CSS / 対話用 JS / data URI 画像が主因なので、図は SVG か HTML+CSS を優先し、不要な対話性を省き、大きなデータは要約する
- 利用条件は Pro/Max/Team/Enterprise かつ `/login` 済みの claude.ai アカウント接続かつ Anthropic API プロバイダ。API キー・ゲートウェイトークン・クラウドプロバイダ資格情報のセッションでは publish できない。**Agent SDK / GitHub Action / MCP サーバー文脈では既定で無効**
- v2.1.182 以降、Artifact 生成時には組み込みのデザインスキルが適用され、プロジェクトに既存のデザインシステム(CLAUDE.md 等に書かれた色・タイポグラフィ・スペーシング)があればそちらが優先される

## スキルは段階的開示だが、一度ロードした本文はターンを越えて残る(2026-07-30)

```yaml
added_on: 2026-07-30
status: 反映済み
status_detail: |-
  2026-08-01 に `claude/skills/skill-audit/checklist.md` へ「スキル内容のライフサイクル」節を追加し、ターンを越えて残ること・後続ターンで読み直されないこと・コンパクション後の再アタッチ上限 5,000/25,000 トークンを明記。「常設の指示として書く」も同節に含めた
applied_to:
  - claude/skills/skill-audit/checklist.md
source: |-
  [Equipping agents for the real world with Agent Skills](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)(2025-10、公開月は二次情報)、[Extend Claude with skills](https://code.claude.com/docs/en/skills)(取得日 2026-07-30)
unverified_note: |-
  engineering 記事は anthropic.com がプロキシ 403 のため**本文未取得**。段階的開示を「3 層」と数える整理と公開月は二次まとめによる。以下の数値・挙動はいずれも WebFetch できた code.claude.com の一次ドキュメントで確認したもの
```

- 通常セッションでロードされるのは **description だけ**。本文は起動(invoke)された時に初めて入る。逆に **subagent にプリロードしたスキルは例外**で、起動時に本文が丸ごと注入される
- 一度ロードされた本文は**ターンを越えてコンテキストに残り続ける**。つまり 1 行ごとが繰り返し効くトークンコストになる。公式の指針は「なぜ・どうやってを語らず、何をするかを書く」で、CLAUDE.md と同じ簡潔さの基準を当てる
- **auto-compaction 後の再アタッチには上限がある**: 各スキルの直近 1 回の起動分だけが要約の後ろに戻され、しかも**先頭 5,000 トークンまで**。再アタッチ全体の合算予算は **25,000 トークン**で、直近に呼んだものから埋めていく。1 セッションで多数のスキルを呼ぶと、古いものは**丸ごと落ちる**
- 起動ディレクトリより下の**ネストした `.claude/skills/`** は起動時にロードされない。そのサブディレクトリ内のファイルを Claude が読み書きした時点で初めて有効になり、それまでは補完に出ず名前でも呼べない。`--add-dir` で渡したディレクトリの `.claude/skills/` はプロジェクトスキルと同列に読まれる
- スキルを作る判断基準は「同じ手順を繰り返し貼っている」か「CLAUDE.md の一節が事実ではなく手順に育った」とき。CLAUDE.md と違って本文は使う時しか載らないので、長い参照資料はスキル側に置く方が安い
- v2.1.215 以降、`/verify` と `/code-review` は**ユーザーが呼んだ時だけ**走る(それ以前は Claude が自発的に起動できた)。v2.1.218 以降 `/code-review` は fork した subagent として走る
- 複数スキルのスタック起動は「先頭 + 続く 5 個まで」展開される。展開はインラインでユーザー起動可能なスキル以外のトークンで打ち切られ、そこから後ろは全スキルへの引数テキストになる
