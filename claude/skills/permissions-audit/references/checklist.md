# 権限監査ベースラインチェックリスト

`/permissions-audit` が評価する項目の実体。SKILL.md は手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/permissions>、<https://code.claude.com/docs/en/settings>

## Contents

- 評価順（判定の前提）
- 権限の矛盾
- 過剰な許可
- パス構文の落とし穴
- Bash ルールの落とし穴
- allow が効かないケース
- 危険な機能フラグ
- サンドボックス
- CLI フラグとの関係
- 静的監査では測れないもの

## 評価順（判定の前提）

**deny が最優先。**`--allowedTools` でも managed settings の deny は上書きできない。
逆に `--disallowedTools` は managed settings を超えて**制限を追加**できる。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PC3 | 評価順を理解している | **deny > ask > allow**（最初にマッチしたものが決める） | — |

設定ファイルの優先順位（後のものが強い、ただし deny は常に勝つ）:

```
~/.claude/settings.json（ユーザー）
.claude/settings.json（プロジェクト・コミット可）
.claude/settings.local.json（ローカル・gitignore）
managed policy settings（組織）
```

## 権限の矛盾

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PC1 | 同一ファイルの allow と deny に同じパターンがない | deny が勝つが、書いた人の意図が割れている証拠 | CRITICAL |
| PC2 | ファイル間で矛盾していない | プロジェクトがユーザーの deny を allow しようとしている等（**deny が常に勝つので allow 側が無効**） | CRITICAL |

## 過剰な許可

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| OP1 | `allow` に `Bash(*)` がない | 全シェルコマンドの許可 | HIGH |
| OP2 | スコープなしの `Read` がない | 無制限のファイル読み取り | HIGH |
| OP3 | スコープなしの `Edit` がない | 無制限のファイル変更 | HIGH |
| OP4 | `mcp__*__*` のワイルドカードがない | 全サーバーの全 MCP ツール | HIGH |

## パス構文の落とし穴

`Read` / `Edit` のパスは **gitignore 形式**で、プレフィックスの意味が独特。

| プレフィックス | 意味 |
|---|---|
| `//` | 絶対パス（ファイルシステムのルートから） |
| `~/` | ホームディレクトリ |
| `/` | **設定ソース相対**（絶対パスではない） |
| なし | cwd 相対 |

**`/` の解決先は「プロジェクトルート」で固定ではない。**公式は "Path relative to the settings
source" と定義し、**どの設定ファイルに書いたか**で解決先が変わる。

| 定義場所 | `/path` の解決先 |
|---|---|
| `.claude/settings.json` | `<project root>/path` |
| `.claude/settings.local.json` | `<original cwd>/path` |
| `~/.claude/settings.json` | **`~/.claude/path`** |
| `--settings <file>` | `<file のディレクトリ>/path` |

公式が挙げる帰結: `Read(/secrets/**)` を**ユーザー設定に書くと `~/.claude/secrets/**` を塞ぐ**
のであって、プロジェクトの `secrets` ディレクトリは塞がない。ユーザー設定から全プロジェクトに
効かせたいなら `//` か `~/` を使う。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS1 | プレフィックスの意味を取り違えていない | 上表 | HIGH |
| PS2 | **`/Users/x` を絶対パスのつもりで書いていない** | これは**設定ソース相対**。絶対パスは `//Users/x` | HIGH |
| PS2b | **`/` 付きルールを、それが書かれた設定ファイルに応じて解決している** | 同じ `Read(/src/**)` でも project settings と user settings で指す先が違う。**指摘するときは「どこに解決されるか」まで書く** | HIGH |

**PS2 は最も多い誤り。**書いた本人は絶対パスのつもりで、実際には存在しないパスを指すため、
deny のつもりのルールが何も守らない。

**指摘の書き方に注意。**「プロジェクトルート相対なので絶対パスではない」は project settings
でしか正しくない。ユーザー設定の指摘でこう書くと、結論（`//` を使え）は合っていても
解決先の説明が誤りになる。

## Bash ルールの落とし穴

**`Bash(cmd *)` のプレフィックスマッチは「スペースまたは文字列終端が続くこと」を要求する。**

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS3 | 語境界を意識している | `Bash(ls *)` と `Bash(ls*)` は別物 | HIGH |
| **PS4** | **プレフィックス deny を回避できる書き方を考慮している** | `Bash(rm *)` を deny しても、`sh -c 'rm -rf x'` や `URL=...; curl $URL` のように**別のコマンドの引数に包む**と先頭が `rm` でなくなる | **CRITICAL** |

**区切り文字での連結は塞がれている。**公式は "Claude Code is aware of shell operators" と明記し、
`&&` `||` `;` `|` `|&` `&` と改行で分割したうえで **"A rule must match each subcommand
independently"** としている。つまり `cd /tmp && rm -rf x` は `rm -rf x` が独立に deny 判定される
ので**回避にならない**。これを回避例として挙げると、存在しない穴のためにフックを足させる。

