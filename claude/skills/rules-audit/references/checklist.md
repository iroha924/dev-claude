# ルール監査ベースラインチェックリスト

`/rules-audit`が評価する項目の実体。SKILL.mdは手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/memory>（`.claude/rules/`の節）、<https://code.claude.com/docs/en/claude-directory>

## Contents

- ロードの仕組み（判定の前提）
- 構造
- pathsフロントマター
- globの壊れ方（実害が出る）
- コンテンツ品質
- 重複と矛盾
- rulesで書くべきでないもの
- セキュリティ
- 静的監査では測れないもの

## ロードの仕組み（判定の前提）

| 事実 | 出典の要点 |
|---|---|
| `paths`なしのルールは**起動時にロード**され、優先度は`.claude/CLAUDE.md`と同じ | "Rules without `paths` frontmatter are loaded at launch with the same priority as `.claude/CLAUDE.md`" |
| `paths`ありは**Claudeがマッチするファイルを読んだとき**にロードされる。ツール呼び出しごとではない | "Path-scoped rules trigger when Claude reads files matching the pattern, not on every tool use" |
| `.md`は**再帰的に探索される**。`frontend/` `backend/`のようなサブディレクトリを切れる | "All `.md` files are discovered recursively" |
| user-level（`~/.claude/rules/`）は**プロジェクトルールより先にロードされ、プロジェクト側が優先** | "User-level rules are loaded before project rules, giving project rules higher priority" |
| symlinkがサポートされる。循環も検出される。v2.1.198以降はsymlink経由のパスでも`paths`マッチが効く | "The `.claude/rules/` directory supports symlinks" |
| **`/compact`後、`paths`付きルールは自動で再注入されない。** 次にマッチするファイルを読むまで復帰しない | "rules with `paths:` frontmatter are not re-injected automatically" |
| `--setting-sources`から`project`を外すとプロジェクトルールはスキップされる（v2.1.211より前はon-demandのものは読まれていた） | — |
| **`--add-dir`で足したディレクトリのルールは既定でロードされない** | "By default, CLAUDE.md files from these directories are not loaded" |

**この前提が効くのは2箇所。** `paths`なしのルールは常時トークンを食う（S3の判定根拠）。`/compact`を挟む長いセッションでは`paths`付きルールが黙って消える（C4の判定根拠）。

### 「読まれない」の原因はルールファイルの外に2つある

どちらも**エラーも警告も出ず、ルールファイル側に痕跡が残らない**。ルールだけ眺めても永遠に見つからない型。

| 原因 | 効いているかの確かめ方 |
|---|---|
| `claudeMdExcludes`のglobに当たっている（D6） | 対象ディレクトリから遡ったsettings全層を読む。**絶対パスに対するglob**で判定される |
| **`--add-dir`経由のディレクトリにある** | `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD=1`が設定されているか。設定すると`CLAUDE.md` / `.claude/CLAUDE.md` / `.claude/rules/*.md` / `CLAUDE.local.md`が読まれる（`--setting-sources`から`local`を外すと`CLAUDE.local.md`だけ除かれる） |

`claudeMdExcludes`はuser / project / local / managedのどの層にも書け、**配列は全層でマージされる**。
ただし**公式が例示している置き場所は`.claude/settings.local.json`**（"so the exclusion stays local to your machine"）。
**共有される`.claude/settings.json`に書かれていたら、除外がチーム全員に配られる**ので、そこは指摘する。
managed policyのCLAUDE.mdだけは除外できない。

## 構造

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| S1 | 1ファイル1トピック | ファイル名が単一の関心事を表す | HIGH |
| S2 | 説明的なファイル名 | `testing.md` `api-design.md`。`rules.md` `misc.md` `general.md`は不可 | HIGH |
| S3 | `paths`なしなら簡潔 | **常時ロードされるので全行がトークンコスト。** `paths`を付けられるなら付ける。付けられないなら行数を正当化できるか。**判定値は200行** — 公式は "target under 200 lines" / "When CLAUDE.md approaches 200 lines, start splitting into rules" と明記しており、`paths`なしルールは同じ予算に載る | HIGH |
| S4 | Markdown構造 | 見出しと箇条書き。密な段落にしない | MEDIUM |
| S5 | サブディレクトリの使い方 | 10ファイルを超えたら`frontend/` `backend/`等に分けられないか。再帰探索されるので機能する | LOW |

