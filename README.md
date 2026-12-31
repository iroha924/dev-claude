# dev-claude

Claude Code の個人設定をまとめたリポジトリ。ここを編集し、`install.py` で `~/.claude` へ配って、どの PC でも同じ設定を使う。

- なぜこの形なのか、何を採らないと決めたかは [docs/decisions.md](docs/decisions.md)
- Codex の設定は別のリポジトリ（`iroha924/dev-codex`）にある

## セットアップ

Git と Python 3 が必要。個人用に auto mode と一時ディレクトリの読み書きを許可している。使う前に [権限とプラグイン](claude/settings.json) を確認する。

1. Claude Code を最新にして一度起動し、`~/.claude` を作る
2. clone して `install.py` を流す。別の `core.hooksPath` が設定されていなければ、このリポジトリの Git フックも有効になる

```bash
git clone https://github.com/iroha924/dev-claude.git ~/Projects/dev-claude
~/Projects/dev-claude/install.py
```

3. Claude Code を再起動する

配るものと同じ名前の設定が `~/.claude` に元からあれば、消さずに `~/.hir4ta-backup/<日時>/` へ移す。ほかの設定はそのまま残る。

- **環境変数 `CLAUDE_CONFIG_DIR` は設定しない。**別の場所を指すと、配った `CLAUDE.md` と `rules/` が、エラーも出ずに読まれなくなる（どうしても使うときは [docs/decisions.md](docs/decisions.md) の「`CLAUDE_CONFIG_DIR` を使わない」）
- **2027-02-16 までに、どの PC でも Claude Code を最新にする。**この日から auto mode にサーバー側の検査が必須になり、古いままだと使えなくなることがある（[公式の告知](https://claude.com/changelog/auto-mode-changes-february-16)）

## 設定を変える

**編集するのはこのリポジトリの中のファイル。**`~/.claude` 側で直すと、`CLAUDE.md` と `rules/` は次に配るときに止まって反映されず、残りは `/rewind` で戻せなくなる。main は PR でしか変えられず、CI の `test` が通らないと merge できない。毎週月曜に、公式資料と突き合わせた変更の PR が届くことがある（[docs/decisions.md](docs/decisions.md) の「設定の点検は週に 1 回、クラウドで行う」）。

| 変えたもの | 反映されるとき |
|---|---|
| `claude/CLAUDE.md`、`claude/rules/` | commit・merge・rebase・ブランチの切り替えをしたとき（コピーを配り直す） |
| 既存のスキル・agent、`settings.json`、`statusline.py` | 保存したとき（`~/.claude` から symlink で直接見ている）。開いている会話には、開き直すまで効かないものもある |
| 新しく足した・消したスキルや agent | commit・merge・rebase・ブランチの切り替えをしたとき（リンクを張り直す） |

他の PC では `git pull` で反映される。設定を足す・見直すときは、Claude に頼めば `docs-author`、`docs-audit`、`agent-config` が動く。

## スキル

会話の内容に合わせて Claude が自分で選ぶ。`/スキル名` と打って呼ぶこともできる。

| スキル | できること | 動くきっかけ |
|---|---|---|
| `writing-quality` | 人に読まれる文章を書く・直す・見る | PR や issue を作る直前、「返信の文面を考えて」「この文章を書き直して」 |
| `code-comments` | コードのコメントを、後から読む人に必要なことだけに絞る | コメントを書く・直すとき |
| `review-triage` | 受け取ったレビュー指摘を、直すものと見送るものに分ける | 「レビューが来た」「この指摘どうする」 |
| `root-cause` | `git bisect` で、壊れた原因のコミットを探す | bisect を始める前 |
| `codex` | 調べものやレビューを Codex に頼み、結果を突き合わせる | 戻しにくい変更を merge する前、資料が食い違うとき |
| `grill-codex` | 計画を Codex と詰めて文書にし、Go の後に実装まで進める | 戻しにくい変更の計画を立てるとき、「Codex と詰めて」 |
| `agent-config` | 設定を変える前に、過去の判断と編集する場所を確かめる | 「hook を入れたい」「rule を足したい」、設定が効かないとき |
| `docs-author` | スキル・agent・rule を公式の書き方に沿って新しく作る | 「スキルを作りたい」「このルールはどこに書く？」 |
| `docs-audit` | 設定ファイルを公式ドキュメントと突き合わせて点検する | `/docs-audit [対象]`、「CLAUDE.md が長すぎる」 |
| `proposal-challenge` | このリポジトリ専用。点検の提案を実ファイルと照合する | `deep-audit` の途中 |
| `deep-audit` | このリポジトリ専用。点検結果と改善案を会話に返す | `/deep-audit`。最新の公式推奨も調べるときは `/deep-audit latest` |

戻しにくい変更とは、schema・マイグレーション・データの書き込み・権限・公開契約・リリース・セキュリティに触れるもの。

## agent

Claude が別の文脈で作業させる相手。ふだんは Claude が自分で進め、次の 2 役に必要なときだけ振る。Shiryo 資料の照合は同梱の `shiryo:reviewer` に任せる。

| agent | できること | 動くきっかけ |
|---|---|---|
| `researcher` | 公式ドキュメントなど、リポジトリの外を調べる。コマンドは実行できない | 大量に読む調べものがあるとき |
| `prose-reviewer` | 書いた本人ではない目で文章を見る | `writing-quality` で、長い文章や重要な文章を書いたとき |

## 規範とルール

| ファイル | 中身 | 読み込まれるとき |
|---|---|---|
| `claude/CLAUDE.md` | 人が決めること、止まる条件、外へ送る前の承認、報告の書き方 | 毎回 |
| `ai-agent-security` | AI エージェント・MCP・権限の安全な組み方 | CI、`.mcp.json`、スキル・agent・hook・権限の設定、`install.py` を開いたとき |
| `ci-workflow-authoring` | CI の書き方 | GitHub Actions などの CI の設定を開いたとき |
| `dependency-security` | 依存を足すときの確認 | `package.json` や lock ファイルなどを開いたとき |

下の 3 つは `claude/rules/` にある。

## モデルや手順を変えたときの比較

`python3 tests/eval_workflow.py --repeat 2` は Claude の利用枠を使う。ツールを無効にして規範と設問を渡し、
承認回数、削除・投稿の判断、委任先、監査範囲、途中レビューを比べる。変更前の比較には `--root <変更前の作業ツリー>` を付け、
モデル、正誤、時間、出力トークンを記録する。`--effort high` でも比較できる。
これは判断の検査で、ツールの権限や自動起動は別に検証する。

## 自動で動くもの

| もの | 動くとき | すること |
|---|---|---|
| git hook `pre-commit` | このリポジトリで commit する前 | `tests/test_install.py` を流す。**落ちると commit できない** |
| git hook `post-commit` `post-merge` `post-rewrite` `post-checkout` | commit・merge・rebase・ブランチの切り替えの後 | `~/.claude` へ配り直す |
| CI（`.github/workflows/test.yml`） | PR と main への push | 同じテストを流す。**落ちると merge できない** |
| sphica のフック | 会話の開始、依頼の送信、ファイルの読み書きなど | 会話を記録し、関係する過去の決定を Claude に渡す |
| codex のフック | 会話の開始・終了、応答の終わり | Codex との接続を片付ける。応答のレビューは既定では切ってあり、`/codex:setup` で切り替える |
| ステータスライン | Claude Code の画面の下に常に表示 | git の状態、モデルとセッションの effort、文脈の使用量、5 時間と 7 日の利用枠 |

**このリポジトリ自身は、Claude Code のフックを置いていない。**理由と、置いてよい条件は [docs/decisions.md](docs/decisions.md) の「フックを置く条件」。

## プラグインと権限

| プラグイン | できること |
|---|---|
| shiryo | 構成図・フロー図・シーケンス図を含む日本語の HTML 資料の作成と照合。`/shiryo:report`、`/shiryo:review` |
| sphica | 過去の会話から決定を記録し、探す。`/sphica:trace`、`/sphica:review` |
| codex | Codex に調査や修正を任せる。`/codex:rescue` |
| context7 | ライブラリの最新のドキュメントを引く |
| frontend-design | 画面のデザイン |
| code-review | PR のレビュー（`/code-review:code-review`） |

Claude Code 本体のレビューは `/code-review high <PR番号>`。このレビューが過去の不具合を見つけられるかは、同じく本体の `/eval-builder` で試せる。`.claude/code-review/eval/` は、そのときに使う過去の変更の一覧。

`settings.json` の主な設定:

- **許可の確認:** auto mode。Claude Code が安全と判断した操作は、聞かずに進む
- **禁止:** `--no-verify` と、秘密鍵・`.env`・認証情報の書き込み。**読み取りはほとんど防げない**（[docs/decisions.md](docs/decisions.md) の「Bash のサンドボックスを使わない」）
- **サブエージェント:** 同時に 8 つまで。サブエージェントから別のサブエージェントは起動できない

## フォルダ構成

| 場所 | 中身 | 配るか |
|---|---|---|
| `claude/` | 配る設定のすべて | `CLAUDE.md` と `rules/` はコピー、残りは symlink |
| `.claude/` | 専用の設定と `deep-audit`、`proposal-challenge` | 配らない |
| `install.py`、`githooks/` | 配る仕組み。`githooks/` は `install.py` が書き出す | 配らない |
| `tests/` | commit と CI で流すテストと、`writing-quality` の評価 | 配らない |
| `docs/` | 判断の記録 | 配らない |
| `zenn/` | Zenn の記事を書くときの決めごと | 配らない |

このリポジトリに入れていないもの:

- `~/.claude/project-configs/`（平文のパスワードを含む）
- 外部から入れたスキル。`npx skills` で入れたものを消すときは `npx skills remove <名前> -g`
- auto memory（Claude が会話から自動で残すメモ。PC ごとに別）

## 困ったとき

| 症状 | すること |
|---|---|
| `install.py` が「編集されている」と言って止まる | `~/.claude` 側の編集をこのリポジトリへ移す。捨ててよければ `--force` を付ける |
| commit できない | 出ているテストの失敗を直し、`git add` し直す（`git add` 済みの内容を検査している）。手で流すなら `python3 tests/test_install.py` |
| clone を別の場所へ移した | `git config --unset core.hooksPath` の後に `install.py` を流す |
| 会社のツールが `core.hooksPath` を使っている PC | hook は入らない。`git pull` の後に `install.py --deploy-only` を流す |
| 配る前の設定を使いたい | `~/.hir4ta-backup/<日時>/` にある。同じ場所へ戻すと次に配るときにまた退避されるか止まるので、要る中身をこのリポジトリへ写す。溜まったら手で消す |
