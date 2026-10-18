---
kind: plan
status: approved
codex_session: 01a14d67-8037-75f3-be63-8ad42a168af6
codex_rounds: 4
approved_at: 2026-10-18
---

# deep-latest をグローバルの skill にし、実行したリポジトリの Claude の設定を相手にする

## 要点

- `.claude/skills/deep-latest/` を `claude/skills/deep-latest/` へ移し、`~/.claude/skills` に配る。どのプロジェクトでも `/deep-latest` が使える
- 相手は実行したディレクトリの git ルート。その下の Claude の設定を、形で集めてホストで分類したものだけを突き合わせる
- 既読の記録はリポジトリごとに分け、初回（全体の突き合わせを終えた記録が無い回）は自動で `--full` にする
- 手順から dev-claude を前提にした部分（`tests/test_install.py`、README の棄却の記録、`install.py`）を外し、相手のリポジトリから探す書き方にする
- Codex 用は dev-codex と dev-com に別に作る（それぞれの `.claude/plans/2026/10/18-global-deep-latest.plan.md`）。このリポジトリでは Claude 用だけを変える
- 変えないもの: 見るソースの 6 本、価値ゲートと `proposal-challenge`、PR を作るかをその場で聞く流れ、`deep-audit`（このリポジトリ専用のまま）

## 持ち主の決定

- deep-latest を dev-codex と dev-com にも持たせ、Codex 側で動く skill にする（2026-10-18）
- 3 つともグローバルにする。どのプロジェクトで実行しても、その配下の設定が対象になる（2026-10-18、議論の 1 往復目の後に持ち主が追加）

## 目的

- dev-claude 以外のリポジトリで `claude` を開いて `/deep-latest` と打つと、そのリポジトリの Claude の設定を相手に、前回以降の公式アップデートで直すものを探し、PR を作るかを聞くところまで進む
- 同じ PC で 2 つのリポジトリを回しても、片方の記録が進んだせいでもう片方が項目を見落とさない
- 初めて回すリポジトリでは、直近 7 日の外の変更も全体の突き合わせで拾われる

## 対象外

- `deep-audit` のグローバル化（このリポジトリの内部の整合を見るもので、相手を選ぶ意味が無い）
- 今の `~/.claude/deep-latest-seen.json` の移し替え（dev-claude の次の実行は初回の `--full` になる。古いファイルは使わなくなる）
- Codex の設定の突き合わせ（Codex 用の役目）
- 全体の突き合わせを `docs-audit` に任せる作り替え（範囲が広がるので見送る。`--full` の中身は今のまま）

## 前提

- 今の deep-latest は `.claude/skills/deep-latest/`（SKILL.md、`scripts/fetch_updates.py`）。README「設定の監査（手で叩く）」が、相手がこのリポジトリ自身なので配らないと書いている（README.md:215-222）
- `install.py:295-300` は `claude/skills/` の下を 1 つずつ `~/.claude/skills` に symlink で張る。移すだけで配られる
- テストは `tests/test_install.py:826` の `load_fetch_updates()` が `.claude/skills/deep-latest/scripts/fetch_updates.py` を読み、`FetchUpdatesTest` と `CodexCliTagsTest`（:916）が使う。ネットワークには出ない
- `fetch_updates.py` は記録を `~/.claude/deep-latest-seen.json` 1 本に持ち（:25）、`commit` は結果と記録先を別々に受け取って相手の一致を見ない（:180-195）。全ソースが失敗しても `checked_at` を持つ記録を作る。全体の突き合わせを終えたかの情報は無い
- 手順の中で dev-claude を前提にしているのは、`python3 tests/test_install.py`（SKILL.md:95）、README の「フックを置く条件」（:86）、突き合わせの対象の `claude/**`・`install.py`（:67）
- `SKILL.md` は Claude と Codex で同じ形なので、ファイル名だけではホストが分からない（https://learn.chatgpt.com/docs/build-skills 、2026-10-18 に確認）。dev-claude には Codex を呼ぶ Claude の skill（`claude/skills/codex` など）がある
- Claude の rules はサブディレクトリにも置ける（https://code.claude.com/docs/en/memory 、2026-10-18 に確認）
- 未検証: 別のリポジトリで実行したときに `proposal-challenge` が拾われるか（グローバルの skill なので拾われる見込み。A5 で確かめる）

## 方針

### 置き場所と呼び方

