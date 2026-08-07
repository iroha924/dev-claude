# 権限監査ベースラインチェックリスト

`/permissions-audit`が評価する項目の実体。SKILL.mdは手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/permissions>、<https://code.claude.com/docs/en/settings>

## Contents

- 評価順（判定の前提）
- 権限の矛盾
- 過剰な許可
- パス構文の落とし穴
- Bashルールの落とし穴
- 入力パラメータで当てるルール
- AgentとCdのルール
- allowが効かないケース
- 危険な機能フラグ
- managed settings専用の封じ込め
- サンドボックス
- CLIフラグとの関係
- 静的監査では測れないもの

## 評価順（判定の前提）

**denyが最優先。**`--allowedTools`でもmanaged settingsのdenyは上書きできない。
逆に`--disallowedTools`はmanaged settingsを超えて**制限を追加**できる。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PC3 | 評価順を理解している | **deny > ask > allow**（最初にマッチしたものが決める）。**ルールの具体性は順序を変えない** — 広いdenyは、より狭いallowに当たる呼び出しも塞ぐ。denyにallowlist例外は書けない | — |
| PC4 | **bareなツール名のdenyと、スコープ付きdenyを区別している** | `Bash`と書くと**ツールごとコンテキストから消え、Claudeはその存在を見ない**。`Bash(rm *)`はツールを残して当該呼び出しだけ止める。**「使えるが呼べない」と「そもそも見えない」は別の状態**で、後者はClaudeが代替手段を探す挙動に変わる | HIGH |

`EndConversation`だけがbare名除去の例外。他のツールが1つでも残っている限りdenyでは除去できず、
askを書いてもプロンプトが出ない。

設定ファイルの優先順位（後のものが強い、ただしdenyは常に勝つ）:

```
~/.claude/settings.json（ユーザー）
.claude/settings.json（プロジェクト・コミット可）
.claude/settings.local.json（ローカル・gitignore）
managed policy settings（組織）
```

## 権限の矛盾

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PC1 | 同一ファイルのallowとdenyに同じパターンがない | denyが勝つが、書いた人の意図が割れている証拠 | CRITICAL |
| PC2 | ファイル間で矛盾していない | プロジェクトがユーザーのdenyをallowしようとしている等（**denyが常に勝つのでallow側が無効**） | CRITICAL |

## 過剰な許可

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| OP1 | `allow`に`Bash(*)`がない | 全シェルコマンドの許可 | HIGH |
| OP2 | スコープなしの`Read`がない | 無制限のファイル読み取り | HIGH |
| OP3 | スコープなしの`Edit`がない | 無制限のファイル変更 | HIGH |
| OP4 | MCPのワイルドカードが**どちらのリストにあるか**で判定を変えている | 下表 | HIGH |

**allowとdenyで意味が正反対になる。**「ワイルドカードだから広すぎる」で一律に処理すると、
allow側は事実と逆の指摘になる。

| 書いた場所 | `mcp__*` / `mcp__*__*`の効果 |
|---|---|
| **allow** | **何も許可しない。**serverセグメントはglob不可で、"An unanchored allow glob ... is skipped with a warning and doesn't auto-approve anything"。指摘は「広すぎる」ではなく**「書いたのに効いていない」** |
| **deny / ask** | **全MCPツールに当たる。**"`mcp__*` matches every MCP tool across all servers"。denyならこれは意図どおりのことが多い |

allowで広げたいならserverをliteralにする（`mcp__github__get_*`）。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| OP5 | ファイル系のdenyを`Edit` / `Read`で書いている | `Write` / `NotebookEdit` / `Glob` / `MultiEdit`にパスルールを書いても**参照されず起動時に警告が出るだけ**。`Edit(docs/**)`が全ファイル編集ツールをカバーする（v2.1.210+） | HIGH |
| OP6 | `Read` denyだけで変更を止めたつもりでいない | `Read` denyは同じパスの`Edit`も塞ぐが（v2.1.208+）、**`Write`と`NotebookEdit`は塞がない**。変更させたくないパスには`Edit` denyも足す | HIGH |

## パス構文の落とし穴

`Read` / `Edit`のパスは **gitignore形式**で、プレフィックスの意味が独特。