**実際に残る穴は「別コマンドの引数に包む」形**。`sh -c '...'` / `xargs` / 変数展開
（公式が挙げる `URL=http://github.com && curl $URL`）は区切り文字ではないので、
中身が静的には見えない。

**PS4 の判定**: deny に Bash のプレフィックスルールがあるとき、それを「保証」として扱っていないか。
本当に止めたいならフックか sandbox を併用する。

## allow が効かないケース

**allow を書いても毎回プロンプトが出る組み合わせがある。**設定ミスに見えるが仕様。

| ケース | 挙動 |
|---|---|
| 同じツールに `ask` ルールがある | **allow は効かず、毎回プロンプト**が出る |
| 組織が `ask` に設定したコネクタツール | 同上 |
| `requiresUserConfirmation` が付いた MCP ツール | 同上 |

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| AL1 | allow と ask が同じツールに当たっていないか | 当たっていれば allow は死んでいる | MEDIUM |

## 危険な機能フラグ

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| DF1 | `bypassPermissions` モードでない | 全チェックをスキップする。**`defaultMode: auto` と混同しない** — auto は分類器がコマンドを審査してスコープ逸脱・未知のインフラ・敵対的コンテンツ由来の操作だけを止める仕組みで、公式が提示する承認削減手段の1つ。auto を bypassPermissions 相当として指摘するのは**誤り** | CRITICAL |
| DF2 | `enableAllProjectMcpServers` が無効 | 信頼されていない MCP サーバーを自動承認する | CRITICAL |
| DF3 | `disableAllHooks` が無効 | 安全フックが止まる。**managed settings の hook は これでは止められない** | CRITICAL |
| DF5 | `disableBypassPermissionsMode` の設定を確認 | managed settings で `bypassPermissions` を禁止できる。組織配布なら設定されているべき | MEDIUM |

**sandbox の未設定は DF 群に入れない。**sandbox は緩和策であって危険な機能ではなく、
既定は opt-in（`/sandbox` か `sandbox.enabled: true`）で無効。「未設定なら CRITICAL」に
すると**既定構成の settings ファイルが全て CRITICAL になり**、本物の CRITICAL が埋もれる。
sandbox については下の SB 群で扱う。

## サンドボックス

キーの階層は `sandbox.filesystem.*` と `sandbox.network.*`。`sandbox` 直下に
`allowedDomains` や `allowWrite` は無い。

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| SB0 | sandbox を使う運用なら `sandbox.enabled` が立っている | 既定は無効。**未設定それ自体は欠陥ではない**（機密を扱う運用なら有効化を推奨する、に留める） | LOW |
| SB1 | `sandbox.filesystem.allowWrite` のパスが過度に広くない | — | MEDIUM |
| SB2 | `sandbox.filesystem.denyRead` がシークレットをカバーしている | `~/.ssh`、認証情報ファイル。`sandbox.credentials` でも同等の保護ができる | MEDIUM |
| SB3 | `sandbox.network.allowedDomains` がスコープ付き | 全ドメインに `*` を書いていないか | MEDIUM |

**SB 群に PS1-PS2b の doctrine を当てない。**公式が明示している:
"This syntax differs from Read and Edit permission rules, which use `//path` for absolute and
`/path` for project-relative. Sandbox filesystem paths use standard conventions: `/tmp/build`
is absolute." つまり sandbox のパスでは `/tmp/build` が**そのまま絶対パス**。
`denyRead: ["/Users/x"]` を「相対パスだから効いていない」と指摘したら偽陽性。

## CLI フラグとの関係

| フラグ | できること |
|---|---|
| `--allowedTools` | 許可を追加する。**managed settings の deny は上書きできない** |
| `--disallowedTools` | **managed settings を超えて制限を追加できる** |
| `--setting-sources` | 読む設定ソースを絞る。`project` を外すとプロジェクト設定と rules がスキップされる |

`allowManagedHooksOnly` を managed settings で立てると、user / project / plugin の hook がブロックされる。

## 静的監査では測れないもの

設定の検査は、**その権限で実際に何ができるかを証明しない**。

| 測れない | 測るには |
|---|---|
| deny が実際に止めるか | 該当コマンドを実行させて止まるか観察する |
| プレフィックス deny を回避できるか | **シェルの組み合わせは無限。**静的には尽くせない |
| どの設定が最終的に効いているか | `/permissions` で実効値を見る |
| MCP ツールの `requiresUserConfirmation` | サーバー側の定義なので設定ファイルからは見えない |

**「deny に書いてあるから安全」と結論しない。**特に Bash のプレフィックスルールは、
シェル構文の組み合わせで回避できる。保証が要るならフックか sandbox を併用する。
