# スキル監査ベースラインチェックリスト

これは**書いた時点のスナップショット**である。SKILL.md のフェーズ 0 で一次ソースを取得できたときは、そちらを優先する。ここに無い書き方を INVALID と断定しない。

## Contents

- Name ルール / 命名規約
- Description ルール
- その他のフロントマターフィールド
- フロントマターの整合性（噛み合わせ）
- フロントマターセキュリティ
- 構造ルール
- 段階的開示
- コンテンツガイドライン
- Description 予算
- 文字列置換
- スキル内容のライフサイクル
- 静的監査では測れないもの

公式ソース（実行時に最新版を取得）:

- <https://code.claude.com/docs/en/skills> — Claude Code のフロントマター仕様と実行モデル
- <https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices> — authoring のベストプラクティスと公式チェックリスト
- <https://agentskills.io/specification> — Agent Skills オープン標準（`skills-ref validate ./my-skill` が仕様準拠を機械検証する）
- <https://github.com/anthropics/skills> — 公式サンプル

※ `code.claude.com/docs/en/best-practices` にスキルの authoring ルールは載っていない。上記 2 番目と混同しない。

## Name ルール

- Claude Code では任意（listing に出る表示名。コマンド名はディレクトリ名から決まり、plugin skill のみ `name` がコマンド末尾セグメントを上書き）。Agent Skills 仕様では必須
- 1-64 文字
- 小文字、数字、ハイフンのみ
- 親ディレクトリ名と一致
- 先頭/末尾のハイフン禁止
- 連続ハイフン (`--`) 禁止。**`^[a-z0-9]([a-z0-9-]*[a-z0-9])?$` では検出できない** — `my--broken-skill` はこの式にマッチする（`m` + `y--broken-skil` + `l`）。文字種と先頭末尾はこの式で見て、連続ハイフンは `--` の部分一致で別に判定する
- 予約語禁止: "claude", "anthropic"。公式は "Cannot contain **reserved words**" であって「先頭が」ではない。`claude-md-audit` のように**語の途中や末尾に含む場合も違反**

**A4 の深刻度は配布経路で決まる。**この検証を実際に走らせるのは spec 側であって Claude Code ではない。

| 経路 | A4 違反の結果 |
|---|---|
| Claude Code の personal / project skill | **何も起きない。**`name` は listing の表示名にすぎず、コマンド名はディレクトリ名から決まる |
| claude.ai へのアップロード / Skills API / `package_skill.py` | **hard error** |
| Cowork・cloud session（routines 含む）で **personal skill** として有効化 | 上と同じ（内部で claude.ai へアップロードされる） |
| cloud session でリポジトリの `.claude/skills/` にコミット | **spec 検証を通らない。**A4 は効かない |

**判定の前に、そのスキルが spec 検証経路に載りうるかを確かめる。**`when_to_use` / `argument-hint` /
`context` / `disallowed-tools` など **spec 外フィールドを 1 つでも使っていれば、その経路には
そもそも載れない**（`Unexpected key(s) in SKILL.md frontmatter` で先に落ちる）。この場合の A4 は
CRITICAL ではなく、「spec 経路に載せる予定が立った時点で改名が要る」という LOW の申し送りにする。
逆に spec 準拠のフィールドだけで書かれたスキルなら CRITICAL のままでよい。

### 命名規約

- 公式の推奨は **gerund 形**（`processing-pdfs`, `analyzing-spreadsheets`）。名詞句（`pdf-processing`）や動詞形（`process-pdfs`）も許容
- 避ける: 曖昧な名前（`helper`, `utils`, `tools`）、汎用すぎる名前（`documents`, `data`）、コレクション内での命名の不統一
- ※ 推奨であって必須ではない。既存スキル群が別の規約で揃っているなら、統一されている方を優先する

## Description ルール

- 必須フィールド（Claude Code では推奨、Agent Skills 仕様では必須）。**省略すると markdown 本文の最初の段落が description として使われる**ので、Claude Code では「無い」こと自体を CRITICAL にしない — その段落が発火判定に耐えるかで評価する
- 1-1024 文字（Agent Skills 仕様の上限）。Claude Code の listing では `description` + `when_to_use` の合算が 1,536 文字で切り詰め（`skillListingMaxDescChars` 設定で変更可）
- **主要ユースケースを先頭に置く**。切り詰めは末尾から起きる
- string 型であること（YAML リストではない — 既知のパースバグ）
- 構造: [何をするか] + [いつ使うか] + [主要機能]
- ユーザーが実際に言いそうなトリガーフレーズを含む
- **三人称で書く**（公式 Warning）。description はシステムプロンプトに注入されるので、視点が混ざると発火判定が狂う
- XML アングルブラケット (< >) 禁止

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

