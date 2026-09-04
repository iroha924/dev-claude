# スキル監査ベースラインチェックリスト

これは**書いた時点のスナップショット**である。SKILL.mdのフェーズ0で一次ソースを取得できたときは、そちらを優先する。ここに無い書き方をINVALIDと断定しない。

## Contents

- Nameルール / 命名規約
- Descriptionルール
- その他のフロントマターフィールド
- フロントマターの整合性（噛み合わせ）
- フロントマターセキュリティ
- 構造ルール
- 段階的開示
- コンテンツガイドライン
- Description予算
- 文字列置換
- スキル内容のライフサイクル
- 静的監査では測れないもの

公式ソース（実行時に最新版を取得）:

- <https://code.claude.com/docs/en/skills> — Claude Codeのフロントマター仕様と実行モデル
- <https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices> — authoringのベストプラクティスと公式チェックリスト
- <https://agentskills.io/specification> — Agent Skillsオープン標準（`skills-ref validate ./my-skill`が仕様準拠を機械検証する）
- <https://github.com/anthropics/skills> — 公式サンプル

※ `code.claude.com/docs/en/best-practices`にスキルのauthoringルールは載っていない。上記2番目と混同しない。

## Nameルール

- Claude Codeでは任意（listingに出る表示名。コマンド名はディレクトリ名から決まり、plugin skillのみ`name`がコマンド末尾セグメントを上書き）。Agent Skills仕様では必須
- 1-64文字
- 小文字、数字、ハイフンのみ
- 親ディレクトリ名と一致
- 先頭/末尾のハイフン禁止
- 連続ハイフン (`--`) 禁止。**`^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`では検出できない** — `my--broken-skill`はこの式にマッチする（`m` + `y--broken-skil` + `l`）。文字種と先頭末尾はこの式で見て、連続ハイフンは`--`の部分一致で別に判定する
- 予約語禁止: "claude", "anthropic"。公式は "Cannot contain **reserved words**" であって「先頭が」ではない。`claude-md-audit`のように**語の途中や末尾に含む場合も違反**

**A4の深刻度は配布経路で決まる。**この検証を実際に走らせるのはspec側であってClaude Codeではない。

| 経路 | A4違反の結果 |
|---|---|
| Claude Codeのpersonal / project skill | **何も起きない。**`name`はlistingの表示名にすぎず、コマンド名はディレクトリ名から決まる |
| claude.aiへのアップロード / Skills API / `package_skill.py` | **hard error** |
| Cowork・cloud session（routines含む）で **personal skill** として有効化 | 上と同じ（内部でclaude.aiへアップロードされる） |
| cloud sessionでリポジトリの`.claude/skills/`にコミット | **spec検証を通らない。**A4は効かない |

**判定の前に、そのスキルがspec検証経路に載りうるかを確かめる。**`when_to_use` / `argument-hint` /
`context` / `disallowed-tools`など **spec外フィールドを1つでも使っていれば、その経路には
そもそも載れない**（`Unexpected key(s) in SKILL.md frontmatter`で先に落ちる）。この場合のA4は
CRITICALではなく、「spec経路に載せる予定が立った時点で改名が要る」というLOWの申し送りにする。
逆にspec準拠のフィールドだけで書かれたスキルならCRITICALのままでよい。

### 命名規約

- 公式の推奨は **gerund形**（`processing-pdfs`, `analyzing-spreadsheets`）。名詞句（`pdf-processing`）や動詞形（`process-pdfs`）も許容
- 避ける: 曖昧な名前（`helper`, `utils`, `tools`）、汎用すぎる名前（`documents`, `data`）、コレクション内での命名の不統一
- ※ 推奨であって必須ではない。既存スキル群が別の規約で揃っているなら、統一されている方を優先する

## Descriptionルール

