# Codex の呼び方

検証: codex-cli 0.157.1（2026-09-27）

Claude から Codex（`codex exec`）を呼ぶコマンドは、このファイルにだけ置く。他のスキルはここを参照する
（`tests/test_install.py` の `CodexCliTest` が、コードブロックの写しと付け忘れを落とす）。

## コマンド

依頼文と出力は実行ごとの一時ディレクトリ `<dir>` に置く。Bash の呼び出しをまたいでシェル変数は残らないので、パスは実際の値で書く。
cwd は対象のリポジトリにする。git リポジトリの外なら `--skip-git-repo-check` を足す。モデルと effort は渡さない（`~/.codex/config.toml` に従う）。

```bash
# 新しい会話
codex exec -s read-only --ignore-rules -o <dir>/out1.md - < <dir>/prompt1.md > <dir>/log1 2>&1
# 同じ会話の続き。<session id> は <dir>/log1 の `session id:` の行
codex exec resume <session id> -c 'sandbox_mode="read-only"' --ignore-rules -o <dir>/outN.md - < <dir>/promptN.md > <dir>/logN 2>&1
```

- Bash の `run_in_background` で投げ、完了の通知を待つ。重い依頼は 1 往復 10〜15 分かかる。途中で止めない
- 続ける見込みの無い 1 回きりなら、新しい会話に `--ephemeral` を足してよい（セッションファイルを残さない。付けた会話は resume できない）

## 必ず守ること

| 項目 | 理由 | 出典 |
|---|---|---|
| `--ignore-rules` を付ける | `~/.codex/rules/*.rules` の `prefix_rule(..., decision="allow")` に当たるコマンドは、`-s read-only` でも sandbox の外で走る。対話で「常に許可」した `git commit`・`git push`・`npm publish` などが溜まっている | 実測 2026-09-27: `git add` が通り index に書き込まれ、`--ignore-rules` を付けると `Operation not permitted` |
| 新しい会話は `-s read-only`、resume は `-c 'sandbox_mode="read-only"'` | `exec resume` には `-s` が無く、渡さずに再開すると `workspace-write` になる | 実測 2026-09-23: 付けないと `touch` が通った |
| 依頼文は `- < <dir>/prompt.md` で渡す | 引数で渡すと stdin を追加の文脈として読みに行き、stdin が閉じないと `Reading additional input from stdin...` で止まる。長文はクォートでも壊れる | 実測 2026-09-27 |
| 再開は `--last` ではなく session id で | `--last` は cwd の直近の会話を選ぶので、並行の依頼と取り違える | https://learn.chatgpt.com/docs/non-interactive-mode |
| 同じ session id を並行で resume しない | 同じ会話への並行の turn の順序は保証が確認できない。並行で頼むなら会話を分ける | 未検証（保証が見つからない） |

塞げる範囲: Claude が直接呼ぶ `codex exec` の shell コマンドについて、rules の allow による sandbox の回避だけ。
**read-only は読み取りを隔離しない**（リポジトリの外も `~/.codex/auth.json` も読める。README「委任の構成（素の claude で始める）」）。
プラグイン・MCP・フック経由の動作と、対話の Codex のサブエージェントは対象外。

## 受け取り

- `<dir>/out*.md`（`-o` の先）が最終の答え。`-o` は stdout にも同じものを出すので、log にも残る
- 終了コードが 0 でない、または出力が空なら `<dir>/log*` を読む。利用上限・障害で返らなかったら「Codex の返答なし」と明示する
- **終了コード 0 は、Codex の中で走ったコマンドの成功を意味しない**（openai/codex#15536）。検査を流したと書かれていたら、自分で同じコマンドを流して確かめる
- 読み終えた `<dir>` は消す

## バージョン行を上げるとき

1. 手元の `codex --version` と、上の「検証」の行のバージョンの間にある正式リリース（https://github.com/openai/codex/releases の `rust-vX.Y.Z`）のノートを先に読む
2. このファイルの各項目のうち、変わり得るものを実測し直し、表の日付を直す
3. 同じ変更の中で「検証」の行を上げる
