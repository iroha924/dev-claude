---
kind: plan
status: approved
codex_session: 01a12056-9897-7492-897d-82e472bde53d
codex_rounds: 3
approved_at: 2026-10-09
---

# Claude と Codex のバージョンを文書に書かない運用にし、deep-latest の Codex CLI の起点を既読記録へ移し、再び書かれたら検査で落とす

## 要点

- `claude/skills/codex/references/cli.md` の「検証: codex-cli X.Y.Z」の行と「バージョン行を上げるとき」の節を消し、「Codex の新しいリリースが出たら確かめ直す項目」に置き換える
- deep-latest の codex-cli のソースは、ほかの 5 本と同じく PC ごとの既読記録（`~/.claude/deep-latest-seen.json`、リポジトリの外）で前回からの新しいタグを出す
- 規範・手順・テストのコメントにある Claude Code と Codex のバージョン番号を、日付か今の挙動の書き方へ直す
- `tests/test_install.py` に、追跡中の文書にツールのバージョン番号が入ったら落ちる検査を足す（過去の記録は対象外）
- 変えないもの: 過去の記録（`.claude/plans/`、`tests/writing-quality/results/`）、`zenn/`、テストの中で偽のタグとして使う文字列

## 持ち主の決定

- Claude も Codex も常に最新のバージョンに追従するので、その時の最新のバージョンなども記載しない運用にする（2026-10-09）
- 範囲の選び方は「妥協しない。徹底的に良くする」（範囲を A だけ・A と B・今後だけの 3 案で聞いた答え）

## 目的

- 追跡中の文書（過去の記録を除く）に、Claude Code と Codex CLI のバージョン番号が 1 つも無い
- 新しく書いたら commit の前に落ちる
- deep-latest は、cli.md を書き換えなくても、前回の実行から後に出た Codex CLI の正式リリースを出す

## 対象外

- 過去の記録の書き換え（`.claude/plans/`、`tests/writing-quality/results/`、git の履歴）。当時の事実の記録で、運用の文書ではない
- モデルの名前（`gpt-6.1-sol` など）。ツールのバージョンではない。ただし、今の既定のモデルを前提にした書き方は、方針 3 で今の挙動の書き方に直す
- `zenn/` の記事

## 前提

- バージョンを「今の状態」として持っているもの: `claude/skills/codex/references/cli.md:3`（検証の行）と 98-104 行（バージョン行を上げるとき）、`.claude/skills/deep-latest/scripts/fetch_updates.py:31-37,72-84,179-191`（cli.md の行を起点に新しいタグを出し、記録を持たない）、`.claude/skills/deep-latest/SKILL.md:35-38`、`tests/test_install.py` の `CodexCliTest.test_cli_md_records_the_verified_codex_version` と `CodexCliTagsTest`
- 事実の出典としてバージョンを書いているもの（`git grep` 2026-10-09）: `README.md:27,243,276,371,531`、`claude/skills/codex/references/cli.md:46,65`、`claude/skills/docs-audit/references/claude-md.md:41,49`、`claude/skills/docs-audit/references/rules.md:34`、`claude/skills/docs-author/examples/mechanism-decision.md:59,62`、`claude/skills/docs-author/references/subagents.md:38,142,150`、`tests/test_install.py:450,472`
- ほかの 5 本のソースは `~/.claude/deep-latest-seen.json` に `newest`（日時）と `links_at_newest` を持ち、記録が無ければ直近 N 日（既定 7）を見る（`fetch_updates.py:136-165`）。codex-cli のタグは `git ls-remote` で取るので日時を持たない
- 0.160.1 でも `--ignore-rules` を付けないと `~/.codex/rules/default.rules` の allow（`git add`）が read-only を抜けて index に書き、付けると止まる（実測 2026-10-09）。cli.md の「必ず守ること」は今も成り立つ

## 方針