## pathsフロントマター

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| P1 | glob構文が有効 | 各パターンがコンパイルできる | HIGH |
| P2 | パターンが実ファイルにマッチする | `src/**/*.ts` — 一致するファイルが実在するか。**0件なら死んだルール** | HIGH |
| P3 | ブレース展開が有効 | `*.{ts,tsx}`の形式 | HIGH |
| **P4** | **`paths: "**/*"`を「常時ロード」のつもりで書いていない** | 下記 | **HIGH** |
| P5 | **ブレース展開の予算内** | 下記「globの壊れ方」参照 | **CRITICAL** |
| P6 | **`[`がブラケット式として読める** | 同上 | **CRITICAL** |
| P7 | **カンマ区切りのインライン`paths`を無効と判定していない** | `paths: a/**, b/**`はYAML上はスカラだがClaude Codeは分割して評価する。2要素目以降も、引用符なしのブレース展開も効く（v2.1.224実測）。**公式ドキュメントに例が無いのでCRITICALに誤判定しやすい** | — |

**`**/*`はコストを下げず、存在を不確実にするだけ。**`paths`を持つルールは
**マッチするファイルを最初に読むまでコンテキストに載らない**。`**/*`も例外ではない。

| | `paths`なし | `paths: "**/*"` |
|---|---|---|
| 起動時 | **載る** | **載らない** |
| 最初のReadの後 | 載る | 載る |
| `/compact`後 | **再注入される** | **戻らない**（次に何か読むまで） |
| トークンコスト | 全行 | 実質同じ（どのみちすぐ載る） |

実測: 使い捨てプロジェクトで、マッチしないルールを対照に置き、ツールを1つも使わない
ターンで比較した。`paths`なしだけがコンテキストに現れた。

**壊れ方が最も痛いのはgovernance系。**「毎ターン効いていること」を前提にした権限境界・
コミット規約・委譲方針を`**/*`で書くと、BashやMCPだけで始まるセッションでは
一度も載らない。常に効かせたいなら **`paths`キーごと削除する**。

## globの壊れ方（実害が出る）

ここは**書いた本人が気付けない**形で壊れる。ルールは存在するのに一度も適用されず、エラーも出ない。

### ブレース展開の予算超過

1つのルールの`paths`リスト**全体**で **1,000展開パターン / 4 MiB** の予算を共有する。ブレースを含まないパターンは予算を消費しない。

各ブレース群は掛け算になる。

```
src/*.{ts,tsx}              → 2 パターン
{a,b}/{c,d}/*.{ts,tsx}      → 8 パターン
```

**予算を超えると、そのパターンは未展開のまま使われる。**リテラルの波括弧は何のファイルにもマッチしない。

> Claude Code uses any pattern that would exceed the budget unexpanded, and its literal braces match no files.

v2.1.217より前は、ブレース群が多い`paths`は**起動時にCLIをストールまたはクラッシュさせた**。

**監査での見方**: `paths`の各パターンのブレース群を数え、積が1,000を超えないか計算する。超えていればCRITICAL。

### `[`がブラケット式として読めない

glob構文では`[`はブラケット式（`[abc]`）の開始として解釈される。ブラケット式として読めない`[`を含むパターンは**無効で、何にもマッチしない**。

```
photos [2024/**      → 無効。マッチしない
photos \[2024/**     → 正しい。リテラルの [ にマッチ
```

**そのルールの他のパターンは生き続ける**ので、部分的に効いているように見えて一部だけ死ぬ。

v2.1.207より前は、1つの無効パターンが**そのルールの評価対象になった全ファイルでReadツールを失敗させた**。

**監査での見方**: `paths`に`[`があれば、対応する`]`があってブラケット式として成立するか確認する。エスケープなしの裸の`[`はCRITICAL。

## コンテンツ品質

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| C1 | 指示が実行可能 | 「Xを使う」であって「Xを検討する」ではない | MEDIUM |
| C2 | 曖昧な指導がない | 「良いコードを書く」は無意味 | MEDIUM |
| C3 | 検証可能 | 従ったかどうかを後から確認できる | MEDIUM |
| C4 | **`/compact`を跨いでも成立するか** | `paths`付きルールはcompact後に自動で戻らない。「セッション中ずっと効いていること」を前提にした書き方をしていないか | MEDIUM |
| C5 | 具体性 | 「2スペースインデント」であって「適切にフォーマット」ではない（公式の例そのまま） | MEDIUM |