- 必須フィールド（Claude Codeでは推奨、Agent Skills仕様では必須）。**省略するとmarkdown本文の最初の段落がdescriptionとして使われる**ので、Claude Codeでは「無い」こと自体をCRITICALにしない — その段落が発火判定に耐えるかで評価する
- 1-1024文字（Agent Skills仕様の上限）。Claude Codeのlistingでは`description` + `when_to_use`の合算が1,536文字で切り詰め（`skillListingMaxDescChars`設定で変更可）
- **主要ユースケースを先頭に置く**。切り詰めは末尾から起きる
- string型であること（YAMLリストではない — 既知のパースバグ）
- 構造: [何をするか] + [いつ使うか] + [主要機能]
- ユーザーが実際に言いそうなトリガーフレーズを含む
- **三人称で書く**（公式Warning）。descriptionはシステムプロンプトに注入されるので、視点が混ざると発火判定が狂う
- XMLアングルブラケット (< >) 禁止

### 良い例

```
# 具体的 + トリガーフレーズ + 三人称
description: Figma デザインファイルを分析し、開発者向けハンドオフ
  ドキュメントを生成する。.fig ファイルのアップロード時、「デザイン仕様」
  「コンポーネントドキュメント」「デザインからコードへの引き継ぎ」を
  求められた時に使用。
```

### 悪い例

```
# 曖昧すぎる
description: プロジェクトを支援します。

# トリガーなし
description: 洗練されたマルチページドキュメントシステムを作成。

# 技術的すぎる
description: 階層関係を持つ Project エンティティモデルを実装。

# 一人称・二人称（発火判定が狂う）
description: I can help you process Excel files.
```

## その他のフロントマターフィールド（Claude Code）

全フィールド任意。推奨されるのは`description`のみ。真偽値は`true`/`false`に加え`yes`/`no`/`on`/`off`/`1`/`0`を大小文字問わず受ける（v2.1.218以降）。

| フィールド | 意味 |
| --- | --- |
| `when_to_use` | いつ使うかの追加コンテキスト（トリガーフレーズ・依頼例）。listingで`description`に連結され、1,536文字上限に合算 |
| `argument-hint` | 補完時に出る引数のヒント |
| `arguments` | `$name`置換用の名前付き位置引数。空白区切り文字列かYAMLリスト |
| `disable-model-invocation` | `true`でClaudeからの自動ロードを止める。**スケジュールされたタスクがそのスキルをプロンプトとして発火したときも実行を止める**（v2.1.196以降）。subagentへのプリロードも止まる |
| `user-invocable` | `false`で`/`メニューから隠す。Skillツール経由の呼び出しは止まらない |
| `allowed-tools` | 起動ターン中だけ承認を省く事前承認。次のユーザーメッセージで解除 |
| `disallowed-tools` | スキル有効中に使用プールから除外するツール。次のユーザーメッセージで解除 |
| `model` | スキル有効中のモデル。`/model`と同じ値、または`inherit`。**有効範囲は現ターンの残りだけ**でsettingsには保存されず、次のプロンプトでセッションのモデルに戻る。組織の`availableModels` allowlistで除外されている値は無視され、セッションのモデルが維持される。**`context: fork`のときは代わりにfork先サブエージェントのモデルを設定する**（除外値の扱いはsubagentのモデル上書きと同じ規則に従う） |
| `effort` | スキル有効中のeffort (`low`/`medium`/`high`/`xhigh`/`max`)。既定はセッション継承。機械的な処理を安く回せる |
| `context` | `fork`で独立したサブエージェント文脈として実行 |
| `agent` | `context: fork`時のサブエージェント種別。省略時は`general-purpose` |
| `background` | `context: fork`時のみ有効。`false`で起動ターン内に結果を待つ（既定`true` = バックグラウンド）。**v2.1.218以降が必要**で、それ以前はforkが常に起動ターンをブロックしていた |
| `hooks` | このスキルのライフサイクルに限定したフック |
| `paths` | globに一致するファイルを扱っているときだけ自動ロード。rulesの`paths`と同形式 |
| `shell` | `` !`command` ``に使うシェル。`bash`（既定）か`powershell` |

