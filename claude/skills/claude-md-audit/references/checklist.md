# CLAUDE.md監査ベースラインチェックリスト

`/claude-md-audit`が評価する項目の実体。SKILL.mdは手順だけを持ち、判定基準はここにある。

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
| 作業ディレクトリより上のCLAUDE.md / CLAUDE.local.mdは**起動時に全文ロード**される | — |
| サブディレクトリのものは**そのディレクトリのファイルを読んだとき**にロードされる | — |
| 全部が**連結**される（上書きではない）。ルートに近いものが先、起動場所に近いものが後 | "All discovered files are concatenated into context rather than overriding each other" |
| 各ディレクトリ内では`CLAUDE.local.md`が`CLAUDE.md`の後に来る | — |
| **ブロックレベルのHTMLコメントはcontextに載る前に除去される** | 人間向けのメモをトークンを使わずに書ける |

読み込み順（広い→狭い）: managed policy → user(`~/.claude/CLAUDE.md`) → project(`./CLAUDE.md` or `./.claude/CLAUDE.md`) → local(`./CLAUDE.local.md`)

projectの位置には、作業ディレクトリとその上位にCLAUDE.md系が1つも無いときだけ`./AGENTS.md`と`./.claude/AGENTS.md`が入る（v2.1.277以降）

## サイズと構造

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| **S1** | **200行以内** | **公式が "target under 200 lines per CLAUDE.md file" と明記**。超えるとコンテキストを食い、遵守率が下がる。ただし行数超過を単独の指摘にしない — 各行に判定テスト「**この行を削ったらClaudeは間違えるか**」を当て、削れる行が実際にあるときに指摘する | HIGH |
| S2 | Markdownヘッダーを使っている | テキストの壁ではなくスキャンできる構造 | MEDIUM |
| S3 | 箇条書き・リストを使っている | 密な段落にしない | MEDIUM |
| S4 | 推奨セクションがある | スタック、コマンド、構造、ルールのいずれか | LOW |
| **S5** | **超えているなら分割先が正しい** | 事実 → `.claude/rules/`（`paths`を付ければコンテキスト削減になる）、手順 → skill。**`@import`は整理にはなるがコンテキストは減らない**（起動時に全部ロードされる） | HIGH |

## コンテンツ品質

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| C1 | 具体的 | 「2スペースインデント」であって「コードを適切にフォーマット」ではない | HIGH |
| C2 | 検証可能 | 従ったか後から確認できる | HIGH |
| C3 | コマンドがコピペできる | `npm test`であって「テストを実行」ではない | HIGH |
| C4 | 自明なルールがない | 「きれいなコードを書く」は無価値 | MEDIUM |
| C5 | 陳腐化していない | 存在しないファイル・コマンドへの参照 | HIGH |
| C6 | 常に効く内容だけ | **ときどきしか関係しない**ドメイン知識や手順はskillへ。移せる節があれば名指しする | HIGH |
| C7 | コードから分かることを書いていない | 公式の除外リスト: コードを読めば分かること、言語の標準的慣習、詳細なAPIドキュメント（リンクで足りる）、頻繁に変わる情報、ファイルごとの説明 | HIGH |
| **C8** | **強制を期待していない** | 「絶対に〜するな」「必ず〜前に〜する」で**機構化できる操作を止めようとしていないか**。CLAUDE.mdに書いても保証されず、hook / permissionsの仕事 | HIGH |

**C8は強調表現そのものを禁じる項目ではない。**公式は逆に "You can tune instructions by
adding emphasis (e.g., 'IMPORTANT' or 'YOU MUST') to improve adherence." と推奨している。
問うのは**その指示が保証を必要としているか**の1点。