- `git mv .claude/skills/deep-latest claude/skills/deep-latest`。install の変更は無い
- スクリプトは今と同じく `python3 "${CLAUDE_SKILL_DIR}/scripts/fetch_updates.py"`
- description は「この設定リポジトリ」を「実行したリポジトリの Claude の設定」に直す

### fetch_updates.py

- サブコマンドは `check`、`commit`、`targets` の 3 つ
- `check --repo <path> [--days N] [--state PATH] --out <path>`
  - `git -C <path> rev-parse --show-toplevel` の結果を `Path.resolve()` した実パスを `repo_root` に入れる。`--repo` が空・git が失敗したら止まる（終了コード 2）
  - 記録先は `~/.claude/deep-latest/<名前>-<hash>.json`。`<名前>` は git ルートのディレクトリ名で、40 文字まで、`[A-Za-z0-9._-]` 以外は `_`。`<hash>` は `repo_root` の文字列の sha256 の先頭 12 桁。`--state` を渡したらそちらを使う。どちらでも結果の `state_path` に入れる
  - 結果に `full_required` を入れる。記録に `full_done_at` が無い・壊れている・旧形式なら `true`
  - 結果は `--out` に UTF-8 で書く（標準出力に出さない）
- `commit <result> [--state PATH] [--hold SOURCE ...] [--full-done]`
  - 記録先は結果の `repo_root` から計算し直す。`--state` を渡したらそれを使う。どちらでも結果の `state_path` と食い違えば書かずに止まる（終了コード 2）
  - `--full-done` を付けた回だけ `full_done_at` を書く。付けない回は前の値を残す
  - 取得に失敗したソースと `--hold` のソースは進めない（今のまま）
- `targets --repo <path> --host claude`
  - `git ls-files` から候補を形で集める: `CLAUDE.md`、`CLAUDE.local.md`、`AGENTS.md`、`AGENTS.override.md`、`SKILL.md`、`rules/**/*.md`、`agents/*.md`、`agents/openai.yaml`、`settings*.json`（親が `.claude/` か `claude/`）、`.mcp.json`、`*.toml`（`.codex/` の下か `developer_instructions` を持つもの）、`hooks.json`。`evals/`・`fixtures/`・`vendor/`・`node_modules/` の下は除く
  - 配置で分類できるものだけ分類する。両ホストの手掛かりに当たるものは分類しない。Claude: `.claude/` の下、`CLAUDE.md`・`CLAUDE.local.md`、`.mcp.json`。Codex: `.agents/` と `.codex/` の下、`AGENTS.md`・`AGENTS.override.md`、`agents/openai.yaml`
  - 出力は `{"repo_root", "host", "classified": [...], "other_host": [...], "unclassified": [...]}`。`unclassified` の分類は SKILL.md の手順でモデルがする
- ファイルと subprocess の encoding は全部 `utf-8` と書く（Codex 用と揃えるため。Mac では挙動は変わらない）
- 見るソースの 6 本と、日時の比較・タグの扱いは変えない

### SKILL.md の手順（変えるところ）

- 0: `git rev-parse --show-toplevel` で相手を決める。git の外なら止めて聞く。`git status --short` が空でなければ止めて聞く（今のまま）
- 1: `check --repo <ルート> --out <scratchpad>/updates.json`。`full_required` が `true` なら `--full` の扱いにし、報告に初回であることを書く
- 3 の対象: `targets` の `classified` と、`unclassified` のうち相手のリポジトリの install のスクリプトか README が `~/.claude` に配ると書いているもの、内容が Claude 固有（`allowed-tools`、`context: fork`、`${CLAUDE_SKILL_DIR}` など）のもの。分類できないものは報告に名前だけ出し、提案を作らない
- 3 の読む範囲: 通常の実行では、拾った項目に関わる設定の参照先だけを辿る。`--full` では、選んだ全設定を起点に、今の仕様との判定に要る参照先・配布や生成の元・設定の例を辿る。README などは「採らないと決めたもの」を探す材料として読み、突き合わせの相手にしない
- 3 の「モデル依存の混入」: モデル名・バージョンの番号を書くかは、相手の README と指示ファイルの決まりに従う。決まりが無ければ消す提案はせず、書かれた名前が今も公式にあるかだけを見る
- 4 の「README で採らないと決めたもの」: 相手の README と指示ファイルから探す。無ければその段を飛ばしたと報告する
- 5 の検査: 相手の README・指示ファイル・CI の workflow から検査のコマンドを探す。見つからなければ「検査なし」と報告し、「PR を作る」を選択肢から外す
- 6: 順序は「選ばれた処理を完了 → `commit` → 最終報告」。全体の突き合わせ・根拠のページの取得・`proposal-challenge` を全部終えた回だけ `--full-done` を付ける（「何もしない」を選んでも、監査を終えていれば付ける）。`commit` が失敗したら、記録を進められなかったことと、次回に同じ項目が出ることを報告に書く

