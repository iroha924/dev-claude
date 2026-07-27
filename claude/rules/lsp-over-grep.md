# シンボルの question は grep ではなく LSP に投げる

`LSP` ツールが使えるファイル（設定済みの言語サーバーがある拡張子）では、**シンボルに関する問いは
grep より先に LSP を試す**。`LSP` は deferred ツールなので、意識しないと存在ごと忘れる。

| 問い | 使うもの |
|---|---|
| この関数はどこで定義されている / 誰が呼んでいる | `goToDefinition` / `findReferences` |
| この値の型は / このシンボルは何 | `hover` |
| このファイル / プロジェクトにどんなシンボルがあるか | `documentSymbol` / `workspaceSymbol` |
| この interface の実装は / 呼び出し階層は | `goToImplementation` / `incomingCalls` / `outgoingCalls` |
| 文字列そのものを探す（ログ文言、TODO、設定値、コメント） | grep |

grep が劣るのは**同名の別物を拾い、別名や再エクスポート経由の参照を落とす**から。grep の件数は
文字列一致の件数であって参照の件数ではない。ただし件数を言い切る前に、次の節を必ず確認する。

## ワークスペース monorepo では境界を越えない

パッケージ同士がパッケージ名で import し合う構成（pnpm workspace 等）では、言語サーバーは
`@scope/b` を **ビルド済みの `dist/*.d.ts` に解決**し、`packages/b/src` まで辿らない。結果:

- `findReferences` は**自パッケージ内の参照しか返さない**
- import している側からの `goToDefinition` は**何も返さない**
- `documentSymbol` はどこでも動くので、**サーバーは健全に見えて欠落だけが見えない**

実測（iroha、TypeScript 7 内蔵 LSP）: `classifyCommandTarget` の `findReferences` は 2 ファイル
23 箇所を返したが、grep では別パッケージに 4 箇所あった。アダプタ側からの `goToDefinition` は
"No definition found"。

**grep より危険なのは、外す方向に外れること。** grep は過剰報告なので余計なヒットは見えて捨てられる。
こちらは過少報告で、欠けた参照は痕跡を残さない。「2 ファイルで使用」は事実として読まれ、
判断を変えたはずの参照が存在しないものとして扱われる。

- **リポジトリ全体の件数**を出すなら grep。パッケージ境界を越える参照はこれでしか数えられない
- **1 パッケージ内**の精度が要るときは `findReferences`（同名の別物を避け、再エクスポートを追う）
- 確かめ方: **越境していると分かっている呼び出し箇所**を 1 つ選んで `goToDefinition` する。
  何も返らなければ境界は不透明

根底にあるのは、**ビルド成果物を経由して解決するツールは API の形しか見ておらず、それを使う
コードを見ていない**ということ。

`No LSP server available for file type: .xxx` が返ったら、その言語にはサーバーが無いということ。
その場での対応は grep への切り替えでよい。導入はユーザーの判断なので、勝手に入れない。

## サーバーが無いと分かったとき

`LSP` ツールは**プラグインを入れるまで存在しない**。単独の設定項目ではないので、
「設定を有効にする」では有効にならない。公式マーケットプレイス (`claude-plugins-official`)
に言語ごとのプラグインがあり、**プラグインとは別に言語サーバーのバイナリが要る**。

| 言語 | プラグイン | 必要なバイナリ |
|---|---|---|
| C / C++ | `clangd-lsp` | `clangd` |
| C# | `csharp-lsp` | `csharp-ls` |
| Go | `gopls-lsp` | `gopls` |
| Java | `jdtls-lsp` | `jdtls` |
| Kotlin | `kotlin-lsp` | `kotlin-language-server` |
| Lua | `lua-lsp` | `lua-language-server` |
| PHP | `php-lsp` | `intelephense` |
| Python | `pyright-lsp` | `pyright-langserver` |
| Rust | `rust-analyzer-lsp` | `rust-analyzer` |
| Swift | `swift-lsp` | `sourcekit-lsp` |
| TypeScript | `typescript-lsp` | `typescript-language-server` |

`/plugin install <name>@claude-plugins-official` で入れて `/reload-plugins`。上表に無い言語は
自作の LSP プラグインで対応できる。

導入を提案してよいのは、**そのセッションで実際に grep が力不足だった**とき
（同名シンボルの取り違え、再エクスポート経由の参照漏れ）。「あると便利そう」では提案しない。

`rust-analyzer` と `pyright` は大規模リポジトリでメモリを大量に食う。重いと感じたら
`/plugin disable <name>` で切って組み込みの検索に戻せる、と伝える。

## 副次的な効果: 編集後の自動診断

プラグインが有効なとき、LSP は**ファイル編集のたびに型エラーと警告を自動で返す**。
ビルドを回さずに型エラー・import 漏れ・構文エラーが分かるので、
`goal-driven-execution.md` の verify を 1 段速く回せる。ナビゲーションだけの機能ではない。
