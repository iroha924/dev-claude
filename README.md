# hir4ta-developer

Claude Code と Codex で共有する規範・スキル・agent 定義の編集元。原則は `~/.claude` と `~/.codex` から symlink で参照し、symlink を拒否する読込口だけ実ファイルでデプロイして、複数の PC で同じ設定を使う。

**規範はホスト別に 2 本持ち、互いを import しない。**Claude は `claude/CLAUDE.md` と `paths` 付きの `claude/rules/` を、Codex は `AGENTS.md` を読む。両方に写した規範は invariant の名前で結び、検査が突き合わせる（「ホスト別の規範へ分けた（2026-09-23）」）。

## Contents

- セットアップ
- 更新の流れ
- 構成
- フックを置く条件
- Bash のサンドボックスを使わない方針
- 設定の監査（手で叩く）
- 委任の構成（素の claude で始める）
- このリポジトリに入れていないもの

## セットアップ

```bash
git clone git@github.com:iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer
~/Projects/hir4ta-developer/install.py
```

`install.py` は `~/.claude`、`~/.codex`、`~/.agents` へ必要な設定をデプロイする。`~/.claude` が無い PC では Claude 分を、`~/.codex` が無い PC では Codex 分を飛ばすので、Claude Code と Codex は先に一度起動してディレクトリを作っておく。Codex の `config.toml` はデプロイしない。配る先に元からあった、このリポジトリのものでないものは消さず、`~/.hir4ta-backup/<日時>/` へ退避する（下の「配る先に元からあるもの」）。

`CLAUDE.md`、`rules/`、Codex の agent 定義は symlink ではなく実ファイルでデプロイする。Cowork セッションは working directory の外を指す symlink の `~/.claude/CLAUDE.md` と `~/.claude/rules/` をエラーを出さずにスキップする（公式 memory ページの Warning）。`CLAUDE.md` には `@` の import を置かない — Cowork は user scope から作業ディレクトリ外へ解決する import も同様にスキップする。Codex は symlink の agent 定義を拒否し（2026-09-22 に確認）、symlink の場合も起動時のエラーは `agent type is currently not available` となるため、`codex/agents/` を `~/.codex/agents/` へコピーする。

二重ロードを止めるのに `claudeMdExcludes`（project scope）を使い、公式の `instructionFiles` は使わない。パターンにはリポジトリのディレクトリ名を入れない（`**/AGENTS.md` の形にする）。名前を入れると、worktree（`.claude/worktrees/<名前>/`）や別名の clone で外れ、Codex 用の `AGENTS.md` が Claude にも載る。**`instructionFiles` は user scope の settings でしか効かないので、全プロジェクトで AGENTS.md の直読みを止めてしまう** — このリポジトリ固有の事情を、`AGENTS.md` 1 本で書かれた他のリポジトリへ持ち込まないため。代償として、clone してから `install.py` を走らせるまでの間にこのリポジトリで Claude Code を開くと、規範が 1 枚も載らない（エラーは出ない）。

デプロイした `CLAUDE.md`、`rules/`、Codex の agent 定義は生成物であって編集元ではない。デプロイ先に編集がある場合、次回のデプロイ時に `~/.claude/.hir4ta-manifest.json` と `~/.codex/.hir4ta-agents-manifest.json` の hash で検出して停止する（捨ててよいなら `--force`）。

`git pull` のたびに手で叩かなくてよいように、`install.py` は `core.hooksPath` をこの clone の `githooks/` の絶対パスへ向ける。`post-merge` / `post-rewrite` / `post-checkout` / `post-commit` が `install.py --deploy-only` を流してデプロイをやり直し（実ファイルの再生成に加えて、symlink の作成と壊れたリンクの片付けもする。しないのは hook の導入だけ）、`pre-commit` が規範の検査を走らせる（**落ちると commit できない**）。**この 1 回の実行が bootstrap を兼ねている** — `.git/hooks` は git 管理外なので clone 直後には存在しない。

### 配る先に元からあるもの

`install.py` は、自分が配ったものだけを上書き・削除する。「自分のもの」は、`~/.claude/.hir4ta-manifest.json` と `~/.codex/.hir4ta-*-manifest.json` に記録した実ファイルと、このリポジトリの中を指す symlink である。

- 記録の無い既存の `CLAUDE.md`・同名の rule・同名の Codex の定義、このリポジトリの外を指す symlink、実ファイル・ディレクトリは、置き換える前に `~/.hir4ta-backup/<日時>/<HOME からの相対パス>` へ移す。symlink はリンクそのものを移し、参照先には触らない。退避は溜まるので、要らなくなったら手で消す
- 配布元に無い rule は、記録がある実ファイルだけを消す。会社や他のツールが置いた rule はその場に残る
- **`~/.claude/rules` 自体が外のディレクトリへの symlink だった場合は、リンクごと退避し、実ディレクトリを作り直す。**その中の rule は以後読み込まれない。戻すなら、退避先のリンクの参照先から要る rule を `~/.claude/rules/` へ写す。リンクが相対パスだった場合、参照先は退避先ではなく元の `~/.claude/` を基準に読む（`readlink` で出た相対パスを `~/.claude/` から辿る）
- 退避先を配る先と同じディレクトリに置かないのは、`~/.claude/skills/<名前>.bak-<日時>/SKILL.md` のような退避がスキルとして読まれうるため（2026-10-09 までの挙動）

hook はメインの clone の中でだけ配る。

- `core.hooksPath` を絶対パスにしているのは、相対だと linked worktree で切り出したコミットの `githooks/` が走るため。post-* の hook は、linked worktree の中では何もしない。bisect（`root-cause`）や Claude の worktree で、切り出したコミットの設定が全体へ配られ、worktree を消すとリンクが壊れるのを止める（2026-10-09 に実測）
- **clone を別の場所へ移したら、`git config --unset core.hooksPath` で古い設定を外してから `install.py` を流し直す。**古い絶対パスが残っている間は、post-* の配布も pre-commit の検査も走らない
- 会社や他のツールが `core.hooksPath`（global を含む）を置いている PC では、`install.py` はそれを変えず、hook を入れない。その PC では `git pull` の後に `install.py --deploy-only` を手で流す

見送った穴（2026-10-09。起きる条件が今の使い方ではまれで、塞ぐ費用が大きい）:

- `~/.codex/agents` のような親ディレクトリ自体が別の clone への symlink だと、その clone の編集元を消しうる（以前の配り方の名残。今の PC には無い）
- 2 つの clone の両方に hook を入れると、最後に commit した方へ配布元が切り替わる
- `install.py` は `githooks/` を毎回生成し直すので、そこに未コミットの編集があると上書きする
- 途中で中止しても（ローカルの編集の検出など）、それまでに配った分は戻らない
- ハードリンクと、manifest 自身が symlink の場合は見ていない

## 更新の流れ

**編集はリポジトリ側のパスで行う。**`~/.claude/` 側は symlink か生成物で、そちらを編集しても編集元は変わらず、次のデプロイで消えるか manifest の差分として止まる。symlink のものは**`/rewind` も効かなくなる**（理由は下記）。

```bash
cd ~/Projects/hir4ta-developer
$EDITOR claude/rules/ai-agent-security.md
git add -A && git commit -m "docs: ルールを更新" && git push
```