Agent Skills仕様由来で、**Claude Codeのフィールド表にも載っている**もの。Claude Codeは受け付けるが
中身に対して何もしない:

| フィールド | 意味 |
| --- | --- |
| `license` | ライセンス名、または同梱ライセンスファイルへの参照 |
| `compatibility` | 最大500文字。想定プロダクト・必要なsystemパッケージなどの環境要件 |
| `metadata` | 自分のツールが読むための自由形式のYAMLマップ。**マップでない値は破棄される。**`paths`のような既存フロントマター名をキーに再利用しない |

### 配布経路で使えるフィールドが変わる

**Claude Codeの外へ出す瞬間に、許容フィールドが6つへ絞られる。**

| 配布経路 | 使えるフィールド |
|---|---|
| Claude Codeのスキル（プラグイン含む） | 上のフィールド表の全て |
| **claude.aiへのアップロード / Skills API / `package_skill.py`** | `name` `description` `license` `compatibility` `metadata` `allowed-tools` **のみ** |

**仕様外のフィールドが1つでもあると、無視ではなくハードエラーで落ちる**:

```
Unexpected key(s) in SKILL.md frontmatter: argument-hint. Allowed properties are: allowed-tools, compatibility, description, license, metadata, name
```

**これはG7と地続きである。**cloud session / Coworkで個人スキルを使うにはclaude.aiへアップロードするので、
`when_to_use` / `argument-hint` / `context` / `disallowed-tools` / `model` / `effort`を持つスキルは
**その経路に載せられない**。「claude.aiで有効化すればよい」を回避策として書くときは、対象スキルの
フロントマターが6フィールドに収まるかを先に確かめる。`context: fork`のようなClaude Code専用の
本文機能もclaude.ai / API側では動かない。

これらを「公式にないフィールド」として指摘しないこと。`metadata.version`は仕様が用意した欄なので、E5（時限情報）の対象にもしない。

## フロントマターの整合性（噛み合わせ）

単体では妥当でも、組み合わせが噛み合わないと**エラーを出さずに静かに空振りする**:

- `background` / `agent`は`context: fork`とセットでのみ有効
- `context: fork`は**実行可能な指示があるスキル専用**（公式Warning）。規約集のような参照系の内容をforkすると、サブエージェントはタスクを受け取らず、意味のある出力を返さない
- **forkのツールセットは2段のフィルタで決まる。** スキルの`context: fork`は通常のagent typeとして走るので、公式が「会話をフォークするsubagent」だけに与えているフィルタ免除の対象外である
  - **第1フィルタ（前景・背景を問わず全subagent）**: `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow`を除去。`ExitPlanMode`は`permissionMode: plan`のときだけ残り、`Agent`は深さ上限に達しているときだけ除去される。**ここで消えるものは`background: false`にしても戻らない** — 特に`AskUserQuestion`に依存する手順はforkにできない
  - **第2フィルタ（背景実行時のみ）**: 組み込みツールが`Read` `Grep` `Glob` `Bash` `PowerShell` `Edit` `Write` `NotebookEdit` `WebFetch` `WebSearch` `TodoWrite` `Skill` `ToolSearch` `EnterWorktree` `ExitWorktree` `Monitor` `TaskStop` `SendMessage` `Artifact`とMCPツールに絞られる。`Agent`と`ExitPlanMode`は例外で第1フィルタの条件に従うため、**`Agent`は背景forkでも使える**。この一覧に無いツール（`LSP`、`Task*`系など）に依存する手順は`background: false`が要る
  - 除去はエラーを出さない。`tools`が空に解決されたときだけ起動に失敗する
  - **`background: false`を書かなくても前景で待つケースが4つある**: 非対話モード（`-p` / Agent SDK）、`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`（バックグラウンド機能ごと無効化されるためforkも同期実行になる）、同一スキルの多重起動、スケジュールされたタスクがそのスキルをプロンプトとして発火したとき。**これらの経路では第2フィルタがかからない**ので、forkのツール成立性を「背景前提」で一律に判定しないこと
  - `context: fork`のスキルは **CLAUDE.mdも読み込む**（`agent`が`Explore` / `Plan`のときを除く）
  - 会話をフォークするsubagentでは`Agent`は一覧に残るが、呼ぶとエラーを返す（除去ではない）
