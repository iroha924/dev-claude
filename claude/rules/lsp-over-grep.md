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

grep が劣るのは**同名の別物を拾い、別名や再エクスポート経由の参照を落とす**から。「参照は N 箇所」と
言い切るなら `findReferences` で数える。grep の件数は文字列一致の件数であって参照の件数ではない。

`No LSP server available for file type: .xxx` が返ったら、その言語にはサーバーが無いということ。
grep に切り替えればよく、サーバーの導入は別の判断（プラグインの追加が要る）。
