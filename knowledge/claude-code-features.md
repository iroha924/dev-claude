# claude-code-features — Claude Code の機能

## v2.1.219: Opus 5 対応と新設定・新フックイベント(2026-07-24)

- 出典: [claude-code v2.1.219 release](https://github.com/anthropics/claude-code/releases/tag/v2.1.219)(2026-07-24)
- 追加日: 2026-07-27
- 適用状況: 見送り(2026-07-28 の週次監査で判断。`sandbox.network.strictAllowlist` は sandbox 未設定のため対象なし、`workflowSizeGuideline` は既定で足りており YAGNI。新フックイベント `DirectoryAdded` はフック廃止方針の対象外)

- Claude Opus 5 がデフォルトの Opus モデルに
- 新設定: `sandbox.network.strictAllowlist`、`workflowSizeGuideline`
- 新フックイベント: `DirectoryAdded`
- ネストされたサブエージェントが深さ 3 まで可能に
- `/code-review` はバックグラウンドのサブエージェントとして実行される(v2.1.218)

## 「レビュアーは健全なコードにも指摘を出す」— 全件対応は過剰実装を生む(2026-07-27)

- 出典: [Best practices for Claude Code](https://code.claude.com/docs/en/best-practices)(取得日 2026-07-27)
- 追加日: 2026-07-27
- 適用状況: 反映済み (`claude/rules/code-review-triage.md`「直す基準を先に決める」)

- 指摘を探せと指示されたレビュアーは、対象が健全でも指摘を出す。それが依頼された仕事だから
- 全件を直そうとすると、余計な抽象レイヤー・防御的コード・起こりえないケースのテストが積み上がる
- 公式の推奨は「correctness か明示要件に効くものだけを finding として扱い、残りは optional とする」
- 「全 finding を漏れなく読む」規律と「読んだものを全部直す」は別物。前者は維持し、後者に基準を置く

## auto memory はマシンローカルで、複数 PC 間で同期されない(2026-07-27)

- 出典: [How Claude remembers your project](https://code.claude.com/docs/en/memory)(取得日 2026-07-27)
- 追加日: 2026-07-27
- 適用状況: 反映済み (`claude/CLAUDE.md`「知見をどこに書くか」、`README.md`)

- auto memory はデフォルト有効。保存先は `~/.claude/projects/<project>/memory/`
- `<project>` は git リポジトリから導出され、同一リポジトリの全 worktree で共有される
- 公式に "not shared across machines or cloud environments" と明記。同じリポジトリでも PC ごとに内容が分岐する
- `MEMORY.md` は先頭 200 行または 25KB のみセッション開始時にロードされる。トピックファイルは必要時に読まれる
- サブエージェントは親の auto memory を継承しない(fork は例外)
- 設定で無効化 (`autoMemoryEnabled: false`) や保存先変更 (`autoMemoryDirectory`) が可能。ただし checked-in な `.claude/settings.json` に書いた `autoMemoryDirectory` はセキュリティ上無視される

## skills フロントマターの未活用フィールド(2026-07-27)

- 出典: [Extend Claude with skills](https://code.claude.com/docs/en/skills)(取得日 2026-07-27)
- 追加日: 2026-07-27
- 適用状況: 反映済み (`when_to_use` を 9 スキルに追加。`paths` は見送り、理由は下記)

- `when_to_use`: トリガーフレーズや依頼例を書く欄。`description` に追記される形で扱われ、**両者の合計が 1,536 文字で切られる**
- `user-invocable: false`: `/` メニューから隠す。ユーザーが直接呼ぶべきでない背景知識向け
- `effort`: スキル有効時の effort (`low`〜`max`)。機械的な処理を安く回せる
- `paths`: glob に一致するファイルを扱っているときだけ自動ロードする。rules の `paths` と同形式
- `agent`: `context: fork` 時に使うサブエージェント種別
- `${CLAUDE_SKILL_DIR}` / `${CLAUDE_PROJECT_DIR}` が展開されるのは **SKILL.md 本文と `allowed-tools` の Bash ルールのみ**。reference ファイル内では展開されない
- `background`: `context: fork` 時のみ有効。`false` で起動ターン内に結果を待つ(既定 `true` = バックグラウンド)
- ※ `disable-model-invocation: true` と `paths` は、スケジュールされたルーティンがスキルを呼び出す構成では使えない。前者は公式に「**スケジュールされたタスクがそのスキルをプロンプトとして発火したときも実行を止める**」と明記されている(v2.1.196 以降)。後者は自動ロード条件を絞る。空振りしてもエラーにならず静かに指摘ゼロになる
- ※ `allowed-tools` は**アクセス制限ではない**。公式に "It does not restrict which tools are available: every tool remains callable" と明記。起動ターン中の事前承認を与えるだけで、次のユーザーメッセージで解除される。ツールを実際に取り上げるのは `disallowed-tools` の側

## skillOverrides で他人のスキルを触らずに可視性を制御できる(2026-07-27)

- 出典: [Claude Code settings JSON schema](https://json.schemastore.org/claude-code-settings.json)(取得日 2026-07-27。2026-07-28 に `www.schemastore.org` からの 301 リダイレクト先へ更新)
- 追加日: 2026-07-27
- 適用状況: 反映済み (`claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md` の陳腐化スキャンに確認項目として追加)

- `skillOverrides` はスキルごとの可視性設定。値は `on` / `name-only` / `user-invocable-only` / `off`
- 外部インストールのスキルを、そのファイルを編集せずに Claude から隠せる
- **プラグイン由来のスキルには効かない**
- 関連: `skillListingBudgetFraction` はスキル一覧に割く context window の割合(デフォルト 0.01 = 1%)。超過分は description が短縮される

## code intelligence (LSP) はプラグインを入れるまで存在しない(2026-07-27)

- 出典: [Discover plugins](https://code.claude.com/docs/en/discover-plugins), [Tools reference](https://code.claude.com/docs/en/tools-reference)(取得日 2026-07-27)
- 追加日: 2026-07-27
- 適用状況: 反映済み (`claude/rules/lsp-over-grep.md` に公式プラグイン対応表)

- `LSP` ツールは設定項目ではなく、公式マーケットプレイスの言語別プラグインで有効化する
- 公式提供は 11 言語 (C/C++, C#, Go, Java, Kotlin, Lua, PHP, Python, Rust, Swift, TypeScript)。上表に無い言語は自作可能
- プラグインとは別に**言語サーバーのバイナリが必要**
- ナビゲーション(定義・参照・型・実装・呼び出し階層)に加え、**ファイル編集のたびに型エラーと警告を自動で返す**。ビルドを回さずに検証を 1 段速く回せる
- `rust-analyzer` と `pyright` は大規模リポジトリでメモリを大量に消費する。重ければ `/plugin disable` で切れる

## CLAUDE.md のブロックレベル HTML コメントは context に載らない(2026-07-27)

- 出典: [How Claude remembers your project](https://code.claude.com/docs/en/memory)(取得日 2026-07-27)
- 追加日: 2026-07-27
- 適用状況: 見送り(ルールの「なぜ」は本文に書くべきで、コメントに回すと重複するか、本文で書けていない言い訳になる。経緯や出典はこの knowledge/ が担当する)

- CLAUDE.md 内の `<!-- ... -->` は context に注入される前に除去される。トークンを消費しない
- コードブロック内のコメントは保持される。Read ツールで直接開けば人間には見える
- ルール本文を短く保ったまま、由来・出典・過去の失敗を残せる
- auto memory の `MEMORY.md` でも、frontmatter と HTML コメントは 200 行 / 25KB の上限計算から除外される(v2.1.211 以降)