- `disable-model-invocation: true`と`paths`は、スケジュールされたルーティンや他スキルが呼び出す構成では使えない。空振りしてもエラーにならず静かに指摘ゼロになる
- **スキルの探索場所は実行環境で違う。** Cowork sessionとcloud session（Routinesを含む）は**`~/.claude/skills/`を読まない**。読むのは次の2つ: (a) **claude.aiアカウントで有効化したスキル**（対話・スケジュール問わずセッション開始時に同期）、(b) **cloud sessionのみ追加で**、クローンしたリポジトリの`.claude/skills/`。ユーザーレベルにしか置いていないスキルはcloud routineからnot foundになる（各実行が新しいリモートセッションとして始まるため）。Desktop scheduled taskはローカル実行なので通常どおり読む。`~/.claude/skills/*`をリポジトリへのsymlinkで運用していて`.claude/skills/`が無い構成は、cloud routineに載せ替えた瞬間に呼び出しが全滅する
  - 回避策は2つ: **claude.aiアカウントで有効化する**（ただし上の「配布経路で使えるフィールド」の6フィールド制約に当たる）、または **cloud sessionなら**リポジトリの`.claude/skills/`にコミットするか、リポジトリの`.claude/settings.json`が宣言するプラグインに載せる。**ユーザー設定でだけ有効にしたプラグインは転送されない**
- **ネストした`.claude/skills/`は起動時にロードされない。**作業ディレクトリ配下のサブディレクトリにあるスキルは、Claudeがそのディレクトリ内のファイルを読むか編集した時点で初めて使えるようになる。それまでは補完に出ず、名前でも呼べない。名前が他のスキルと衝突する場合は**ディレクトリ修飾名**になる（`apps/web/.claude/skills/deploy` → `/apps/web:deploy`）。修飾なしで呼ぶとプロジェクトルート側がロードされ、ディレクトリ修飾版の一覧が内容に追記される
- 背景forkの編集はセッションのチェックポイント外で起きるので`/rewind`で戻せない
- `context: fork`のとき、スキル側の **`effort`はfork先に伝播する**（2026-08-01に実測）。同一プロンプトのforkを`effort: low`と未指定（セッション`xhigh`）で各2回走らせた結果、low側は35,259 / 35,228トークンでツール呼び出し1回に固定、未指定側は43,834 / 43,342トークンでツール呼び出し3回と6回。群内のばらつき0.09% に対して群間差23%。**`model`もfork先へ伝播する** — ただしこちらは実測ではなく公式が明記した仕様で、fork時は「スキル有効中のモデル」ではなく「fork先サブエージェントのモデル」を設定する。したがって`model`をforkに効かせる設計は正当であり、「未検証の仮定」として指摘しない

## フロントマターセキュリティ