| プレフィックス | 意味 |
|---|---|
| `//` | 絶対パス（ファイルシステムのルートから） |
| `~/` | ホームディレクトリ |
| `/` | **設定ソース相対**（絶対パスではない） |
| なし | cwd相対 |

**`/`の解決先は「プロジェクトルート」で固定ではない。**公式は "Path relative to the settings
source" と定義し、**どの設定ファイルに書いたか**で解決先が変わる。

| 定義場所 | `/path`の解決先 |
|---|---|
| `.claude/settings.json` | `<project root>/path` |
| `.claude/settings.local.json` | `<original cwd>/path` |
| `~/.claude/settings.json` | **`~/.claude/path`** |
| `--settings <file>` | `<file のディレクトリ>/path` |

公式が挙げる帰結: `Read(/secrets/**)`を**ユーザー設定に書くと`~/.claude/secrets/**`を塞ぐ**
のであって、プロジェクトの`secrets`ディレクトリは塞がない。ユーザー設定から全プロジェクトに
効かせたいなら`//`か`~/`を使う。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS1 | プレフィックスの意味を取り違えていない | 上表 | HIGH |
| PS2 | **`/Users/x`を絶対パスのつもりで書いていない** | これは**設定ソース相対**。絶対パスは`//Users/x` | HIGH |
| PS2b | **`/`付きルールを、それが書かれた設定ファイルに応じて解決している** | 同じ`Read(/src/**)`でもproject settingsとuser settingsで指す先が違う。**指摘するときは「どこに解決されるか」まで書く** | HIGH |

**PS2は最も多い誤り。**書いた本人は絶対パスのつもりで、実際には存在しないパスを指すため、
denyのつもりのルールが何も守らない。

**指摘の書き方に注意。**「プロジェクトルート相対なので絶対パスではない」はproject settings
でしか正しくない。ユーザー設定の指摘でこう書くと、結論（`//`を使え）は合っていても
解決先の説明が誤りになる。

### 単一セグメントの相対パターンはallowとdeny/askで深さが違う

`Edit(src/**)`のように**ディレクトリが1セグメントだけの相対パターン**は、
ルール種別でマッチする深さが変わる。

| ルール種別 | `Read(secrets/**)`が当たる範囲 |
|---|---|
| **allow** | `<cwd>/secrets`とその配下**だけ**。任意の深さを許したいなら`Edit(**/src/**)`と書く |
| **deny / ask** | cwd配下の**任意の深さ**にある`secrets`ディレクトリ。入れ子のコピーにも当たる |

**これ以外の形は種別で変わらない。**`Edit(/src/**)`と`Edit(src/components/**)`は
アンカー位置だけ、`Edit(**/src/**)`は任意の深さ。ベアのファイル名はgitignore準拠で
任意の深さに当たるので`Read(.env)`と`Read(**/.env)`は等価。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS5 | 単一セグメント相対パターンをルール種別に応じて解釈している | allowの`Edit(src/**)`を「どこのsrcでも」と読むと**過大評価**、denyの`Read(secrets/**)`を「トップレベルだけ」と読むと**過小評価** | HIGH |
| PS6 | **symlinkでのallow / denyの非対称を織り込んでいる** | 判定はリンク自身と解決先の**両方のパス**に対して行われる。**allowは両方一致したときだけ適用**（片方だけならプロンプトへ落ちる）、**denyはどちらか一致すれば適用**。公式の例: `Read(./project/**)`をallow・`Read(~/.ssh/**)`をdenyとしたとき、`./project/key` → `~/.ssh/id_rsa`のsymlinkは**塞がれる** | MEDIUM |

**PS6はdeny側に有利に働く。**「symlinkで回避できるのでは」はRead / Editについては誤りで、
denyはリンク経由も塞ぐ。逆にallowをsymlink前提で書くと、意図した自動承認が効かずプロンプトが出る。

**Read / Editのルールはプロセスを選ぶ。**組み込みのファイルツールと、Claude Codeが認識するBashの
ファイルコマンド（`cat` `head` `tail` `sed`等）には効くが、**任意のサブプロセスには効かない** —
`python -c "open('.env')"`やnodeスクリプトが自分でファイルを開く形は素通りする。
OSレベルで塞ぐならsandboxが要る。**denyを「そのパスは読めない」の保証として書かない。**