## 重複と矛盾

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| D1 | CLAUDE.mdと重複していない | 同じ指示が両方にある | MEDIUM |
| D2 | ルール間で重複していない | 別ファイルに同じルール | MEDIUM |
| D3 | CLAUDE.mdと矛盾していない | **矛盾があるとどちらか一方が任意に選ばれる**（"Claude may pick one arbitrarily"） | **HIGH** |
| D4 | ルール間で矛盾していない | 同上 | HIGH |
| D5 | user-levelとproject-levelが衝突していない | project側が優先されるので、user側の指示が黙って無効になっていないか | MEDIUM |
| **D6** | **`claudeMdExcludes`で丸ごと除外されていないか** | 下記 | HIGH |
| D7 | **HTMLコメントの扱いをCLAUDE.mdから類推していない** | 公式が「注入前に除去される」と書いているのは**`CLAUDE.md`ファイルについてだけ**で、`.claude/rules/`に同じ扱いが及ぶかは**明記が無い（未検証）**。ルール中の長いHTMLコメントを「コストゼロ」と断定しない。断定するなら`/context`か`InstructionsLoaded`フックで実測する | — |

**`claudeMdExcludes`はCLAUDE.mdだけでなくルールディレクトリも除外できる。**公式の例が
そのまま`"/home/user/monorepo/other-team/.claude/rules/**"`を挙げている。**絶対パスに対する
glob** で判定し、user / project / local / managedのどの層にも書け、配列はマージされる。

「ルールが効かない」の原因候補としてここを見る。`paths`のglobが壊れているのと同じで
**エラーが出ないまま読まれなくなる**が、原因はルールファイル側に無いので、ルールだけ
眺めても永遠に見つからない。`managed policy の CLAUDE.md`だけは除外できない。

## rulesで書くべきでないもの

**rulesはClaudeが読むガイダンスであって、Claude Codeが強制する設定ではない。**

> Like CLAUDE.md, rules are guidance Claude reads, not configuration Claude Code enforces. For guaranteed behavior use hooks or permissions.

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| W1 | 強制が要るものをrulesに書いていない | 「絶対に〜するな」「必ず〜前に〜する」はhooks（`PreToolUse`）か`permissions.deny`の仕事。rulesに書いても守られる保証はない | HIGH |
| W2 | 手順をrulesに書いていない | 複数ステップの手続きはskill。rulesは常時ロードされるので、手順を置くとコンテキストを食い続ける | MEDIUM |
| W3 | コードベースから導けることを書いていない | ディレクトリ構成・依存一覧はClaudeが読めば分かる。落とし穴・理由・ツール既定と違う規約だけを残す | MEDIUM |

**W1の判定**: 「必ず」「絶対に」「〜してはいけない」を含む行を抽出し、それがhooks / permissionsで機構化できるものかを見る。できるなら「rulesに書いても保証されない」と指摘する。

## セキュリティ

| # | チェック | ルール | 深刻度 |
|---|---------|-------|--------|
| F1 | シークレットが入っていない | APIキー、トークン、認証情報のパス | CRITICAL |
| F2 | 外部importに注意 | projectスコープのルールから作業ディレクトリ外をimportすると承認ダイアログが出る。userスコープ（`~/.claude/rules/`）は自分が書いたものとして無条件でロードされる | LOW |

## 静的監査では測れないもの

構造とフロントマターの検査は、**ルールが意図どおり効くことを証明しない**。

| 測れない | 測るには |
|---|---|
| そのルールが実際にロードされているか | `/context`のMemory files、または`InstructionsLoaded`フックでログを取る |
| ロードされたうえで守られているか | 実際に該当ファイルを触るタスクを回して観察する |
| `paths`が意図したファイルにマッチしているか | 該当ファイルをReadさせて、ルールが効いた形跡があるか見る |

**`InstructionsLoaded`フック**は「どの指示ファイルが、いつ、なぜロードされたか」をログできる。path-specificルールやサブディレクトリの遅延ロードのデバッグに使える（公式が明示的に薦めている手段）。

監査レポートには「静的に見た結果であり、発火は未検証」と明記する。
