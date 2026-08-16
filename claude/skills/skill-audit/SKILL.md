---
name: skill-audit
description: >
  SKILL.mdファイルをAnthropic公式ガイドラインとAgent Skillsオープン標準に
  基づいて監査する。検査するのは、フロントマター準拠（name 1-64文字kebab-case
  連続ハイフン禁止、description 1-1024文字WHAT+WHEN含む三人称、XMLブラケット禁止、
  予約プレフィックス禁止）、フロントマターの整合性（fork前提フィールドの空振り、
  自動呼び出し元との衝突、model/effortの値）、構造（SKILL.md正確な命名、フォルダ
  kebab-case、500行以内）、段階的開示（参照は1階層まで、100行超の参照ファイルに目次）、
  ベストプラクティス（実行可能な指示、時限情報の排除、用語の一貫性、例示、否定トリガー）、
  セキュリティ（事前承認の範囲、埋め込みシークレット禁止）。深刻度別の指摘を出し、
  --fixで修正案を提示。スキル公開前の監査、プラグイン品質チェック、ガイドライン
  更新後の確認に使用。コードレビューには使わない（コードレビューツールを使用）。
  CLAUDE.mdレビューには使わない（/claude-md-auditを使用）。
when_to_use: >
  「スキルをレビューして」「SKILL.mdをチェック」「スキルが発火しない」と言われたとき。SKILL.mdを書いた直後、スキルを配布・公開する前。
