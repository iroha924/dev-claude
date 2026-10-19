# dev-claude

Claude Code の規範・スキル・agent 定義の編集元。原則は `~/.claude` から symlink で参照し、symlink を拒否する読込口だけ実ファイルでデプロイして、複数の PC で同じ設定を使う。

**Codex の設定は dev-codex（`iroha924/dev-codex`）にある**（2026-10-18 に分けた）。会社の PC の Codex の設定は dev-com。3 つは互いを参照せず、それぞれ単独で入れられる。Codex と同じ skill（writing-quality など）も、ここでは `claude/skills/` に別のファイルとして持つ。Codex を使わない PC もあるため（持ち主の判断）。

## Contents

- セットアップ
- 更新の流れ
- 構成
- フックを置く条件
- Bash のサンドボックスを使わない方針
- 設定の監査（手で叩く）
- 週次の定期実行（deep-latest/）
- 委任の構成（素の claude で始める）
- このリポジトリに入れていないもの

## セットアップ

```bash
git clone git@github.com:iroha924/dev-claude.git ~/Projects/dev-claude
~/Projects/dev-claude/install.py
```

`install.py` は `~/.claude` へ必要な設定をデプロイする。Claude Code を先に一度起動して `~/.claude` を作っておく（無いと止まる）。配る先に元からあった、このリポジトリのものでないものは消さず、`~/.hir4ta-backup/<日時>/` へ退避する（下の「配る先に元からあるもの」）。

`CLAUDE.md` と `rules/` は symlink ではなく実ファイルでデプロイする。Cowork セッションは working directory の外を指す symlink の `~/.claude/CLAUDE.md` と `~/.claude/rules/` をエラーを出さずにスキップする（公式 memory ページの Warning）。`CLAUDE.md` には `@` の import を置かない — Cowork は user scope から作業ディレクトリ外へ解決する import も同様にスキップする。

二重ロードを止めるのに `claudeMdExcludes`（project scope）を使う。このリポジトリで Claude Code を開くと、`~/.claude/CLAUDE.md` と `claude/CLAUDE.md` が同じ本文で 2 回載るため。パターンにはリポジトリのディレクトリ名を入れない（`**/claude/CLAUDE.md` の形にする）。名前を入れると、worktree（`.claude/worktrees/<名前>/`）や別名の clone で外れる。代償として、clone してから `install.py` を走らせるまでの間にこのリポジトリで Claude Code を開くと、規範が 1 枚も載らない（エラーは出ない）。

デプロイした `CLAUDE.md` と `rules/` は生成物であって編集元ではない。デプロイ先に編集がある場合、次回のデプロイ時に `~/.claude/.hir4ta-manifest.json` の hash で検出して停止する（捨ててよいなら `--force`）。manifest と退避先（`~/.hir4ta-backup/`）の名前は、リポジトリの名前を変える前のまま使っている。

`git pull` のたびに手で叩かなくてよいように、`install.py` は `core.hooksPath` をこの clone の `githooks/` の絶対パスへ向ける。`post-merge` / `post-rewrite` / `post-checkout` / `post-commit` が `install.py --deploy-only` を流してデプロイをやり直し（実ファイルの再生成に加えて、symlink の作成と壊れたリンクの片付けもする。しないのは hook の導入だけ）、`pre-commit` が規範の検査を走らせる（**落ちると commit できない**）。**この 1 回の実行が bootstrap を兼ねている** — `.git/hooks` は git 管理外なので clone 直後には存在しない。

### 配る先に元からあるもの

`install.py` は、自分が配ったものだけを上書き・削除する。「自分のもの」は、`~/.claude/.hir4ta-manifest.json` に記録した実ファイルと、このリポジトリの中を指す symlink である。

