# hir4ta-developer

Claude Code の個人設定一式。`~/.claude` から symlink で参照させ、複数の PC で同じ設定を使う。

## Contents

- セットアップ
- 更新の流れ
- 構成
- フックを置かない方針
- Bash のサンドボックスを使わない方針
- 公式情報ウォッチ（GitHub Actions による自動運用）
- Web アプリ
- このリポジトリに入れていないもの

## セットアップ

```bash
git clone git@github.com:iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer
~/Projects/hir4ta-developer/install.sh
```

`install.sh` は `~/.claude` 配下に symlink を張る。既に実体のファイル・ディレクトリがある場合は `*.bak-<timestamp>` に退避してから張るので、既存環境で実行しても壊れない。

## 更新の流れ

**編集はリポジトリ側のパスで行う。**`~/.claude/rules/foo.md`（symlink）を編集しても symlink 経由で同じ実体が変わるので結果は同じだが、**`/rewind` が効かなくなる**（理由は下記）。

```bash
cd ~/Projects/hir4ta-developer
$EDITOR claude/rules/foo.md
git add -A && git commit -m "docs: ルールを更新" && git push
```

他の PC では `git pull` だけで反映される（symlink なので再コピーは不要）。

### なぜ symlink 側で編集しないのか

Claude Code のチェックポイント機能は、**symlink とハードリンクのパスを復元しない**。