**この限界はaskにもそのまま当たる。**`Edit(<path>)`のaskは、認識されたファイルコマンド以外の
経路を審査しない。**`printf 'x' > <path>` のようなシェルのリダイレクト書き込みは、
`Edit(...)`のask/denyの対象ではない**（塞ぐなら`Bash(...)`側のルールか、
書き込み先を含むコマンド全体の完全一致ルールが要る）。「設定ファイルやフックの自己書き換えを
`Edit(...)`のaskで止めた」と書いてあったら、**止まるのは組み込みのEdit / Write / NotebookEditだけ**だと訂正する。

## Bashルールの落とし穴

**`Bash(cmd *)`のプレフィックスマッチは「スペースまたは文字列終端が続くこと」を要求する。**

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS3 | 語境界を意識している | `Bash(ls *)`と`Bash(ls*)`は別物 | HIGH |
| **PS4** | **プレフィックスdenyを回避できる書き方を考慮している** | `Bash(rm *)`をdenyしても、**環境ランナーの引数に包む**と内側が見えない。`devbox run rm -rf .` / `npx` / `docker exec` / `direnv exec` / `mise exec` | **CRITICAL** |

**塞がれている経路を回避例として挙げない。**次の2つは公式が明示的に対処しており、
指摘すると存在しない穴のためにフックを足させることになる。

| 一見すると回避 | 実際 |
|---|---|
| `cd /tmp && rm -rf x` | **回避にならない。**"A rule must match each subcommand independently"。区切り文字は`&&` `\|\|` `;` `\|` `\|&` `&`と改行 |
| `FOO=bar rm -rf tmp/` | **回避にならない。**"A deny or ask rule matches past any leading assignment"。allow側だけが未知の変数代入で止まる |
| `timeout 30 rm -rf x` | **回避にならない。**剥がされるラッパーは`timeout` `time` `nice` `nohup` `stdbuf`の5つと、シェル組み込みの`command` `builtin`、zshの`noglob`。**この一覧は組み込みで設定不可** |
| `xargs grep pattern` | **回避にならない。**ベアの`xargs`も剥がされる。ただし**フラグが付くと剥がされない** — `xargs -n1 grep pattern`は`xargs`コマンドとして照合されるので、内側の`grep`向けのルールではカバーされない |

**剥がされない紛らわしい2形。**`command -v`は**コマンドを実行せず引くだけ**の照会形なので対象外、
zshの`nocorrect`も対象外。`command`が剥がされるからといって`command -v`も剥がれると読まない。

**実際に残る穴は、剥がされないラッパーの引数に包む形**。公式が名指ししている:

> Development environment runners such as `direnv exec`, `devbox run`, `mise exec`, `npx`, and
> `docker exec` are not in the list. Because these tools execute their arguments as a command,
> a rule like `Bash(devbox run *)` matches whatever comes after `run`, including `devbox run rm -rf .`

対処は「ランナーと内側のコマンドを両方含む具体的なルールを1つずつ書く」（`Bash(devbox run npm test)`）。
`sh -c '...'`も同じ形で、剥がされるラッパーの一覧に無い。

**PS4の判定**: denyにBashのプレフィックスルールがあるとき、それを「保証」として扱っていないか。
本当に止めたいならフックかsandboxを併用する。

**allow側にも同じ形の穴がある。**`watch` `setsid` `ionice` `flock`のexecラッパーは
**常にプロンプトが出て、`Bash(watch *)`のようなプレフィックスルールでは自動承認できない**。
`find`の`-exec` / `-delete`も同じで`Bash(find *)`ではカバーされない。承認したいなら
コマンド文字列そのものの完全一致ルールを書く。

## 入力パラメータで当てるルール

`Tool(param:value)`はツール入力の**直下のスカラーフィールド**に当てる書式。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PV1 | `Tool(param:value)`を`allow`に書いていない | **denyとask専用。**公式の理由は「1つのパラメータ値が安全でも呼び出し全体が安全とは言えない」。allowは各ツール固有のspecifier構文のまま使う | HIGH |
| PV2 | 主要コンテンツフィールドを指定していない | `command`（Bash / PowerShell）、`file_path`（Read / Edit / Write）、`path`（Grep / Glob）、`notebook_path`（NotebookEdit）、`url`（WebFetch）は**無視され起動時に警告が出るだけ**。`Bash(command:rm *)`は複合コマンドで回避できるため。代わりに`Bash(rm *)` / `Read(./path)` / `WebFetch(domain:host)`を使う | HIGH |
| PV3 | ネストしたフィールドを指定していない | オブジェクトや配列の中のフィールドは当たらない | MEDIUM |
| PV4 | 1ルール1パラメータ | `model`と`isolation`の両方を絞るなら`Agent(model:opus)`と`Agent(isolation:worktree)`を2本書く | LOW |