argument-hint: "[skill-path or --all] [--fix]"
allowed-tools: Read, Glob, Grep, WebFetch(domain:code.claude.com), WebFetch(domain:platform.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /skill-audit — スキル品質監査ツール

公式ガイドラインに基づいてスキルを監査する。自己更新型: 毎回最新のベストプラクティスを取得する。

## フェーズ0: 知識更新（必ず最初に実行）

最新のスキルガイドラインを以下の公式ソースから取得:

1. **WebFetch** `https://code.claude.com/docs/en/skills`プロンプト:
   「全スキルフロントマターフィールドの表（必須/任意、既定値、許容値）、フィールド間の
   依存関係、コマンド名の決まり方、スキル内容のライフサイクル、descriptionが切り詰め
   られる条件を抽出」

2. **WebFetch** `https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices`
   プロンプト:
   「descriptionの書き方、命名規約、段階的開示のパターン、参照ファイルの構成ルール、
   コンテンツガイドライン、アンチパターン、末尾のChecklist for effective Skillsを
   そのまま抽出」

   Claude Code側の`best-practices`ページ（`code.claude.com/docs/en/best-practices`）には
   スキルのauthoringルールは載っていない。**そちらで代用しないこと** — 取得できたつもりで
   中身が空になる。

3. 取得したルールをベースライン [checklist.md](checklist.md) とマージ。
   取得ドキュメントにチェックリストにない新ルールがあれば**新しい方を使用**し、レポートに
   「今回の実行で新たに適用したルール」として列挙する（チェックリストの更新漏れが見える）。

## フェーズ1: スキル検出

`$ARGUMENTS`を解析:
- `SKILL.md`直下を指すパス、またはその1つ上のディレクトリ(`<dir>/SKILL.md`が存在する) → そのスキル1つだけをレビュー
- `SKILL.md`を持たないディレクトリ(1階層下に複数の`*/SKILL.md`がある) → そのディレクトリ配下の全スキルをスキャン(`<dir>/*/SKILL.md`)。`.claude/skills/`以外の任意のディレクトリでも同じ扱いにする(例: `skill-audit claude/skills/`、`skill-audit claude/scheduled-tasks/`)
- `--all` → スキャン: `.claude/skills/*/SKILL.md`, `claude/skills/*/SKILL.md`, `~/.claude/skills/*/SKILL.md`
- 引数なし → カレントプロジェクトの`.claude/skills/`と`claude/skills/`のうち存在する方

※ `claude/`(ドットなし)も見るのは、設定の実体を`claude/`に置いて`~/.claude/`からsymlinkする
構成があるため。片側だけだと、呼び出し元が明示パスを渡し損ねた実行が黙って0件で終わる。

## フェーズ2: 各スキルの評価

[checklist.md](checklist.md) のチェックリストを読み込み、全項目を評価。

**下の表は最低ラインであって、探索の範囲ではない。** 表を埋め終わったら、表に無い観点で欠陥を探すこと。特に次の2つは表の形では書けないので、毎回自分で問う:

- **フロントマターの宣言と本文の手順が噛み合っているか。** `allowed-tools`に本文が使うツールが無い、手順が参照するファイルの中身が空、といった類。表の項目には現れない。ただし**「`argument-hint`を宣言したのに本文が`$ARGUMENTS`を消費していない」は破綻ではない** — 引数は末尾に`ARGUMENTS: <value>`として追記されるので失われない（[checklist.md](checklist.md)「文字列置換」）。挙げるならLOWに留める
- **本文の主張が事実として正しいか。** 「〜は設計上ありえない」「〜が保証される」と書いてあるなら、その保証が実際に成立するか確かめる。成立しない保証は、保証が無いより悪い

表に無い観点で見つけたものは、`G+`のように独自の番号を付けて報告し、レポート末尾の「今回の実行で新たに適用したルール」にも挙げること（次回のchecklist.md更新の材料になる）。

### A. フロントマター準拠（CRITICAL）

| # | チェック | ルール |
|---|---------|-------|
| A1 | nameがあればkebab-case | `^[a-z0-9]([a-z0-9-]*[a-z0-9])?$`、`--`禁止、1-64文字。**nameの欠落をCRITICAL扱いしない** — Claude Codeでは任意で、省略時はディレクトリ名が使われる。personal/project skillでは表示ラベルにしか効かず、コマンド名はディレクトリ名から決まるので「フォルダ名と一致」も要求しない（plugin skillとAgent Skills仕様での扱いは [checklist.md](checklist.md) を参照） |
| A2 | description存在 | 空でない、string型（YAMLリストではない） |
| A3 | 全フロントマターフィールドにXMLアングルブラケットなし | `<` `>`禁止（セキュリティ: フロントマターはシステムプロンプトに注入される） |
| A4 | 予約語なし | nameに "claude" または "anthropic" を**含む**（先頭に限らない）と予約語違反。**ただし深刻度は配布経路で決まる** — spec外フィールド（`when_to_use` / `argument-hint` / `context` / `disallowed-tools`等）を使っているスキルはclaude.ai upload / Skills APIの経路にそもそも載れないので、CRITICALではなくLOWの申し送りにする。判定表は [checklist.md](checklist.md) |

### B. Description品質（HIGH）

| # | チェック | ルール |
|---|---------|-------|
| B1 | WHATを含む | 最初の文がアクションを説明 |
| B2 | WHENを含む | トリガーフレーズ: 「〜の時に使用」、ユーザーが言いそうなタスク |
| B3 | 1024文字以内 | Agent Skills仕様の上限（Claude Codeのlistingはdescription + when_to_use合算1,536文字で切り詰め）。**主要ユースケースを先頭に置く** — 切り詰めは末尾から起きる |
| B4 | 具体的かつ実行可能 | 曖昧な表現は不可（「プロジェクトを支援」= 不合格） |
| B5 | 三人称で書かれている | 公式はWarningとして明記（descriptionはシステムプロンプトに注入されるため、視点が混ざると発火判定が狂う）。「〜します」「I can help you...」「You can use this to...」は不合格、「〜する」「Processes Excel files」は合格 |

### C. 構造（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| C1 | SKILL.md正確なファイル名 | CRITICAL | 大文字小文字区別 |
| C2 | フォルダ名kebab-case | CRITICAL | A1と同形式 |
| C3 | 500行以内 | MEDIUM | 詳細ドキュメントはreferences/ へ |
| C4 | スキルフォルダ内にREADME.mdなし | LOW | ドキュメントはSKILL.md or references/。※ 公式に明文の根拠はない本リポジトリの方針。他人のスキルを監査するときは指摘に添えて「方針差」と明示する |

### D. 段階的開示（MEDIUM）

| # | チェック | ルール |
|---|---------|-------|
| D1 | 200行超のスキルはサポートファイルを使用 | scripts/, references/, examples/ |
| D2 | サポートファイルがSKILL.mdから参照されている | 相対パスのリンク。逆に、**参照されていないバンドルファイル**は不要か、SKILL.mdでの案内が足りていない |
| D3 | SKILL.mdはコア指示に集中 | リファレンス資料は別ファイル |
| D4 | 参照はSKILL.mdから1階層まで | 参照ファイルがさらに別ファイルを参照していると、Claudeは`head`などで部分的に読んで不完全な情報で進む。全参照をSKILL.mdから直リンクする |
| D5 | 100行超の参照ファイルに目次 | 部分読みされても全体像が見えるよう、先頭にContentsを置く |

### E. ベストプラクティス（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| E1 | 実行可能な指示 | MEDIUM | 「Xを実行」であって「検証してください」ではない |
| E2 | エラーハンドリングの記載 | MEDIUM | トラブルシューティングセクション（2項目以上） |
| E3 | 例の提供 | LOW | 1つ以上の使用例セクション |
| E4 | 否定トリガー | LOW | descriptionに「Xには使わない — Yを使用」 |
| E5 | 時限情報なし | MEDIUM | 「YYYY-MM-DD更新」「N月以前は旧API」のような、放置すると誤りになる記述。過去の経緯は「旧パターン」節に隔離する。バージョン番号や更新日をフロントマターに書くのも同じ問題 |
| E6 | 用語が一貫している | LOW | 同じ対象を複数の語で呼んでいないか（「フィールド」と「項目」、「取得」と「フェッチ」の混在） |
| E7 | 選択肢を並べていない | LOW | 「AでもBでもCでもよい」ではなく既定を1つ示し、逸脱条件を添える |
| E8 | パス区切りが`/` | LOW | `scripts\helper.py`のようなWindows形式はUnix環境で壊れる |

### F. セキュリティ（混合）

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| F1 | allowed-toolsの事前承認が広すぎない | MEDIUM | `allowed-tools`は**制限ではない**（公式: "It does not restrict which tools are available: every tool remains callable"）。起動ターン中だけ承認を省く指定なので、範囲は手順が実際に使うものに絞る。ツールをプールから外したいなら`disallowed-tools` |
| F2 | コンテンツにシークレットなし | CRITICAL | APIキー、トークン、パスワード禁止 |

### G. フロントマターの整合性（混合）

フィールド単体は妥当でも、組み合わせが噛み合っていないと**エラーを出さずに静かに空振りする**。構文チェックでは捕まらないので独立した観点として見る。

| # | チェック | 重要度 | ルール |
|---|---------|--------|-------|
| G1 | `background` / `agent`は`context: fork`とセット | HIGH | どちらもfork時のみ有効。forkでないスキルに書いても無視される |
| G2 | `context: fork`のスキルに実行可能な指示がある | HIGH | 公式がWarningとして明記。「このAPI規約に従え」のような参照系の内容をforkすると、サブエージェントは指針だけ受け取ってタスクがなく、意味のある出力を返さずに終わる |
| G3 | 自動呼び出し元があるスキルに`disable-model-invocation` / `paths`が付いていない | HIGH | 前者はClaudeから不可視にするため、スケジュールされたタスクや他スキルからの呼び出しごと止める（公式に「スケジュールされたタスクがそのスキルをプロンプトとして発火したときも実行を止める」と明記）。しかも**そのときdescriptionはコンテキストに載らない**ので、トリガーフレーズを書いても文字列として無効になる。後者は自動ロード条件を絞る。どちらも**空振りしてもエラーにならず、静かに指摘ゼロになる**。呼び出し元があるかは実際にgrepして確かめる |
| G7 | 呼び出し元の実行環境でスキルが探索される | HIGH | Cowork / cloud session（Routinesを含む）は**`~/.claude/skills/`を読まない**。読むのは (a) claude.aiアカウントで有効化したスキル（セッション開始時に同期）、(b) cloud sessionのみ追加で、クローンしたリポジトリの`.claude/skills/`。ユーザーレベルにしか置いていないスキルをcloud routineから呼ぶとnot foundになる（Desktop scheduled taskはローカル実行なので読む）。**回避策を挙げるときは「claude.aiで有効化」の経路に潜む制約まで書く**（[checklist.md](checklist.md)「スキルの探索場所」） |
| G4 | `model` / `effort`の値が有効 | MEDIUM | `model`は`/model`と同じ値または`inherit`、`effort`は`low`/`medium`/`high`/`xhigh`/`max`（利用可能な段はモデル依存）。どちらも`context: fork`のfork先に**伝播する** — `effort`は本リポジトリの実測、`model`は公式が明記した仕様（fork時は「スキル有効中のモデル」ではなくfork先サブエージェントのモデルを設定する）。詳細は [checklist.md](checklist.md)。**`model`をforkに効かせる設計を「未検証の仮定」として指摘しない** |
| G5 | forkのツールセットで手順が成立する | HIGH | スキルの`context: fork`は**通常のagent type** として走るため、公式が「会話をフォークするsubagent」だけに与えているフィルタ免除の対象外。2段のフィルタがかかる。**(a) 前景・背景を問わず全subagentから除去**: `AskUserQuestion` `EndConversation` `EnterPlanMode` `ScheduleWakeup` `TaskOutput` `WaitForMcpServers` `Workflow`（`ExitPlanMode`は`permissionMode: plan`のときだけ残る）。これらに依存する手順は **`background: false`にしても復活しない** — fork自体を諦める。**(b) 背景実行時のみ**、組み込みツールが`Read` `Grep` `Glob` `Bash` `PowerShell` `Edit` `Write` `NotebookEdit` `WebFetch` `WebSearch` `TodoWrite` `Skill` `ToolSearch` `EnterWorktree` `ExitWorktree` `Monitor` `TaskStop` `SendMessage` `Artifact`とMCPツールに絞られる。`Agent`と`ExitPlanMode`はここでも例外で (a) の条件に従うので、**`Agent`は背景forkでも使える**（深さ上限内なら）。この一覧に無いツール（`LSP`、`Task*`系など）に依存するなら`background: false`が必要。除去はエラーを出さず、`tools`が空に解決されたときだけ起動に失敗する |
| G6 | ツール制限を「保証」と書いていない | **HIGH** | `allowed-tools` / `disallowed-tools`が`context: fork`のfork先に伝播するかは公式に明記がなく、**本リポジトリでの実測2件はどちらも伝播していなかった**。(1) `disallowed-tools: Edit, Write, NotebookEdit`を持つforkスキルのサブエージェントに`Edit` `Write`が渡っていた。(2) `allowed-tools`に`Bash`を持たない`permissions-audit`のサブエージェントが`curl` `rg` `printf >`を実行し、**deny済みの`.env`を読んでネットワークへ送信した**（ハーネスがData Exfiltrationとして警告）。**片方向ではなく両方のフィールドが空振りする。**forkスキルの本文が「〜できないことを設計で保証している」と書いていたら指摘する。機構で禁じたいなら`settings.json`のdenyルールが要る。forkでないスキルなら素直に効く |
| **G8** | **危険な操作を本文で禁じているか（forkスキルのみ）** | **HIGH** | G6のとおりフロントマターは効かないので、**本文だけが唯一効く層**になる。監査・検証系のforkスキルが「穴の実在を、その穴を実際に使って示す」余地を残していないか見る。実測の2件目はこれが無かったために起きた。境界を本文の冒頭に置いているか、置いていなければ指摘する |

## フェーズ3: 指摘とレポート

**全項目を評価し、不合格を漏れなく出す。** 深刻度が低いからといって報告を省かない — 何を直すかの判断は次の節でやる別の仕事であり、ここで抑制すると実在する指摘が消える。

出すのは**深刻度別の件数と指摘そのもの**で、独自の合計点は出さない。点数の重み付けは呼び出し元（`claude-docs-deep-audit`のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に2つの点数が付く。該当しない項目はN/Aとし、件数に数えない。

※ 呼び出し元のスコアカードの式にはCRITICALの項がない。CRITICALを出したときは、件数内訳に加えて**レポート冒頭で名指しする**（集計に埋もれさせない）。

指摘を出し終えたら、`claude/rules/code-review-triage.md`の基準で2つに分ける:

- **直す** — 発火しない・空振りする・誤った出力になる、明示された仕様に反する、シークレット混入
- **見送り** — 設計の好み、網羅性の不足、スタイル。**棄却したことと理由を残す**（黙って落とさない）

### 出力形式

```
## スキル監査: {name}

**指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**（N/A {n} 件は対象外）
{CRITICAL があれば: **CRITICAL: <一行>**}

| # | チェック | 結果 | 根拠 |
|---|---------|------|------|
| A1 | name kebab-case | OK/NG/N-A | "my-skill" |
...

### 直す
1. [CRITICAL] description (行 N) — <何が壊れるか>

### 見送り
1. [LOW] C4 README.md — <棄却理由>

### 今回の実行で新たに適用したルール
- <取得ドキュメントにあり checklist.md に無かったもの。なければ「なし」>

### サマリー (--all)
| スキル | CRITICAL | HIGH | MEDIUM | LOW | 直す件数 |
|--------|----------|------|--------|-----|---------|
```

### この監査で測れないこと（レポートに必ず添える）

フロントマターと構造の静的検査でしかないので、**スキルが意図どおり働くかは判定していない**。公式は「発火したことは、意図どおり動いた証明にはならない」として、2つを別々に測ることを求めている: 発火すべきプロンプトで発火するか、発火したときの出力が期待どおりか。

**このスキル自身のevalは [evals/](evals/evals.json) にある。** 既知の欠陥を仕込んだfixture 2つと、それに対応する正解セット（negativeケースを含む）が入っている。回し方と過去の測定結果、踏みやすい罠は [evals/how-to-run.md](evals/how-to-run.md) にまとめてある。他のスキルを測るときも同じ手順が使える。

`skill-creator`プラグイン（`/plugin install skill-creator@claude-plugins-official`）は同じ比較ループと、descriptionのトリガー率測定・版間のA/Bを自動化する。

レポート末尾に「静的監査のみ。発火率と出力品質は未検証」と明記する。

## フェーズ4: 修正案の提示 (--fix)

フロントマターの問題について**修正案の提示のみ**行う。適用はユーザーが別途指示する。

このスキルのフロントマターには`disallowed-tools: Edit, Write, NotebookEdit`があるが、**それを機構としての保証と考えないこと** — `context: fork`のfork先へ伝播するかは公式に明記がなく、実測では伝播していなかった（G6）。提示に留めるのはこの指示によるものである。
- A3: argument-hintから`<` `>`を除去する案
- B2: 追加するトリガーフレーズの案
- G1/G3/G5: 噛み合っていないフィールドの組み合わせと、どちらを直すべきか

指示やセマンティックコンテンツの変更は提案に含めない。

## 使用例

ユーザー: `/skill-audit --all`

```
## スキル監査サマリー

| スキル | CRITICAL | HIGH | MEDIUM | LOW | 直す件数 |
|--------|----------|------|--------|-----|---------|
| deploy | 0 | 0 | 0 | 1 | 0 |
| review | 0 | 1 | 1 | 0 | 1 |
| my-tool | 1 | 1 | 0 | 0 | 2 |

**CRITICAL: my-tool の argument-hint にアングルブラケット**

my-tool — 直す:
1. [CRITICAL] A3: argument-hint に "<url>" — フロントマターはシステムプロンプトに注入される
2. [HIGH] G5: 手順が `LSP` に依存しているが `background: false` がない — 背景 fork では
   第 2 フィルタで `LSP` が取り上げられ、エラーも出ずに手順が空振りする

review — 見送り:
1. [MEDIUM] E6: 「フィールド」と「項目」の混在 — 読解に支障がなく、correctness に効かない

静的監査のみ。発火率と出力品質は未検証。
```

## トラブルシューティング

- **WebFetch失敗**: [checklist.md](checklist.md) にフォールバックする。ただしこれは**書いた時点のスナップショット**であって公式の現行仕様ではない。フロントマターのフィールドは追加され続けるので、チェックリストに載っていない書き方を **INVALIDと断定しない** — 「checklist.mdに無いが一次ソース未確認」として報告し、判断をユーザーに委ねる。断定してよいのは公式ドキュメントを取得できたときだけ。レポートには「一次ソースを取得できず、ベースラインで代用した」と明記する
- **スキルが見つからない**: パスを確認。`--all`でプロジェクトとユーザーの両方をスキャン
- **フロントマターが読めない / 空に見える**: YAMLが壊れているとClaude Codeは本文だけをメタデータ空でロードするため、`/skill-name`は動くのにdescriptionが効かない。`--debug`でパースエラーが出る
