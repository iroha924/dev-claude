#!/bin/sh
# セッションの冒頭で LSP をロードさせる。
#
# **`LSP` は deferred ツールで、`ToolSearch` を打つまで名前しか見えない。** 呼んでも
# `InputValidationError` になる。規律そのものは `rules/lsp-over-grep.md` が既に持っているが、
# **読んだうえでロードの一手を省くと、そのセッションでは一度も使えないまま終わる**
# （実測。kanade-stock の App Proxy 実装で、定義位置と export 一覧を全部 grep で引いた）。
#
# だからここへ書くのは規律の再掲ではなく、**最初に打つ 1 コマンド**である。守ったかどうかを
# 自分で判定できる形にしないと、「知っているが今回は要らない」で毎回飛ばされる。
#
# **背景で走る subagent は LSP を持てない。** 公式 sub-agents ドキュメントが挙げる背景
# subagent の built-in 許可リスト（Read / Grep / Glob / Bash / … / Skill / ToolSearch）に
# `LSP` は無く、**`tools` へ書いても取り除かれる。しかもエラーは出ない**（tools が空集合に
# ならない限り）。委譲側のプロンプトへ何を書いても効かないので、**渡さないことが唯一の策**。
#
# SessionStart は stdout をそのままコンテキストへ入れる（公式 hooks ドキュメント）。
# JSON を組む必要は無い。
#
# **`sh` で書いてあるのは意図的。** 出力は固定文字列なので処理系は要らず、`node` を要求すると
# その解決に失敗したセッションでリマインダが黙って消える。node がバージョンマネージャ管理下に
# あると、それを有効化していない環境からの起動で実際に `node: command not found` になる（実測）。
# SessionStart はブロックしないので、**失敗しても止まらず、ただ効かなくなる** — このフックが
# 埋めようとしている「テキストに書いても守られない」状態へ静かに戻る。
cat <<'EOF'
code intelligence には LSP を使う。

**最初のツール呼び出しで `ToolSearch({query: "select:LSP"})` を打つ。** これを省くと `LSP` は
名前しか見えておらず、呼んでも InputValidationError になる。

- シンボルの定義・参照・型・実装・呼び出し階層は grep ではなく LSP で引く（`~/.claude/rules/lsp-over-grep.md`）
- 文字列そのものの探索（ログ文言、TODO、設定値、コメント、節番号）は grep でよい
- **リポジトリ全体の件数を言い切るときは grep。** 依存先がビルド成果物へ解決される構成では
  `findReferences` がパッケージ境界で止まり、**越境した参照を落としたまま件数を返す**。
  過少報告なので欠けたことに気付けない
- **シンボルの調査を subagent へ渡さない。** 背景で走る subagent からは `LSP` が取り上げられる
  （公式 sub-agents ドキュメントの許可リストに無い）。`tools` へ書いても消え、エラーも出ないので、
  委譲した時点で必ず grep へ落ちる。ファイル横断の grep や読み込みだけを渡す
- 言語サーバーが無いファイルでは `No LSP server available` が返る。その場は grep へ切り替える
EOF
