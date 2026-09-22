@../AGENTS.md

## Claude 固有

- 手順は Skill、ファイルに紐付く規範は `claude/rules/` に `paths` 付きで置く。
  **`paths` の無い rule は常時ロードされ、`paths` 付きは一致するファイルを読んだときだけ載る。**
  コマンドを流すだけの経路（`npm install`、`git push`）では載らないので、そこに要る規範はコアへ
- 共有したい知見は auto memory ではなく git 管理下へ書く（auto memory は公式に machine-local）
- 委任に使う役は `~/.claude/agents/` の `prose-reviewer` と `researcher` だけ。
  定義の `tools` へ `LSP` を足さない —— **書いても取り除かれ、エラーも出ない**