| 記述 | 判定 |
|---|---|
| 「絶対にmainへ直接pushしない」 | **NG。**`PreToolUse`フックか`Bash(git push *)`のdenyで機構化できる操作を、守られる保証のない場所に書いている |
| 「必ずcommit前にlintを実行」 | **NG。**同上（`PreToolUse`で強制できる） |
| 「IMPORTANT: 回答は日本語で書く」 | **OK。**機構で強制する手段がなく、ガイダンスとして書くのが正しい形。強調は遵守率を上げる |

判定の手順は「強い語を抽出する」ではなく、抽出したうえで**それを止める機構が存在するか**を
問うこと。存在するならNG、存在しないなら強調は正しい。

### C9 強調が飽和していないか

**C8とは別項目。**C8は「強制を期待していないか」、C9は「強調が量で無力化していないか」を見る。
公式は両方を書いており、片方だけ読むと逆の結論になる。

> If Claude keeps skipping one instruction, add emphasis such as "IMPORTANT" to that line alone.
> If you emphasize many lines, none of them stands out.
> — <https://code.claude.com/docs/en/best-practices>

測り方: `grep -c '\*\*' <file>` を全行数と比べる。**節ごとに数える**（全体の比率が低くても、
1つの節に集中していればその節の中では何も目立たない）。

| 判定 | 目安 |
|---|---|
| OK | 強調が「実際に破られた記録がある」「直感に反する」行に限られている |
| NG | 見出しの言い換え、段落の主題、これから書くことの予告に付いている |

**閾値を数字で固定しない。**公式に数値は無く、問うのは比率ではなく**残った強調が何を指しているか**。
実測（2026-09-09、`mitos/AGENTS.md`）: 157行中39行が太字。基準を当てた直後が173行中14行で、
残ったものはすべて実行すべき1手か、実測で踏んだ罠だった。

**C1の判定基準は公式の例そのまま**:

```
"Use 2-space indentation"       ではなく  "Format code properly"
"Run `npm test` before commit"  ではなく  "Test your changes"
"API handlers live in src/api/handlers/" ではなく "Keep files organized"
```

## @import

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| I1 | import先が存在する | 各`@path`が解決できるか | MEDIUM |
| **I2** | **import深度が4ホップ以内** | 公式は "a maximum depth of four hops"。**5ではない** | MEDIUM |
| I3 | 循環importがない | A→B→A | MEDIUM |
| **I4** | **相対パスの基準を取り違えていない** | 相対パスは**そのファイルからの相対**であって、作業ディレクトリからではない | MEDIUM |
| **I5** | **リテラルの`@`をバッククォートで囲んでいる** | import解析は**コードスパンとコードブロックをスキップする**。`` `@README` ``はリテラル、`@README`はimport | LOW |
| **I6** | **外部importの承認が要ることを認識している** | projectスコープのCLAUDE.mdから作業ディレクトリ外をimportすると、**初回に承認ダイアログ**が出る。断ると以降無効のまま。userスコープ（`~/.claude/`）は自分が書いたものとして無条件でロードされる。**`AGENTS.md`からの外部importではダイアログが出ず、そのプロジェクトで既に承認済みのときだけロードされる**（未承認なら黙って落ちる） | LOW |

**`@import`はコンテキストを減らさない。**起動時に全部展開される。減らしたいなら
`paths`付きのruleかskillへ移す。

## 矛盾

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| X1 | 自己矛盾がない | 同一ファイル内で相反するルール | HIGH |
| X2 | `.claude/rules/`と矛盾していない | 同じ指示で内容が違う | HIGH |
| X3 | 親子間で矛盾していない | モノレポの階層 | HIGH |

**矛盾があるとClaudeはどちらかを任意に選ぶ**（"Claude may pick one arbitrarily"）。
どちらが勝つかは決まっていないので、「優先順位で解決される」と説明しない。

モノレポで他チームのCLAUDE.mdが拾われるなら`claudeMdExcludes`で除外できる
（globで絶対パスにマッチ。任意のsettingsレイヤーに書け、配列はマージされる）。
**managed policyのCLAUDE.mdは除外できない。**

