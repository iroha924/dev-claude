# CLAUDE.md 監査ベースラインチェックリスト

`/claude-md-audit` が評価する項目の実体。SKILL.md は手順だけを持ち、判定基準はここにある。

一次ソース: <https://code.claude.com/docs/en/memory>、<https://code.claude.com/docs/en/best-practices>

## Contents

- ロードの仕組み（判定の前提）
- サイズと構造
- コンテンツ品質
- @import
- 矛盾
- コンパクション後の挙動
- セキュリティ
- 静的監査では測れないもの

## ロードの仕組み（判定の前提）

| 事実 | 出典の要点 |
|---|---|
| **システムプロンプトではない。**システムプロンプトの後の**ユーザーメッセージ**として届く | "CLAUDE.md content is delivered as a user message after the system prompt" |
| したがって**強制ではない** | "Claude treats them as context, not enforced configuration. To block an action regardless of what Claude decides, use a PreToolUse hook instead" |
| 作業ディレクトリより上の CLAUDE.md / CLAUDE.local.md は**起動時に全文ロード**される | — |
| サブディレクトリのものは**そのディレクトリのファイルを読んだとき**にロードされる | — |
| 全部が**連結**される（上書きではない）。ルートに近いものが先、起動場所に近いものが後 | "All discovered files are concatenated into context rather than overriding each other" |
| 各ディレクトリ内では `CLAUDE.local.md` が `CLAUDE.md` の後に来る | — |
| **ブロックレベルの HTML コメントは context に載る前に除去される** | 人間向けのメモをトークンを使わずに書ける |

読み込み順（広い→狭い）: managed policy → user(`~/.claude/CLAUDE.md`) → project(`./CLAUDE.md` or `./.claude/CLAUDE.md`) → local(`./CLAUDE.local.md`)

## サイズと構造

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| **S1** | **200行以内** | **公式が "target under 200 lines per CLAUDE.md file" と明記**。超えるとコンテキストを食い、遵守率が下がる。ただし行数超過を単独の指摘にしない — 各行に判定テスト「**この行を削ったら Claude は間違えるか**」を当て、削れる行が実際にあるときに指摘する | HIGH |
| S2 | Markdown ヘッダーを使っている | テキストの壁ではなくスキャンできる構造 | MEDIUM |
| S3 | 箇条書き・リストを使っている | 密な段落にしない | MEDIUM |
| S4 | 推奨セクションがある | スタック、コマンド、構造、ルールのいずれか | LOW |
| **S5** | **超えているなら分割先が正しい** | 事実 → `.claude/rules/`（`paths` を付ければコンテキスト削減になる）、手順 → skill。**`@import` は整理にはなるがコンテキストは減らない**（起動時に全部ロードされる） | HIGH |

## コンテンツ品質

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| C1 | 具体的 | 「2スペースインデント」であって「コードを適切にフォーマット」ではない | HIGH |
| C2 | 検証可能 | 従ったか後から確認できる | HIGH |
| C3 | コマンドがコピペできる | `npm test` であって「テストを実行」ではない | HIGH |
| C4 | 自明なルールがない | 「きれいなコードを書く」は無価値 | MEDIUM |
| C5 | 陳腐化していない | 存在しないファイル・コマンドへの参照 | HIGH |
| C6 | 常に効く内容だけ | **ときどきしか関係しない**ドメイン知識や手順は skill へ。移せる節があれば名指しする | HIGH |
| C7 | コードから分かることを書いていない | 公式の除外リスト: コードを読めば分かること、言語の標準的慣習、詳細な API ドキュメント（リンクで足りる）、頻繁に変わる情報、ファイルごとの説明 | HIGH |
| **C8** | **強制を期待していない** | 「絶対に〜するな」「必ず〜前に〜する」で**機構化できる操作を止めようとしていないか**。CLAUDE.md に書いても保証されず、hook / permissions の仕事 | HIGH |

**C8 は強調表現そのものを禁じる項目ではない。**公式は逆に "You can tune instructions by
adding emphasis (e.g., 'IMPORTANT' or 'YOU MUST') to improve adherence." と推奨している。
問うのは**その指示が保証を必要としているか**の 1 点。

