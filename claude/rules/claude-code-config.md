---
paths:
  - "**/.claude/**"
  - "**/CLAUDE.md"
  - "claude/**"
---

# Claude Codeの設定を変える前に

skills / rules / agents / hooks / settings.json / CLAUDE.mdを評価・変更するときは、**公式ドキュメントより先に`~/.claude/knowledge/`を開く**。

- 該当トピック: `claude-code-features.md`(hooks / skills / settings / プラグイン)、`agent-design.md`(subagent / ハーネス)、`context-engineering.md`、`prompting.md`、`models.md`
- 各項目の**適用状況**を読む。`見送り(理由)`と書かれているものを再提案しない
- 採らないと決めた機構は**設定リポジトリ直下の`README.md`** に節がある(「フックを置かない方針」「Bashのサンドボックスを使わない方針」)。`~/.claude/knowledge/README.md`ではないし、**作業中のプロジェクトのREADMEでもない**

公式ドキュメントは「今どう動くか」しか書かない。knowledgeの適用状況は**それをこの環境に当てて却下した記録**であり、読まずに提案すると却下済みの案を根拠付きで再提出することになる。

実測(2026-08-05): `--no-verify`を弾く`PreToolUse`フックを「3行で書ける」と提案した。READMEにはその実装が27行から669行のシェルパーサに膨れて廃止された経緯が書かれていた。

## 書くときはsymlinkの実体側を開く

`~/.claude/`配下がsymlinkになっている構成では、**そこを開いて編集すると`/rewind`が効かなくなる**。チェックポイントはsymlinkとハードリンクのパスを復元対象から外し、`Restored the code, but skipped N files`とだけ出す — どのファイルが飛ばされたかは表示されない。

読むのはどちらのパスでもよい。**書くときだけ実体側**、つまり設定リポジトリのワーキングツリーを開く。一次ソースと詳細は**設定リポジトリ直下の`README.md`**「なぜ symlink 側で編集しないのか」にある。