1. cli.md: 3 行目の「検証: …」と「バージョン行を上げるとき」の節を消す。代わりに「新しいリリースが出たら」の節を置く。中身は、deep-latest が Codex CLI の新しいリリースを出したらノートを読み、この文書の「必ず守ること」の各項目と、`tests/test_install.py` の `CODEX_ROLE_KEYS`（`codex-rs/core/src/agent/role.rs`）で、変わりうるものを実測し直す、実測した日付を各項目に書く、というもの
2. deep-latest:
   - codex-cli のソースも記録を持つ。記録は「見た正式タグの一覧」（`seen_tags`）。check は、取得した正式タグの一覧（`tags`）を結果に入れ、`seen_tags` に無いものを新しい項目として数値の大きい順に出す（プレリリースは除く）
   - `commit` は、check の結果の `tags` と保存済みの `seen_tags` の和を保存する（commit の時点で取り直さない。消えて戻ったタグを再び出さない）。取得に失敗したソースは記録を進めない
   - 記録が無いときは、正式タグのうち大きい順に 5 件を新しい項目として出す（ほかのソースの「直近 7 日」に当たる初回の見方）。それより古いタグは、初回の commit で既読になる
   - **ノートが未公開のタグがあるときは、codex-cli の記録だけを進めない。**`commit` に `--hold <ソース名>`（複数可）を足し、指定したソースは保存済みの記録をそのまま残す。SKILL.md の手順で、報告したタグのノートを読み切れなかった回は `--hold codex-cli` を付ける
   - SKILL.md の 11 行目（codex-cli は記録を持たない）、35-38 行（cli.md の検証バージョンより新しいもの、cli.md を上げるまで毎回出る）、57 行目（インストール済みのバージョンを記録）を、ほかのソースと同じ扱いと `--hold` の説明に直す
3. 事実の出典のバージョンを直す:
   - 「v2.1.280 で入った」「2.1.270 で実測」のような、ツールの番号で時点を示す書き方は、確認した日付で書く（「2026-09-14 に実測」）。確認日が分からないものは、確かめ直して日付を書くか、「確認日は不明」と書く。番号を日付に置き換えるだけで、確かめ直したことにはしない
   - ソースへのリンクがタグを指しているもの（`rust-v0.157.1` の URL、「codex-cli 0.160.1 の role.rs」）は、ツールの番号を含まない commit SHA の URL と確認日で固定する。今の仕様の確かめ先として `main` を併記してよい
   - 番号ではなく、番号を書くよう求める説明も直す: `README.md:193`（codex-cli の番号）、`README.md:394`（先頭に検証した codex-cli のバージョンを書く）。番号の検索に加えて、「検証バージョン」「バージョンを記録」「記録を持たない」などの言い回しも確かめる。番号が要る調査の記録は、リポジトリの外（評価の実行記録や deep-latest の既読記録）に置くと README に書く
4. 検査: `tests/test_install.py` に `VersionPinTest` を足す
   - 対象: 既存の `TermTest` と同じ拡張子（`tests/test_install.py` の `TEXT_SUFFIXES`。`.html`・`.mjs`・`.js`・`.yaml` を含む）の、git で追跡中のテキスト。pre-commit の書き出し先（`.git` が無い）では書き出された全ファイルで、拡張子は変えない。除外は `.claude/plans/`・`tests/writing-quality/results/`・`zenn/`・`fixtures/` の下だけ。テストの偽のタグと陽性の例は、番号の部分も分けて組み立て（`"rust-v" + "0." + "157.1"` のように）、ファイル全体は除外しない
   - 見つけ方: (1) ツール名（`Claude Code`・`Codex CLI`・`codex-cli`・`Codex`）に、空白か `v` を挟んで続く `\d+\.\d+(\.\d+)?`。(2) `rust-v\d+\.\d+\.\d+`。(3) ツール名の付かない番号のうち、Claude Code の番号の形 `v?2\.\d+\.\d{3}` と、Codex CLI の番号の形 `v?0\.1\d{2}\.\d+`（このリポジトリで実際に使われてきた「2.1.280 で LSP が加わった」「v2.1.271 以降」「v2.1.280 より前」を拾う）
   - 陽性の例（「Claude Code v2.2.0」「Codex CLI 0.160.1」「codex-cli v0.160.1」「rust-v0.158.0」「2.1.280 で LSP が加わった」「v2.1.271以降」「v2.1.280 より前」「0.160.1 で実測」）と、陰性の例（他の製品の番号 `v1.2.3`、`Python 3.9`、モデル名 `gpt-6.1-sol`、日付 `2026-10-09`、`node 20.11.1`）を、この検査のテストに持つ。検出の限界（他の製品が同じ形の番号を使う、ツール名の無い別の形）は検査のコメントに書く
   - 落ちたら「バージョンではなく確認日か今の挙動で書く」と出す。stage した番号を作業ツリーだけで消しても、pre-commit（index の書き出し先）で落ちることを確かめる