| 記述 | 判定 |
|---|---|
| 「絶対に main へ直接 push しない」 | **NG。**`PreToolUse` フックか `Bash(git push *)` の deny で機構化できる操作を、守られる保証のない場所に書いている |
| 「必ず commit 前に lint を実行」 | **NG。**同上（`PreToolUse` で強制できる） |
| 「IMPORTANT: 回答は日本語で書く」 | **OK。**機構で強制する手段がなく、ガイダンスとして書くのが正しい形。強調は遵守率を上げる |

判定の手順は「強い語を抽出する」ではなく、抽出したうえで**それを止める機構が存在するか**を
問うこと。存在するなら NG、存在しないなら強調は正しい。

**C1 の判定基準は公式の例そのまま**:

```
"Use 2-space indentation"       ではなく  "Format code properly"
"Run `npm test` before commit"  ではなく  "Test your changes"
"API handlers live in src/api/handlers/" ではなく "Keep files organized"
```

## @import

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| I1 | import 先が存在する | 各 `@path` が解決できるか | MEDIUM |
| **I2** | **import 深度が 4 ホップ以内** | 公式は "a maximum depth of four hops"。**5 ではない** | MEDIUM |
| I3 | 循環 import がない | A→B→A | MEDIUM |
| **I4** | **相対パスの基準を取り違えていない** | 相対パスは**そのファイルからの相対**であって、作業ディレクトリからではない | MEDIUM |
| **I5** | **リテラルの `@` をバッククォートで囲んでいる** | import 解析は**コードスパンとコードブロックをスキップする**。`` `@README` `` はリテラル、`@README` は import | LOW |
| **I6** | **外部 import の承認が要ることを認識している** | project スコープの CLAUDE.md から作業ディレクトリ外を import すると、**初回に承認ダイアログ**が出る。断ると以降無効のまま。user スコープ（`~/.claude/`）は自分が書いたものとして無条件でロードされる | LOW |

**`@import` はコンテキストを減らさない。**起動時に全部展開される。減らしたいなら
`paths` 付きの rule か skill へ移す。

## 矛盾

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| X1 | 自己矛盾がない | 同一ファイル内で相反するルール | HIGH |
| X2 | `.claude/rules/` と矛盾していない | 同じ指示で内容が違う | HIGH |
| X3 | 親子間で矛盾していない | モノレポの階層 | HIGH |

**矛盾があると Claude はどちらかを任意に選ぶ**（"Claude may pick one arbitrarily"）。
どちらが勝つかは決まっていないので、「優先順位で解決される」と説明しない。

モノレポで他チームの CLAUDE.md が拾われるなら `claudeMdExcludes` で除外できる
（glob で絶対パスにマッチ。任意の settings レイヤーに書け、配列はマージされる）。
**managed policy の CLAUDE.md は除外できない。**

## コンパクション後の挙動

| 対象 | `/compact` 後 |
|---|---|
| プロジェクトルートの CLAUDE.md | **再読込されて再注入される** |
| サブディレクトリのネストした CLAUDE.md | **戻らない。**そのディレクトリのファイルを次に読むまで |
| `paths` 付きの rule | **戻らない。**マッチするファイルを次に読むまで |
| 会話中にだけ与えた指示 | 消える |

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| **CP1** | **長いセッションで効き続ける前提の指示が、戻らない場所に置かれていないか** | ネストした CLAUDE.md や `paths` 付き rule に「セッション全体に効かせたい指示」を置いていないか | MEDIUM |

## セキュリティ

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| F1 | シークレットがない | API キー、トークン、パスワード | CRITICAL |
| F2 | 絶対ユーザーパスがない | `/Users/name/...` は他のメンバーで壊れる | HIGH |

## 静的監査では測れないもの

| 測れない | 測るには |
|---|---|
| 実際にロードされているか | `/context` の **Memory files** を見る |
| 守られているか | 該当する作業を実際に回して観察する |
| どのファイルがいつ・なぜロードされたか | **`InstructionsLoaded` フック**でログを取る |
| 削れる行はどれか | `/doctor` の trim 提案（v2.1.206 以降。コードベースから導ける内容を切り、落とし穴・理由・ツール既定と違う規約を残す） |

**`AGENTS.md` は読まれない。**他のエージェント向けに `AGENTS.md` を持つリポジトリでは、
`CLAUDE.md` から `@AGENTS.md` で import するか symlink を張る。監査でこれを見つけたら指摘する。
