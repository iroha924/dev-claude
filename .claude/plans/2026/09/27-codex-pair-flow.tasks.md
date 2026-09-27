---
kind: tasks
plan: 27-codex-pair-flow.plan.md
branch: feat/codex-pair-flow
base: main
---

# Claude から Codex への呼び出しを、rules で抜けない read-only・構造化した返答・1 枚の使い方に揃え、ペアプロとして往復を続けやすくする のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: 安全な呼び方を 1 枚に集める

Claude から Codex を呼ぶコマンドが cli.md だけにあり、全部 `--ignore-rules` と read-only 付きで、付け忘れはテストが落とす。

- [x] T01: cli.md を置き、コマンドを集めて `--ignore-rules` を付け、検査を足す
  - 種別: 修正
  - 計画: S1
  - 依存: なし
  - 変更: `claude/skills/codex/references/cli.md`, `claude/skills/codex/SKILL.md`, `claude/skills/grill-codex/SKILL.md`, `tests/test_install.py`
  - red: `python3 tests/test_install.py -k codex_exec` → cli.md が無い・スキル本文のコマンドに `--ignore-rules` が無いことで失敗
  - 完了条件: `python3 tests/test_install.py` → OK。使い捨てのリポジトリで cli.md の形で `git add` を頼むと `Operation not permitted`
  - コミット: `fix(codex): Claude から呼ぶ codex exec を rules の allow で抜けさせず、呼び方を cli.md に集める`
  - 結果: red 実測 `python3 tests/test_install.py -k CodexCli` → cli.md が無い 2 件の ERROR と、codex/SKILL.md:18 の直書きで FAIL。実装後 `python3 tests/test_install.py` → OK（54 件）。使い捨てのリポジトリで cli.md の新しい会話の形で `git add a.txt` を頼む → 終了コード 128、`.git/index.lock': Operation not permitted`、`git status --short` は `?? a.txt`