全フィールド任意。推奨されるのは `description` のみ。真偽値は `true`/`false` に加え `yes`/`no`/`on`/`off`/`1`/`0` を大小文字問わず受ける（v2.1.218 以降）。

| フィールド | 意味 |
| --- | --- |
| `when_to_use` | いつ使うかの追加コンテキスト（トリガーフレーズ・依頼例）。listing で `description` に連結され、1,536 文字上限に合算 |
| `argument-hint` | 補完時に出る引数のヒント |
| `arguments` | `$name` 置換用の名前付き位置引数。空白区切り文字列か YAML リスト |
| `disable-model-invocation` | `true` で Claude からの自動ロードを止める。**スケジュールされたタスクがそのスキルをプロンプトとして発火したときも実行を止める**（v2.1.196 以降）。subagent へのプリロードも止まる |
| `user-invocable` | `false` で `/` メニューから隠す。Skill ツール経由の呼び出しは止まらない |
| `allowed-tools` | 起動ターン中だけ承認を省く事前承認。次のユーザーメッセージで解除 |
| `disallowed-tools` | スキル有効中に使用プールから除外するツール。次のユーザーメッセージで解除 |
| `model` | スキル有効中のモデル。`/model` と同じ値、または `inherit`。**有効範囲は現ターンの残りだけ**で settings には保存されず、次のプロンプトでセッションのモデルに戻る。組織の `availableModels` allowlist で除外されている値は無視され、セッションのモデルが維持される |
| `effort` | スキル有効中の effort (`low`/`medium`/`high`/`xhigh`/`max`)。既定はセッション継承。機械的な処理を安く回せる |
| `context` | `fork` で独立したサブエージェント文脈として実行 |
| `agent` | `context: fork` 時のサブエージェント種別。省略時は `general-purpose` |
| `background` | `context: fork` 時のみ有効。`false` で起動ターン内に結果を待つ（既定 `true` = バックグラウンド） |
| `hooks` | このスキルのライフサイクルに限定したフック |
| `paths` | glob に一致するファイルを扱っているときだけ自動ロード。rules の `paths` と同形式 |
| `shell` | `` !`command` `` に使うシェル。`bash`（既定）か `powershell` |

Agent Skills 仕様側にあり、Claude Code のフィールド表には出てこないが**書いても正当**なもの（Claude Code は無視するだけ）:

| フィールド | 意味 |
| --- | --- |
| `license` | ライセンス名、または同梱ライセンスファイルへの参照。短く保つことが推奨されている |
| `compatibility` | 1-500 文字。想定プロダクト・必要な system パッケージ・ネットワーク要否などの環境要件。ほとんどのスキルには不要 |
| `metadata` | 任意の文字列キー・値のマップ。仕様の例は `author` と `version`。キー名は衝突を避けて一意寄りにする |

これらを「公式にないフィールド」として指摘しないこと。`metadata.version` は仕様が用意した欄なので、E5（時限情報）の対象にもしない。

## フロントマターの整合性（噛み合わせ）

単体では妥当でも、組み合わせが噛み合わないと**エラーを出さずに静かに空振りする**:

- `background` / `agent` は `context: fork` とセットでのみ有効
- `context: fork` は**実行可能な指示があるスキル専用**（公式 Warning）。規約集のような参照系の内容を fork すると、サブエージェントはタスクを受け取らず、意味のある出力を返さない
- **fork のツールセットは 2 段のフィルタで決まる。** スキルの `context: fork` は通常の agent type として走るので、公式が「会話をフォークする subagent」だけに与えているフィルタ免除の対象外である
  - **第 1 フィルタ（前景・背景を問わず全 subagent）**: `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow` を除去。`ExitPlanMode` は `permissionMode: plan` のときだけ残り、`Agent` は深さ上限に達しているときだけ除去される。**ここで消えるものは `background: false` にしても戻らない** — 特に `AskUserQuestion` に依存する手順は fork にできない
  - **第 2 フィルタ（背景実行時のみ）**: 組み込みツールが `Read` `Grep` `Glob` `Bash` `PowerShell` `Edit` `Write` `NotebookEdit` `WebFetch` `WebSearch` `TodoWrite` `Skill` `ToolSearch` `EnterWorktree` `ExitWorktree` `Monitor` `TaskStop` `SendMessage` `Artifact` と MCP ツールに絞られる。`Agent` と `ExitPlanMode` は例外で第 1 フィルタの条件に従うため、**`Agent` は背景 fork でも使える**。この一覧に無いツール（`LSP`、`Task*` 系など）に依存する手順は `background: false` が要る
  - 除去はエラーを出さない。`tools` が空に解決されたときだけ起動に失敗する
  - **`background: false` を書かなくても前景で待つケースが 4 つある**: 非対話モード（`-p` / Agent SDK）、`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`（バックグラウンド機能ごと無効化されるため fork も同期実行になる）、同一スキルの多重起動、スケジュールされたタスクがそのスキルをプロンプトとして発火したとき。**これらの経路では第 2 フィルタがかからない**ので、fork のツール成立性を「背景前提」で一律に判定しないこと
  - `context: fork` のスキルは **CLAUDE.md も読み込む**（`agent` が `Explore` / `Plan` のときを除く）
  - 会話をフォークする subagent では `Agent` は一覧に残るが、呼ぶとエラーを返す（除去ではない）
