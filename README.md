# hir4ta-developer

Claude Code と Codex の個人設定一式。`~/.claude` と `~/.codex` から symlink で参照させ、複数の PC で同じ設定を使う。

**共通ルールは `AGENTS.md` 1 本**で、両ツールがこれを読む。ツール固有の指示だけを `claude/` と `codex/` に置く。

## Contents

- セットアップ
- 更新の流れ
- 構成
- フックを置かない方針
- Bash のサンドボックスを使わない方針
- 公式情報ウォッチ（GitHub Actions による自動運用）
- develop コマンド（Claude と Codex を並べる）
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
AGENTS.md              両ツール共通のルール（人間が編集するのはここ）
claude/
├── CLAUDE.md          Claude 固有の指示。1 行目の @../AGENTS.md で共通ルールを取り込む
├── settings.json      権限・プラグイン・言語設定
├── statusline.sh      ステータスライン（git の状態・コンテキスト使用量・レート制限を表示）
├── agents/            サブエージェント定義
├── rules/             常駐ルールと、`paths` で対象ファイルを絞ったルール
├── scheduled-tasks/   週次ルーティンの手順書と帳簿
└── skills/            スキル
codex/
└── agents/            Codex のサブエージェント定義（TOML）
zellij/
├── config.kdl         zellij 本体の設定（キーバインドとテーマ指定）
├── develop.kdl        開発用の 3 ペインレイアウト
└── themes/            gruvbox ベースの配色
bin/develop            そのレイアウトで zellij を起動するコマンド
zenn/                  記事投稿のルールと実例（symlink しない）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/` `rules/` | ディレクトリごと symlink |
| `claude/scheduled-tasks/` | 張らない。GitHub Actions がリポジトリ相対で読むので、`~/.claude` 側は経路に入らない |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |

`~/.codex` 側での対応:

| リポジトリ側 | `~/.codex` 側 |
| --- | --- |
| `AGENTS.md`（リポジトリ直下） | `~/.codex/AGENTS.md` として symlink |
| `codex/agents/` | ディレクトリごと symlink |
| `config.toml` | **配らない**。Codex 自身が marketplaces の `last_updated` などを書き換えるので、symlink にすると git が常に汚れる |

`skills` だけディレクトリ単位で張らないのは、`~/.claude/skills` に外部インストールのスキルが同居するため。Skills CLI（`npx skills`）で入れたものは `~/.agents/.skill-lock.json` の hash 管理下にあり、ディレクトリごと置き換えると巻き込んでしまう（現在は `sentry-cli` が該当）。

## フックを置く条件

個人用グローバル設定に `PreToolUse` フックは置いていない。過去に `--no-verify` を弾くフックを廃止した経緯がある。

- 元は 27 行だった。「`bash -c` 経由なら抜ける」「`eval` なら抜ける」を塞ぐうちに 669 行のシェルパーサになり、回帰テストが 232 件まで膨らんだ
- **シェル構文は実質無限なので、この方向に終端がない**。1 つ塞ぐと隣の面が開く
- そして実際に危険だったバグは全部、その複雑さ自体が原因だった。終了ステータスの取りこぼしで全チェックが無効化、文字ループが二次オーダーでタイムアウト → fail-open、`bash` 3.2 非対応で macOS では無検査。素朴な実装なら起きない
- 脅威モデルが違う。ここでコマンドを書くのは Claude であって、フックを騙そうとする攻撃者ではない。現実の失敗は「うっかり `--no-verify`」であり、それは `rules/git-commit.md` と `settings.json` の `permissions` で足りる

**この失敗が否定したのはフックという機構ではなく、開かれた面を塞ぐ設計である。**両者を混ぜて機構ごと禁じると、終端のある用途まで巻き添えになる。判定は次で行う。

置かない:

- 開かれた面（シェル構文、任意入力）を**塞ぐ**もの。1 つ塞ぐと隣が開き、収束しない
- 実害の証拠が無いのに機構で促すだけのもの。`SessionStart` で `LSP` の使用を促すフックをこの理由で外した（使いどころと限界は `claude/rules/lsp-over-grep.md` にルールとして残してある）

置いてよい:

- 判定対象が有限で、**塞がずに情報を足すだけ**のもの
- 過剰マッチが無害で、過小マッチが現状維持へ戻るだけのもの
- 決定的・短く・fail-open で、プローブを伴うもの

個人用グローバル設定には、この条件を満たすものが今のところ無い。**プロジェクトリポジトリは自分の基準で判断してよい** — 例として nomophyl は `scripts/agent-hooks/block-main-writes.ts`（main への直接書き込みを拒否）と `scripts/agent-hooks/surface-path-rules.ts`（変更パスに対応するルールを提示）を持つ。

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
| `audit` | リポジトリ全体を公式ドキュメントと突き合わせて監査。構造監査・陳腐化検出・スコアカード更新・修正 PR |

日曜 8:00 JST（土曜 23:00 UTC）に走る。**順序は `needs` で保証している。** 監査の内容自体は watch の結果に依存しないが、両者が同じ帳簿（`history.json`）へ追記するので直列化する。cron は 1 本だけで、時刻差ではなく `needs` に依存させてあるので、実行が遅れても順序は崩れない。

認証は **`claude setup-token` で作るサブスクのトークン**（`CLAUDE_CODE_OAUTH_TOKEN`）を使う。API キーだと従量課金になり、実測で watch 1 回が **$5.12** だった（2026-08-06、既定モデルが `claude-opus-5[1m]` で 52 ターン）。公式に「OAuth トークンで認証した実行はサブスクを消費し、API 課金にならない」と明記されている。

**Claude に資格情報を渡していない。** Claude はファイルを編集するだけで、commit / push / PR 作成はワークフローの bash が行う（`claude/rules/ai-agent-security.md` の「推論する層と資格情報を持つ層を分離する」）。公式の action が「起動されたブランチ以外へ push しない」「PR は作らない」をシステムプロンプトで強制しているため、Claude 側に任せても成立しないという事情も重なる。

手順の実体は `claude/scheduled-tasks/<name>/SKILL.md` の 1 つだけ。ワークフローがそれを `.claude/skills/` へ写して `/<name>` として起動する（公式の「リポジトリのスキルは `.claude/skills/` に置く」に従うため）。`--append-system-prompt` で「commit / push / PR はしない」を伝えているので、手順書の該当節は読み飛ばされる。

**そのぶん、PR を作った後の帳簿更新もワークフローの仕事になる。** Claude は提案を `status: "planned"` として予約するだけで、ブランチと PR ができるのは Claude が終了した後なので、`branch` と `pr_url` を知り得ない。`.github/actions/run-routine/record-pr.py` が `gh pr create` の直後にこの 2 つを帳簿へ書き戻して `open` へ昇格させる。**これが無いと `planned` のまま滞留し、翌週以降の再試行が 3 回で打ち切られて、実在する PR が「棄却済み」として記録される。**

手順書は `claude/scheduled-tasks/claude-docs-watch/SKILL.md` と `claude/scheduled-tasks/claude-docs-deep-audit/SKILL.md`。巡回結果・提案 PR の結末・監査スコアの全履歴は `claude/scheduled-tasks/claude-docs-watch/history.json` に追記専用で蓄積される。**ルーティンは帳簿を書くところまでを担い、閲覧用の画面は持たない**。結果は Actions のログと PR、帳簿 JSON を直接読む。

**リポジトリ設定を 1 つ有効化しておく必要がある。** Settings → Actions → General → Workflow permissions の **Allow GitHub Actions to create and approve pull requests**。既定では off で、その状態だとワークフローの `gh pr create` が `GitHub Actions is not permitted to create or approve pull requests` で失敗する。ブランチの push までは成功するので、提案そのものは残る。

運用ルール:

- ルーティンが main へ直接 push するのは帳簿（`state.json`・`history.json`・`freshness.json`）のみ。rules/skills/agents/CLAUDE.md の変更は必ず PR 経由
- 提案 PR を**マージせず close した場合、その提案は再提出されない**（リジェクト記憶）。理由を PR コメントに残しておくと次回以降の判断材料になる

## develop コマンド（Claude と Codex を並べる）

`develop` を叩くと、叩いたディレクトリで zellij が 3 ペインで開く。

| ペイン | 中身 | 役割 |
| --- | --- | --- |
| 左 40% | `claude` | 設計と実装のハブ。issue / Linear / ドキュメントのキャッチアップもここ |
| 中 35% | `codex` | レビューと第二意見 |
| 右 25% | シェル | git / テスト / 確認コマンド |

**Claude から Codex への受け渡しは `codex` プラグインが担う**（MCP ではなく CLI を直接叩く）。

- `/codex:transfer` — 現在の Claude セッションを**再開可能な Codex スレッドへ転送**する。返ってくる `codex resume <session-id>` を中央ペインに貼れば、**Claude が拾った issue の背景や設計の経緯を引き継いだ状態**で Codex が始まる
- `/codex:review` `/codex:adversarial-review` — git 状態に対するレビュー。`--wait` で同期、`--background` で非同期
- `/codex:status` `/codex:result` `/codex:cancel` — ジョブの確認・取得・中断
- `/codex:setup --enable-review-gate` — Claude が応答を終えるたびに Codex レビューを挟む（既定は無効。細かいやり取りのたびに待ちが入るので、要所で手動で叩く方が軽い）

### 見た目

配色は `zellij/themes/gruvbox-develop.kdl`（組み込みの `gruvbox-dark` が土台）。**アクティブなペインのタイトルに背景色を敷いてある** — 組み込みテーマは `frame_selected` の `background` が `0`（背景なし）で、文字色しか変わらず判別しづらいため。

キーバインドは **Unlock First**（`Ctrl g` で解除してからモードに入る）。既定の `Default` は `Ctrl b c f g h n o p q s t` の 11 個を奪い、**Claude Code の `Ctrl b` / `Ctrl o` / `Ctrl t` や中断の `Ctrl c` と衝突する**ため。

### 前提

zellij 本体は各 PC で入れる（公式の `THIRD_PARTY_INSTALL.md` が案内する方法）。

```bash
brew install zellij
```

`install.sh` は zellij が入っていなければレイアウトを張らずにスキップする。

## このリポジトリに入れていないもの

| 対象 | 理由 |
| --- | --- |
| `~/.claude/project-configs/` | staging 検証用アカウントの**平文パスワード**を含む。ローカル限定 |
| Skills CLI で入れた外部スキル（`sentry-cli` 等） | 外部 OSS。`~/.agents/.skill-lock.json` で hash 管理されており、更新時に上書きされる。削除は `npx skills remove <name> -g` |
| `~/.claude/projects/<repo>/memory/`（auto memory） | 公式に machine-local と規定されており、そもそも同期できない。下記参照 |
| `projects/` `sessions/` `history.jsonl` `shell-snapshots/` 等 | Claude Code のランタイム生成物 |

### auto memory は同期されない

Claude は会話中に気づいたこと（ビルドコマンド、デバッグの勘所、好み）を auto memory に自動保存する（デフォルト有効）。これは `~/.claude/projects/<repo>/memory/` に置かれ、**公式に machine-local と明記されている** — 同じリポジトリで作業していても PC ごとに別の内容が貯まる。

このリポジトリの目的は「複数 PC で同じ設定」なので、ここは意識的に境界を引いてある。**恒久的に共有したい知見は auto memory ではなく git 管理下**（`claude/rules/`・`claude/CLAUDE.md`）**に書く**。この振り分けは `claude/CLAUDE.md` の「知見をどこに書くか」に表で書いてあり、Claude 自身がそれを読んで判断する。

auto memory 自体は無効化していない。リポジトリ固有・マシン固有の事実はむしろそこに置くのが正しく、切ると毎回学び直すことになる。