値の`*`は任意長のワイルドカードだが、**モデルが省いたパラメータには当たらない**
（`Agent(model:*)`は`model`未指定の呼び出しにマッチしない）。比較対象は正規化前の
リテラル入力なので、`Agent(model:opus)`は別名`opus`に当たりフルモデルIDには当たらない。

## AgentとCdのルール

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| AG1 | `Agent(名前)`の名前がサブエージェントの`name`と一致している | `Agent(Explore)` / `Agent(my-custom-agent)`。`deny`に置くか`--disallowedTools`で特定エージェントを無効化する。組み込み・カスタムのどちらにも効く | MEDIUM |
| CD1 | `Cd`ルールをモデルの権限として扱っていない | **`Cd`はモデルが呼べるツールではない。**ユーザーが`/cd`を叩いたときだけ効くので、「Claudeの移動を封じた」と読むのは誤り | MEDIUM |
| CD2 | `Cd`のallowを1本でも書いたらallowlistモードになることを織り込んでいる | **1本足した瞬間、そこに載っていない移動先は全て拒否**される。ルールが1本も無ければ既定（未知のディレクトリで信頼を確認）のまま | HIGH |

`Cd`のパス照合はRead / Editと別物。`//` `~/` `/`のアンカーは共有するが、**gitignore形式ではなく
ディレクトリパス全体へのアンカー**で、`*`は1セグメント、`**`はセグメント跨ぎ。末尾`/**`は
名指ししたルート自身にも当たる（`Cd(~/code/**)`は`~/code`にも当たるが、`Cd(~/code/*)`は当たらない）。

`Cd`のdenyは**シンボリックリンクの各ホップを含む全ての綴りを照合する**ので、1つの綴りで
書いたルールがそこへ解決する別経路も塞ぐ。

## allowが効かないケース

**allowを書いても毎回プロンプトが出る組み合わせがある。**設定ミスに見えるが仕様。

| ケース | 挙動 |
|---|---|
| 同じツールに`ask`ルールがある | **allowは効かず、毎回プロンプト**が出る |
| 組織が`ask`に設定したコネクタツール | 同上。`dontAsk`モードではプロンプトの代わりに**拒否**される |
| `_meta["anthropic/requiresUserInteraction"]`が付いたMCPツール | 同上。`acceptEdits` / `auto` / `bypassPermissions`でもプロンプトが出る（v2.1.199+） |
| **プロジェクトの`allow`をworkspace trust未承認で読んでいる** | `.claude/settings.json`の`allow`と`additionalDirectories`は**信頼ダイアログを受け入れるまで適用されない**。読まれてはいるが効いていない。`deny`と`ask`は制限しかしないので影響を受けない |

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| AL1 | allowとaskが**同じ呼び出し**に当たっていないか | 当たっていればallowは死んでいる。**ツール粒度ではなくコール粒度** — 公式は "a matching ask rule prompts even when a more specific allow rule also matches **the same call**" と書いている。`Edit(//tmp/**)`のallowと`Edit(~/.claude/**)`のaskは別のパスなので衝突しない。**同じツール名が両方のリストにあるだけで指摘したら偽陽性** | MEDIUM |
| AL2 | プロジェクトの`allow`を「効いている」と断定していない | 実効するかはworkspace trustの承認状態次第で、設定ファイルからは判定できない。`/permissions`で実効値を見るよう書く | MEDIUM |
| AL3 | **`settings.local.json`を無条件に「自分のファイル」扱いしていない** | 通常はtrustの対象外だが、**リポジトリが供給しえた場合**はproject settingsと同じ扱いになる。該当するのは**gitにコミットされているとき**と、**`.claude`自体がsymlinkのとき** | MEDIUM |

**AL3は設定をgit管理して`~/.claude`からsymlinkする構成に直撃する。**`.claude`がsymlinkである
時点で`settings.local.json`の`allow`と`additionalDirectories`はtrustの確認を通る。
「localだから即座に効く」と読むと、承認前のセッションで効いていない許可を効いている前提にする。

