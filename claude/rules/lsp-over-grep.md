# シンボルのquestionはgrepではなくLSPに投げる

`LSP`ツールが使えるファイル（設定済みの言語サーバーがある拡張子）では、**シンボルに関する問いは
grepより先にLSPを試す**。`LSP`はdeferredツールなので、意識しないと存在ごと忘れる。

**呼ぶ前にロードが要る。** 下表を見て「LSPを使う」と決めた時点で、まずこれを叩く:

```
ToolSearch({query: "select:LSP", max_results: 3})
```

これを省くと`LSP`は名前しか見えておらず、呼んでも`InputValidationError`になる。
「忘れる」の実体はこの1手であり、ロードさえすれば以降はそのセッション中ずっと呼べる。

| 問い | 使うもの |
|---|---|
| この関数はどこで定義されている / 誰が呼んでいる | `goToDefinition` / `findReferences` |
| この値の型は / このシンボルは何 | `hover` |
| このファイル / プロジェクトにどんなシンボルがあるか | `documentSymbol` / `workspaceSymbol` |
| このinterfaceの実装は / 呼び出し階層は | `goToImplementation` / `incomingCalls` / `outgoingCalls` |
| 文字列そのものを探す（ログ文言、TODO、設定値、コメント） | grep |

grepが劣るのは**同名の別物を拾い、別名や再エクスポート経由の参照を落とす**から。grepの件数は
文字列一致の件数であって参照の件数ではない。ただし件数を言い切る前に、次の節を必ず確認する。

## パッケージ境界を越えない

**言語サーバーが越境参照をビルド成果物に解決する構成では、そこで探索が止まる。** 依存先の
ソースではなく、そこから生成されたインターフェース（型定義・パッケージメタデータ・
コンパイル済みアーティファクト）に当たるため、定義まで辿り着けない。**言語を問わず起きる** —
ワークスペース内パッケージを名前でimportする形、ベンダリングされた依存、
ビルド済みライブラリへのリンク、いずれも同じ形になる。結果:

- `findReferences`は**自パッケージ内の参照しか返さない**
- importしている側からの`goToDefinition`は**何も返さない**
- `documentSymbol`はどこでも動くので、**サーバーは健全に見えて欠落だけが見えない**

実測（TypeScript のワークスペース。言語サーバーが `@scope/b` を `dist/*.d.ts` へ解決し
`packages/b/src` まで辿らなかった）: あるシンボルの`findReferences`は2ファイル23箇所を
返したが、grepでは別パッケージに4箇所あった。越境側からの`goToDefinition`は
"No definition found"。**この形はTypeScript固有ではない。**同じ検証を、自分の言語の
越境呼び出し1箇所で必ず行うこと（下の「確かめ方」）。

**grepより危険なのは、外す方向に外れること。** grepは過剰報告なので余計なヒットは見えて捨てられる。
こちらは過少報告で、欠けた参照は痕跡を残さない。「2ファイルで使用」は事実として読まれ、
判断を変えたはずの参照が存在しないものとして扱われる。

- **リポジトリ全体の件数**を出すならgrep。パッケージ境界を越える参照はこれでしか数えられない
- 境界の有無は**言語ではなく構成で決まる**。単一パッケージなら越境自体が無いので、この節は当たらない
- **1パッケージ内**の精度が要るときは`findReferences`（同名の別物を避け、再エクスポートを追う）
- 確かめ方: **越境していると分かっている呼び出し箇所**を1つ選んで`goToDefinition`する。
  何も返らなければ境界は不透明

根底にあるのは、**ビルド成果物を経由して解決するツールはAPIの形しか見ておらず、それを使う
コードを見ていない**ということ。

`No LSP server available for file type: .xxx`が返ったら、その言語にはサーバーが無いということ。
その場での対応はgrepへの切り替えでよい。導入はユーザーの判断なので、勝手に入れない。

## 背景で走るsubagentはLSPを持てない

**調査をsubagentへ渡した時点でgrepへ落ちる。** 公式のsub-agentsドキュメントが挙げる、
背景subagentが保持するbuilt-inツールの一覧に`LSP`は無い。

> a background subagent keeps every MCP tool but only these built-in tools: `Read`, `Grep`,
> `Glob`, `Bash`, `PowerShell`, `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`,
> `TodoWrite`, `Skill`, `ToolSearch`, ... Claude Code removes every other built-in tool from a
> background subagent, **whether inherited or listed in the `tools` field**

**`tools`へ書いても取り除かれ、エラーも出ない**（`tools`が空集合へ解決しない限り）。
エージェント定義へ`LSP`を足すと、**書いたのに効かない**状態になる。`Skill`を書き忘れると
スキルを呼べないのとは向きが逆で、書いても効かない側なので気付けない。

- **シンボルの調査を委譲しない。** 自分でLSPを引く
- 委譲してよいのは、ファイル横断のgrepと読み込みで足りる調査
- `.claude/agents/*.md`の`tools`へ`LSP`を足さない

`investigate-before-asking.md`は「必要ならサブエージェントに調査を委譲してでも調べ切る」と
書いているが、**シンボルの調査はその例外**である。委譲すると精度が下がる。

## サーバーが無いと分かったとき

`LSP`ツールは**プラグインを入れるまで存在しない**。単独の設定項目ではないので、
「設定を有効にする」では有効にならない。言語ごとの公式プラグインと、それとは別に必要な
言語サーバーのバイナリの対応表は`~/.claude/knowledge/claude-code-features.md`の
「code intelligence (LSP) はプラグインを入れるまで存在しない」を開く。

導入を提案してよいのは、**そのセッションで実際にgrepが力不足だった**とき
（同名シンボルの取り違え、再エクスポート経由の参照漏れ）。「あると便利そう」では提案しない。
導入するかはユーザーの判断なので、勝手に入れない。

## 副次的な効果: 編集後の自動診断

プラグインが有効なとき、LSPは**ファイル編集のたびに型エラーと警告を自動で返す**。
ビルドを回さずに型エラー・import漏れ・構文エラーが分かるので、
`goal-driven-execution.md`のverifyを1段速く回せる。ナビゲーションだけの機能ではない。