## コンパクション後の挙動

| 対象 | `/compact`後 |
|---|---|
| プロジェクトルートのCLAUDE.md | **再読込されて再注入される** |
| サブディレクトリのネストしたCLAUDE.md | **戻らない。**そのディレクトリのファイルを次に読むまで |
| `paths`付きのrule | **戻らない。**マッチするファイルを次に読むまで |
| 会話中にだけ与えた指示 | 消える |

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| **CP1** | **長いセッションで効き続ける前提の指示が、戻らない場所に置かれていないか** | ネストしたCLAUDE.mdや`paths`付きruleに「セッション全体に効かせたい指示」を置いていないか | MEDIUM |

## セキュリティ

| # | チェック | ルール | 深刻度 |
|---|---|---|---|
| F1 | シークレットがない | APIキー、トークン、パスワード | CRITICAL |
| F2 | 絶対ユーザーパスがない | `/Users/name/...`は他のメンバーで壊れる | HIGH |

## 静的監査では測れないもの

| 測れない | 測るには |
|---|---|
| 実際にロードされているか | `/context`の **Memory files** を見る。**直接読まれた`AGENTS.md`はここに出ない**ので、対話セッションの開始時に出る`no CLAUDE.md found; AGENTS.md loaded: <path>`の行を見る（`claude -p`には出ない。実測 2026-09-19） |
| 守られているか | 該当する作業を実際に回して観察する |
| どのファイルがいつ・なぜロードされたか | **`InstructionsLoaded`フック**でログを取る。**直接読まれた`AGENTS.md`では発火しない**（`CLAUDE.md`がimport / symlinkした`AGENTS.md`なら発火する） |
| 削れる行はどれか | `/doctor`のtrim提案（v2.1.206以降。コードベースから導ける内容を切り、落とし穴・理由・ツール既定と違う規約を残す） |

**既定（`instructionFiles: claude-md-or-agents-md`）では、`AGENTS.md`は作業ディレクトリとその上位に
`CLAUDE.md` / `.claude/CLAUDE.md` / `CLAUDE.local.md`が1つも無いときだけプロジェクト指示として読まれる**
（v2.1.277以降）。`claude-md-and-agents-md`にすると両方が載り、`claude-md`では`AGENTS.md`を読まない。
この設定は`~/.claude/settings.json`か`--settings`かmanagedの`pluginConfigs`の`agents-md@builtin`に置く
（project / localのsettingsでは無視される）。`~/.claude/CLAUDE.md`とmanaged policy、
`.claude/rules/`はこの判定に数えられず、`AGENTS.md`と並んでロードされる。空ファイルと空白だけのファイルは
無いものとして扱われ、`AGENTS.md`側へ倒れる（実測 2026-09-19 / v2.1.278）。

**直読みが効かないセッションがある。**Bedrock / Vertex / Foundry、telemetryを切った環境、インストールや
アップグレード直後の初回セッション、`disableAllHooks` / `allowManagedHooksOnly`、`agents-md`プラグインを
無効にした場合、リモートワークスペースでは`CLAUDE.md`しか読まない。**`CLAUDE.md`を持たず`@AGENTS.md`のimportもsymlinkも張っていない
構成は、これらのセッションで規約が0枚になる。**そこを使う可能性があるなら指摘する。

**二重に載るかはパスで決まる。**重複排除が効くのは`CLAUDE.md`が同じパスをimportまたはsymlinkしている
ときで、これは指摘しない。**内容をコピーしたり`@import`を展開したりして別ファイルにした構成は二重に載る**ので、
`claudeMdExcludes`でどちらかを落とすまで指摘する。**除外が効いたかはセッション内から観測できない**
（`/context`にも`InstructionsLoaded`にも出ない）ので、確かめるなら開始時の`AGENTS.md loaded:`行が
消えたことを見る。