- 記録の無い既存の `CLAUDE.md`・同名の rule、このリポジトリの外を指す symlink、実ファイル・ディレクトリは、置き換える前に `~/.hir4ta-backup/<日時>/<HOME からの相対パス>` へ移す。symlink はリンクそのものを移し、参照先には触らない。退避は溜まるので、要らなくなったら手で消す
- 配布元に無い rule は、記録がある実ファイルだけを消す。会社や他のツールが置いた rule はその場に残る
- **`~/.claude/rules` 自体が外のディレクトリへの symlink だった場合は、リンクごと退避し、実ディレクトリを作り直す。**その中の rule は以後読み込まれない。戻すなら、退避先のリンクの参照先から要る rule を `~/.claude/rules/` へ写す。リンクが相対パスだった場合、参照先は退避先ではなく元の `~/.claude/` を基準に読む（`readlink` で出た相対パスを `~/.claude/` から辿る）
- 退避先を配る先と同じディレクトリに置かないのは、`~/.claude/skills/<名前>.bak-<日時>/SKILL.md` のような退避がスキルとして読まれうるため（2026-10-09 までの挙動）

hook はメインの clone の中でだけ配る。

- `core.hooksPath` を絶対パスにしているのは、相対だと linked worktree で切り出したコミットの `githooks/` が走るため。post-* の hook は、linked worktree の中では何もしない。bisect（`root-cause`）や Claude の worktree で、切り出したコミットの設定が全体へ配られ、worktree を消すとリンクが壊れるのを止める（2026-10-09 に実測）
- **clone を別の場所へ移したら、`git config --unset core.hooksPath` で古い設定を外してから `install.py` を流し直す。**古い絶対パスが残っている間は、post-* の配布も pre-commit の検査も走らない
- 会社や他のツールが `core.hooksPath`（global を含む）を置いている PC では、`install.py` はそれを変えず、hook を入れない。その PC では `git pull` の後に `install.py --deploy-only` を手で流す

見送った穴（2026-10-09。起きる条件が今の使い方ではまれで、塞ぐ費用が大きい）:

- 2 つの clone の両方に hook を入れると、最後に commit した方へ配布元が切り替わる
- `install.py` は `githooks/` を毎回生成し直すので、そこに未コミットの編集があると上書きする
- 途中で中止しても（ローカルの編集の検出など）、それまでに配った分は戻らない
- ハードリンクと、manifest 自身が symlink の場合は見ていない

## 更新の流れ

**編集はリポジトリ側のパスで行う。**`~/.claude/` 側は symlink か生成物で、そちらを編集しても編集元は変わらず、次のデプロイで消えるか manifest の差分として止まる。symlink のものは**`/rewind` も効かなくなる**（理由は下記）。

```bash
cd ~/Projects/dev-claude
$EDITOR claude/rules/ai-agent-security.md
git add -A && git commit -m "docs: ルールを更新" && git push
```

`install.py` で git hook を導入済みの PC では、`git pull` により反映される。symlink は編集元を直接参照し、実ファイルでデプロイするファイルは hook が再生成する。新しく足したスキルのリンクも hook が張る。hook 未導入の PC では `install.py` を実行する。

`~/.claude/CLAUDE.md` は `claude/CLAUDE.md` の**作業ツリー**から生成する。生成が走るのは上の 4 フックが動いたとき（commit / merge / rebase / branch 切り替え）なので、**編集しただけではデプロイしたものは変わらない**。このリポジトリで Claude を開いているあいだ、規範として載っているのは最後にフックが走った時点のバージョンである。