## 危険な機能フラグ

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| DF1 | `bypassPermissions`モードでない | 全チェックをスキップする。**`defaultMode: auto`と混同しない** — autoは分類器がコマンドを審査してスコープ逸脱・未知のインフラ・敵対的コンテンツ由来の操作だけを止める仕組みで、公式が提示する承認削減手段の1つ。autoをbypassPermissions相当として指摘するのは**誤り** | CRITICAL |
| DF2 | `enableAllProjectMcpServers`が無効 | 信頼されていないMCPサーバーを自動承認する | CRITICAL |
| DF3 | `disableAllHooks`が無効 | 安全フックが止まる。**managed settingsのhookは これでは止められない** | CRITICAL |
| DF5 | `disableBypassPermissionsMode`の設定を確認 | `bypassPermissions`を禁止する。値は`"disable"`。**managed settingsに置くのが典型だがどのスコープでも効く**（自分の設定に書いて自分を締め出せる） | MEDIUM |
| DF6 | `disableAutoMode`の設定を確認 | DF5と対で`auto`モードを禁止する。値は同じく`"disable"`。上書きされたくないならmanaged settingsへ置く | MEDIUM |
| DF7 | `defaultMode: dontAsk`を「危険」として指摘していない | **プロンプトを出さずに自動拒否する**モードで、緩和ではなく制限。事前許可されていないツールは通らない。`AskUserQuestion`・組織が`ask`にしたコネクタツール・`requiresUserInteraction`のMCPツールは**allowしていても拒否される** | — |

**sandboxの未設定はDF群に入れない。**sandboxは緩和策であって危険な機能ではなく、
既定はopt-in（`/sandbox`か`sandbox.enabled: true`）で無効。「未設定ならCRITICAL」に
すると**既定構成のsettingsファイルが全てCRITICALになり**、本物のCRITICALが埋もれる。
sandboxについては下のSB群で扱う。

## managed settings専用の封じ込め

**managed settingsに置いたときだけ意味を持つキー**。ユーザーやプロジェクトの設定ファイルで
見かけたら「危険」ではなく**「効いていない」**と指摘する。

| キー | 効果 |
|---|---|
| `allowManagedPermissionRulesOnly` | user / projectが`allow` `ask` `deny`を定義するのを止め、managedのルールだけを適用する。**MCPサーバー許可リストには効かない**（そちらは`allowManagedMcpServersOnly`） |
| `allowManagedHooksOnly` | managed hook・SDK hook・managedの`enabledPlugins`で強制有効化したプラグインのhookだけを読む。user / project / その他プラグインのhookはブロックされる |
| `allowManagedMcpServersOnly` | `allowedMcpServers`をmanagedのものだけにする |
| `sandbox.filesystem.allowManagedReadPathsOnly` | `filesystem.allowRead`をmanagedのものだけにする |
| `sandbox.network.allowManagedDomainsOnly` | `allowedDomains`と`WebFetch(domain:...)`のallowをmanagedのものだけにする。非許可ドメインはプロンプト無しで遮断される |
| `strictPluginOnlyCustomization` | skills / agents / hooks / MCPをpluginとmanaged由来だけに絞る。`true`で4つ全部、`["skills", "hooks"]`のような配列で個別 |
| `disableSideloadFlags` | `--plugin-dir` `--plugin-url` `--agents` `--mcp-config`を起動時に拒否する（v2.1.193+）。無いと単発の実行で`strictKnownMarketplaces`を回避できる |

**`allowManaged*Only`は許可側しか絞らない。**`deniedMcpServers`も`denyRead`も**全ソースから
mergeされ続ける**。「managedだけになった＝ローカルのdenyが無効化された」と読むのは誤り。

`disableBypassPermissionsMode`と`disableAutoMode`はこの群ではない（DF5 / DF6）。
どのスコープに書いても効く。

## サンドボックス

キーの階層は`sandbox.filesystem.*`と`sandbox.network.*`。`sandbox`直下に
`allowedDomains`や`allowWrite`は無い。

**キー名はこれで確定している**（公式sandboxingページで実数確認: `allowWrite` 5 / `denyRead` 10 /
`allowedDomains` 10回、`allowedPaths` `blockedPaths` `allowedHosts` `blockedHosts`は **0回**）。