> Checkpointing doesn't rewind symlinked or hard-linked files. … Claude Code skips any tracked path that is a symlink or hard link and shows a `Restored the code, but skipped N files` warning.
> — [Checkpointing](https://code.claude.com/docs/en/checkpointing)

このリポジトリは配布方式が丸ごと symlink なので、`~/.claude/` 側のパスで編集すると **`/rewind` の「コードを復元」がそのファイルだけ黙って素通りする**。警告は出るがスキップ件数だけで、どのファイルかは表示されない（`/debug` を有効にすれば `~/.claude/debug/<session-id>.txt` に記録される）。

リポジトリ側の実体ファイルを編集していれば通常どおり復元される。

なお subagent が行った編集も復元されない。ただし `context: fork` を**フォアグラウンド**で走らせた場合（`background: false`）は呼び出したターン内の編集なので復元対象になる。

## 構成

```
claude/
├── CLAUDE.md          グローバル指示（全プロジェクト共通）
├── settings.json      権限・プラグイン・言語設定
├── statusline.sh      ステータスライン（レート制限とコンテキスト使用量を表示）。未使用 — `settings.json` の `statusLine` は Orca を呼ぶ
├── agents/            サブエージェント定義
├── hooks/             フック本体（下記「フックを置かない方針」の例外 1 つだけ）
├── rules/             常駐ルールと、`paths` で対象ファイルを絞ったルール
├── scheduled-tasks/   週次ルーティンの手順書と帳簿
└── skills/            スキル
knowledge/             公式情報ウォッチが蓄積するベストプラクティス集（~/.claude/knowledge へ symlink）
lib/                   検索ロジック（CLI と Vercel Function で共有）
api/                   Vercel Function（検索だけサーバー側を通す）
scripts/               knowledge と帳簿を Supabase へ同期する
supabase/migrations/   DB スキーマ
web/                   閲覧用の Web アプリ（Vite + React + shadcn）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/` `hooks/` `rules/` | ディレクトリごと symlink |
| `claude/scheduled-tasks/` | 張らない。GitHub Actions がリポジトリ相対で読むので、`~/.claude` 側は経路に入らない |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |
| `knowledge/`（リポジトリ直下） | `~/.claude/knowledge` として symlink。常駐ロードはされず、必要時に参照される |

`skills` だけディレクトリ単位で張らないのは、`~/.claude/skills` に外部インストールのスキルが同居するため。`hallmark`（`nutlope/hallmark` を `~/.agents/skills/` へインストールしたもの）は `.skill-lock.json` の hash 管理下にあり、ディレクトリごと置き換えると巻き込んでしまう。

## フックを置かない方針

`PreToolUse` フックは廃止した。個人用のルールセットに対して割に合わなかった。

- 元は `--no-verify` を弾く 27 行だった。「`bash -c` 経由なら抜ける」「`eval` なら抜ける」を塞ぐうちに 669 行のシェルパーサになり、回帰テストが 232 件まで膨らんだ
- **シェル構文は実質無限なので、この方向に終端がない**。1 つ塞ぐと隣の面が開く
- そして実際に危険だったバグは全部、その複雑さ自体が原因だった。終了ステータスの取りこぼしで全チェックが無効化、文字ループが二次オーダーでタイムアウト → fail-open、`bash` 3.2 非対応で macOS では無検査。素朴な実装なら起きない
- 脅威モデルが違う。ここでコマンドを書くのは Claude であって、フックを騙そうとする攻撃者ではない。現実の失敗は「うっかり `--no-verify`」であり、それは `rules/git-commit.md` と `settings.json` の `permissions` で足りる

`CLAUDE.md` の最上位に「KISS は他のすべてのルールに優先する」と書いてある以上、その隣に 669 行のパーサを置いておくのは筋が通らない。**ウォッチ／監査ルーティンがフックの追加を提案してきた場合も、この判断を覆す新しい根拠がない限り採用しない。**

例外は 3 つあり、どれも**コマンドを検査しない**ので上の「終端がない」問題は起きない。

- `SessionStart` の `require-lsp.sh`。`LSP` ツールは deferred なので、ロードを促さないと存在ごと忘れて grep に落ちる（実測は `rules/lsp-over-grep.md`）。ルールのテキストに書いても守られなかったので機構へ寄せた。出力は固定
- `claude-watch.sh`。`InstructionsLoaded` / `UserPromptSubmit` / `SubagentStart` / `SubagentStop` / `PostCompact` の 5 イベントを [claude-watch](https://github.com/iroha924/claude-watch) へ転送して、ルール・スキル・サブエージェントが実際に使われているかを計測する。`async: true` で会話をブロックせず、リスナーが居なければ curl が即あきらめて `exit 0` する
- Orca の `~/.orca/agent-hooks/claude-hook.sh`。11 イベント（`PreToolUse` / `PostToolUse` / `PostToolUseFailure` / `PermissionRequest` / `Stop` / `StopFailure` / `TeammateIdle` / `SessionStart` / `UserPromptSubmit` / `SubagentStart` / `SubagentStop`）のペイロードを `127.0.0.1` の Orca へ POST する。Orca のインストーラが `settings.json` へ直接書き込むので、**手で足したものではない**

Orca の分だけ `PreToolUse` を含み `async` も付いていないため、上の 2 つとは性質が違う。それでも受け入れているのは次の理由による。

- 検査ではなく転送なので、`--no-verify` パーサのような「1 つ塞ぐと隣が開く」構造を持たない。コマンド文字列を読まない
- 待ち時間に上限がある。`curl` が `--connect-timeout 0.5 --max-time 1.5`、フック側も `timeout: 10`
- Orca のペインの外では即 `exit 0` する。`ORCA_AGENT_HOOK_PORT` / `ORCA_AGENT_HOOK_TOKEN` / `ORCA_PANE_KEY` が揃わなければ curl まで到達しない
- 他の PC では `~/.orca/agent-hooks/claude-hook.sh` が無いので、`settings.json` 側の `[ -f ]` ガードが stdin を捨てて終わる。`install.sh` はこのスクリプトを配らない（Orca 自身が置く）

Orca を使わなくなったらこの 11 エントリは消してよい。消し忘れても上の 3 点目と 4 点目で無害に空振りする。

スキルやフックを削除した後は、他の PC で `install.sh` を再実行する。`git pull` はリポジトリ側のファイルを消すだけで `~/.claude` の symlink は残るため、矢印だけがリンク切れとして居座る。`install.sh` はリンク先が本リポジトリ配下の壊れた symlink だけを削除するので、外部インストールのスキルは巻き込まない。

## Bash のサンドボックスを使わない方針

`settings.json` に `sandbox` は置かない。捨てたフックの受け皿として「実行後の到達範囲を OS に強制させる」狙いで入れたことがあるが、`~/.claude` の更新や `install.sh` の再実行のような日常の書き込みが弾かれ、その都度サンドボックスを解除して回す運用になった。

**削除で開いたままになる穴**は `rules/ai-agent-security.md` に書いてあるとおり。`permissions.deny` の `Read(...)` は Bash 経由を塞がず、Bash パターンは前方一致で迂回できる。`~/.ssh` `~/.aws` `~/.gnupg` は `permissions.deny` の `Read(...)` と一部の `Bash(cat ...)` パターンでのみ守られている状態に戻る。`autoAllowBashIfSandboxed` による確認プロンプトの削減も失われる（`permissions.defaultMode` が `auto` なので大半は分類器が処理する）。

導入時の設定内容・OS 別セットアップ・相性の悪いコマンドの調査結果（`gh` の TLS 検証失敗、SSH がプロキシを通らない、pnpm ストアだけを `allowWrite` する理由）は git 履歴に残している。

```bash
git log -S'excludedCommands' -- README.md
```

## 公式情報ウォッチ（GitHub Actions による自動運用）

`.github/workflows/weekly-docs.yml` が週 1 回、このリポジトリを最新のベストプラクティスに追従させる:

| ジョブ | 役割 |
| --- | --- |
| `watch` | 公式ドキュメント・ブログ・リリースの新着を検出し、要約・トリアージ。rules/skills/agents に影響する知見は PR で提案 |
| `audit` | リポジトリ全体を `knowledge/` と突き合わせて監査。陳腐化検出・スコアカード更新・修正 PR |

日曜 8:00 JST（土曜 23:00 UTC）に走る。**順序は `needs` で保証している。** audit は外部を一切取得せず `knowledge/` を読んで突き合わせるだけなので、それを埋める watch が先に走らないと 1 週間古い蓄積を監査することになる。cron は 1 本だけで、時刻差ではなく `needs` に依存させてあるので、実行が遅れても順序は崩れない。

認証は **`claude setup-token` で作るサブスクのトークン**（`CLAUDE_CODE_OAUTH_TOKEN`）を使う。API キーだと従量課金になり、実測で watch 1 回が **$5.12** だった（2026-08-06、既定モデルが `claude-opus-5[1m]` で 52 ターン）。公式に「OAuth トークンで認証した実行はサブスクを消費し、API 課金にならない」と明記されている。

**Claude に資格情報を渡していない。** Claude はファイルを編集するだけで、commit / push / PR 作成はワークフローの bash が行う（`claude/rules/ai-agent-security.md` の「推論する層と資格情報を持つ層を分離する」）。公式の action が「起動されたブランチ以外へ push しない」「PR は作らない」をシステムプロンプトで強制しているため、Claude 側に任せても成立しないという事情も重なる。

手順の実体は `claude/scheduled-tasks/<name>/SKILL.md` の 1 つだけ。ワークフローがそれを `.claude/skills/` へ写して `/<name>` として起動する（公式の「リポジトリのスキルは `.claude/skills/` に置く」に従うため）。`--append-system-prompt` で「commit / push / PR はしない」を伝えているので、手順書の該当節は読み飛ばされる。

**そのぶん、PR を作った後の帳簿更新もワークフローの仕事になる。** Claude は提案を `status: "planned"` として予約するだけで、ブランチと PR ができるのは Claude が終了した後なので、`branch` と `pr_url` を知り得ない。`.github/actions/run-routine/record-pr.py` が `gh pr create` の直後にこの 2 つを帳簿へ書き戻して `open` へ昇格させる。**これが無いと `planned` のまま滞留し、翌週以降の再試行が 3 回で打ち切られて、実在する PR が「棄却済み」として記録される。**

手順書は `claude/scheduled-tasks/claude-docs-watch/SKILL.md` と `claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md`。巡回結果・提案 PR の結末・監査スコアの全履歴は `claude/scheduled-tasks/claude-docs-watch/history.json` に追記専用で蓄積される。**ルーティンは帳簿を書くところまでを担い、閲覧用の画面は持たない**。閲覧は下記の Web アプリが担う。

**リポジトリ設定を 1 つ有効化しておく必要がある。** Settings → Actions → General → Workflow permissions の **Allow GitHub Actions to create and approve pull requests**。既定では off で、その状態だとワークフローの `gh pr create` が `GitHub Actions is not permitted to create or approve pull requests` で失敗する。ブランチの push までは成功するので、提案そのものは残る。

運用ルール:

- ルーティンが main へ直接 push するのは帳簿（`state.json`・`history.json`・`freshness.json`）と `knowledge/` のみ。rules/skills/agents/CLAUDE.md の変更は必ず PR 経由
- 提案 PR を**マージせず close した場合、その提案は再提出されない**（リジェクト記憶）。理由を PR コメントに残しておくと次回以降の判断材料になる

## Web アプリ

`knowledge/` と帳簿を引くための画面。git が SSOT で、**DB はその投影**（`knowledge/` を消して DB 一本化にはしない — `install.sh` が `~/.claude/knowledge` へ symlink しており、他プロジェクトの Claude Code はネットワークもキーも無しにファイルとして読む）。

| 層 | 中身 |
| --- | --- |
| 書く | `knowledge/*.md` と帳簿 JSON。編集は git、レビューは PR の diff |
| 投影 | `scripts/sync-to-db.mjs` が push 時に Supabase へ upsert。差分だけ埋め込むので再実行は 0 トークン |
| 引く | `web/`（一覧・帳簿）と `api/search.ts`（voyage の埋め込み + rerank-2.5） |

### 読み取りの認可

**`to authenticated using (true)` は使わない。** publishable key はブラウザのバンドルに載る＝公開情報なので、それだけだと「URL を知る人が任意の GitHub アカウントでサインインすれば全件読める」状態になる（Supabase 公式も `TO authenticated` 単独を BOLA / IDOR として挙げている）。

- 読み取りの認可は Postgres の RLS 1 箇所。`app_owner` に登録された `auth.users.id` だけが読める。**空なら誰も読めない**
- ブラウザは publishable key + 自分の JWT で Supabase を直接叩く。secret key は CLI と CI にしか無く、**Vercel には置かない**
- 検索だけ `api/` を通るのは voyage のキーを隠すため。RLS が 0 行を返すのでは遅い（埋め込みと rerank の代金は先に出る）ので、`lib/authz.ts` が JWT の `sub` を `OWNER_USER_ID` と突き合わせて先に弾く。判定を純関数にしてあるのは拒否経路をテストで踏むため（`bun test`）
- 認可に `user_metadata` を使わない。利用者自身が `updateUser` で書き換えられる

### 初期設定

1. Supabase の Authentication > Sign In / Providers で GitHub を有効化し、GitHub 側で OAuth App を作って Client ID / Secret を貼る。Callback は `https://<ref>.supabase.co/auth/v1/callback`
2. アプリからサインインする（ここで `auth.users` に行ができる）
3. その uuid を許可する:
   ```sql
   insert into app_owner (user_id, note) values ('<auth.users.id>', 'github:iroha924');
   ```
4. 同じ uuid を Vercel の `OWNER_USER_ID` に入れる

### ローカル

```
bun install
bun run dev      # web/ を Vite で起動
bun run check    # biome + tsc + web の typecheck + bun test
bun run search "サブエージェントをいつ使うべきか"
```

`vercel.json` の SPA 用 rewrite（`/(.*)` → `/index.html`）が `/api/*` を潰さないのは、Vercel が**ファイルシステムを rewrite より先に見る**と公式に明記しているため。

`framework: null` は「Other」を明示するもの（公式に `null` = Other と記載）。これを書かないと Vercel が `web/` の Vite を検出して Framework Preset と **Root Directory を `web` に先に埋めてくる**。`web` を root にすると `api/` と `bun.lock` が参照範囲から外れる（公式に「その外のファイルにアクセスできない」と明記）ので、**Root Directory はリポジトリルートのまま**にする。

`installCommand` は**書かない**。`bun.lock` があれば Vercel が Bun を自動検出して `bun install` を走らせる（公式の対応表で Bun >= 1.2）。逆に明示すると「指定したパッケージマネージャのうちビルドコンテナで最も古い版を使う」と公式に書かれており、テキスト形式の `bun.lock` を読めない 1.2 未満を掴む危険がある。

## このリポジトリに入れていないもの

| 対象 | 理由 |
| --- | --- |
| `~/.claude/project-configs/` | staging 検証用アカウントの**平文パスワード**を含む。ローカル限定 |
| `~/.claude/skills/hallmark` | 外部 OSS。`.skill-lock.json` で hash 管理されており、更新時に上書きされる |
| `~/.claude/projects/<repo>/memory/`（auto memory） | 公式に machine-local と規定されており、そもそも同期できない。下記参照 |
| `projects/` `sessions/` `history.jsonl` `shell-snapshots/` 等 | Claude Code のランタイム生成物 |

### auto memory は同期されない

Claude は会話中に気づいたこと（ビルドコマンド、デバッグの勘所、好み）を auto memory に自動保存する（デフォルト有効）。これは `~/.claude/projects/<repo>/memory/` に置かれ、**公式に machine-local と明記されている** — 同じリポジトリで作業していても PC ごとに別の内容が貯まる。

このリポジトリの目的は「複数 PC で同じ設定」なので、ここは意識的に境界を引いてある。**恒久的に共有したい知見は auto memory ではなく git 管理下**（`claude/rules/`・`claude/CLAUDE.md`・`knowledge/`）**に書く**。この振り分けは `claude/CLAUDE.md` の「知見をどこに書くか」に表で書いてあり、Claude 自身がそれを読んで判断する。

auto memory 自体は無効化していない。リポジトリ固有・マシン固有の事実はむしろそこに置くのが正しく、切ると毎回学び直すことになる。