## 採った案と棄却した案

- 採用: codex-cli も既読記録に乗せ、ノートが未公開の回は `--hold` で進めない。棄却: cli.md の行を日付に変えて起点にする（日付は起点にならず、結局どこかに状態が要る）、正式タグを全部既読にする（後で公開されたノートを見落とす）
- 採用: 出典のバージョンは確認日へ、ソースは commit SHA の URL へ。棄却: 出典の番号を残す（持ち主の決定に反する）、`main` と取得日だけにする（実測したときのソースを後から確かめられない）
- 採用: 過去の記録は書き換えない。棄却: 全部消す（当時の事実の記録で、書き換えると記録の意味が変わる）

## 手順

- S1: 検査を足し、今の文書で落ちることを確かめる
- S2: deep-latest の codex-cli を既読記録へ移す（スクリプト・SKILL.md・テスト）。先に、新しいテスト（commit の後に同じタグを出さない、など）が今のコードで落ちることを確かめる
- S3: cli.md の検証の行と節の置き換え、出典のバージョンの書き直し、番号を書くよう求める説明の書き直し、README

## 完了条件

- A1: `python3 tests/test_install.py` → OK（`VersionPinTest` と、codex-cli の既読記録のテストを含む。どちらも変更前のコードと文書で落ちた記録がある）。テストは、追加のタグ、数値順、プレリリースの除外、初回に出さなかった古いタグ、check の後に増えたタグ、取得の失敗、壊れた記録、`--hold`、ほかのソースの記録の保持をネットワークなしで見る
- A2: `python3 tests/test_install.py -k VersionPin` → OK（A1 と同じ検出処理で、同じ対象を見る）。作業ツリーで番号を 1 つ書いて stage し、作業ツリーだけ戻して `git commit` → pre-commit で落ちる
- A3: `python3 .claude/skills/deep-latest/scripts/fetch_updates.py check --state <一時ファイル>` → codex-cli のソースが ok で、記録が無いので大きい順に 5 件を出す。続けて `commit` してから `check` → 既読にしたタグは出ない（取得の間に出た新しいタグは出てよい。厳密な 0 件は A1 の固定データのテストで見る）。ネットワークへの接続の確かめで、ノートを読み切れない回の `--hold` の扱いも A1 で見る

## リスク

- 検査が正当な記述（日付や他の製品の番号）を誤って拾う → パターンをツール名と結び付けて狭くし、テストで誤検出しない例を持つ
- 初回の 5 件では、記録が無い PC で見落としが出る → 記録の無い PC は初回の実行で揃い、以後は漏れない。5 件は直近の変更の目安

## 未解決

なし

## 変更履歴
- 2026-10-09 / 持ち主の指示（「最新バージョンを記載しない運用にしないといけない」「妥協しない。徹底的に良くする」）を方針の Go とみなして approved にした / 依頼文が範囲と方針を指定していたため / Go は依頼文で取得済み
- 2026-10-09 / 新しい実行記録は「リポジトリの外に置く」をやめ、「バージョンを書かず日付で足りる」にした / 評価の記録はリポジトリで共有したく、常に最新に追従するなら日付で特定できるため（全差分のレビュー F4） / Go は不要（範囲を狭める向きで、外へ出す処理を足さない）