- `disable-model-invocation: true` と `paths` は、スケジュールされたルーティンや他スキルが呼び出す構成では使えない。空振りしてもエラーにならず静かに指摘ゼロになる
- **スキルの探索場所は実行環境で違う。** cloud session（Routines）は**クローンしたリポジトリの `.claude/skills/` しか読まず、`~/.claude/skills/` を読まない**。ユーザーレベルにしか置いていないスキルは cloud routine から not found になる。Desktop scheduled task はローカル実行なので通常どおり読む。`~/.claude/skills/*` をリポジトリへの symlink で運用していて `.claude/skills/` が無い構成は、cloud routine に載せ替えた瞬間に呼び出しが全滅する
- 背景 fork の編集はセッションのチェックポイント外で起きるので `/rewind` で戻せない
- `context: fork` のとき、スキル側の **`effort` は fork 先に伝播する**（2026-08-01 に実測）。同一プロンプトの fork を `effort: low` と未指定（セッション `xhigh`）で各 2 回走らせた結果、low 側は 35,259 / 35,228 トークンでツール呼び出し 1 回に固定、未指定側は 43,834 / 43,342 トークンでツール呼び出し 3 回と 6 回。群内のばらつき 0.09% に対して群間差 23%。`model` の伝播は未検証

## フロントマターセキュリティ

- 全フィールドに XML アングルブラケット (< >) 禁止（システムプロンプトに注入される）
- YAML 内でのコード実行禁止
- `allowed-tools` は**アクセス制限ではない**。公式は "It does not restrict which tools are available: every tool remains callable" と明記しており、スキルを起動したターンの間だけ承認プロンプトを省く事前承認にすぎない。範囲は手順が実際に使うものに絞る
- `allowed-tools` の区切りは**ホストで違う**。Claude Code は空白・カンマ・YAML リストを受けるが、Agent Skills 仕様は**空白区切りのみ**を規定し、しかも `(Experimental)` 扱い。カンマ区切りは Claude Code では正当だが、他ツールへ持ち出すなら空白区切りにする
- ツールを実際に使用プールから外すのは `disallowed-tools`。読み取り専用の監査・レビュー系スキルでは編集ツールを外す。ただし **`context: fork` のスキルでは機構としての保証にならない**: fork 先へ伝播するかは公式に明記がなく、実測 1 件では伝播していなかった（`disallowed-tools: Edit, Write, NotebookEdit` を持つ fork スキルのサブエージェントに `Edit` `Write` が渡っていた）。fork スキルで「編集できないことを保証している」と書かないこと。機構で禁じたいなら `settings.json` の deny ルールを使う
- `disallowed-tools` は deny ルールと同様、**他のツールが残っている限り `EndConversation` を外せない**
- プロジェクトの `.claude/skills/` に置かれたスキルの `allowed-tools` は、そのフォルダを信頼した時点で有効になる。**スキルは自分自身に広いツール権限を与えられる**ので、リポジトリを信頼する前に読む

## 構造ルール

- ファイル名は厳密に `SKILL.md`（大文字小文字区別）
- フォルダは kebab-case
- 500 行以内（詳細ドキュメントは references/ へ）
- 5000 語以内推奨
- スキルフォルダ内に README.md 不要（※ 公式に明文の根拠はない本リポジトリの方針）
- サポートファイルは相対リンクで参照
- パス区切りは `/`。Windows 形式（`scripts\helper.py`）は Unix で壊れる
- ファイル名は中身が分かるものにする（`form_validation_rules.md` であって `doc2.md` ではない）

## 段階的開示