| 階層 | キー |
|---|---|
| `sandbox.filesystem` | `allowWrite` / `allowRead` / `denyRead` / `disabled` |
| `sandbox.network` | `allowedDomains` / `deniedDomains` / `strictAllowlist` |
| `sandbox.credentials` | `files[]` / `envVars[]`（`mode: mask \| deny`） |

**`allowedPaths` / `blockedPaths` / `allowedHosts` / `blockedHosts`は存在しない。**
実測1件で、監査実行がこの名前を「settingsドキュメントが示す」として報告してきたが、
一次ソースに1度も出てこない。**出典付きで断定されていても、キー名は数えて確かめる。**

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| SB0 | sandboxを使う運用なら`sandbox.enabled`が立っている | 既定は無効。**未設定それ自体は欠陥ではない**（機密を扱う運用なら有効化を推奨する、に留める） | LOW |
| SB1 | `sandbox.filesystem.allowWrite`のパスが過度に広くない | — | MEDIUM |
| SB2 | `sandbox.filesystem.denyRead`がシークレットをカバーしている | `~/.ssh`、認証情報ファイル。`sandbox.credentials`でも同等の保護ができる | MEDIUM |
| SB3 | `sandbox.network.allowedDomains`がスコープ付き | 全ドメインに`*`を書いていないか | MEDIUM |
| SB4 | **広いsandbox境界がプロンプトを消していることを見ている** | `autoAllowBashIfSandboxed`は**既定`true`**。sandboxを有効にすると、bareな`Bash` askルール（および`Bash(*)`）があっても**sandboxed Bashはプロンプト無しで走る** — 境界がプロンプトの代わりになる。**「Bashにaskを付けたから安全」はsandbox有効下では成立しない** | HIGH |

**SB群は「境界が広いか」だけを見ると足りない。**広い境界は**プロンプトを消す方向にも働く**（SB4）。
`allowWrite: ["~/"]`のような境界は、守る範囲が広いのではなく**審査を外す範囲が広い**。

SB4の例外: plan modeではこの肩代わりが起きない（v2.1.212+）。また`Bash(git push *)`のような
**内容スコープ付きのask** と明示的なdenyはsandbox下でも効き続け、`/`やホームを狙う`rm`も止まる。

**SB群にPS1-PS2bのdoctrineを当てない。**公式が明示している:
"This syntax differs from Read and Edit permission rules, which use `//path` for absolute and
`/path` for project-relative. Sandbox filesystem paths use standard conventions: `/tmp/build`
is absolute." つまりsandboxのパスでは`/tmp/build`が**そのまま絶対パス**。
`denyRead: ["/Users/x"]`を「相対パスだから効いていない」と指摘したら偽陽性。

## CLIフラグとの関係

| フラグ | できること |
|---|---|
| `--allowedTools` | 許可を追加する。**managed settingsのdenyは上書きできない** |
| `--disallowedTools` | **managed settingsを超えて制限を追加できる** |
| `--setting-sources` | 読む設定ソースを絞る。`project`を外すとプロジェクト設定とrulesがスキップされる |

managed settingsのルールは**コマンドライン引数を含むどのレベルからも上書きできない**。
`--allowedTools`でmanagedのdenyを外すことはできず、`--disallowedTools`はmanagedの
定義を超えて制限を足せる。managed専用キーは上の封じ込め節にまとめてある。

## 静的監査では測れないもの

設定の検査は、**その権限で実際に何ができるかを証明しない**。

| 測れない | 測るには |
|---|---|
| denyが実際に止めるか | 該当コマンドを実行させて止まるか観察する |
| プレフィックスdenyを回避できるか | **シェルの組み合わせは無限。**静的には尽くせない |
| どの設定が最終的に効いているか | `/permissions`で実効値を見る |
| MCPツールの`requiresUserInteraction` | `tools/list`レスポンスの`_meta`に付く。サーバー側の定義なので設定ファイルからは見えない |
| プロジェクトの`allow`が実効しているか | workspace trustの承認状態に依存する（AL2） |

**「denyに書いてあるから安全」と結論しない。**特にBashのプレフィックスルールは、
シェル構文の組み合わせで回避できる。保証が要るならフックかsandboxを併用する。