### 文書

- README「設定の監査（手で叩く）」: `/deep-latest` をグローバルに配る skill として書き直し、`.claude/skills/` に置く理由を `/deep-audit` だけに絞る。記録の場所を `~/.claude/deep-latest/<名前>-<hash>.json` にし、`~/.claude/deep-latest-seen.json` は使わなくなったので消してよいと書く
- README:75 の既読記録の場所を同じく直す
- `.claude/skills/deep-audit/SKILL.md:12` の境界の書き方を、相手がどのリポジトリでもよい deep-latest に合わせる

## 採った案と棄却した案

- 採用: グローバルに配り、実行したリポジトリを相手にする。棄却: dev-claude と各リポジトリの専用の skill（持ち主の決定）
- 採用: 記録をリポジトリの実パスごとに分ける。棄却: PC に 1 本（片方で進めるともう片方が見落とす）
- 採用: 全体の突き合わせを終えた記録を、既読の記録と別に持つ。棄却: 記録ファイルの有無で初回を決める（全ソースが失敗した回でもファイルができ、全体の突き合わせを飛ばす）
- 採用: 候補を形で集めてからホストで分類し、分類できないものは提案しない。棄却: 形だけで拾う（`SKILL.md` は両ホストで同じ形で、Codex の skill を Claude の仕様で直す提案が出る）
- 採用: 初回は自動で `--full`。棄却: 初回も直近 7 日だけ（前の変更を拾えず、基準ができない）

## 手順

- S1: スクリプトを `claude/skills/deep-latest/` へ移し、テストの読み込み先を直す
- S2: `fetch_updates.py` に `--repo`・`--out`・リポジトリごとの記録・`full_done_at`・`targets` を足し、テストを足す
- S3: SKILL.md を相手のリポジトリを知らない書き方に直す
- S4: README と deep-audit の境界の書き方を直す

## 完了条件

- A1: `python3 tests/test_install.py` → OK（移した `FetchUpdatesTest`・`CodexCliTagsTest` と、足したテストを含む）
- A2: `python3 claude/skills/deep-latest/scripts/fetch_updates.py check --repo . --state <一時>/s.json --out <一時>/r.json` → claude-code・claude-platform・codex・openai-news・claude-code-docs の `since_from` が `7 days`、codex-cli が `記録なし（大きい順に 5 件）`、全ソース `ok: true`、`full_required: true`。続けて `commit <一時>/r.json --state <一時>/s.json --full-done` → 終了コード 0 で `<一時>/s.json` に `full_done_at` が入る。`--state` を渡さない `commit` は終了コード 2 で止まる
- A3: `python3 claude/skills/deep-latest/scripts/fetch_updates.py targets --repo ~/Projects/dev-codex --host claude` → `classified` が空、`other_host` に `AGENTS.md`・`.codex/config.toml` が入る
- A4: `ls -l ~/.claude/skills/deep-latest` → このリポジトリの `claude/skills/deep-latest` を指す symlink
- A5: `cd ~/Projects/dev-codex/skills && claude "/deep-latest"` → 相手が `~/Projects/dev-codex` になり、Claude の設定が無いことと、`unclassified` の扱いが報告に出る（手順 7 の形）
- A6: `gh pr checks <PR の番号>` → test が pass

## リスク

- `targets` の配置の分類が粗く、`unclassified` が多い → モデルが README と install から分類する。分類できなければ報告に名前を出すだけで提案はしないので、誤った提案にはならない
- 記録の場所が変わり、dev-claude の次の実行が `--full` になって重い → 1 回だけ。報告に初回と書く
- 別のリポジトリで実行したとき、そのリポジトリの PR の作り方の決まりと合わない → 5 の検査と PR の作成は相手の指示ファイルに従い、検査が見つからなければ PR を選択肢から外す

## 未解決

なし

## 変更履歴
2026-10-18 / targets の候補の `settings*.json` と `*.toml` の絞り方、両ホストに当たる置き場所を分類しないことを書いた / 2 往復目で合意した絞り方が plan の文面に無く、T03 のレビューで食い違いとして指摘された / Go 不要（合意した範囲の書き足し）