`install.py` で git hook を導入済みの PC では、`git pull` により反映される。symlink は編集元を直接参照し、実ファイルでデプロイするファイルは hook が再生成する。新しく足したスキルや mod のリンクも hook が張る。hook 未導入の PC では `install.py` を実行する。

`~/.claude/CLAUDE.md` は `claude/CLAUDE.md` の**作業ツリー**から生成する。生成が走るのは上の 4 フックが動いたとき（commit / merge / rebase / branch 切り替え）なので、**編集しただけではデプロイしたものは変わらない**。このリポジトリで Claude を開いているあいだ、規範として載っているのは最後にフックが走った時点のバージョンである。

**Claude と Codex のバージョンは文書に書かない**（2026-10-09、持ち主の判断）。どちらも常に最新に追従するので、
書いた番号はすぐ古くなり、書き換える作業だけが残る。いつ確かめたかは日付で書き、今の挙動は今の挙動として書く。
ソースの行を根拠にするときは、番号の付かない commit SHA の URL で固定する。新しく残す実行の記録（評価の結果など）にも
バージョンは書かず、実行した日付で足りる。今ある計画（`.claude/plans/`）と評価の結果（`tests/writing-quality/results/`）は
当時の事実の記録なので書き換えない。deep-latest の既読記録は PC ごとのファイルで、リポジトリには置かない。
`tests/test_install.py` の `VersionPinTest` が、ツール名に続く番号と、これまで使われた番号の形を commit の前に落とす。

### なぜ symlink 側で編集しないのか

Claude Code のチェックポイント機能は、**symlink とハードリンクのパスを復元しない**。

