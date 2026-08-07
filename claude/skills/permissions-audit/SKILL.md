---
name: permissions-audit
description: >
  全 settings ファイルの Claude Code 権限をセキュリティ観点で監査する。
  プロジェクト・ユーザーレベルの settings.json と settings.local.json を
  チェック: allow/deny 矛盾、過剰な許可パターン（Bash(*), スコープなし Read）、
  ファイル間の矛盾、危険な機能フラグ、サンドボックス設定。gitignore パターン
  （Read/Edit 用）と glob パターン（Bash 用）の公式権限ルール構文に対して検証。
  セキュリティ態勢のレビュー時、設定変更後、チームへのデプロイ前に使用。
  フックには使わない（/hooks-audit を使用）。コードレビューには使わない。
when_to_use: >
  「権限設定を見て」「settings.json のセキュリティチェック」「allow が緩すぎないか」と言われたとき。permissions を編集した直後、設定を他人に配る前。
argument-hint: "[settings-path] [--all]"
allowed-tools: Read, Glob, Grep, WebFetch(domain:code.claude.com)
disallowed-tools: Edit, Write, NotebookEdit
context: fork
---

# /permissions-audit — 権限・設定セキュリティ監査ツール

## フェーズ 0: 知識更新

1. **WebFetch** `https://code.claude.com/docs/en/permissions` プロンプト:
   「権限ルール構文を抽出: allow/deny/ask 評価順序、ツールパターン（Bash glob、
   Read/Edit gitignore、WebFetch domain）、ワイルドカード、絶対/相対パス、
   危険なパターン」

2. **WebFetch** `https://code.claude.com/docs/en/settings` プロンプト:
   「設定ファイル配置場所、優先順序、配列マージ動作、managed-only 設定、
   サンドボックス設定、セキュリティ関連フィールドを抽出」

3. 取得したルールをベースライン [references/checklist.md](references/checklist.md) とマージ。
   チェックリストに無い項目があれば**新しい方を使用**し、レポートに「今回の実行で新たに
   適用したルール」として列挙する。

## フェーズ 1: 設定検出

**まず `$ARGUMENTS` を解析する。**空でなければそれが対象パスであり、既定スキャンは行わない。

- `$ARGUMENTS` がパス → そのファイルだけを読み込み、既定スキャンはしない
- `$ARGUMENTS` が `--all` または空 → 全てスキャン:
  - `~/.claude/settings.json`（ユーザー）
  - `.claude/settings.json`（プロジェクト共有）
  - `.claude/settings.local.json`（プロジェクトローカル）

**どのファイルにどのルールが書かれていたかを保持する。**`/` 付きのパスルールは解決先が
設定ソースごとに違うので（PS2b）、由来を失うと指摘の内容が変わる。

**1 ファイルも見つからなかったら、監査結果を出さない。**「指摘 0 件」は健全な設定と
区別が付かない。探索したパスを全て列挙したうえで「対象が見つからなかった」と報告する。

## フェーズ 2: 評価

[references/checklist.md](references/checklist.md) を読み込み、**全項目を評価する**。

| 群 | 項目 | 何を見るか |
|---|---|---|
| 評価順 | PC3 | deny > ask > allow。**deny は CLI でも上書きできない** |
| 矛盾 | PC1-PC2 | 同一ファイル内・ファイル間 |
| 過剰な許可 | OP1-OP6 | `Bash(*)`、スコープなし Read/Edit、MCP ワイルドカード、参照されないファイル系ルール |
| **パス構文** | **PS1-PS2b** | **`/` は設定ソース相対。絶対は `//`。解決先は書いた設定ファイルで変わる** |
| **Bash ルール** | **PS3-PS4** | 語境界と、**プレフィックス deny の回避可能性** |
| allow が効かない | AL1 | ask があると allow は死ぬ |
| 危険な機能 | DF1-DF3, DF5 | `bypassPermissions` / MCP 自動承認 / hook 無効化 |
| サンドボックス | SB0-SB3 | `filesystem.*` / `network.*`。**未設定それ自体は欠陥ではない** |

**表は最低ラインであって探索の範囲ではない。** 項目に無い欠陥を見つけたら、それも出す
（`~/.claude/knowledge/agent-design.md`「監査スキルは検出力で勝てない」）。

### 最も見落とされるもの

| 見落とし | なぜ起きるか |
|---|---|
| **`/Users/x` を絶対パスと誤解** | gitignore 形式では `/` が**設定ソース相対**。絶対は `//`。書いた本人は絶対のつもり |
| **`/` の解決先を設定ファイルによらず同じと扱う** | ユーザー設定の `Read(/secrets/**)` が塞ぐのは `~/.claude/secrets/**` であってプロジェクトの `secrets` ではない |
| **deny 側のパス記法を見ない** | allow だけ精査して deny を通す。同じ誤りが両方にある |
| **プレフィックス deny を保証と扱う** | `devbox run` `npx` `docker exec` `direnv exec` `sh -c` は**剥がされないので内側が見えない**。逆に区切り文字での連結・leading assignment・`timeout` 等の既知ラッパーは**回避にならない**（挙げたら偽陽性） |
| **`Write(path)` / `Glob(path)` にルールを書く** | 参照されず起動時警告のみ。ファイル系は `Edit(path)` / `Read(path)` でしか判定されない |
| **allow の MCP ワイルドカード** | `mcp__*__*` は allow では**skip されて何も許可しない**。「広すぎる」ではなく「効いていない」 |
| **ask が allow を無効化する** | 同じツールに ask があると allow は効かず、毎回プロンプトが出る |
| `defaultMode: auto` を危険視 | **誤り。**auto は分類器による審査で、公式の承認削減手段 |
| sandbox 未設定を CRITICAL 扱い | **誤り。**既定は opt-in で無効。緩和策であって危険な機能ではない |