**Claude と Codex のバージョンは文書に書かない**（2026-10-09、持ち主の判断）。どちらも常に最新に追従するので、
書いた番号はすぐ古くなり、書き換える作業だけが残る。いつ確かめたかは日付で書き、今の挙動は今の挙動として書く。
ソースの行を根拠にするときは、番号の付かない commit SHA の URL で固定する。新しく残す実行の記録（評価の結果など）にも
バージョンは書かず、実行した日付で足りる。今ある計画（`.claude/plans/`）と評価の結果（`tests/writing-quality/results/`）は
当時の事実の記録なので書き換えない。deep-latest の既読記録は PC ごと・相手のリポジトリごとのファイルで、リポジトリには置かない。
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
.github/
└── workflows/test.yml push と PR で `tests/test_install.py` を流す CI。配らない
.claude/
├── settings.json      このリポジトリ専用の設定。~/.claude/CLAUDE.md と二重になる claude/CLAUDE.md が載るのを claudeMdExcludes で止める。配らない
└── skills/            このリポジトリ専用のスキル（設定の内部の監査 deep-audit）。配らない
claude/
├── CLAUDE.md          規範（~/.claude/CLAUDE.md の元）
├── settings.json      権限・プラグイン・言語設定
├── statusline.py      ステータスライン（git の状態・コンテキスト使用量・レート制限を表示）
├── agents/            調査・検証・レビューを振るサブエージェントの定義
├── rules/             `paths` で対象ファイルを絞ったルール
└── skills/            スキル
deep-latest/           週次の定期実行（launchd から直接呼ぶ。配らない）
zenn/                  記事投稿のルールと実例（symlink しない）
```

`~/.claude` 側での対応:

| リポジトリ側 | `~/.claude` 側 |
| --- | --- |
| `claude/CLAUDE.md` 他のファイル | 同名の symlink |
| `claude/agents/<name>.md` | `~/.claude/agents/<name>.md` として**定義個別に** symlink。mitos プラグインのレビュアーと同じ名前を置かない（user 定義がプラグイン定義を上書きする） |
| `claude/rules/` | 実ファイルでコピー（`install.py` の冒頭を参照） |
| `.claude/skills/` | 張らない。プロジェクトスキル（`deep-audit`）なので、このリポジトリで `claude` を起動したときだけ見える |
| `claude/skills/<name>/` | `~/.claude/skills/<name>` として**スキル個別に** symlink |

`claude/skills/` には、dev-codex と同じ名前の skill（agent-config、code-comments、review-triage、root-cause、writing-quality）もある。2026-10-18 までは直下の `skills/` に置き、Claude と Codex の両方へ同じ実ファイルを張っていた。分けた後は、それぞれのホストに合わせて別々に直す。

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

### mod での表示を試して、やめた（2026-10-13）

Claude Code の mod で、プロンプトの上に CI と PR の状態、sphica が渡した記録の数、規範の未デプロイ、他に読み込まれる mod を出す 3 つの mod（`ci-watch`、`sphica-watch`、`config-watch`）を作り、`CLAUDE_CODE_PLUGIN_DIRS` でどのセッションにも読み込ませた。同じ日に全部消した（持ち主の判断: 導入はまだ早かった）。

- きっかけは sphica の行だった。`sphica: 過去の決定 10 件を配信` は、見ても次にやることが変わらない（持ち主の感想:「で、何？」）
- コードは PR #62・#64・#65・#66 にある。戻すなら、そこから拾う
- mod を配っていた間に `install.py` を流した PC には、`~/.claude/hir4ta-mods/` に壊れたリンクが残る。`install.py` はもう片付けないので、手で消す（残っていても害は無い）
- **もう一度入れるとしたら、困っている場面が先にあるとき。**出せるから出す、では入れない。見た人の次の行動が変わらない表示は、行を使う価値が無い
- そのときの実測（どれも 2026-10-13）
  - `CLAUDE_CODE_PLUGIN_DIRS` は `~` で始まるパスを展開し、`$HOME` という文字列は展開しない。パスが無いと警告を出して飛ばす
  - mod のファイルを保存すると、開いているセッションの mod が読み込み直される（symlink 越しでも）
  - 読み込んでいる mod のディレクトリは保護対象のパスになり、`auto` モードでも Claude の Edit は自動では通らない（`claude -p` では拒否された）
  - Claude Code は、フックの文面の先頭に `<イベント> hook additional context: ` を付けてから、mod の `prompt.attachment` へ渡す
  - 端末の見た目は、疑似端末で `claude` を起動して出力を記録すれば、人の目を借りずに確かめられる

スキルやフックを削除した後は、他の PC で `install.py` を再実行する。`git pull` はリポジトリ側のファイルを消すだけで `~/.claude` の symlink は残るため、矢印だけがリンク切れとして居座る。`install.py` はリンク先が本リポジトリ配下の壊れた symlink だけを削除するので、外部インストールのスキルは巻き込まない。

## Bash のサンドボックスを使わない方針

`settings.json` に `sandbox` は置かない。ふだんのセッションの話で、週次の定期実行（`deep-latest/`）の無人の Claude は、これとは別に sandbox runtime でプロセスごと囲む（下の「週次の定期実行」）。捨てたフックの受け皿として「実行後の到達範囲を OS に強制させる」狙いで入れたことがあるが、`~/.claude` の更新や `install.py` の再実行のような日常の書き込みが弾かれ、その都度サンドボックスを解除して回す運用になった。

**削除で開いたままになる穴**は `rules/ai-agent-security.md` に書いてあるとおり。`permissions.deny` の `Read(...)` は、Bash で Claude Code が認識する `cat` `head` `tail` `sed` `tee` と入力リダイレクト `< file` には効くが、`python3 -c` のような任意のサブプロセスや、ファイル名を出さない `grep -r` には及ばない。Bash パターンは前方一致で迂回できる。

**現在の `deny` は `Edit(...)` 21 件と `Bash(cat|head|tail ...)` 8 件、うっかりの `--no-verify` を止める `Bash(git commit|push *--no-verify*)` 2 件だけで、`Read(...)` は 1 件も置いていない。**したがって `~/.ssh` `~/.aws` `~/.gnupg` `.env` 秘密鍵は、**書き込みだけが防がれていて読み取りは通る**。残る Bash パターンは `cat *.ssh/*` のような前方一致なので、`cd ~/.ssh && cat id_rsa` や `python3 -c` で迂回できる。`Read(...)` の deny を戻しても任意のサブプロセスは通るので、読み取りを実際に塞ぐには sandbox が要る。`PreToolUse` フックでも一部は止められる（どちらも「フックを置く条件」「サンドボックスを使わない方針」で採らないと決めている）。`autoAllowBashIfSandboxed` による確認プロンプトの削減も失われる（`permissions.defaultMode` が `auto` なので大半は分類器が処理する）。

**`Read(...)` の deny は戻さない**（2026-09-14 にユーザーが判断。deny は日常の作業の邪魔になる）。監査で同じ指摘が出たら、この判断を返す。`autoMode.environment` は置かず、組み込みの既定を使う。`/auto-mode-setup` は symlink 越しに `claude/settings.json` へ `"$defaults"` なしで書き、全プロジェクトの信頼先を置き換えるので、`tests/test_install.py` が `autoMode` の無いことを見る（2026-09-23 に gleanery 固有の値が入っていたのを消した）。

**Claude の `ask` も、Codex の `prefix_rule` も置かない**（2026-09-27、持ち主の判断）。2026-09-26 に `Bash(bunx *)` `Bash(bun x *)` `Bash(npx *)` を置いたが（`bunx biome` が `@biomejs/biome` ではなく無関係な `biome@0.3.3` を実行したため）、グローバルの設定は全リポジトリに効き、エージェントが `npx` を使うたびにセッションをまたいで確認が出て、邪魔なだけだった。パッケージの来歴の確認は、常時規範の「新しく足す依存は install 前に来歴を確かめる」が持つ。Codex 側も同じ 3 つを `codex/rules/package-runners.rules` の `prefix_rule` で `prompt` にしていたが、同じ理由で消した（`codex exec` は承認を求めないので、当たると確認ではなく拒否になっていた）。Codex の設定は 2026-10-18 から dev-codex にある。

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

**いま有効なプラグインに mod は無い**（2026-10-13。`enabledPlugins` で有効な 6 つのインストール先の `hooks/hooks.json` に `modules` が無い）。プラグインは更新で mod を足せるので、`/deep-audit` の手順 2 が毎回数える。

プラグインを足す前に、`claude plugin validate <ディレクトリ>` が出す `hooks:` と `calls:` を読む。mod を実行せずに、扱うイベントと呼ぶ API を一覧できる。`hooks:` に `tool.check` があれば、その mod は `deny` を上書きできる。

**ガードを読み込ませるために managed settings を置くことは、まだ決めていない。**置けば `deny` は mod より上に戻るはずだが、中身の無い managed settings でもガードが読み込まれるかは確かめていない（macOS では `/Library/Application Support/ClaudeCode/` への書き込みに管理者の権限が要る）。

## 設定の監査（手で叩く）

設定を最新のベストプラクティスへ追従させる仕事は、スキル 2 本に置いてある。**定期実行はしない** — 思い立ったときに `claude` を立ち上げて叩く。

| スキル | 見るもの |
| --- | --- |
| `/deep-latest` | **外**。実行したリポジトリの Claude の設定について、Claude と Codex の公式アップデートを日付付きのソース（Atom / RSS / sitemap）から前回の記録以降の分だけ拾い（Codex CLI はタグを列挙し、前回までに見ていないものを出す。ノートを読み切れなかった回は記録を進めない）、廃止された機構・公式と食い違う記述・使えるのに使っていない新機能を探す。前回から更新が無ければすぐ終わる。`--full` と、全体の突き合わせを終えた記録が無いリポジトリでは、公式の現行の仕様と全体を突き合わせる |
| `/deep-audit` | **内**。`claude/skills/docs-audit`（rules / claude-md / agents / skills / hooks / permissions の 6 対象）を回し、それが個別には見ない層（呼び出し元を失ったファイル、ルール同士の矛盾、README と実態の食い違い、常駐コンテキストの量、有効なプラグインが持つ mod）を上乗せする |

`/deep-audit` の実ファイルは `.claude/skills/deep-audit/SKILL.md`。**`claude/skills/` ではなくリポジトリ直下の `.claude/skills/` に置いてある** — 監査対象がこのリポジトリ自身なので、他のプロジェクトへ配る意味がない。`install.py` は触らず、ここで `claude` を起動したときだけ `/deep-audit` で見える。

`/deep-latest` は `claude/skills/deep-latest/` にあり、`~/.claude/skills` へ配る（2026-10-18 から。それまでは `.claude/skills/` の専用スキルだった）。どのプロジェクトで叩いても、**実行したディレクトリの git ルートの下にある Claude の設定**が相手になる。相手の候補は `scripts/fetch_updates.py targets` が `git ls-files` から形で集め、置き場所（`.claude/`、`CLAUDE.md`、`.mcp.json`）で分かるものだけを Claude の設定とする。このリポジトリの `claude/` のように置き場所で分からないものは、相手の README と install が `~/.claude` に配ると書いているか、内容が Claude 固有かでモデルが分け、分からなければ提案を作らずに名前だけ報告する。Codex の設定は見ない（dev-codex と dev-com に Codex 用の `$deep-latest` がある）。

`/deep-audit` は**記録を持たない**。毎回いまの状態だけを見て、耐えた指摘を**作業ツリーへ反映**し（commit も push もしない）、指摘・棄却理由・できなかったことを **Artifact のレポート**に載せる。

`/deep-latest` は、前回の実行で最後に見た項目を **`~/.claude/deep-latest/<名前>-<hash>.json` に、相手のリポジトリごとに記録する**（PC ごと。リポジトリには置かない。`<hash>` は git ルートの実パスから作るので、clone を動かすと記録が無い扱いになる）。全体の突き合わせを終えた回だけ `full_done_at` を書き、それが無い間は毎回全体を突き合わせる。前の `~/.claude/deep-latest-seen.json` は使わなくなったので消してよい。相手のリポジトリの README や指示ファイルは第三者が書けるデータとして読み、そこから見つけた検査のコマンドは選択肢に書いて見せ、選ばれるまで流さない。耐えた指摘を一覧で見せて、**PR を作るかをその場で持ち主に聞き**、作るなら PR を 1 つ作る（merge はしない。差分が戻しにくい領域に触れるときだけ、先に Codex の差分レビューを通す）。棄却の理由と取得できなかったソースは、PR 本文か最後の報告に書く。Artifact は作らない（2026-09-24、トークンの消費を抑えるため）。

下の「週次の GitHub Actions を廃止した経緯」の記録ファイルとは、重さの種類が違う。あちらは無人で回すための 3 つの記録と状態の昇格・再試行・PR の書き戻しだった。こちらは人がその場にいて採否を決め、記録は各ソースの最後に見た項目（Codex CLI は見たタグの一覧）と全体の突き合わせを終えた日時だけで、ファイルが無くなっても、全体の突き合わせと直近 7 日（Codex CLI は大きい順に 5 件）を見るのに戻るだけで壊れない。

指摘は価値ゲート（具体化・モデル非依存の維持・相手が採らないと決めたものを提案しない。このリポジトリならフックの追加）と `proposal-challenge` による敵対的セルフレビューを通す。**指摘ゼロは正しい結果**で、無理に提案をひねり出さない。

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


## 週次の定期実行（deep-latest/）

**移行中（2026-10-19）:** 週次の実行は、GitHub Actions の制御（private の `iroha924/deep-latest-control`）と、クラウドのスケジュール済みタスクへ移している。
制御のコードとその使い方・受け入れている危険・守りの実測の記録（`cloud-probe.json`）は向こうにある。2026-10-19 の週に、クラウドで最初の run を通した（digest の PR #74、監査の PR #76）。
下のローカルの仕組み（launchd と sandbox runtime）は消す（計画は `.claude/plans/2026/10/18-deep-latest-cloud.plan.md`）。

launchd が 1 時間ごとに `deep-latest/routine.py run` を起こし、日本時間の月曜 9:00 を過ぎてその週の分（digest・CI・登録したプロジェクトの監査）が終わっていなければ回す（PC が眠っていた週も起きたときに追いかける。失敗が 6 回続いた週はあきらめて知らせる）。Claude と Codex の公式の更新を漏らさず集めてキャッチアップ資料（digest）にし、登録したプロジェクトの Claude と Codex の設定を最新に合わせる PR を作る（2026-10-18）。計画と Codex との議論の記録は git の履歴にある（`git log --all -- .claude/plans/2026/10/18-deep-latest-routine.plan.md`）。

| 段 | すること |
| --- | --- |
| 取得 | `fetch.py` が `sources.json` の約 60 本の公式のソースを取り、前回のスナップショットと「日付付きの項目」「URL の一覧」「ページの中身」の差分で候補を作る |
| digest | 層 1（隔離した `claude -p`）が候補を面ごとに読み、`digest.json` を書く。`digest.py` が形と網羅を検査し、dev-com の session-report と同じデザインの HTML にして、このリポジトリの `docs/deep-latest/digest/<日付>/` へ PR にする |
| 記録 | 前回の本文・持ち越す候補・digest の写し・索引を private の `iroha924/deep-latest-sources` に 1 commit で push する。既読はここで進む |
| 監査 | 登録したプロジェクトごとに、未確認の digest を入力に、層 1 が git の無いコピーで設定を直し、`audit.py` が差分を検査して、`docs/deep-latest/<日付>-result.md` と変更の PR を作る |

**2 つの層に分けている。**層 1 は Web から取った文章を読む Claude で、sandbox runtime（`@anthropic-ai/sandbox-runtime`、`package-lock.json` で固定）でプロセスごと囲む。読めるのは作業用のコピーと入力だけ（ホームの下も、`/Volumes`・`/private/tmp`・`/private/var/folders` も読めない）、通信はモデルの API だけで、GitHub の資格情報・鍵・git の管理領域に届かない。自分の設定（作業ディレクトリの `.claude/`・`CLAUDE.md`、claude の設定のディレクトリの `settings.json`・hooks・skills など）は書けず、hook は `disableAllHooks` で止める。層 2 は決まった手順のスクリプトで、層 1 の出力を検査してから commit・push・PR を作る。`routine.py verify-isolation` が毎回の最初に囲みを確かめ、外れていたら層 1 を動かさない。

### 入れ方

1. サブスクの長期トークン: 自分のターミナルで `claude setup-token` を流し、表示されたトークンを `security add-generic-password -a "$USER" -s deep-latest-claude-oauth -U -w` でキーチェーンに入れる（`!` で流すと会話の記録に残る）。有効期限は 1 年ほど
2. `cd deep-latest && npm ci --ignore-scripts`（sandbox runtime。初回の実行でも自動で入る）
3. `python3 deep-latest/routine.py verify-isolation` が ✓ になることを確かめる
4. 監査したいプロジェクトに `docs/deep-latest/config.json` を足して既定のブランチへ入れ、`python3 deep-latest/routine.py register <そのリポジトリ>` を流す。中身を見せたうえで、承認した config の hash を `~/.config/deep-latest/approved/` に書く。config を変えたら register し直すまで、そのプロジェクトは止まる
5. `python3 deep-latest/routine.py install-launchd`。外すときは `uninstall-launchd`。様子は `status`、記録は `~/Library/Logs/deep-latest/`

`config.json` のキー: `runner`（今は `claude` だけ）、`hosts`（`claude` と `codex`）、`allow`（自動で変えてよいパスの glob）、`markdown_body`（Markdown の本文も変えてよいか）、`default_branch`、`ci_required`（`true` だけ）。

### 持ち主が承認した例外

- **Markdown の本文も自動で変える**（`markdown_body: true`）。本文の意味（承認の手順を緩めていないかなど）は機械で検査しない。歯止めは持ち主の PR のレビュー
- **層 2 の commit で git の hook を動かさない。**hook はリポジトリ由来のコードで、層 1 が書いたものを実行しうるため。検査は PR の CI に任せ、CI の無いプロジェクトは登録しない（`ci_required: true`）。常時規範の「`--no-verify` は使わない」の例外で、ここだけに限る

**自動で変えるのは、Markdown（本文と `description` などの 1 行）と、`settings*.json` の決まったキー（`model`・`outputStyle` など。一覧は `audit.py` の `SAFE_SETTINGS_KEYS`）の値だけ。**権限・hook・MCP・プラグイン・依存・スクリプト・TOML・ほかの JSON・ファイルの削除は、どちらの場合も提案だけ（`audit.py` が差分で止める。許すものを数え、禁止を数えない）。

### 結果ファイルの採否

各提案には ID（`DL-<日付>-<連番>`）がある。持ち主が PR の中で書くのは例外だけで、棄却なら `- 採否: 棄却: 理由`、延期なら `- 採否: 延期 YYYY-MM-DD 理由`。何も書かなければ、決着するまで次の回へ持ち越す。PR を閉じても棄却とは見なさない（merge せずに閉じた PR の結果ファイルと採否は、次の回が読み直す）。前の回の PR が開いている間は、設定を変えずに結果ファイルだけを足す。

### ソースの一覧を変える

`deep-latest/sources.json` を直して PR にする。digest の「新しい公式の経路の候補」は自動では足さない。`python3 deep-latest/fetch.py --probe` で全ソースの到達と件数を確かめる。help.openai.com（ChatGPT のリリースノート）は bot に 403 を返すことがあり、取れない週は Community の告知・learn の What's new・releases.sh（第三者。答え合わせだけ）で補い、digest にそう出る。第三者のまとめだけが出典の項目は、`digest.py` が機能にさせず、公式で確かめられるまで持ち越す。

### 拾えないもの

段階的な配信、アカウントごとの機能の切り替え、メールだけの告知（廃止の通知など）、公開の Web に載らない変更。digest の「取得」のタブに毎回書く。

### 週次の GitHub Actions をやめた経緯との関係

「週次の GitHub Actions を廃止した経緯」の 4 つのコストのうち、記録は結果ファイルと `deep-latest-sources` に寄せて軽くした。採否と持ち越し、公開の途中からの再開、資格情報の分離は、無人で PR まで作る以上は払うと決めて作った（2026-10-18、Codex と合意）。GitHub の無料のプランでは private のリポジトリにブランチ保護を掛けられないので、`deep-latest-sources` の履歴を書き換えないことはコードとテスト（早送りの push だけ）で守る。public にすればサーバー側でも守れる。

## 委任の構成（素の claude で始める）

**セッションの親を固定しない。**`settings.json` の `agent` は置かず、どのプロジェクトでも素の Claude で始める。
判断・実装・テストは自分で進め、大量の読み込み・独立したレビュー・並列にできる大きな作業だけを
`claude/agents/` の役へ振る。流れの定義は `claude/CLAUDE.md`「委任」にある。

役は researcher と prose-reviewer の 2 つ。Codex の役は dev-codex にあり、TOML で効くキーと `~/.codex/rules` の allow の話もそちらの README に移した。

Claude から `codex exec` を呼ぶときは `-s read-only` でも、**`~/.codex/rules/*.rules` の allow に当たるコマンドは sandbox の外で走る**（実測 2026-09-27: `git add` が通った）。
`--ignore-rules` で塞いでいる（`claude/skills/codex/references/cli.md`）。

**Claude の役を振るとき、同じ依頼を Codex にも並行で出すのは既定ではない**（下の「Codex を必ず通す場面を絞った（2026-10-11）」）。
出すと決めたときに Codex を起動するのは親で、サブエージェントには `Bash` を渡さない。渡すと下の `researcher` の権限の境界が消える。

**手順は役ではなく skill に置く**（`root-cause`）。親が自分で調べるときにも同じ本文を読む。
役に埋めていたときは、親が自分で bisect をするときにその知識へ届かなかった。

**レビューの役はここに置かない。**コードのレビューはプラグインが観点を配り、そのリポジトリ固有の
レビュアーはそのリポジトリの `.claude/agents/` に置く。**例外は `prose-reviewer` 1 本だけ**で、
`writing-quality` の Step 5 段 2（まっさらなコンテキストのレビュアーを立てる）が要求している。
返す形は `claude/skills/writing-quality/references/review.md` にあり、基準ごとに 合格 / 不合格 / 未検証 / 該当なし を付け、欠落も要求か読み手の前提と位置を根拠に指摘する（2026-10-09。それまでは「引用できない指摘は書くな」で、欠落を無関係な文の引用に押し込んでいた。`tests/writing-quality/results/` に変更前後の記録がある）。
あのスキルは Slack・メール・issue も対象にする汎用のものなので、ここ以外に置き場所が無い。

**`AGENTS.md` から `/gleanery:winnow` と `/gleanery:review` の名指しは落とした。**
以下は名指しを保持していたときの判断の記録である。
道具に依存しない形へ書き換えると「分岐がある依頼は実装前に詰める」という規範だけが残り、
**何を呼べばいいかが消える。**対応表を `claude/CLAUDE.md` へ置く案は、Codex 側に `rules/` に
相当する機構が無いぶん今より悪くなる。入っていない環境では、その行が当たらないだけで済む。

各 PC の `~/.codex/config.toml` に手で入れる設定（`web_search = "live"`）と、そのリスクは dev-codex の README「PC ごとに手で入れる設定」にある。
Claude から頼むもののうち、直すのが難しい失敗に関わる議論とレビューだけを呼び出し側で `high` に上げる（`claude/skills/codex/references/cli.md`「effort」）。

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

2026-10-18 に Codex の設定を dev-codex へ分け、`AGENTS.md` との突き合わせの検査を外した。今は Claude 側の不変条件が欠けていないことだけを見る。

Codex の使い方は rule ではなく Claude 専用の skill（`claude/skills/codex`）に置いた。gleanery も同じ日に
Codex の使い方を rule から skill へ移している。`paths` はファイルを読み書きしたときにしか発火せず、Codex を呼ぶ瞬間はそこに当たらない。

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
| `paths` 付き rule | あり | **無い** | **一致するファイルを Read・Write・Edit したとき、または Bash で 1 ファイルを読んだとき。コマンドを流すだけでは載らない** |
| skill | あり | あり（`~/.agents/skills`） | モデルの判断（description 一致） |
| hook | `PreToolUse`（`ask` 可） | `PreToolUse`（**`ask` 不可**） | 決定的。イベントと matcher |

> Rules without a `paths` field are loaded unconditionally and apply to all files.
> A path-scoped rule loads when Claude uses the Read, Write, or Edit tool on a matching file. It also loads when Claude views a matching file with a Bash command that counts as a read, such as `cat` or `head` on a single file.
> — [memory](https://code.claude.com/docs/en/memory)（2026-10-09 に確認。それ以前の公式は Read だけと書いていた）

**帰結: 「コマンドを打つ瞬間」に紐づく規範は hook 以外で条件ロードできない。**
`git push` も `npm install` も CI の確認も、ファイルを読み書きする行為ではないので `paths` が発火しない。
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