- 全フィールドにXMLアングルブラケット (< >) 禁止（システムプロンプトに注入される）
- YAML内でのコード実行禁止
- `allowed-tools`は**アクセス制限ではない**。公式は "It does not restrict which tools are available: every tool remains callable" と明記しており、スキルを起動したターンの間だけ承認プロンプトを省く事前承認にすぎない。範囲は手順が実際に使うものに絞る
- `allowed-tools`の区切りは**ホストで違う**。Claude Codeは空白・カンマ・YAMLリストを受けるが、Agent Skills仕様は**空白区切りのみ**を規定し、しかも`(Experimental)`扱い。カンマ区切りはClaude Codeでは正当だが、他ツールへ持ち出すなら空白区切りにする
- ツールを実際に使用プールから外すのは`disallowed-tools`。読み取り専用の監査・レビュー系スキルでは編集ツールを外す。ただし **`context: fork`のスキルでは機構としての保証にならない**: fork先へ伝播するかは公式に明記がなく、実測1件では伝播していなかった（`disallowed-tools: Edit, Write, NotebookEdit`を持つforkスキルのサブエージェントに`Edit` `Write`が渡っていた）。forkスキルで「編集できないことを保証している」と書かないこと。機構で禁じたいなら`settings.json`のdenyルールを使う
- `disallowed-tools`はdenyルールと同様、**他のツールが残っている限り`EndConversation`を外せない**
- プロジェクトの`.claude/skills/`に置かれたスキルの`allowed-tools`は、そのフォルダを信頼した時点で有効になる。**スキルは自分自身に広いツール権限を与えられる**ので、リポジトリを信頼する前に読む
- **`Write` / `NotebookEdit` / `Glob` にパスを添えた指定は受け付けられるが一度も参照されない**（起動時に警告が出るだけ。`--allowedTools`経由の`Glob`のみ例外）。同様に、ツールの主要フィールドを名前で書く形（`Bash(command:rm *)`等）も無視されて警告になる。**「範囲が広すぎるからパスで絞れ」と指摘するときは、この形を提案しない** — 直したつもりで静かに空振りする。ファイルパスで絞れるのは`Edit(<path>)` / `Read(<path>)`。加えて、セッション固有のスクラッチパッドのように**起動時にパスが確定しない**書き込み先は原理的に絞れないので、裸の`Write`が正しい設計になることがある

## 構造ルール

- ファイル名は厳密に`SKILL.md`（大文字小文字区別）
- フォルダはkebab-case
- 500行以内（詳細ドキュメントはreferences/ へ）
- 5000語以内推奨
- スキルフォルダ内にREADME.md不要（※ 公式に明文の根拠はない本リポジトリの方針）
- サポートファイルは相対リンクで参照
- パス区切りは`/`。Windows形式（`scripts\helper.py`）はUnixで壊れる
- ファイル名は中身が分かるものにする（`form_validation_rules.md`であって`doc2.md`ではない）

## 段階的開示

- レベル1（フロントマター）: ~100トークン、起動時にロード
- レベル2（SKILL.md本文）: < 5000トークン、アクティベーション時にロード
- レベル3（references/scripts/assets）: オンデマンドでロード
- **参照はSKILL.mdから1階層まで**。参照ファイルがさらに別ファイルを参照すると、Claudeは`head`などで部分的に読んで不完全な情報で進む
- **100行超の参照ファイルには先頭に目次**を置く。部分読みされても全体像が見える
- 参照されていないバンドルファイルは、不要か案内が足りていない
- スクリプトは「実行する」のか「参考として読む」のかを明示する。ほとんどの場合は実行

## コンテンツガイドライン

- **時限情報を書かない**。「YYYY-MM-DD更新」「N月以前は旧API」は放置すると誤りになる。過去の経緯は「旧パターン」節に隔離する。バージョン番号や更新日をフロントマターに持たせるのも同じ問題
- **用語を一貫させる**。同じ対象を複数の語で呼ばない
- **選択肢を並べない**。既定を1つ示し、逸脱条件を添える
- **Claudeが既に知っていることを書かない**。「この段落はトークンコストに見合うか」を各行に問う
- 例は具体的に。抽象的なルールの列挙より、入出力の対を見せる方が効く
- 壊れやすい手順は自由度を下げ（正確なコマンドを1つ）、判断が要る手順は自由度を上げる（方針だけ渡す）
- MCPツールは完全修飾名で書く

## Description予算