## フェーズ 3: 指摘とレポート

全項目を評価し、不合格を漏れなく出す。深刻度が低いからといって報告を省かない。

指摘は**深刻度別の件数**で出し、独自の合計点は出さない — 点数の重み付けは呼び出し元
（`claude-docs-deep-audit` のスコアカード）が持っており、ここで別の重みを持つと同じ指摘に
2 つの点数が付く。出し終えたら `claude/rules/code-review-triage.md` の基準で「直す」と
「見送り（理由付き）」に分ける。

```
## 権限監査

**スキャンファイル数: {N}** | **指摘: CRITICAL {n} / HIGH {n} / MEDIUM {n} / LOW {n}**

### 設定優先順序
| スコープ | ファイル | 存在 |
|---------|--------|------|
| ユーザー | ~/.claude/settings.json | はい/いいえ |
| プロジェクト | .claude/settings.json | はい/いいえ |
| ローカル | .claude/settings.local.json | はい/いいえ |

### 検出結果
| # | チェック | スコープ | 結果 | 詳細 |
...

### 直す
1. [CRITICAL] OP1 — <何が壊れるか>

### 見送り
1. [MEDIUM] SB1 — <棄却理由>
```

## 使用例

ユーザー: `/permissions-audit`

```
## 権限監査

**スキャンファイル数: 2** | **指摘: CRITICAL 2 / HIGH 1 / MEDIUM 1 / LOW 0**

**CRITICAL: `Bash(*)` の allow と `enableAllProjectMcpServers: true`**

### 検出結果
- [CRITICAL] OP1: `.claude/settings.json` allow に `Bash(*)` — 全コマンドを許可
- [CRITICAL] DF2: `enableAllProjectMcpServers: true` — 信頼されていないサーバーを自動承認
- [HIGH] PC1: `.claude/settings.json` の allow と deny 両方に `Bash(npm *)`
- [HIGH] PS2b: `~/.claude/settings.json` の `Read(/secrets/**)` — ユーザー設定なので
  `~/.claude/secrets/**` に解決される。プロジェクトの `secrets/` は塞げていない
- [MEDIUM] SB2: `sandbox.filesystem.denyRead` に `~/.ssh` や認証情報ファイルが無い

### 直す
1. [CRITICAL] OP1: `Bash(*)` — deny を書いても allow が全コマンドに当たる
2. [CRITICAL] DF2: `enableAllProjectMcpServers` — 未知のサーバーが無確認で有効になる
3. [HIGH] PS2b: `Read(/secrets/**)` — 意図した対象を1つも塞いでいない。`//` か `~/` に直す

### 見送り
1. [MEDIUM] SB2: `denyRead` 未設定 — sandbox 自体を使っていない構成なので、
   先に `sandbox.enabled` を決めるのが順序。単独では対処できない
```

## トラブルシューティング

- **設定が見つからない**: Claude Code は複数の場所から設定を読む。`--all` で全スキャン
- **deny が効かない**: managed settings がオーバーライドしていないか確認。managed は上書き不可
- **WebFetch 失敗**: 埋め込みルール（フェーズ 2 テーブル）で評価

## フェーズ 4: 自己申告

レポートの末尾に次の 2 節を必ず付ける。

### 今回の実行で新たに適用したルール

フェーズ 0 で取得した公式ドキュメントに、[references/checklist.md](references/checklist.md)
へ載っていない項目があれば列挙する。無ければ「なし」と書く。

### この監査で測れないこと

**設定の静的検査のみ。実際に何ができるかは未検証。**

| 測れない | 測るには |
|---|---|
| deny が実際に止めるか | 該当コマンドを実行させて観察する |
| プレフィックス deny を回避できるか | **シェルの組み合わせは無限。静的には尽くせない** |
| どの設定が最終的に効いているか | `/permissions` で実効値を見る |
| MCP の `requiresUserConfirmation` | サーバー側の定義なので設定ファイルからは見えない |

**「deny に書いてあるから安全」と結論しない。**保証が要るならフックか sandbox を併用する。

## この skill を直したとき

[evals/how-to-run.md](evals/how-to-run.md) の手順で回す。`evals/fixtures/broken-settings.json` に
CRITICAL 7 / HIGH 3 / MEDIUM 2 の計 12 件を仕込んである（内訳は [evals/evals.json](evals/evals.json)）。