- [x] T06: 付け忘れの検査がコメントのフラグとチルダのコードブロックを見逃すのを直す
  - 種別: 修正
  - 計画: S1
  - 依存: T01（直す対象の検査が要る）
  - 変更: `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexCli` → `test_tilde_fence_is_a_code_block` が `[] != [2]` で FAIL、`test_flag_in_a_shell_comment_does_not_count` が ERROR
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(test): codex exec の検査でコメントのフラグとチルダのコードブロックを見逃さない`
  - 結果: red 実測は上のとおり（F2 は意図どおりの失敗。F1 は Codex が再現済みで、元の判定が行全体の部分一致なのを読んで確定）。修正後 `python3 tests/test_install.py` → OK

- [x] T08: 付け忘れの検査が、長いフェンスの中のコードブロックを見逃すのを直す
  - 種別: 修正
  - 計画: S1
  - 依存: T06（直す対象のフェンスの判定が要る）
  - 変更: `tests/test_install.py`
  - red: `python3 tests/test_install.py -k CodexCliTest` → `test_longer_fence_keeps_an_inner_fence_as_text` が `[] != [3]` で FAIL
  - 完了条件: `python3 tests/test_install.py` → OK。追跡中の Markdown で検出されるのは cli.md の 4 行だけ
  - コミット: `fix(test): codex exec の検査でフェンスの開閉を記号と長さで対応させる`
  - 結果: red は上のとおり実測。修正後 `python3 tests/test_install.py` → OK（60 件）。全 Markdown の検出は cli.md の 15・17・34・36 行だけで、修正前と同じ

## P2: 返答の形と会話の続け方

コードレビューと議論の返答がスキーマで固定され、同じ論点は resume で続き、実装中の挙動を変えるタスクは終えるたびに並行でレビューされる。

- [x] T02: スキーマ 2 つと受け取りの 3 段、resume で続ける手順を codex スキルに書く
  - 種別: 追加
  - 計画: S2, S3
  - 依存: T01（cli.md にスキーマ付きのコマンドとパスを書くので、cli.md が要る）
  - 変更: `claude/skills/codex/assets/review.schema.json`, `claude/skills/codex/assets/discuss.schema.json`, `claude/skills/codex/SKILL.md`, `claude/skills/codex/references/cli.md`
  - 完了条件: `python3 tests/test_install.py` → OK。review / discuss の各スキーマで 1 回ずつ（discuss は resume でも）呼び、出力が JSON として読めて required が揃う
  - コミット: `feat(codex): レビューと議論の返答をスキーマで固定し、同じ論点は resume で続ける`
  - 結果: `python3 tests/test_install.py` → OK。cli.md の形で review.schema.json（新規、対象 dfdf3e3）、discuss.schema.json（新規と resume）を 1 回ずつ流す → 3 回とも exit 0、required の 1 行検査が 0。review の `reviewed_scope.target` は `dfdf3e3`、resume の discuss は C1 に `accept`、残りに `hold` を返した

- [x] T03: grill-codex の議論に議論用スキーマを使い、タスクごとの background レビューと回収を足す
  - 種別: 変更
  - 計画: S3, S4
  - 依存: T02（議論用とレビュー用のスキーマが要る）
  - 変更: `claude/skills/grill-codex/SKILL.md`, `claude/skills/grill-codex/references/planning.md`, `claude/skills/grill-codex/references/implementing.md`, `claude/skills/grill-codex/references/finishing.md`
  - 完了条件: `python3 tests/test_install.py` → OK（雛形と検査器は変えていない）
  - コミット: `feat(grill-codex): 議論を構造化し、挙動を変えるタスクは終えるたびに並行でレビューする`
  - 結果: `python3 tests/test_install.py` → OK（雛形と check_plan.py は未変更）。`python3 claude/skills/grill-codex/scripts/check_plan.py tasks` をこのファイルに流す → 違反 0 件

- [x] T09: タスクごとのレビューの出力先が、消えた一時ディレクトリを指すのを直す
  - 種別: 修正
  - 計画: S4
  - 依存: T03（直す対象の手順が要る）
  - 変更: `claude/skills/grill-codex/references/implementing.md`
  - red: `grep -n "mktemp" claude/skills/grill-codex/references/implementing.md` → 一致なし（レビューの一時ディレクトリを作る手順が無い）
  - 完了条件: 同じ grep → タスクごとのレビューの節に `mktemp -d` の行がある。`python3 tests/test_install.py` → OK
  - コミット: `fix(grill-codex): タスクごとのレビューはレビューごとに一時ディレクトリを作る`
  - 結果: red は一致なし（exit 1）を実測。修正後の grep で 1 行一致、`python3 tests/test_install.py` → OK

## P3: Codex CLI のリリースを追う

deep-latest が openai/codex の正式リリースを拾い、記録が無いときは cli.md の検証バージョンより新しいものから読む。

- [x] T04: fetch_updates.py に Codex CLI の正式バージョンのタグを足す
  - 種別: 追加
  - 計画: S5
  - 依存: T01（記録が無いときの下限に cli.md の検証バージョンを読む）
  - 変更: `.claude/skills/deep-latest/scripts/fetch_updates.py`, `.claude/skills/deep-latest/SKILL.md`, `tests/test_install.py`, `claude/skills/codex/references/cli.md`, `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 .claude/skills/deep-latest/scripts/fetch_updates.py check --days 30` → codex-cli のソースが ok で、since_from が `cli.md codex-cli 0.157.1`、タイトルが全部 `rust-vX.Y.Z`
  - コミット: `feat(deep-latest): Codex CLI の正式バージョンのタグを cli.md の検証バージョンから拾う`
  - 結果: `python3 tests/test_install.py` → OK（59 件、CodexCliTagsTest 3 件を含む）。`fetch_updates.py check --days 30 --state /dev/null` → 6 ソースとも ok、codex-cli は `since_from: cli.md codex-cli 0.157.1`、項目 0（最新の正式タグ rust-v0.157.1 と同じ）

- [x] T07: T04 のレビューの指摘（バージョン比較と検証行の欠落のテストの見逃し、SKILL.md 冒頭の説明）を直す
  - 種別: 変更
  - 計画: S5
  - 依存: T04（直す対象のテストと説明が要る）
  - 変更: `tests/test_install.py`, `.claude/skills/deep-latest/SKILL.md`
  - 完了条件: `python3 tests/test_install.py` → OK。バージョンを文字列で比べる実装と、検証の行が無くても通す実装に差し替えると、それぞれ CodexCliTagsTest が落ちる
  - コミット: `test(deep-latest): codex-cli のバージョン比較と検証行の欠落をテストで捕まえ、冒頭の説明を合わせる`
  - 結果: `python3 tests/test_install.py` → OK（59 件）。バージョンを文字列のまま比べる差し替え → `test_lists_only_stable_tags_newer_than_cli_md` が FAIL。検証の行が無いと `[0, 0, 0]` を返す差し替え → `test_failures_are_not_reported_as_no_updates (broken='no-verified-line')` が FAIL。どちらも元に戻した

## P4: 記録

README が今の判断（rules の穴と塞ぎ方、cli.md が入口、app-server ブリッジを作らない理由）と一致する。

- [x] T05: README の read-only の記述と Codex の呼び方の節を直す
  - 種別: 変更
  - 計画: S6
  - 依存: T02（README が cli.md とスキーマを指すので、それらが要る）
  - 変更: `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK（README 内の節参照とリンクの検査を含む）
  - コミット: `docs(readme): rules の allow で read-only が抜ける件と、Codex の呼び方の判断を記録する`
  - 結果: `python3 tests/test_install.py` → OK（節参照・リンク・用語の検査を含む）。「Codex はラッパーを通さずに呼ぶ」の見出しは参照元があるので名前を保ち、日付だけ足した