> Checkpointing doesn't rewind symlinked or hard-linked files. … Claude Code skips any tracked path that is a symlink or hard link and shows a `Restored the code, but skipped N files` warning.
> — [Checkpointing](https://code.claude.com/docs/en/checkpointing)

symlink で配る対象を `~/.claude/` 側のパスで編集すると、`/rewind` の「コードを復元」がそのファイルだけ黙って素通りする。警告は出るがスキップ件数だけで、どのファイルかは表示されない（`/debug` を有効にすれば `~/.claude/debug/<session-id>.txt` に記録される）。

リポジトリ側の実ファイルを編集していれば通常どおり復元される。

なお subagent が行った編集も復元されない。ただし `context: fork` を**フォアグラウンド**で走らせた場合（`background: false`）は呼び出したターン内の編集なので復元対象になる。

## 構成

```
AGENTS.md              Codex 用の規範（~/.codex/AGENTS.md の元）
skills/                両ツール共有のスキル（Claude と Codex の両方へ配る）
.github/
└── workflows/test.yml push と PR で `tests/test_install.py` を流す CI。配らない
.claude/
├── settings.json      このリポジトリ専用の設定。~/.claude/CLAUDE.md と二重になる claude/CLAUDE.md と、Codex 用の AGENTS.md が載るのを claudeMdExcludes で止める。配らない
└── skills/            このリポジトリ専用のスキル（設定の監査 2 本）。配らない
.codex/
└── config.toml        このリポジトリ専用の設定。~/.codex/AGENTS.md と直下の AGENTS.md が二重に載るのを project_doc_max_bytes = 0 で止める。配らない
claude/
├── CLAUDE.md          Claude 用の規範（~/.claude/CLAUDE.md の元）。AGENTS.md を import しない
├── settings.json      権限・プラグイン・言語設定
├── statusline.py      ステータスライン（git の状態・コンテキスト使用量・レート制限を表示）
├── agents/            調査・検証・レビューを振るサブエージェントの定義
├── rules/             `paths` で対象ファイルを絞ったルール
└── skills/            Claude だけへ配るスキル（Claude 固有の機構が対象のもの）
codex/
└── agents/            Codex 側のサブエージェント定義（TOML）
mods/                  Claude Code の mod。`~/.claude/hir4ta-mods/` へ張り、`settings.json` の `CLAUDE_CODE_PLUGIN_DIRS` で読む
zenn/                  記事投稿のルールと実例（symlink しない）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/<name>.md` | `~/.claude/agents/<name>.md` として**定義個別に** symlink。mitos プラグインのレビュアーと同じ名前を置かない（user 定義がプラグイン定義を上書きする） |
| `claude/rules/` | 実ファイルでコピー（`install.py` の冒頭を参照） |
| `.claude/skills/` | 張らない。プロジェクトスキルなので、このリポジトリで `claude` を起動したときだけ見える |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |
| `skills/<name>/` | `~/.claude/skills/<name>` として symlink（Codex へも同じ実ファイルを張る） |
| `mods/<name>/` | `~/.claude/hir4ta-mods/<name>` として**mod 個別に** symlink。読み込むのは `claude/settings.json` の `CLAUDE_CODE_PLUGIN_DIRS` に書いたものだけ |

`~/.codex` 側での対応:

| リポジトリ側 | `~/.codex` 側 |
| --- | --- |
| `AGENTS.md`（リポジトリ直下） | `~/.codex/AGENTS.md` として symlink |
| `codex/agents/<name>.toml` | `~/.codex/agents/<name>.toml` へ実ファイルでコピー。Codex が symlink の agent 定義を拒否するため |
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
- 脅威モデルが違う。ここでコマンドを書くのは Claude であって、フックを騙そうとする攻撃者ではない。現実の失敗は「うっかり `--no-verify`」であり、それは `claude/CLAUDE.md`「外へ出すもの」と `settings.json` の `permissions` で足りる

**この失敗が否定したのはフックという機構ではなく、開かれた面を塞ぐ設計である。**両者を混ぜて機構ごと禁じると、終端のある用途まで巻き添えになる。判定は次で行う。

置かない:

- 開かれた面（シェル構文、任意入力）を**塞ぐ**もの。1 つ塞ぐと隣が開き、収束しない
- 実害の証拠が無いのに機構で促すだけのもの。`SessionStart` で `LSP` の使用を促すフックをこの理由で外した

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

### CI の状態を出す mod（2026-10-13）

`mods/ci-watch/` は、push 済みの HEAD の CI を `gh run list --commit` で、そのブランチの PR を `gh pr view` で引き、プロンプトの上に 1 行で出す。CI が失敗したときは run のページへのリンクを、PR があるときは PR へのリンクと状態（レビュー、merge の可否）を添える。「push したら CI を完了まで見届ける」は報告を書く本人の自己申告なので、報告と別の経路で人が見られるようにする。`install.py` が `~/.claude/hir4ta-mods/ci-watch` へ張り、`claude/settings.json` の `env` の `CLAUDE_CODE_PLUGIN_DIRS` がそこを指すので、どのセッションでも読み込まれる。表示が出るのは、ターミナルとデスクトップアプリの対話のセッションだけである。

上の「置いてよい」に当てて採った。

| 条件 | この mod |
|---|---|
| 判定対象が有限 | HEAD と上流の SHA の一致と、`gh` が返す run の `status` / `conclusion` だけ。コマンドの文字列は読まない |
| 塞がずに情報を足すだけ | 扱うイベントは `session.start` / `turn.complete` / `ui.render` で、ツール呼び出しにもプロンプトにも触らない |
| 過剰マッチが無害 | 出るのは 1 行で、判定を誤っても何も止まらない |
| 過小マッチが現状維持 | `git` や `gh` が使えない、上流が無い、push していない、CI が無いときは何も出さない |
| 決定的・短く・fail-open | 60 秒ごとと、ターンの終わりに引く。CI は pass で確定したら HEAD が変わるまで引かない。PR は開いているあいだだけ 60 秒ごとに引き、無いブランチではターンの終わりにだけ探す |

- Claude 専用である。Codex に mod は無いので、規範を届ける用途には使わない
- 入れる前に見るもの（下の「mod は deny を上書きできる（2026-10-13）」）は、この mod では `hooks: session.start, turn.complete, ui.render{component=AbovePrompt}` と `calls: $.clock.after, $.clock.every, $.clock.now, $.process.run, $.ui.invalidate, $.ui.resolve` である
- 直したら `mods/ci-watch/` で `claude plugin test` を流す。`pre-commit` は流さない（`claude` の CLI に依存させないため）
- 採らなかった案: 危険なコマンドの前に止めて聞く mod（シェル構文の判定になり、`ask` を消したのと同じ確認の多さを生む）、コンテキストの残量を出す mod（`statusline.py` が既に出している）
- 配り方は `CLAUDE_CODE_PLUGIN_DIRS` にした（2026-10-13、持ち主の判断）。symlink の先はリポジトリの実ファイルなので、`git pull` だけで反映される。この変数は `~` で始まるパスを展開し、パスが無い PC では警告を出して飛ばす（どちらも 2026-10-13 に実測）
- 採らなかった配り方: マーケットプレイスから入れる（バージョンごとにキャッシュされ、`git pull` だけでは反映されない）、clone の場所を設定へ直接書く（別の場所や別名の clone ではパスが無くなり、読み込まれない。警告はデバッグログに出る）
- 設定に書けるのは `~/.claude/hir4ta-mods/<名前>` の形だけで、リポジトリに無い mod を指すと `tests/test_install.py` の `SettingsTest` が落とす
- mod のファイルを保存すると、開いているセッションの mod が読み込み直される（symlink 越しでも効く。2026-10-13 に実測）
- 読み込んでいる mod のディレクトリは保護対象のパスになり、`auto` モードでも Claude の Edit は自動では通らない（2026-10-13 に実測。`claude -p` では分類器が判定を返さず拒否された。対話のセッションで確認が出るかは見ていない）
- やめるときは、`claude/settings.json` の `CLAUDE_CODE_PLUGIN_DIRS` と `mods/ci-watch/` を消し、他の PC で `install.py` を流し直す（壊れたリンクを消すため）

### sphica の配信を数える mod（2026-10-13）

`mods/sphica-watch/` は、sphica のフックがこのセッションで Claude に渡した過去の決定の数と、trace 待ちのセッションの数を出す（`sphica: trace 待ち 1 · 過去の決定 5 件を配信`）。何が渡ったかを、人が Claude の応答と別に知るためである。sphica のリポジトリには手を入れない（sphica の側では、mod を持つ価値が無いと判断した。2026-10-13）。

- `prompt.attachment` で、設定のフックが足した文面だけを読む。読むだけで文面は変えず、外へ出る呼び出しは 1 つも無い（`calls: $.ui.invalidate, $.ui.resolve`）
- **数える目印は sphica の文面の形である**（`- trace:<セッション>/<名前> (decision): …` の行と、`- N sessions waiting to be traced` の行）。sphica が形を変えると、壊れはしないが何も出なくなる。出なくなったら `hooks/register.js` の 2 つの正規表現を見る
- Claude Code は、フックの文面の先頭に `<イベント> hook additional context: ` を付ける（2026-10-13 に実測）。1 行目はその後ろから始まるので、行頭だけを見ると数え落とす
- 採らなかった案: sphica の MCP ツール（`status`、`overview`）を mod から呼ぶ。返るのは Claude が読むための文章で、配信の一覧は直近のセッションの例しか含まない

### 設定リポジトリを見る mod（2026-10-13）

`mods/config-watch/` は 2 つのことを出す。

- **規範の未デプロイ**（このリポジトリの中のセッションでだけ）。`claude/CLAUDE.md` と `claude/rules/` は、編集しただけではデプロイ先が変わらない（上の「更新の流れ」）。`install.py --check` が、デプロイ先といま配れば書く内容を比べ、違うファイルの名前を出して終了コード 1 で終わる。何も書かない。mod はこれを 120 秒ごとと、ターンの終わりに流す
- **他に読み込まれる mod**（どのセッションでも）。`enabledPlugins` で有効なプラグインと `CLAUDE_CODE_PLUGIN_DIRS` のうち、`hooks/hooks.json` に `modules` を持つものを数え、ソースに `tool.check` があるものを「deny を上書きできる」として名指しする（下の「mod は deny を上書きできる（2026-10-13）」）。このリポジトリの mod は数えない。**他の mod が 1 つも無いときは何も出さない**
- 見ていない経路がある。`--plugin-dir` で渡した mod と、Claude がセッションの中で書いた mod（`~/.claude/dev-mods/`）である。漏れなく数えるものではない。`enabledPlugins` は全部の設定ソースを重ねた結果を読むので、project scope で有効にしたプラグインは数える（型定義の説明による。実物では確かめていない）
- 数え直すのは、セッションの開始時と 10 分ごとである。プラグインを有効にした直後には出ない
- この mod だけが、設定とファイルを読む（`calls:` に `$.env.get`、`$.fs.read`、`$.settings.read`、`$.process.run`）。読むのは `HOME` と `CLAUDE_CODE_PLUGIN_DIRS`、`installed_plugins.json`、各プラグインの `hooks/` である

スキルやフックを削除した後は、他の PC で `install.py` を再実行する。`git pull` はリポジトリ側のファイルを消すだけで `~/.claude` の symlink は残るため、矢印だけがリンク切れとして居座る。`install.py` はリンク先が本リポジトリ配下の壊れた symlink だけを削除するので、外部インストールのスキルは巻き込まない。

## Bash のサンドボックスを使わない方針

`settings.json` に `sandbox` は置かない。捨てたフックの受け皿として「実行後の到達範囲を OS に強制させる」狙いで入れたことがあるが、`~/.claude` の更新や `install.py` の再実行のような日常の書き込みが弾かれ、その都度サンドボックスを解除して回す運用になった。

**削除で開いたままになる穴**は `rules/ai-agent-security.md` に書いてあるとおり。`permissions.deny` の `Read(...)` は、Bash で Claude Code が認識する `cat` `head` `tail` `sed` `tee` と入力リダイレクト `< file` には効くが、`python3 -c` のような任意のサブプロセスや、ファイル名を出さない `grep -r` には及ばない。Bash パターンは前方一致で迂回できる。

**現在の `deny` は `Edit(...)` 21 件と `Bash(cat|head|tail ...)` 8 件、うっかりの `--no-verify` を止める `Bash(git commit|push *--no-verify*)` 2 件だけで、`Read(...)` は 1 件も置いていない。**したがって `~/.ssh` `~/.aws` `~/.gnupg` `.env` 秘密鍵は、**書き込みだけが防がれていて読み取りは通る**。残る Bash パターンは `cat *.ssh/*` のような前方一致なので、`cd ~/.ssh && cat id_rsa` や `python3 -c` で迂回できる。`Read(...)` の deny を戻しても任意のサブプロセスは通るので、読み取りを実際に塞ぐには sandbox が要る。`PreToolUse` フックでも一部は止められる（どちらも「フックを置く条件」「サンドボックスを使わない方針」で採らないと決めている）。`autoAllowBashIfSandboxed` による確認プロンプトの削減も失われる（`permissions.defaultMode` が `auto` なので大半は分類器が処理する）。

**`Read(...)` の deny は戻さない**（2026-09-14 にユーザーが判断。deny は日常の作業の邪魔になる）。監査で同じ指摘が出たら、この判断を返す。`autoMode.environment` は置かず、組み込みの既定を使う。`/auto-mode-setup` は symlink 越しに `claude/settings.json` へ `"$defaults"` なしで書き、全プロジェクトの信頼先を置き換えるので、`tests/test_install.py` が `autoMode` の無いことを見る（2026-09-23 に gleanery 固有の値が入っていたのを消した）。

**Claude の `ask` も、Codex の `prefix_rule` も置かない**（2026-09-27、持ち主の判断）。2026-09-26 に `Bash(bunx *)` `Bash(bun x *)` `Bash(npx *)` を置いたが（`bunx biome` が `@biomejs/biome` ではなく無関係な `biome@0.3.3` を実行したため）、グローバルの設定は全リポジトリに効き、エージェントが `npx` を使うたびにセッションをまたいで確認が出て、邪魔なだけだった。パッケージの来歴の確認は、常時規範の「新しく足す依存は install 前に来歴を確かめる」が持つ。Codex 側も同じ 3 つを `codex/rules/package-runners.rules` の `prefix_rule` で `prompt` にしていたが、同じ理由で消した（`codex exec` は承認を求めないので、当たると確認ではなく拒否になっていた）。Codex の rules を足すなら `codex/rules/*.rules` に置けば、`install.py` が `~/.codex/rules/` へ実ファイルで配る（symlink の `.rules` は読まれない。2026-09-26 に実測）。`~/.codex/rules/default.rules` は Codex が許可を書き込むファイルなので配らない。

導入時の設定内容・OS 別セットアップ・相性の悪いコマンドの調査結果（`gh` の TLS 検証失敗、SSH がプロキシを通らない、pnpm ストアだけを `allowWrite` する理由）は git 履歴に残している。

```bash
git log -S'excludedCommands' -- README.md
```

### mod は deny を上書きできる（2026-10-13）

Claude Code の mod は、プラグインの `hooks/hooks.json` の `modules` が指す JS / TS で、Claude Code のプロセスの中で動く。`tool.check` を扱う mod は、権限ルールとフックが出した判定を置き換えられる。**この構成では、上の `deny` も置き換えられる。**

- 実測（2026-10-13）: リポジトリの外に、`Bash(echo modprobe-*)` の deny と、そのコマンドだけに `allow` を返す mod を置き、`claude -p` で同じコマンドを流した。mod なしでは拒否され、mod ありでは実行された
- deny を mod より上に置く組み込みのガード（`cc-plugin-sec-default`）は、managed settings のある PC か、Team / Enterprise でサインインしているときだけ読み込まれる（[permissions](https://code.claude.com/docs/en/permissions) の Extend permissions with hooks の節）。この PC はどちらでもなく、`--debug` のログに `cc-plugin-sec-default@builtin not seated` と出る
- `permissions.defaultMode` が `auto` なので、mod が承認した呼び出しは分類器も通らない（同じ節）
- mod は sandbox の外で、ユーザーの権限のまま動く。`deny` は、mod 自身のファイル操作とプロセスの起動（`$.fs`、`$.process`）には効かない（[Manage mods for your organization](https://code.claude.com/docs/en/plugins/mods/admin)）

**いま有効なプラグインに mod は無い**（2026-10-13。`enabledPlugins` で有効な 6 つのインストール先の `hooks/hooks.json` に `modules` が無い）。読み込んでいる mod は、このリポジトリの `mods/` の 3 つ（`ci-watch`、`sphica-watch`、`config-watch`）だけで、どれも `tool.check` を扱わない（上の「CI の状態を出す mod（2026-10-13）」から 3 節）。プラグインは更新で mod を足せるので、`/deep-audit` の手順 2 が毎回数える。

プラグインを足す前に、`claude plugin validate <ディレクトリ>` が出す `hooks:` と `calls:` を読む。mod を実行せずに、扱うイベントと呼ぶ API を一覧できる。`hooks:` に `tool.check` があれば、その mod は `deny` を上書きできる。

**ガードを読み込ませるために managed settings を置くことは、まだ決めていない。**置けば `deny` は mod より上に戻るはずだが、中身の無い managed settings でもガードが読み込まれるかは確かめていない（macOS では `/Library/Application Support/ClaudeCode/` への書き込みに管理者の権限が要る）。

## 設定の監査（手で叩く）

この設定を最新のベストプラクティスへ追従させる仕事は、プロジェクトスキル 2 本に置いてある。**定期実行はしない** — 思い立ったときに `claude` を立ち上げて叩く。

| スキル | 見るもの |
| --- | --- |
| `/deep-latest` | **外**。Claude と Codex の公式アップデートを日付付きのソース（Atom / RSS / sitemap）から前回の記録以降の分だけ拾い（Codex CLI はタグを列挙し、前回までに見ていないものを出す。ノートを読み切れなかった回は記録を進めない）、廃止された機構・公式と食い違う記述・使えるのに使っていない新機能を探す。前回から更新が無ければすぐ終わる。`--full` で公式の現行の仕様と全体を突き合わせる |
| `/deep-audit` | **内**。`claude/skills/docs-audit`（rules / claude-md / agents / skills / hooks / permissions の 6 対象）を回し、それが個別には見ない層（呼び出し元を失ったファイル、ルール同士の矛盾、README と実態の食い違い、常駐コンテキストの量、有効なプラグインが持つ mod）を上乗せする |

実ファイルは `.claude/skills/<name>/SKILL.md`。**`claude/skills/` ではなくリポジトリ直下の `.claude/skills/` に置いてある** — 監査対象がこのリポジトリ自身なので、他のプロジェクトへ配る意味がない。`install.py` は触らず、ここで `claude` を起動したときだけ `/name` で見える。

`/deep-audit` は**記録を持たない**。毎回いまの状態だけを見て、耐えた指摘を**作業ツリーへ反映**し（commit も push もしない）、指摘・棄却理由・できなかったことを **Artifact のレポート**に載せる。

`/deep-latest` は、前回の実行で最後に見た項目を **`~/.claude/deep-latest-seen.json` に記録する**（PC ごと。リポジトリには置かない）。耐えた指摘を一覧で見せて、**PR を作るかをその場で持ち主に聞き**、作るなら PR を 1 つ作る（merge はしない。差分が戻しにくい領域に触れるときだけ、先に Codex の差分レビューを通す）。棄却の理由と取得できなかったソースは、PR 本文か最後の報告に書く。Artifact は作らない（2026-09-24、トークンの消費を抑えるため）。

下の「週次の GitHub Actions を廃止した経緯」の記録ファイルとは、重さの種類が違う。あちらは無人で回すための 3 つの記録と状態の昇格・再試行・PR の書き戻しだった。こちらは人がその場にいて採否を決め、記録は各ソースの最後に見た項目（Codex CLI は見たタグの一覧）だけで、ファイルが無くなっても直近 7 日（Codex CLI は大きい順に 5 件）を見るのに戻るだけで壊れない。

指摘は価値ゲート（具体化・モデル非依存の維持・フックを追加しない）と `proposal-challenge` による敵対的セルフレビューを通す。**指摘ゼロは正しい結果**で、無理に提案をひねり出さない。

### 週次の GitHub Actions を廃止した経緯

元は `.github/workflows/weekly-docs.yml` が日曜 8:00 JST に同じ 2 本を無人で回し、提案を PR にしていた。廃止したのは、**無人であることのために払っていたコストが、監査そのものより大きかった**から。

- 既読状態（`state.json`）・全履歴（`history.json`）・検証日（`freshness.json`）の 3 つの記録ファイル
- 提案の `planned` → `open` → `merged` / `rejected` 昇格と、PR が実在するのに棄却される事故を塞ぐための再試行カウンタ
- Claude は PR ができた後の branch と URL を知り得ないので、ワークフロー側から記録へ書き戻す `record-pr.py`
- Claude に資格情報を渡さないための、推論する層と commit / push する層の分離

人がその場にいるなら、どれも要らない。採否はその場で決まり、棄却の記憶は人が持つ。**戻したくなったら、この 4 つを全部作り直すことになる**ことを先に見積もる。

### テストだけを CI で流す（2026-10-13）

`.github/workflows/test.yml` は、`main` への push と PR で `python3 tests/test_install.py` を流す。`githooks/pre-commit` が commit の前に流すのと同じ検査で、hook を入れていない PC からの push と、PR の merge 前の確認を拾う。

上の廃止とは別のものである。あちらは CI の中でエージェントを動かし、記録と資格情報の分離を抱えていた。こちらはエージェントを動かさず、権限は `contents: read` だけで、secret を渡さず、状態を持たない。使う Action は `actions/checkout` だけで、commit SHA で固定している。

- `mods/` の `claude plugin test` は流さない。`claude` の CLI を CI に入れることになるため

## 委任の構成（素の claude で始める）

**セッションの親を固定しない。**`settings.json` の `agent` は置かず、どのプロジェクトでも素の Claude で始める。
判断・実装・テストは自分で進め、大量の読み込み・独立したレビュー・並列にできる大きな作業だけを
`claude/agents/` の役へ振る。流れの定義は `claude/CLAUDE.md`「委任」にある。

| 側 | 役 |
| --- | --- |
| Claude | researcher / prose-reviewer |
| Codex | researcher / prose-reviewer |

**Codex の役の TOML では、書き込みも Web 検索も制限できない。**子は親の sandbox・承認・設定を継ぎ、ロールで効くのは
`developer_instructions`・モデルと effort まわり・`features` と `skills` の無効化だけである（https://github.com/openai/codex/blob/d27764b82f7118f674371e6d6e76271d9d606edb/codex-rs/core/src/agent/role.rs 、
2026-10-09 に確認。公式の subagents ページは `sandbox_mode` を書けると説明しており、ソースと食い違う）。
以前は `sandbox_mode = "read-only"` と `web_search = "live"` を書いていたが、どちらも効いていなかったので消した。効くキーの外は
`tests/test_install.py` の `CodexAgentKeysTest` が落とす。Claude から `codex exec -s read-only` で呼ぶ経路では親が read-only なので
役も書けないが、対話の Codex（親が workspace-write）から起動した役は書ける。書き換えないことは役の指示で頼んでいるだけである。
**read-only は `~/.codex/rules/*.rules` の allow に当たるコマンドには効かない**（実測 2026-09-27: `codex exec -s read-only` で
`git add` が通った）。対話で「常に許可」した `git commit`・`git push`・`npm publish` などがそこに溜まる。Claude から直接呼ぶ
`codex exec` は `--ignore-rules` で塞いでいる（`claude/skills/codex/references/cli.md`）。対話の Codex とそのサブエージェントには
渡す口が無く、サブエージェントの read-only も allow に当たると抜ける（実測 2026-09-27）ので、効いてほしくない allow は各 PC で `~/.codex/rules/default.rules` から消す。forbidden を配って塞ぐことは
しない（対話の使い勝手を落とし、全プロジェクトに効くため）。

**Claude の役を振るとき、同じ依頼を Codex にも並行で出すのは既定ではない**（下の「Codex を必ず通す場面を絞った（2026-10-11）」）。
出すと決めたときに Codex を起動するのは親で、サブエージェントには `Bash` を渡さない。渡すと下の `researcher` の権限の境界が消える。

**手順は役ではなく `skills/` に置く**（`root-cause`）。両ホストへ同じ実ファイルを張るので、
Claude も Codex も、親が自分で調べるときに同じ本文を読む。
役に埋めていたときは、親が自分で bisect をするときにその知識へ届かなかった。

**レビューの役はここに置かない。**コードのレビューはプラグインが観点を配り、そのリポジトリ固有の
レビュアーはそのリポジトリの `.claude/agents/` に置く。**例外は `prose-reviewer` 1 本だけ**で、
`writing-quality` の Step 5 段 2（まっさらなコンテキストのレビュアーを立てる）が要求している。
返す形は `skills/writing-quality/references/review.md` にあり、基準ごとに 合格 / 不合格 / 未検証 / 該当なし を付け、欠落も要求か読み手の前提と位置を根拠に指摘する（2026-10-09。それまでは「引用できない指摘は書くな」で、欠落を無関係な文の引用に押し込んでいた。`tests/writing-quality/results/` に変更前後の記録がある）。
あのスキルは Slack・メール・issue も対象にする汎用のものなので、ここ以外に置き場所が無い。

**`AGENTS.md` から `/gleanery:winnow` と `/gleanery:review` の名指しは落とした。**
以下は名指しを保持していたときの判断の記録である。
道具に依存しない形へ書き換えると「分岐がある依頼は実装前に詰める」という規範だけが残り、
**何を呼べばいいかが消える。**対応表を `claude/CLAUDE.md` へ置く案は、Codex 側に `rules/` に
相当する機構が無いぶん今より悪くなる。入っていない環境では、その行が当たらないだけで済む。

**各 PC の `~/.codex/config.toml` に `web_search = "live"` を手で入れる**（`config.toml` は配っていない）。既定の `cached` は
OpenAI の索引だけを引き、現行のドキュメントを外へ取りに行かない。入れていない PC では、外部の調査を Claude の `researcher` へ振る。
**承知の上で採ったリスク（2026-09-15）:** Codex の read-only の sandbox は読み取りを制限せず（実測でリポジトリの外も読めた）、codex プラグインは承認なしで Codex を動かす。live にすると、Issue や Web の本文に仕込まれた指示で、読んだファイルの中身を検索クエリに乗せて外へ出す経路ができる。読めるものには `~/.codex/auth.json` や `~/.claude/.credentials.json`、リポジトリの `.env` も含まれる。Claude の `researcher`（Read と WebFetch を持つ）と同じ種類の経路である。
同じ場所に `model_reasoning_effort = "medium"` も書く。書かないとモデルの既定で動き、gpt-6.1-sol ではそれが `low` になる（`~/.codex/models_cache.json` のカタログ、2026-10-02 に確認）。
Claude から頼むもののうち、直すのが難しい失敗に関わる議論とレビューだけを呼び出し側で `high` に上げる（`claude/skills/codex/references/cli.md`「effort」）。
最初の `[...]` の表より前（`model` の行の近く）に書く。ファイルの末尾に足すと、直前の表のキーとして読まれる。

```toml
web_search = "live"
model_reasoning_effort = "medium"
```

仕組みで縛っているもの:

- サブエージェントの入れ子は `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` で禁じる。孫エージェントの完了通知が親に届かず止まる報告（anthropics/claude-code #75043）と、再帰起動でのトークン暴走の報告（#68110）があるため
- 同時に動くサブエージェントは `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS=8` まで（既定は 20）
- Serena はマーケットプレイスのものを最新のまま使い、全ツールを許可する（信頼範囲 `trusted_project_path_patterns` も `**` のまま）。シェル実行やファイル系のツールは `Read(...)` / `Edit(...)` の deny の外を通り、`.serena/project.yml` の `activation_command` は `activate_project` のたびに走るが、ユーザーが承知のうえで採った（2026-09-14）

### 設計の判断と実測

**自分で進める形（C）を採り、全作業をサブエージェントへ振る形（B）は採らなかった。**A は専用の親を入れる前の設定、
B は親から Edit / Write を外し、事実集め・テスト・実装・文章をすべて振る設定、C は今の設定である。
同じ依頼を同じ手順で流して比べた（2026-09-15）。`/` で並べた値は同じ構成の 2 回分である。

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
| C | $1.03 | 2 分 6 秒 | 0 体 | 60k |  +15 |

**B は費用（利用上限の消費）と時間がともに約 10 倍かかり、品質は変わらず、親の文脈もかえって大きくなった。**
規範（`claude/CLAUDE.md`「委任」）の既定も C と同じ形にしてある。

### 専用の親を置くのをやめた理由（2026-09-21）

`settings.json` の `agent` で専用の親（lead）を固定していたが、やめた。

- **全プロジェクトの全セッションに効く。**道具固有の前提（Codex がある、gleanery が入っている）が、関係ないリポジトリにも載る
- **`tools` の `Agent(...)` が許可リストになり、そこに無い種類は起動できない**（実測: `Agent type 'general-purpose' not found`）。配布物が「汎用のエージェントに本文を渡す」形へ変わったとき、**その環境だけ動かなくなった**
- 流れは `AGENTS.md`「人が決める」へ移した。道具が要る段は、その作業の Skill を呼ぶ

### 役と規範を、賢さで消えないものだけに絞った（2026-09-21）

1055 session / 15 日分の記録から起動回数を数え、`lead` を外す前と後で分けた。

| 役 | lead 時代 | lead 廃止後 | 処置 |
| --- | --- | --- | --- |
| prose-reviewer | 24 | 4 | 残す |
| researcher | 27 | 2 | 残す |
| investigator | 19 | **0** | 消した |
| ui-verifier | 6 | **0** | 消した |
| debugger / ci-triager | **0** | 0 | 消した |
| Codex の researcher / risk-analyst / test-designer / ui-verifier | **0**（382 session 中） | — | 消した |

**「直近 7 日で 19 回」を根拠に investigator を一度戻したが、誤りだった。**その 19 回は全部 lead 時代で、
lead の定義に「大量の読み込みを振る」と書いてあったから振られていただけである。**構造を足すと、
その構造を使った記録が残り、それが必要だった証拠に見える。**lead 廃止後の実績で分け直したら 0 だった。

残した 2 つは、賢さでは埋まらない性質で正当化される。

- `prose-reviewer` —— **文脈の分離。**自分の下書きを自分で新鮮な目では読めない。モデルが賢くなっても変わらない
- `researcher` —— **権限の境界。**`Bash` を渡していない。untrusted な Web の文章を読んだ直後に
  コマンドを実行できる経路を作らないため。これは能力ではなく権限の話である

規範も同じ基準で当て、`investigate-before-asking`（40 行）と `testing`（27 行）を消し、
`goal-driven-execution` と `think-before-coding` を半分にした。`ci-triage` は
当時の ci-discipline ルールの書き写しだった。常時ロードは 786 → 約 620 行。

**残す基準は 4 つ**（`AGENTS.md` 冒頭の「最初の 1 手を打つ前に無いと取り返しがつかないもの」を、当時はこう書き下していた）**。**文脈の分離、権限の境界、道具の癖（実測付き）、自己判定の盲点（終わったかを
判定する主体と報告を書く主体が同じ）。「丁寧に考えろ」「ベストプラクティスに従え」は賢さの側なので置かない。


### 承知のうえで手放したもの（2026-09-21）

**言語サーバーがパッケージ境界を越えた参照を黙って落とす件を、どこにも書いていない。**
実測では参照検索が 2 ファイル 23 箇所を返した一方、grep では別パッケージに 4 箇所あった。
過少報告なので、欠けた参照は痕跡を残さない。

Skill にしていたが消した。**Skill はモデルが「関連する」と判断したときに読み込まれるので、
既に疑っていなければ発火しない。**件数を言い切る直前に自分で思い出せるなら Skill は要らず、
思い出せないなら Skill も読まれない。どちらにしても守りになっていなかった。

リポジトリ全体の件数を言うときは grep でも数える、とだけ覚えておく。

### ホスト別の規範へ分けた（2026-09-23）

下の 2026-09-22 の判断（共有コア 1 本へ戻した）を、ユーザーの判断で上書きした。gleanery の構成に揃えている。

- `claude/CLAUDE.md` は Claude 専用で、`AGENTS.md` を import しない。Opus 5.5 は `paths` 付きの rule で
  条件ロードできるので、常時ロードは絞る
- `AGENTS.md` は Codex 専用。Codex には `rules/` に当たる機構が無いので、Claude では `paths` 付きの rule が
  持つ CI とエージェント基盤の規範のうち、Codex が自分で判断するものを短く写す。Claude の `permissions` の構文は写さない
- 「止まるとき」は分かれる。Claude は Codex と突き合わせる（`codex` スキル）。Codex は別の AI を起動せず、
  未確認として止めてユーザーへ戻す（2026-10-11 に、Claude も持ち主へ戻す形に変えた。Codex との突き合わせは任意。
  下の「Codex を必ず通す場面を絞った（2026-10-11）」）

2026-09-22 に戻した理由は「分離したまま不変条件を手で 2 箇所へ同期する守りが無かった」ことだった。
今回はその守りを先に置いた。`tests/test_install.py` が次を見る。

- 必須の不変条件が、`AGENTS.md` とデプロイ後の `CLAUDE.md` のそれぞれにちょうど 1 回ある。
  `paths` 付きの rule へ逃がすと、コマンドだけの経路で載らないので落とす
- それ以外の共有の不変条件（rule に置いてよいもの）は、「`claude/CLAUDE.md` + `claude/rules/`」と
  `AGENTS.md` の名前の集合が一致する

**名前の一致は文意の一致を保証しない。**片方だけ意味を書き換えたことは検出できない。

Codex の使い方は rule ではなく Claude 専用の skill（`claude/skills/codex`）に置いた。gleanery も同じ日に
Codex の使い方を rule から skill へ移している。`paths` はファイルを読んだときにしか発火せず、Codex を呼ぶ瞬間はそこに当たらない。

### Codex を必ず通す場面を絞った（2026-10-11）

2026-09-23 に常時規範へ足した「Codex を通す場面」4 つを、持ち主の判断で緩めた（個人の規範のために厳しくしすぎても意味がない）。
2026-09-27 の「削るのは議論ではなく往復の手間」は、戻しにくい領域の計画とレビューにだけ残る。

| 場面 | それまで | いま |
| --- | --- | --- |
| 調べもの、`prose-reviewer` | 規模によらず Codex にも並行で出す | 既定では出さない。資料が食い違う、外すと手戻りが大きいと判断したときだけ |
| Go を取る前の計画 | 挙動を変えるものは `grill-codex` で合意してから | 戻しにくい領域に触れるものだけ |
| PR を merge する前の差分 | 挙動を変えるものは Codex のレビュー | 戻しにくい領域に触れるものだけ |
| 止まるとき | まず Codex と議論 | 選択肢とトレードオフを添えて持ち主へ戻す |

戻しにくい領域は、schema・マイグレーション・書き込みの経路・権限・公開契約・リリース・セキュリティを指す。
`deep-latest` の中の手順（調べものの並行、PR を作る前の Codex レビュー）も同じ基準に揃えた。

- 実測（2026-10-11、1 回分）: 論文 1 本がこの設定に当てはまるかを聞かれただけで、`agent-config`、この README の全文、
  `codex` スキル、`cli.md` を読んで Codex を起動した。Codex は約 3 分で返り、結論は自分で公式ページを引いた結果と同じだった
- レビューを領域で絞る根拠は `claude/skills/codex/references/cli.md`「effort」の実測（2026-10-02）。本物の欠陥が出たのは
  マイグレーションと書き込みの経路のタスクで、テストと文面のタスクは指摘なしだった
- 採らなかった案: 戻せる挙動変更の Go・作業ブランチ・PR も省く（Go の往復がまだ邪魔なら「強度」を広げて後から足せる）
- 採らなかった案: 必須の不変条件 8 件だけを残して他を消す（2026-09-22 に 65 行まで削って 10 件を戻したのと同じ形になる）

**戻すとしたら、絞った領域の外で、Codex を通していれば防げた欠陥が実際に出たとき。**

### Codex はラッパーを通さずに呼ぶ（2026-09-23、2026-09-27 に更新）

Claude から Codex へは `codex exec` を直接呼ぶ。**コマンドと既知の癖は `claude/skills/codex/references/cli.md` の 1 枚にだけ置き**、
バージョンは書かず、各項目に確かめた日付を書く（Claude も Codex も常に最新に追従するため。2026-10-09）。他のスキルはそこを参照し、`tests/test_install.py` の `CodexCliTest` が
コードブロックへの写しと `--ignore-rules` / read-only の付け忘れを落とす。以前は codex プラグインの companion を包む自前のスクリプト
（`bin/codex-talk`）を置き、往復のログ、thread の継続、`SessionEnd` フックでの片付けを持たせていたが、`-o` で最終回答だけを
ファイルへ受けられるので要らなくなった。

2026-09-27 に、Claude と Codex がペアプロのように往復を続けられる形へ直した（持ち主の方針。削るのは議論ではなく往復の手間）。

- 同じ論点は `codex exec resume <session id>` で続け、前回の要点を書き直さない。論点が変わったら新しい会話。
  それまでの `--ephemeral` で毎回新しく投げる形は、Codex が文脈を読み直し、Claude が要点を書き直していた
- コードの差分レビューと計画の議論は `--output-schema` で返答を固定する（`claude/skills/codex/assets/` の 2 つ）。
  レビューは `reviewed_scope` で「指摘ゼロ」と「見ていない」を分け、議論は指摘 ID ごとの立場と `no_major_open` で閉じる
- grill-codex の実装中は、挙動を変えるタスクを終えるたびに、新しい会話でそのコミットのレビューを並行して走らせる

**会話を続けるための常駐ブリッジは作らない。**`codex mcp-server`（`codex` / `codex-reply` で thread を続けられた）は削除済みで、
代わりの `codex app-server` を抱える MCP サーバーを自作する案、公式の Claude Code 用プラグインの `task --resume-last`、
コミュニティ製のブリッジを比べて採らなかった。

- 1 往復の固定費は、一言で返す依頼で新規 7 秒・resume 6〜10 秒だった（実測 2026-09-27）。議論の 1 往復は 10〜15 分なので、
  常駐させて削れるのは誤差で、broker の実装と運用の費用に見合わない。`bin/codex-talk` で一度払って捨てた複雑さでもある
- 公式プラグインは任意の thread を指定する引数が無く、通常のタスクに outputSchema を渡せず、rules を扱わない
- コミュニティ製は 0.157 で未検証か、承認と sandbox を外すのが既定のものが多い

### 常時ロードを絞ってから共有コア 1 本へ戻した（2026-09-22。2026-09-23 に上書き）

2026-09-21 に、いったん `AGENTS.md`（Codex 用）と `claude/CLAUDE.md`（Claude 用）へ分離した。
理由は下に残してある。**やめて、コアを絞ったうえで1 本の編集元へ戻した。**

分離が誤りだったのではなく、**分離したまま不変条件を手で 2 箇所へ同期する守りが無かった**のが問題だった。
実際に「外部から足すものは配布元と来歴を確かめる」の 1 句が 826710d の書き直しで消え、
気付かれないまま残った（issue #34）。単に戻すと 237 行が Claude 側へ再投入されるので、
**先にコアを「最初の 1 手を打つ前に無いと取り返しがつかないもの」だけへ絞ってから**戻した。

実測:

| | 2026-09-20 | 2026-09-21（分離） | 2026-09-22（本設計） |
| --- | --- | --- | --- |
| Codex 常時ロード | 237 + rules | 113 非空行 | **84 非空行 / 8,874 bytes** |
| Claude 常時ロード | 519 | 143 非空行 | **92 非空行 / 9,743 bytes** |
| コアの写し | 1 | 2（手で同期） | **1** |

最初のバージョンは 65 / 72 行まで落としたが、独立したレビューを 2 ラウンド回して「置き換え先なしに消えた規定」が
計 10 件出た（動的コード実行の禁止、force push の `master`、停止兆候 2 つ、棄却案を成果物へ残す、
設計段階での `ai-agent-security.md`、デプロイ先ではなく実ファイル側を編集する、red 確認の肯定形、
着手前の計画提示が「宣言を置かない」の例外であること、互換 shim を残さない、どの README を指すか）。
**行数目標より規範を優先して戻し、上限のほうを実測へ合わせた。**

生成ヘッダに絶対パスを埋めないのは、埋めると payload の byte 数が checkout 先のパス長で変わり、
実測ちょうどに置いた上限がパスの長い PC でだけ全 commit を落とすからである（レビューで実際に
別パスの clone を作って再現された）。

配送機構は 4 つしかなく、それぞれ発火の仕方が違う。

| 機構 | Claude | Codex | トリガ |
| --- | --- | --- | --- |
| 常時ロード | `CLAUDE.md` + `paths` 無し rule | `AGENTS.md` | セッション開始 |
| `paths` 付き rule | あり | **無い** | **一致するファイルを読んだとき。ツール実行では載らない** |
| skill | あり | あり（`~/.agents/skills`） | モデルの判断（description 一致） |
| hook | `PreToolUse`（`ask` 可） | `PreToolUse`（**`ask` 不可**） | 決定的。イベントと matcher |

> Rules without a `paths` field are loaded unconditionally and apply to all files.
> Path-scoped rules trigger when Claude reads files matching the pattern, **not on every tool use**.
> — [memory](https://code.claude.com/docs/en/memory)

**帰結: 「コマンドを打つ瞬間」に紐づく規範は hook 以外で条件ロードできない。**
`git push` も `npm install` も CI の確認も、ファイルを読む行為ではないので `paths` が発火しない。
だから常時ロードには下限があり、そこに要るものはコアへ置く。

不変条件が黙って消える経路は、`tests/test_install.py` が塞ぐ。文言ではなく HTML コメントの ID
（`<!-- invariant: ... -->`）を数えるので、言い換えでは腐らない。生成後の payload の行数と
byte 数にも上限があり、測るのは `install.py` が実際に書き出す文字列そのものである。
`rules/<name>.md` 形式のファイル参照と、規範の節を鉤括弧で名指しする形の参照も、実在を確かめる。
`install.py` は `@` の import が生成物に残っていれば止まる —— それを解決するのは
デプロイ先を読む Claude Code のほうなので、入口を塞ぐより出口を見るほうが確実である。

**守る対象は、書き直しのときの取りこぼしである。**リポジトリへ書き込める相手は `install.py` 自体を
書き換えられるので、そこは守らない。レビューが挙げた「部分 stage による回避」「512KB の 1 行による
DoS」「`zenn` という名前のディレクトリ配下への clone」「marker を 2 行に折り返す回避」は、
いずれも事故ではなく敵対者を前提にしているので採らなかった（2026-09-22）。

```bash
python3 tests/test_install.py    # どのディレクトリからでも動く
```

**`githooks/pre-commit` がこれを commit の前に走らせる。**post-* は commit の後なので、
不変条件が消えた規範をそのままデプロイしてしまう。止められる位置はここだけである。

これは fail-closed なので、上の「置いてよい」3 条件には当たらない。**あの条件は個人用グローバル設定の
`PreToolUse` フックについてのもので、同じ節が「プロジェクトリポジトリは自分の基準で判断してよい」と
書いている。**このリポジトリの git hook はそちらで採った。

**意味を別物へ書き換えたことまでは機械検査できない。**

### install を捕まえる hook を作らなかった（2026-09-22）

依存追加の規定を「コマンドを打つ瞬間」に確実へ届ける唯一の手段は hook だが、今回は作らなかった。
**次に思いついたとき再提案の往復をしないための記録である。**

- 非ブロッキングでは間に合わない。`PreToolUse` の `additionalContext` はツール結果と一緒に
  次のモデル呼び出しへ入るので、モデルが規定を読む時点で install は終わっている
- 止めるには判定が要る。`npm install` / `npm i` / `pnpm add` / `uv add` / `go get` / ラッパー /
  複合 shell のどこまで解釈するかに終端が無い。広く当てれば test や audit まで人へ出て確認疲れ、
  狭くすれば抜ける。**「フックを置く条件」で廃止した 669 行のシェルパーサと同じ面である**
- 両ホストで同じ強度にできない。Claude は `permissionDecision: "ask"` で人へ出せるが、
  **Codex は `ask` 非対応**で、返すと hook 失敗扱いのままツール実行が続く
- Codex 公式は hook を "Treat tool hooks as a useful guardrail, **not a complete enforcement
  boundary**" と明記しており、一部の専用 tool 経路は hook を迂回する

作るとしたら、**常時規範を破って install した実例が観測されてから**。そのとき対象コマンドと
許容する誤検知を先に有限化する。

### 規範を skill へ移すとき、何を残すか（2026-09-22）

2026-09-20 に「skill へ移す」を棄却している。理由は「呼ばれたときだけロードされるので、移行や
規約変更のたびに思い出させる目的を満たさない」だった。今回この判断を**部分的に覆した**ので、
根拠を残す。

覆した部分: 発火の契機が観測できる規範（コメントを書く、レビューが返ってきた）は skill でよい。
棄却理由の後段「Codex 側に skill 相当が無い」は解消している —— Codex は `~/.agents/skills` を
走査し、実測でも `code-comments` が自発的に選ばれた（2026-09-22）。

覆さなかった部分: **最初の Write より前に届かないと取り返しがつかないものは、skill に置かない。**
`agent-config` の元ファイルは「`paths` を付けていないのは Write が先行 Read を要さないため」と
自分で書き残していた。独立したレビュー 6 レーンのうち 5 レーンがこの再採用を指摘したので、
**判断の核（デプロイ先ではなく実ファイル側を編集する）はコアの 1 項目へ戻し、手順だけを skill に置いた。**

### 分離していたときの判断（2026-09-21・記録）

以前は `AGENTS.md` 1 本を編集元にし、`claude/CLAUDE.md` から `@AGENTS.md` で import していた。
いったん分離した理由は次のとおり。**コアを絞れば重複を持たずに両立できると分かったので、上の形へ戻した。**

- **Codex には `rules/` のような条件ロードの機構が無い。**Codex にとって `~/.codex/AGENTS.md` が
  唯一の常時規範なので、必要なものは全部そこに置く必要がある
- Claude は `rules/` を持つので、ファイルに紐付く規範は `paths` 付きで外へ出せる。
  ただし**`paths` の無い rule は CLAUDE.md に書いたのと同じで、常時ロードされる**（公式ブログ）。
  実際に `paths` を付けられたのは 134 行中 16 行だけだった
- **`@import` は分量を減らさない。**「Splitting into `@path` imports helps organization but doesn't
  reduce context, since imported files load at launch」（公式 memory ページ）
- Claude が `AGENTS.md` を直接読む機能はある（2026-09-21 に確認）が、**ユーザースコープの `AGENTS.md` は
  公式に定義が無い**（`~/.claude/` の一覧に無い）。さらに feature flag を取得しない
  セッション（テレメトリの無効化など）や、install・更新の直後の最初のセッションでは静かに読まれない。`install.py` が展開して配る今の形のほうが頑健である

そのときの結果: `AGENTS.md` 154 行、Claude の常時ロード 209 行。開始時は 519 行だった
（現在の値は上の表）。

**強調は書いた直後に数える。**この書き直しの最初のバージョンは 54% / 58% の行が太字で、
「強調を飽和させない」と書いてあるファイル自身がそれを破っていた（以前の記録は 25%）。
条件を満たす行だけに絞って 19% / 21% にした。

## このリポジトリに入れていないもの

| 対象 | 理由 |
| --- | --- |
| `~/.claude/project-configs/` | staging 検証用アカウントの**平文パスワード**を含む。ローカル限定 |
| Skills CLI で入れた外部スキル（`sentry-cli` 等） | 外部 OSS。`~/.agents/.skill-lock.json` で hash 管理されており、更新時に上書きされる。削除は `npx skills remove <name> -g` |
| `~/.claude/projects/<repo>/memory/`（auto memory） | 公式に machine-local と規定されており、そもそも同期できない。下記参照 |
| `projects/` `sessions/` `history.jsonl` `shell-snapshots/` 等 | Claude Code のランタイム生成物 |

### auto memory は同期されない

Claude は会話中に気づいたこと（ビルドコマンド、デバッグの勘所、好み）を auto memory に自動保存する（デフォルト有効）。これは `~/.claude/projects/<repo>/memory/` に置かれ、**公式に machine-local と明記されている** — 同じリポジトリで作業していても PC ごとに別の内容が貯まる。

このリポジトリの目的は「複数 PC で同じ設定」なので、ここは意識的に境界を引いてある。**恒久的に共有したい知見は auto memory ではなく git 管理下**（`claude/rules/`・`claude/CLAUDE.md`）**に書く**。この振り分けは `claude/CLAUDE.md` に 1 行で書いてあり、Claude 自身がそれを読んで判断する。

auto memory 自体は無効化していない。リポジトリ固有・マシン固有の事実はむしろそこに置くのが正しく、切ると毎回学び直すことになる。
