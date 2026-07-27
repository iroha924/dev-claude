# hir4ta-developer

Claude Code の個人設定一式。`~/.claude` から symlink で参照させ、複数の PC で同じ設定を使う。

## セットアップ

```bash
git clone git@github.com:iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer
~/Projects/hir4ta-developer/install.sh
```

`install.sh` は `~/.claude` 配下に symlink を張る。既に実体のファイル・ディレクトリがある場合は `*.bak-<timestamp>` に退避してから張るので、既存環境で実行しても壊れない。

## 更新の流れ

`~/.claude/rules/foo.md` を編集すると symlink 経由で本リポジトリの実体が変わる。そのままここで commit して push すれば、他の PC では `git pull` だけで反映される（symlink なので再コピーは不要）。

```bash
cd ~/Projects/hir4ta-developer
git add -A && git commit -m "docs: ルールを更新" && git push
```

## 構成

```
claude/
├── CLAUDE.md          グローバル指示（全プロジェクト共通）
├── settings.json      権限・プラグイン・フック・言語設定
├── statusline.sh      ステータスライン（レート制限とコンテキスト使用量を表示）
├── agents/            サブエージェント定義
├── rules/             パス条件付きでロードされるルール
├── hooks/             フックスクリプト
├── local-marketplace/ 自作プラグイン（~/.claude/local-marketplace へ symlink）
├── scheduled-tasks/   定期実行タスク
└── skills/            スキル
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/` `rules/` `hooks/` `scheduled-tasks/` | ディレクトリごと symlink |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |

`skills` だけディレクトリ単位で張らないのは、`~/.claude/skills` に外部インストールのスキルが同居するため。`hallmark`（`nutlope/hallmark` を `~/.agents/skills/` へインストールしたもの）は `.skill-lock.json` の hash 管理下にあり、ディレクトリごと置き換えると巻き込んでしまう。

## このリポジトリに入れていないもの

| 対象 | 理由 |
| --- | --- |
| `~/.claude/project-configs/` | staging 検証用アカウントの**平文パスワード**を含む。ローカル限定 |
| `~/.claude/skills/hallmark` | 外部 OSS。`.skill-lock.json` で hash 管理されており、更新時に上書きされる |
| `projects/` `sessions/` `history.jsonl` `shell-snapshots/` 等 | Claude Code のランタイム生成物 |