## 記録
2026-09-27 / T01 / タスクごとのレビュー（新しい会話、dfdf3e3）: F1 コメントにだけある `--ignore-rules` を通す、F2 チルダのコードブロックを見ない。どちらも再現付き / 書き間違いで起こり得るので受理し、T06 を足して直した
2026-09-27 / T04 / GitHub の List releases API は 1000 件（10 ページ）より先が 422「Only the first 1000 results are available.」で、合意した「空のページまで取る」ができない。ページ内も日付順でない / 実装中の相談として新しい会話で Codex と議論する
2026-09-27 / T04 / Codex は D（タグの列挙と cli.md の下限、記録なし）に賛成し、未公開ノートの扱い（C6）を足すよう指摘。Go が要るとの指摘（C7）を受けて持ち主に聞き、D に決まった / T04 の名前を「GitHub リリースを足す」から「Codex CLI の正式バージョンのタグを足す」へ、変更欄に `claude/skills/codex/references/cli.md` と `README.md` を足し、完了条件に since_from を足した。plan の方針 5 を直した
2026-09-27 / T05 / T04 より先に T05 を終えた（T05 は T02 にだけ依存し、T04 は Codex の返答待ちだったため）/ 順序の入れ替えだけで、欄は変えていない
2026-09-27 / T04 / タスクごとのレビュー（新しい会話、870d272）: F1 文字列比較への退行を捕まえない、F2 検証行の欠落のケースが別の失敗で通る、F3 SKILL.md 冒頭の説明が codex-cli に合わない。failed_checks（テストと実 API は Codex の sandbox で流せない）は A1・A6 で手元で確認済み / 3 件とも受理し T07 で直した
2026-09-27 / T01 / T01 のレビューは dfdf3e3 で返り、T06 で直した（上の行）。T02・T03 はスキルの手順の文書で、最後の全差分レビューに含める
2026-09-27 / 全体 / 全差分のレビュー（新しい会話、main..58d51d6、1 ラウンド目）: F1 後続のシェルコマンドに置いた `--ignore-rules` を通す、F2 4 つのバッククォートのフェンス内の写しを見逃す / F1 は書き間違いでは起きずわざと作る必要があるので棄却（README 2026-09-22 の脅威モデル: 守るのは書き直しの取りこぼしで、敵対的な回避は採らない）。F2 は Markdown の例で普通に起こるので受理し T08 で直した
2026-09-27 / 全体 / 全差分のレビュー（新しい会話、main..61f6f3c、2 ラウンド目）: F1 タスクごとのレビューの出力先 `<dir>` が planning.md の 3 で消えた後を指す / 読んで確定なので受理し T09 で直した