- 全スキルのdescriptionはコンテキストウィンドウの ~1% を共有（`skillListingBudgetFraction`の既定0.01）
- `SLASH_COMMAND_TOOL_CHAR_BUDGET`環境変数で固定文字数に上書き可能
- 予算超過時は、**呼び出し頻度の低いスキルからdescriptionが落とされる**（名前は常に残る）
- `/doctor`でlistingのコンテキストコストと寄与の大きいスキルが分かる。`/context`のSkills行は予算適用後のサイズ
- 予算を空けるには`skillOverrides`で低優先度のスキルを`"name-only"`にする。値は4種で、`"on"`（既定。`skillOverrides`に無いスキルもこれ扱い） / `"name-only"`（名前だけ残しdescriptionを落とす） / `"user-invocable-only"`（`/`メニューから隠すが名前指定では呼べる。メニュー上の表示は`user-only`） / `"off"`（完全に無効化。v2.1.199以降はRemote ControlとAgent SDKへ広告されるコマンド一覧からも消える）
- `disable-model-invocation: true` = 予算コスト0（リストから除外）

## 文字列置換

- `$ARGUMENTS`, `$ARGUMENTS[N]`, `$N`, `$name`（`arguments`で宣言した名前）
- **`$ARGUMENTS`が本文に無くても引数は失われない。**Claude Codeがスキル内容の末尾に`ARGUMENTS: <value>`を追記する。したがって「`argument-hint`を宣言しているのに本文が`$ARGUMENTS`を消費していない」は**破綻ではない** — 指摘するならLOW（追記位置が本文末尾なので、引数を使う手順から遠いと結び付きが弱い）
- `${CLAUDE_SESSION_ID}`, `${CLAUDE_EFFORT}`, `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`
- `${CLAUDE_PLUGIN_ROOT}`（プラグインのインストール先）と`${CLAUDE_PLUGIN_DATA}`（更新をまたいで残る永続データ領域）は**プラグインスキルでのみ置換される**。プラグインでないスキルで使っても展開されないので、リテラルのまま残ることになる
- `` !`command` ``で動的コンテキスト注入（Claudeが見る前に実行され、出力がplaceholderを置き換える）
- `${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}`が展開されるのは **SKILL.md本文と`allowed-tools`のBashルールのみ**。referenceファイル内では展開されない。プラグインスキルの`${CLAUDE_PLUGIN_ROOT}` / `${CLAUDE_PLUGIN_DATA}`も同じ2箇所。**両方に同じ変数を使うと、同梱スクリプトを承認プロンプトなしで実行できる**

## スキル内容のライフサイクル

- 起動すると、レンダリング済みのSKILL.mdが1通のメッセージとして会話に入り、**セッション中ずっと残る**。Claude Codeは後続ターンでファイルを読み直さない
- したがって、タスク全体に効かせたい指示は**一度きりの手順ではなく常設の指示として書く**
- 同じ内容で再起動すると「既にロード済み」と注記されるだけ（引数や動的コンテキストが変われば全文が再追加される）
- 自動コンパクション後は、各スキルの最新起動分が先頭5,000トークンまで再添付される（合計25,000トークンの共有予算、最近起動した順）

## 静的監査では測れないもの

フロントマターと構造の検査は、**スキルが意図どおり働くことを証明しない**。公式は2つを別々に測ることを求めている:

1. 発火すべきプロンプトで発火するか
2. 発火したときの出力が期待どおりか

どちらもベースライン比較で測る。現実的なプロンプトを数本用意し、スキルを有効にした新規セッションと無効にしたセッションで走らせて比べる。新規セッションであることが重要で、スキルを書いたときの文脈が残っていると指示の欠落が隠れる。

`skill-creator`プラグイン（`/plugin install skill-creator@claude-plugins-official`）がこのループを自動化する: テストケースを`evals/evals.json`に保存し、ケースごとに独立したsubagentで走らせ、with/withoutのパス率・トークン・時間を比較し、版間のA/Bとdescriptionのトリガー率測定も行う。