- レベル 1（フロントマター）: ~100 トークン、起動時にロード
- レベル 2（SKILL.md 本文）: < 5000 トークン、アクティベーション時にロード
- レベル 3（references/scripts/assets）: オンデマンドでロード
- **参照は SKILL.md から 1 階層まで**。参照ファイルがさらに別ファイルを参照すると、Claude は `head` などで部分的に読んで不完全な情報で進む
- **100 行超の参照ファイルには先頭に目次**を置く。部分読みされても全体像が見える
- 参照されていないバンドルファイルは、不要か案内が足りていない
- スクリプトは「実行する」のか「参考として読む」のかを明示する。ほとんどの場合は実行

## コンテンツガイドライン

- **時限情報を書かない**。「YYYY-MM-DD 更新」「N 月以前は旧 API」は放置すると誤りになる。過去の経緯は「旧パターン」節に隔離する。バージョン番号や更新日をフロントマターに持たせるのも同じ問題
- **用語を一貫させる**。同じ対象を複数の語で呼ばない
- **選択肢を並べない**。既定を 1 つ示し、逸脱条件を添える
- **Claude が既に知っていることを書かない**。「この段落はトークンコストに見合うか」を各行に問う
- 例は具体的に。抽象的なルールの列挙より、入出力の対を見せる方が効く
- 壊れやすい手順は自由度を下げ（正確なコマンドを 1 つ）、判断が要る手順は自由度を上げる（方針だけ渡す）
- MCP ツールは完全修飾名で書く

## Description 予算

- 全スキルの description はコンテキストウィンドウの ~1% を共有（`skillListingBudgetFraction` の既定 0.01）
- `SLASH_COMMAND_TOOL_CHAR_BUDGET` 環境変数で固定文字数に上書き可能
- 予算超過時は、**呼び出し頻度の低いスキルから description が落とされる**（名前は常に残る）
- `/doctor` で listing のコンテキストコストと寄与の大きいスキルが分かる。`/context` の Skills 行は予算適用後のサイズ
- 予算を空けるには `skillOverrides` で低優先度のスキルを `"name-only"` にする
- `disable-model-invocation: true` = 予算コスト 0（リストから除外）

## 文字列置換

- `$ARGUMENTS`, `$ARGUMENTS[N]`, `$N`, `$name`（`arguments` で宣言した名前）
- **`$ARGUMENTS` が本文に無くても引数は失われない。**Claude Code がスキル内容の末尾に `ARGUMENTS: <value>` を追記する。したがって「`argument-hint` を宣言しているのに本文が `$ARGUMENTS` を消費していない」は**破綻ではない** — 指摘するなら LOW（追記位置が本文末尾なので、引数を使う手順から遠いと結び付きが弱い）
- `${CLAUDE_SESSION_ID}`, `${CLAUDE_EFFORT}`, `${CLAUDE_SKILL_DIR}`, `${CLAUDE_PROJECT_DIR}`
- `` !`command` `` で動的コンテキスト注入（Claude が見る前に実行され、出力が placeholder を置き換える）
- `${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}` が展開されるのは **SKILL.md 本文と `allowed-tools` の Bash ルールのみ**。reference ファイル内では展開されない

## スキル内容のライフサイクル

- 起動すると、レンダリング済みの SKILL.md が 1 通のメッセージとして会話に入り、**セッション中ずっと残る**。Claude Code は後続ターンでファイルを読み直さない
- したがって、タスク全体に効かせたい指示は**一度きりの手順ではなく常設の指示として書く**
- 同じ内容で再起動すると「既にロード済み」と注記されるだけ（引数や動的コンテキストが変われば全文が再追加される）
- 自動コンパクション後は、各スキルの最新起動分が先頭 5,000 トークンまで再添付される（合計 25,000 トークンの共有予算、最近起動した順）

## 静的監査では測れないもの

フロントマターと構造の検査は、**スキルが意図どおり働くことを証明しない**。公式は 2 つを別々に測ることを求めている:

1. 発火すべきプロンプトで発火するか
2. 発火したときの出力が期待どおりか

どちらもベースライン比較で測る。現実的なプロンプトを数本用意し、スキルを有効にした新規セッションと無効にしたセッションで走らせて比べる。新規セッションであることが重要で、スキルを書いたときの文脈が残っていると指示の欠落が隠れる。

`skill-creator` プラグイン（`/plugin install skill-creator@claude-plugins-official`）がこのループを自動化する: テストケースを `evals/evals.json` に保存し、ケースごとに独立した subagent で走らせ、with/without のパス率・トークン・時間を比較し、版間の A/B と description のトリガー率測定も行う。
