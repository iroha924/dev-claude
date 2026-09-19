# hir4ta-developer

Claude Code と Codex の個人設定一式。`~/.claude` と `~/.codex` から symlink で参照させ、複数の PC で同じ設定を使う。

**共通ルールは `AGENTS.md` 1 本**で、両ツールがこれを読む。ツール固有の指示だけを `claude/` に置く。

## Contents

- セットアップ
- 更新の流れ
- 構成
- フックを置かない方針
- Bash のサンドボックスを使わない方針
- 設定の監査（手で叩く）
- dev コマンド（Claude と Codex を並べる）
- lead 構成（素の claude）
- このリポジトリに入れていないもの

## セットアップ

```bash
git clone git@github.com:iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer
~/Projects/hir4ta-developer/install.py
```

`install.py` は `~/.claude` 配下へ配備する。既に実体のファイル・ディレクトリがある場合は `*.bak-<timestamp>` に退避してから張るので、既存環境で実行しても壊れない。

**`CLAUDE.md` と `rules/` だけは symlink ではなく実体ファイルで配備する。** Cowork セッションは working directory の外を指す symlink の `~/.claude/CLAUDE.md` と `~/.claude/rules/` を**エラーを出さずにスキップする**（公式 memory ページの Warning）。symlink のままだとデスクトップ側で共通規範が一枚も載らない。`CLAUDE.md` は `@../AGENTS.md` を展開した生成物にしてある — Cowork は user scope から作業ディレクトリ外へ解決する import も同様にスキップするため、リンクを外すだけでは `AGENTS.md` が落ちる。

二重ロードを止めるのに `claudeMdExcludes`（project scope）を使い、公式の `instructionFiles` は使わない。**`instructionFiles` は user scope の settings でしか効かないので、全プロジェクトで AGENTS.md の直読みを止めてしまう** — このリポジトリ固有の事情を、`AGENTS.md` 1 本で書かれた他のリポジトリへ持ち込まないため。代償として、clone してから `install.py` を走らせるまでの間にこのリポジトリで Claude Code を開くと、共通ルールが 1 枚も載らない（エラーは出ない）。

配備した `CLAUDE.md` と `rules/` は**生成物であって正本ではない**。`~/.claude` 側を編集しても git に入らず、次の配備で消える。`~/.claude/.hir4ta-manifest.json` の hash で検出して停止するので、黙って失われることはない（捨ててよいなら `--force`）。

`git pull` のたびに手で叩かなくてよいように、`install.py` は `core.hooksPath` を `githooks/` へ向ける。`post-merge` / `post-rewrite` / `post-checkout` / `post-commit` が実体配備だけを再実行する。**この 1 回の実行が bootstrap を兼ねている** — `.git/hooks` は git 管理外なので clone 直後には存在しない。

## 更新の流れ

**編集はリポジトリ側のパスで行う。**`~/.claude/rules/foo.md`（symlink）を編集しても symlink 経由で同じ実体が変わるので結果は同じだが、**`/rewind` が効かなくなる**（理由は下記）。

```bash
cd ~/Projects/hir4ta-developer
$EDITOR claude/rules/foo.md
git add -A && git commit -m "docs: ルールを更新" && git push
```

他の PC では `git pull` だけで反映される（symlink なので再コピーは不要）。

