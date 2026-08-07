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
| `//` | 絶対パス |
| `~/` | ホームディレクトリ |
| `/` | **プロジェクトルート相対**（絶対パスではない） |
| なし | cwd 相対 |

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS1 | プレフィックスの意味を取り違えていない | 上表 | HIGH |
| PS2 | **`/Users/x` を絶対パスのつもりで書いていない** | これは**プロジェクトルート相対**。絶対パスは `//Users/x` | HIGH |

**PS2 は最も多い誤り。**書いた本人は絶対パスのつもりで、実際には存在しないパスを指すため、
deny のつもりのルールが何も守らない。

## Bash ルールの落とし穴

**`Bash(cmd *)` のプレフィックスマッチは「スペースまたは文字列終端が続くこと」を要求する。**

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| PS3 | 語境界を意識している | `Bash(ls *)` と `Bash(ls*)` は別物 | HIGH |
| **PS4** | **プレフィックス deny を回避できる書き方を考慮している** | `Bash(rm *)` を deny しても、`cd /tmp && rm -rf x` や `sh -c 'rm ...'` のようにコマンドを組み合わせれば先頭が `rm` でなくなる | **CRITICAL** |

**PS4 の判定**: deny に Bash のプレフィックスルールがあるとき、それを「保証」として扱っていないか。
シェルの構文は無限に組み合わせられるので、**プレフィックスマッチは防御の第一層でしかない**。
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
| DF4 | sandbox が有効 | ファイルシステム／ネットワーク分離が無い | CRITICAL |
| DF5 | `disableBypassPermissionsMode` の設定を確認 | managed settings で `bypassPermissions` を禁止できる。組織配布なら設定されているべき | MEDIUM |

## サンドボックス

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| SB1 | `allowWrite` のパスが過度に広くない | — | MEDIUM |
| SB2 | `denyRead` がシークレットをカバーしている | `~/.ssh`、認証情報ファイル | MEDIUM |
| SB3 | `allowedDomains` がスコープ付き | 全ドメインに `*` を書いていないか | MEDIUM |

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