`~/.claude/CLAUDE.md` は `AGENTS.md` と `claude/CLAUDE.md` の**作業ツリー**から生成する。生成が走るのは上の 4 フックが動いたとき（commit / merge / rebase / branch 切り替え）なので、**編集しただけでは配備物は変わらない**。このリポジトリで Claude を開いているあいだ、共通ルールとして載っているのは最後にフックが走った時点の版である。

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
skills/                両ツール共有のスキル（Claude と Codex の両方へ配る）
.claude/
├── settings.json      このリポジトリ専用の設定。claude/CLAUDE.md と AGENTS.md が ~/.claude/CLAUDE.md と二重に載るのを claudeMdExcludes で止める。配らない
└── skills/            このリポジトリ専用のスキル（設定の監査 2 本）。配らない
.codex/
└── config.toml        このリポジトリ専用の設定。~/.codex/AGENTS.md と直下の AGENTS.md が二重に載るのを project_doc_max_bytes = 0 で止める。配らない
claude/
├── CLAUDE.md          Claude 固有の指示。1 行目の @../AGENTS.md で共通ルールを取り込む
├── settings.json      権限・プラグイン・言語設定
├── statusline.sh      ステータスライン（git の状態・コンテキスト使用量・レート制限を表示）
├── agents/            lead と、lead が振るサブエージェントの定義
├── rules/             常駐ルールと、`paths` で対象ファイルを絞ったルール
└── skills/            Claude だけへ配るスキル（Claude 固有の機構が対象のもの）
zellij/
├── config.kdl         zellij 本体の設定（キーバインドとテーマ指定）
├── dev.kdl            開発用の 3 ペインレイアウト
└── themes/            gruvbox ベースの配色
bin/dev                そのレイアウトで zellij を起動するコマンド
bin/codex-talk         Claude が Codex と話す唯一の入口
codex/
└── agents/            Codex 側のサブエージェント定義（TOML）
zenn/                  記事投稿のルールと実例（symlink しない）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/<name>.md` | `~/.claude/agents/<name>.md` として**定義個別に** symlink。mitos プラグインのレビュアーと同じ名前を置かない（user 定義がプラグイン定義を上書きする） |
| `claude/rules/` | 実体でコピー（`install.py` の冒頭を参照） |
| `.claude/skills/` | 張らない。プロジェクトスキルなので、このリポジトリで `claude` を起動したときだけ見える |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |
| `skills/<name>/` | `~/.claude/skills/<name>` として symlink（Codex へも同じ実体を張る） |

`~/.codex` 側での対応:

| リポジトリ側 | `~/.codex` 側 |
| --- | --- |
| `AGENTS.md`（リポジトリ直下） | `~/.codex/AGENTS.md` として symlink |
| `codex/agents/<name>.toml` | `~/.codex/agents/<name>.toml` として symlink |
| `config.toml` | **配らない**。Codex 自身が marketplaces の `last_updated` などを書き換えるので、symlink にすると git が常に汚れる |
| `skills/<name>/` | **`~/.codex` ではなく `~/.agents/skills/<name>`**。Codex がユーザースコープで走査するのはそちらで、[公式に symlink を追うと明記されている](https://learn.chatgpt.com/docs/build-skills) |

**両ホストで使うスキルは `skills/` に置く。**判断は「Claude 固有の機構に依存するか」で行う。依存するなら `claude/skills/`（`AskUserQuestion` で聞く、`Agent` でレビュアーを起動する、`.claude/` 配下を検査対象にする、など）。

配布は `install.py` が両方へ張るので置くだけでよいが、**中身は両方で動くように書く必要がある**。

| 要素 | Claude | Codex |
| --- | --- | --- |
| スクリプトの参照 | `${CLAUDE_SKILL_DIR}/scripts/x.py` | スキルディレクトリからの相対パス `scripts/x.py` |
| `allowed-tools` / `argument-hint` | 効く | 無視される（書いても害はない） |
| `AskUserQuestion` / `Agent` ツール | ある | **無い** |

スクリプトの呼び出しは**両方を併記する**。`${CLAUDE_SKILL_DIR}` は Codex では空に展開され、`/scripts/...` を探しにいって失敗する。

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

**プロジェクトリポジトリは自分の基準で判断してよい** — 例として nomophyl は `scripts/agent-hooks/block-main-writes.ts`（main への直接書き込みを拒否）と `scripts/agent-hooks/surface-path-rules.ts`（変更パスに対応するルールを提示）を持つ。

ナレッジ DB からの注入は個人用グローバル設定に置かず、**`mitos` plugin が持つ**
（`iroha924/mitos`）。`PreToolUse`（Edit / Write）で、これから触るファイルのパスを完全一致で引き、
そのパスについて「触らない」と決めた記録があれば提示する。上の条件に当てはまる。
**plugin 側に置くのは、フックとスキルと MCP サーバーが 1 つの機能で、配布の単位が同じだからである。**
ここに置くと `settings.json` がリポジトリ外の絶対パスを直書きすることになり、そのパスが消えても気付けない。

| 条件 | この用途 |
|---|---|
| 判定対象が有限 | ファイルパスの完全一致。意味の推論をしない |
| 塞がずに情報を足すだけ | 提示するだけで、編集は止めない |
| 過剰マッチが無害 | 関係ない記録が出ても、出自が見えるので捨てられる |
| 過小マッチが現状維持 | 当たらなければ今までどおり |
| 決定的・短く・fail-open | 索引の完全一致 1 回。DB が落ちていればそのまま進む |

全プロジェクトで効いてほしい性質なので、プロジェクト側ではなくグローバルに置いている。nomophyl の `surface-path-rules.ts` と同じ形で、参照先がリポジトリ内のルールではなくナレッジ DB になっただけである。

スキルやフックを削除した後は、他の PC で `install.py` を再実行する。`git pull` はリポジトリ側のファイルを消すだけで `~/.claude` の symlink は残るため、矢印だけがリンク切れとして居座る。`install.py` はリンク先が本リポジトリ配下の壊れた symlink だけを削除するので、外部インストールのスキルは巻き込まない。

## Bash のサンドボックスを使わない方針

`settings.json` に `sandbox` は置かない。捨てたフックの受け皿として「実行後の到達範囲を OS に強制させる」狙いで入れたことがあるが、`~/.claude` の更新や `install.py` の再実行のような日常の書き込みが弾かれ、その都度サンドボックスを解除して回す運用になった。

**削除で開いたままになる穴**は `rules/ai-agent-security.md` に書いてあるとおり。`permissions.deny` の `Read(...)` は Bash 経由を塞がず、Bash パターンは前方一致で迂回できる。

**現在の `deny` は `Edit(...)` 21 件と `Bash(cat|head|tail ...)` 8 件だけで、`Read(...)` は 1 件も置いていない。**したがって `~/.ssh` `~/.aws` `~/.gnupg` `.env` 秘密鍵は、**書き込みだけが防がれていて読み取りは通る**。残る Bash パターンは `cat *.ssh/*` のような前方一致なので、`cd ~/.ssh && cat id_rsa` や `python3 -c` で迂回できる。読み取りを実際に塞ぐには `Read(...)` の deny を戻すか、`PreToolUse` フックか sandbox が要る（どちらも「フックを置く条件」「サンドボックスを使わない方針」で採らないと決めている）。`autoAllowBashIfSandboxed` による確認プロンプトの削減も失われる（`permissions.defaultMode` が `auto` なので大半は分類器が処理する）。

**`Read(...)` の deny は戻さない**（2026-09-14 にユーザーが判断。deny は日常の作業の邪魔になる）。監査で同じ指摘が出たら、この判断を返す。`autoMode.environment` は置かず、組み込みの既定を使う。

導入時の設定内容・OS 別セットアップ・相性の悪いコマンドの調査結果（`gh` の TLS 検証失敗、SSH がプロキシを通らない、pnpm ストアだけを `allowWrite` する理由）は git 履歴に残している。

```bash
git log -S'excludedCommands' -- README.md
```

## 設定の監査（手で叩く）

この設定を最新のベストプラクティスへ追従させる仕事は、プロジェクトスキル 2 本に置いてある。**定期実行はしない** — 思い立ったときに `claude` を立ち上げて叩く。

| スキル | 見るもの |
| --- | --- |
| `/deep-latest` | **外**。公式ドキュメントを毎回取り直し、廃止された機構・使えるのに使っていない新フィールド・標準機能の自前再実装・リンク切れ・モデル依存の混入を突き合わせる |
| `/deep-audit` | **内**。`claude/skills/docs-audit`（rules / claude-md / agents / skills / hooks / permissions の 6 対象）を回し、それが個別には見ない層（呼び出し元を失ったファイル、ルール同士の矛盾、README と実態の食い違い、常駐コンテキストの量）を上乗せする |

実体は `.claude/skills/<name>/SKILL.md`。**`claude/skills/` ではなくリポジトリ直下の `.claude/skills/` に置いてある** — 監査対象がこのリポジトリ自身なので、他のプロジェクトへ配る意味がない。`install.py` は触らず、ここで `claude` を起動したときだけ `/name` で見える。

どちらも**帳簿を持たない**。前回何を見たかは記録せず、毎回いまの状態だけを見る。成果物は 2 つ:

- 耐えた指摘を反映した**作業ツリーの変更**。commit も push もしないので、`git diff` を見て採否を決めるのは人
- 指摘・棄却理由・できなかったことを載せた **Artifact のレポート**。棄却の理由が残るのはここだけ

指摘は価値ゲート（具体化・モデル非依存の維持・フックを追加しない）と `proposal-challenge` による敵対的セルフレビューを通す。**指摘ゼロは正しい結果**で、無理に提案をひねり出さない。

### 週次の GitHub Actions を廃止した経緯

元は `.github/workflows/weekly-docs.yml` が日曜 8:00 JST に同じ 2 本を無人で回し、提案を PR にしていた。廃止したのは、**無人であることのために払っていたコストが、監査そのものより大きかった**から。

- 既読状態（`state.json`）・全履歴（`history.json`）・検証日（`freshness.json`）の 3 帳簿
- 提案の `planned` → `open` → `merged` / `rejected` 昇格と、PR が実在するのに棄却される事故を塞ぐための再試行カウンタ
- Claude は PR ができた後の branch と URL を知り得ないので、ワークフロー側から帳簿へ書き戻す `record-pr.py`
- Claude に資格情報を渡さないための、推論する層と commit / push する層の分離

人がその場にいるなら、どれも要らない。採否はその場で決まり、棄却の記憶は人が持つ。**戻したくなったら、この 4 つを全部作り直すことになる**ことを先に見積もる。

## dev コマンド（Claude と Codex を並べる）

`dev` を叩くと、叩いたディレクトリで zellij が 3 ペインで開く。

| ペイン | 中身 | 役割 |
| --- | --- | --- |
| 左 40% | `claude` | 設計と実装のハブ。ここへ issue かやりたいことを投げる |
| 中 35% | `codex-talk-watch` | **Claude と Codex の会話ログ。**読むだけで、打つコマンドは無い |
| 右 25% | シェル | git / テスト / 確認コマンド |

**中ペインで Codex を対話起動しない。**Claude が `codex-talk` で Codex を呼び、往復が
`~/.claude/codex-talk.log` へ流れる。中ペインはそれを `tail -f` している。発言者ごとに
背景色の帯が入るので境目が分かる。誰が何を決めるかは `claude/rules/codex-collaboration.md`、流れは `claude/agents/lead.md` と `grill-with-codex` スキル。

`dev` で起動した開発は Claude + Codex の協働モードになり、**設計に分岐がある依頼は Codex と詰める** — `CLAUDE_CODEX_PAIR=1` が立ち、
`SessionStart` フックが Claude 側へ協働モードを注入する。素の `claude` で起動しても、親の lead が同じ協働で進める（「lead 構成」の節）。

### session の扱い

**抜けるだけなら session は残る。**zellij の detach（`Ctrl o` → `d`）で抜けても、session も
Codex 常駐プロセスも生きたままで、あとから再開できる。普段の開発はこれでよい。

```bash
dev                       新しい session を立てる。名前は <project>-<id> で自動採番
dev list [--all]          session 一覧。既定は今の workspace だけ
dev rename [old] <new>    表示名を変える。old を省くと直近
dev resume [name]         再開。name を省くと直近
dev rm [name] [--keep-log] [--force]
dev log [name]            会話ログを読む
dev prune [--all] [--logs]  EXITED の dev session を片付ける
```

**session 名を主キーにしていない。**名前は rename で変わり、ディレクトリ名は別 clone や worktree で
衝突する（`/repo` と `/repo/src` から実行すると同じ worktree が別物になり、`foo.bar` と `foo-bar` は
sanitize 後に一致する）。不変の id を主キーにして registry へ持つ。

```
~/.claude/codex-talk/sessions/<id>/
  meta.json          zellij_name / workspace_root / cwd / created_at / last_selected_at
  conversation.log
  thread.json
```

運用単位は `realpath(git rev-parse --show-toplevel)`。**`git-common-dir` は使わない** — 同じ
repository の worktree でもシェルも変更中のファイルも別物で、worktree A から B の session を
掴む方が危険なため。

「直近」は**作成時刻ではなく `last_selected_at`**（新規作成 or attach が成功した時刻）で解く。
作成時刻だと、古い session を resume して一日使っても、あとから作った方が「直近」になり続ける。

**`rename` は表示名だけを変え、ログは動かさない。**running な pane の `CODEX_TALK_LOG` は
旧パスのままなので、ファイルを動かすと次の書き込みが旧パスを再生成する。zellij も rename 後に
既存 pane の `ZELLIJ_SESSION_NAME` を更新しない。

**`dev` は Codex の broker を探索も kill もしない。**broker の所有者は companion plugin であり、
job state にも broker 生成にもプロセス間 lock が無い。ここから `ps` で殺すと、他 session の
実行中 turn を壊す。`prune` も **dev が registry に持っている session だけ**を対象にする
（zellij 全体の `delete-all-sessions` は呼ばない）。

### 並列作業（git worktree / 同じ workspace で複数 session）

git worktree は別ディレクトリなので自然に分かれる。同じ workspace で並列に立てるときは
`dev` を続けて叩けばよく、区別が要るなら `dev rename` で名前を付ける。

`dev` は `CODEX_COMPANION_SESSION_ID` に session id を入れる。companion はこれがあると
`--resume-last` の対象を**その session の job だけ**に絞るので、**並列でも `codex-talk --resume` が
自分の議論を継ぐ**（実測: 別 session を挟んでも合言葉を保持した）。この env が無い経路では
リポジトリ全体の直前を拾うため、`codex-talk` 側が thread の食い違いを検出して止める。

### Codex のスレッドは Claude の終了時に消す

`codex-talk` が作った Codex のスレッドは、作った Claude のセッションが終わるときに `codex delete` で消す
（dev の外から呼んだ分も含む）。消さないと ChatGPT アプリ（Codex）の履歴に溜まり続ける。

- `codex-talk` が `--resume` なしで新しく作った thread の id を
  `~/.claude/codex-talk/threads/<CLAUDE_CODE_SESSION_ID>` へ追記し、`SessionEnd` フックの
  `codex-talk --end-session` がそこに書かれた id だけを消す。`--resume` の継続先は記録しない
  （`/codex:rescue` や別セッションが作ったものでありうる）。Codex の DB を条件で探して消すこともしない
  （アプリで自分が立てたスレッドを巻き込む）。Codex が内部で起こした子スレッドは親と一緒に消える（実測）
- 1 往復ごとには消さない。`codex-talk --resume` が同じスレッドで議論を継ぐため。セッションが終わると
  companion が job 記録を消して `--resume` の継続先は無くなる。往復の本文は会話ログに残るが、
  そのスレッドを Codex アプリで開いて足した turn は一緒に消える
- broker 配下の `codex app-server` がスレッドの writer lock を持つ間は `codex delete` が失敗する。broker は
  companion の `SessionEnd` が止めるが、フックは並列に走るので `--end-session` は最大 10 秒リトライする。
  `timeout` を 15 にしているのは、`SessionEnd` の既定の持ち時間が 1.5 秒しかないため
- 消せなかったもの（実行途中で切れた呼び出しのスレッドを含む）は残るだけで、入れる前と同じ状態に戻る

「フックを置く条件」のうち、判定対象が有限（記録した id の完全一致）・過小マッチなら現状維持・fail-open は
満たす。削除するフックなので過剰マッチは無害ではなく（アプリで足した turn も消える）、最長 10 秒かかるので
短くもない。それでも置くのは、アプリで手作業でアーカイブし続けるほうが負担が大きいため。

### 見た目

配色は `zellij/themes/gruvbox-dev.kdl`（組み込みの `gruvbox-dark` が土台）。**アクティブなペインのタイトルに背景色を敷いてある** — 組み込みテーマは `frame_selected` の `background` が `0`（背景なし）で、文字色しか変わらず判別しづらいため。

### 操作（覚えるのは3つだけ）

| キー | 動き |
| --- | --- |
| `Alt h` / `Alt l` | 左右のペインへ移動 |
| `Alt e` | detach（session は残る。`dev resume` で戻る） |

これ以外の zellij 操作は**割り当てていない**。session の作成・一覧・再開・削除は `dev` が持つ。

**`keybinds clear-defaults=true` で既定を全消去してある。**zellij 0.45.1 の既定は通常時に
`Ctrl B/G/H/N/O/P/Q/S/T` の 9 個を奪うが、**Claude Code は Ctrl をほぼ全部使う**
（`A/B/C/D/E/G/H/I/J/K/L/M/N/O/P/R/S/T/U/V/W/Y/Z/_/[`）。個別に `unbind` すると zellij の更新で
新しい Ctrl 割当が入るたびに再発するので、消してから必要な分だけ足す形にした。

`Alt h` / `Alt l` は **zsh の `run-help` と `down-case-word` を潰す。**偶発ではなく、この 2 キーを
zellij へ譲る判断である。`Alt e` を detach にしたのは、`Alt d` / `Alt o` / `Alt p` / `Alt t` が
Claude Code の単語削除・fast mode・モデル選択・thinking 切替と衝突するため。

**Alt が届かないときは Ghostty の `macos-option-as-alt` を設定する。**既定はキーボード配列依存で、
`~/.config/ghostty/config` は空のまま（この設定は Option キーで打つ特殊文字を潰すので、
必要になってから入れる）。

### 前提

zellij 本体は各 PC で入れる（公式の `THIRD_PARTY_INSTALL.md` が案内する方法）。

```bash
brew install zellij
```

`install.py` は zellij が入っていなければレイアウトを張らずにスキップする。

## lead 構成（素の claude）

`settings.json` の `"agent": "lead"` で、`claude` を起動すると親が `claude/agents/lead.md` になる。
lead は方針・実装・テスト・コミット・PR までを自分で進め、大量の読み込み・独立したレビュー・並列にできる大きな作業だけを
事前に定義したサブエージェントへ振る。設計に分岐がある依頼は、Go の前に Codex と詰める（`grill-with-codex` スキル）。
書くのは Claude だけで、Codex の役は深い調査とレビューである。深い調査は Codex へ振り、実行や `gh` が要るものと
Codex が使えないときだけ Claude 側の調査役へ振る。レビューは Claude と Codex の両方で回し、3 ラウンドで収束しなければオーナーに判断を求める。
流れの正本は `lead.md` と `grill-with-codex`、人間が介入する 3 点（方針の Go・PR の最終レビュー・決着しない判断）の正本は
`claude/rules/codex-collaboration.md` にある。

| 側 | 役 | effort |
| --- | --- | --- |
| Claude | lead（親） | セッションの既定（high） |
| Claude | investigator / historian / researcher / ci-triager / prose-reviewer | high |
| Claude | debugger / implementer | xhigh |
| Claude | design-critic / ui-verifier（Codex が使えないときの代役） | xhigh / high |
| Claude | mitos のレビュアー 6 体（`/mitos:review` から） | 定義で固定 |
| Codex | 親スレッド（`codex-talk`） | `~/.codex/config.toml` |
| Codex | investigator / researcher / test-designer / ui-verifier / prose-reviewer | high |
| Codex | risk-analyst / root-cause-analyst | xhigh |

Codex 側はどれも `sandbox_mode = "read-only"` で、ファイルを書き換えるのは Claude 側だけである。

**各 PC の `~/.codex/config.toml` に `web_search = "live"` を手で入れる**（`config.toml` は配っていない）。既定の `cached` は
OpenAI の索引だけを引き、現行のドキュメントを外へ取りに行かないので、外部の一次情報の調査を Codex に任せられない。
入れていない PC では、lead は外部の調査を Claude の `researcher` へ振る。
**承知の上で採ったリスク（2026-09-15）:** Codex の read-only の sandbox は読み取りを制限せず（実測でリポジトリの外も読めた）、codex プラグインは承認なしで Codex を動かす。live にすると、Issue や Web の本文に仕込まれた指示で、読んだファイルの中身を検索クエリに乗せて外へ出す経路ができる。読めるものには `~/.codex/auth.json` や `~/.claude/.credentials.json`、リポジトリの `.env` も含まれる。Claude の `researcher`（Read と WebFetch を持つ）と同じ種類の経路である。`codex/agents/researcher.toml` もエージェント単位で `live` を持つので、それが効くなら live でない PC でも同じ経路がある（効くかは未検証）。
最初の `[...]` の表より前（`model` の行の近く）に書く。ファイルの末尾に足すと、直前の表のキーとして読まれる。

```toml
web_search = "live"
```

仕組みで縛っているもの:

- lead の `tools` の `Agent(...)` は許可リストで、そこに無い種類（組み込みの Explore / general-purpose / Plan を含む）は起動できない（実測: `Agent type 'Explore' not found`）。ただし `context: fork` のスキル（監査系）はこの許可リストの外で、`general-purpose` として起動する（実測）。中身はスキル側に定義されているので、その場で役を作ることにはならない
- サブエージェントの入れ子は `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` で禁じる。孫エージェントの完了通知が親に届かず止まる報告（anthropics/claude-code #75043）と、再帰起動でのトークン暴走の報告（#68110）があるため
- 同時に動くサブエージェントは `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS=8` まで（既定は 20）
- Serena はマーケットプレイス版を最新のまま使い、全ツールを許可する（信頼範囲 `trusted_project_path_patterns` も `**` のまま）。シェル実行やファイル系のツールは `Read(...)` / `Edit(...)` の deny の外を通り、`.serena/project.yml` の `activation_command` は `activate_project` のたびに走るが、ユーザーが承知のうえで採った（2026-09-14）。サブエージェントの定義の `tools` では、役ごとにシンボル単位のツールだけを列挙している（lead はサーバー単位で全部を持つ）

`agent` キーは本文で Claude Code の既定のシステムプロンプトを丸ごと置き換える。CLAUDE.md と rules は通常どおり載る
（<https://code.claude.com/docs/en/sub-agents>）。dev の左ペインの `claude` と、`claude -p` も lead として起動する。
素の Claude で走らせたいとき（eval の対照群など）は `claude --settings '{"agent":""}'` で外す（実測: Edit と Agent を持つ素の構成になる）。

Codex は利用上限に達することが多い。`codex-talk` は上限を終了コード 4 で返し、lead はそれを見て
Claude だけの構成（`design-critic`、Claude 側の調査役ほか）へ切り替える。

### 設計の判断と実測

lead が自分で進める形（C）を採り、全作業をサブエージェントへ振る形（B）は採らなかった。A は lead を入れる前の設定、
B は lead から Edit / Write を外し、事実集め・テスト・実装・文章をすべて振る設定、C は今の設定である。
同じ依頼を同じ手順で流して比べた（2026-09-15。mitos はどの構成でも無効、Codex は利用上限のため不在）。
`/` で並べた値は同じ構成の 2 回分である。

小さな依頼（greet に `--version` を足す）。品質は 3 つとも同等だった。

| 構成 | 費用 | 所要時間 | サブエージェント | 親の文脈の最大 |
| --- | --- | --- | --- | --- |
| A | $0.94 / $0.91 | 2 分 20 秒 | 0 体 | 54k / 53k |
| B | $10.38 / $8.71 | 30 分 31 秒 / 23 分 37 秒 | 5〜6 体 | 93k / 87k |
| C | $0.87 | 1 分 54 秒 | 0 体 | 50k |

中くらいの依頼（humanize の `naturalsize` の非有限値の扱いを `number.py` に揃える）。3 つとも全テストが通り、出力は同一だった。

| 構成 | 費用 | 所要時間 | サブエージェント | 親の文脈の最大 | 足したテスト |
| --- | --- | --- | --- | --- | --- |
| A | $1.21 | 3 分 21 秒 | 0 体 | 67k | +8 |
| B | $11.31 | 29 分 39 秒 | 6 体 | 86k | +24 |
| C | $1.03 | 2 分 6 秒 | 0 体 | 60k | +15 |

B は費用（利用上限の消費）と時間がともに約 10 倍かかり、品質は変わらず、親の文脈もかえって大きくなった。
全作業を振る規範の下では、lead を外した素の Claude も委任し、$6.13・24 分かかった（1 回の観測）。
共通ルール（`AGENTS.md`「委任（サブエージェント）」）の既定も C と同じ形にしてある。

公式の指針も同じ向きである。Opus 5 のプロンプトガイドは、数回のツール呼び出しで終わる作業を委任しないこと、
自分の作業の検証をサブエージェントにさせないことを勧めている。sub-agents のページ（<https://code.claude.com/docs/en/sub-agents>）は、
計画・実装・テストのように文脈を共有する作業を親で行うよう勧めている。Anthropic のブログ（2026-04）は、範囲の狭いエージェントを
数体に絞る形を勧めている。

実験の限界: 各構成 1〜2 回しか流していない。mitos のレビューも Codex との議論も含まない。大きな作業（並列に分けられる実装、
大量の読み込みが要る調査）は測っていない。B に戻すかを考え直すのは、この範囲の外で B が上回る実測が出たときである。

### エージェントチームを有効にしない理由

`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS` が有効な間は、Claude が名前を付けたサブエージェントが
チームメイトとして起動する。チームメイトはリードの effort を引き継ぎ、定義から反映されるのは
`tools` / `model` / 本文 / `mcpServers` だけなので、`implementer` の `xhigh` が効かなくなる
（<https://code.claude.com/docs/en/agent-teams>）。Claude は頼まなくても名前を付けるため、
意図せずチームになる。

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
