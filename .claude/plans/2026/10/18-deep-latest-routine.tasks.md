---
kind: tasks
plan: 18-deep-latest-routine.plan.md
branch: feat/deep-latest-routine
base: main
---

# Claude と Codex の更新を毎週月曜 9 時に漏らさず集めてキャッチアップ資料にし、各プロジェクトの設定の PR を作る のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: 隔離とソースへの到達を確かめる

無人の Claude を安全に囲めるか、約 40 本のソースに実際に届くかが分かる。隔離が通らなければここで止めて持ち主に戻す。

- [x] T01: sandbox runtime の設定と `routine.py verify-isolation` を作り、隔離とサブスクの認証を実測する
  - 種別: 追加
  - 計画: S1
  - 依存: なし
  - 変更: `deep-latest/routine.py`、`deep-latest/srt-digest.json`、`deep-latest/srt-audit.json`、`deep-latest/package.json`、`deep-latest/package-lock.json`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/routine.py verify-isolation` → 認証が通り、偽の秘密・コピーの外への書き込み・モデルの API 以外への通信・git の管理領域・`GH_TOKEN` がすべて拒否か不在で、終了コード 0。`python3 tests/test_install.py` → OK
  - コミット: `feat(deep-latest): 無人の層 1 を sandbox runtime で囲み、隔離を確かめる verify-isolation を足す`
  - 結果: `python3 deep-latest/routine.py verify-isolation` → ✓ 隔離とサブスクの認証を確かめた（偽の秘密・~/.ssh・ホームへの書き込み・入力の書き換え・example.com への通信が拒否、作業ディレクトリへの書き込みは通る、GH_TOKEN と .git が無い、claude -p が PONG を返す）、終了コード 0
  - 結果: `python3 tests/test_install.py` → Ran 153 tests OK（RoutineIsolationTest 4 件）

- [x] T02: `sources.json` と `fetch.py` の 6 種類の取得・正規化・`--probe` を作る
  - 種別: 追加
  - 計画: S1, S2
  - 依存: なし
  - 変更: `deep-latest/sources.json`、`deep-latest/fetch.py`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/fetch.py --probe` → 全ソースの到達・形式・件数の表が出て、取れないものは理由と `fallback` の結果つき。`python3 tests/test_install.py` → OK（rss・atom・md-dated・url-set・content・github-releases・json の解析、200 のエラー画面、移転の記録のテスト）
  - コミット: `feat(deep-latest): Claude と Codex の公式のソースの一覧と、6 種類の取得を足す`
  - 結果: `python3 deep-latest/fetch.py --probe` → 61 ソース中 54 が ✓。✗ の 7 つは help.openai.com の HTTP 403 で、代わりの openai-community-announcements・releases-sh-chatgpt（・codex-whats-new）はすべて ✓。所要 約 70 秒
  - 結果: `python3 tests/test_install.py` → Ran 110 tests OK（RoutineFetchTest 11 件を足した）

## P2: 週次の digest（キャッチアップ資料）

月曜 9 時に dev-claude へ digest の PR ができ、前回の本文と既読が `deep-latest-sources` に残る。

- [x] T03: 前回との比較と候補の作成（項目の ID と hash、URL の集合、本文の差分、一覧からの削除と取得の失敗の区別、releases の既知の項目の取り直し）
  - 種別: 追加
  - 計画: S2
  - 依存: T02（取得と正規化の結果を比べるため）
  - 変更: `deep-latest/fetch.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK（古い日付への追加、同じ項目の本文の変更、既存のページの本文の変更、一覧からの削除、取得の失敗、移転のテスト）
  - コミット: `feat(deep-latest): 前回のスナップショットと比べて、新しく出たものと変わったものを候補にする`
  - 結果: `python3 tests/test_install.py` → Ran 119 tests OK（RoutineCompareTest 9 件: 古い日付への追加、本文の変更と差分、削除と取得の失敗の区別、急な減少を失敗にする、初回は直近の日付だけ、first_seen の保持、移転、ページの順番の再取得と追記の検出、releases の既知の項目の訂正）

- [x] T04: `deep-latest-sources` を作り、スナップショット・manifest・`index.jsonl` の読み書きと、2 つのリポジトリへの公開の順序と再開を作る
  - 種別: 追加
  - 計画: S3
  - 依存: T03（保存する候補とスナップショットの形が要る）
  - 変更: `deep-latest/routine.py`、`deep-latest/store.py`、`tests/test_install.py`
  - 完了条件: `gh repo view iroha924/deep-latest-sources --json visibility -q .visibility` → `PRIVATE`。`python3 tests/test_install.py` → OK（各段階で止めてからの再開、既読が公開の後に進むこと、キャッシュを消した状態からの回復、履歴を書き換える push が無いことのテスト）
  - コミット: `feat(deep-latest): スナップショットと digest の索引を deep-latest-sources に持ち、公開を途中から再開できるようにする`
  - 結果: `gh repo view iroha924/deep-latest-sources --json visibility -q .visibility` → PRIVATE
  - 結果: `python3 tests/test_install.py` → Ran 125 tests OK（RoutineStoreTest 6 件: 1 commit への記録、再開で PR を増やさない、push の失敗で既読を進めない、キャッシュと段階を消した後に二重に記録しない、検査を通らない digest を公開しない、履歴を書き換える push が無い）

- [x] T11: T02・T03 のレビューの指摘（転送先の確認、空とエラーの応答、前書き、llms-full の区切り、ID の衝突、窓と入れ替わり、追跡するページの初回と空の応答、month-then-day の日付、ソースの漏れと releases のページ数）を塞ぐ
  - 種別: 修正
  - 計画: S1, S2
  - 依存: T03（直す対象の比較が要る）
  - 変更: `deep-latest/fetch.py`、`deep-latest/sources.json`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineFetchReviewTest` → 足した 11 のテストが落ちる（未登録のホストへの転送を拒まない、空とエラーの応答を成功にする、前書きを捨てる、水平線の後を捨てる、先頭のページを落とす、ID が衝突する、month-then-day の直近を落とす、入れ替わりを失敗にする、窓から押し出された項目を削除にする、追跡するページの初回と空の応答、ソースの漏れ）
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 deep-latest/fetch.py --probe` → ✗ は help.openai.com の 7 つだけで、代わりがすべて ✓
  - コミット: `fix(deep-latest): 取得を取れたことにする経路と、新しい項目を落とす経路を塞ぐ`
  - 結果: red: `python3 tests/test_install.py RoutineFetchReviewTest` → failures=14, errors=1（11 のテスト）
  - 結果: `python3 tests/test_install.py` → Ran 136 tests OK（意図して変えた挙動に合わせて既存のテスト 7 件を直した）
  - 結果: `python3 deep-latest/fetch.py --probe` → 60 ソース中 53 が ✓。✗ は help.openai.com の 7 つで、代わりはすべて ✓

- [x] T12: digest.json の形と網羅の検査、dev-com の session-report と同じデザインの HTML の描画
  - 種別: 追加
  - 計画: S4
  - 依存: T03（候補の ID の形が要る）
  - 変更: `deep-latest/digest.py`、`deep-latest/digest_template.html`、`deep-latest/vendor/`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK（候補の扱いの欠け・形の崩れ・登録していないホストの出典で検査が落ちる、データの埋め込みからスクリプトが増えない、テンプレートが dev-com の色と部品を持つ）
  - コミット: `feat(deep-latest): 週次の digest の検査と、dev-com と同じデザインの HTML の描画を足す`
  - 結果: `python3 tests/test_install.py` → Ran 149 tests OK（RoutineDigestTest 5 件）
  - 結果: `Google Chrome --headless=new --screenshot sample-digest.html#F1` → dev-com と同じ見た目（ヘッダーの線、四角いタブ、横線の見出し、アクセントの色）で、本文の `<script>` が文字のまま出ることを画像で確かめた
  - 結果: `npm view markdown-it@14.3.2 dist.integrity` と tarball の sha512、`cmp package/dist/markdown-it.min.js vendor/markdown-it.min.js` → 一致（DOMPurify 3.4.16 も同じ。dev-com の vendor/ から写した）

- [x] T05: digest の層 1（`layer1-digest.md`、資料 ID による追加の取得、`digest.json` の出力）と層 2 の検査（形、候補の 4 つの扱い、サイズ）、HTML の描画（dev-com と同じデザイン）、`run-digest` を作る
  - 種別: 追加
  - 計画: S4
  - 依存: T01（層 1 を囲む設定が要る）, T04（公開と既読の仕組みが要る）, T12（digest の検査と描画が要る）
  - 変更: `deep-latest/layer1-digest.md`、`deep-latest/routine.py`、`deep-latest/fetch.py`、`deep-latest/digest.py`、`deep-latest/digest_template.html`、`deep-latest/sources.json`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK（候補の扱いの欠け・形の崩れ・サイズの超過で公開しないこと、追加の取得が登録済みの URL だけで 2 回までのテスト）。`python3 deep-latest/routine.py check-only <テスト用の実行 ID>` → 候補の扱いが欠けた出力で終了コード 3
  - コミット: `feat(deep-latest): 候補を読んで週次の digest を書き、検査して PR にする run-digest を足す`
  - 結果: `python3 tests/test_install.py` → Ran 174 tests OK（RoutineRunDigestTest 7 件: 面と大きさでの分割、要点の組み立て、資料の追加は知っている資料だけ、直しの 1 往復、終わらない塊の持ち越し、検査で止まって公開しない、持ち越した候補が次の週に戻る）
  - 結果: `python3 deep-latest/routine.py check-only test-check-only` → 候補の扱いが欠けた digest で「✗ 扱いの無い候補が 1 件」、終了コード 3
  - 結果: 本物の取得と層 1 で公開の手前まで（取得 → 書く → 検査 → HTML）を通した: `python3 dry/run.py dry/runs` → 候補 239 件、機能 76 件（Claude Code 16）、検査の違反 0 件、持ち越し 0 件、取得 292 秒・書く 686 秒

## P3: プロジェクトの監査と定期実行

登録したプロジェクトに結果ファイルと変更の PR ができ、launchd が毎週月曜 9 時に全体を回す。

- [x] T06: プロジェクトの結果ファイルの形式（起点、提案の引き継ぎ、確かめた digest の位置）と登録（`config.json`、`register`、hash の照合）
  - 種別: 追加
  - 計画: S5
  - 依存: T04（`index.jsonl` から未確認の digest を列挙するため）
  - 変更: `deep-latest/routine.py`、`deep-latest/result.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK（起点の計算、90 日での全体監査、同じキーの提案の ID の引き継ぎ、棄却と延期の扱い、複数週の休止の後の digest の列挙、config の hash の不一致で止まるテスト）
  - コミット: `feat(deep-latest): プロジェクトの結果ファイルと登録の照合を足す`
  - 結果: `python3 tests/test_install.py` → Ran 144 tests OK（RoutineResultTest 8 件: 記録の往復と壊れた記録で止まる、最新の結果ファイル、複数週の休止の後の digest の列挙、初回・90 日・索引の欠けでの全体監査、採否の読み取りと延期の日付、提案の ID の引き継ぎと棄却・延期、config の検査と承認の照合、register が基準 commit の config を承認する）

- [x] T13: T04・T06・T11・T12 のレビューの 16 件（最初の接続先のホスト、初回の取得の上限、窓の中の削除、前書きと減少の判定、Git の環境変数、未公開の索引、再開の commit、提案のキー、抑止の漏れ、採否の行の欠け、登録の型、リンクの検査、JSON の型、候補の双方向の対応、未処理の全件、表の横スクロール）を塞ぐ
  - 種別: 修正
  - 計画: S2, S3, S4, S5
  - 依存: T06（直す対象の結果ファイルと登録が要る）, T11（直す対象の取得が要る）, T12（直す対象の digest の検査と描画が要る）
  - 変更: `deep-latest/fetch.py`、`deep-latest/store.py`、`deep-latest/routine.py`、`deep-latest/result.py`、`deep-latest/digest.py`、`deep-latest/digest_template.html`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound2Test` → 足した 14 のテストが落ちる（failures=20, errors=5）
  - 完了条件: `python3 tests/test_install.py` → OK。`python3 deep-latest/fetch.py --probe` → ✗ は help.openai.com の 7 つだけで、代わりがすべて ✓
  - コミット: `fix(deep-latest): 取得・保存・結果ファイル・digest の検査の抜けを塞ぐ`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound2Test` → Ran 14 tests, failures=20, errors=5
  - 結果: `python3 tests/test_install.py` → Ran 167 tests OK（前の見本 2 つを、追跡するページの hosts と候補の双方向の対応に合わせて直した）
  - 結果: `python3 deep-latest/fetch.py --probe` → 60 ソース中 53 が ✓。✗ は help.openai.com の 7 つで、代わりはすべて ✓

- [x] T07: 監査の層 1（`layer1-audit.md`、git の無い作業用のコピー）と層 2 の検査と公開（許可したパス、禁止したキー、hook を無効にした commit、既存の PR への追記、CI の待ち）、`run-one`
  - 種別: 追加
  - 計画: S6
  - 依存: T01（層 1 を囲む設定が要る）, T06（結果ファイルと登録が要る）
  - 変更: `deep-latest/layer1-audit.md`、`deep-latest/audit.py`、`deep-latest/routine.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py` → OK（`allow` の外・禁止したキー・symlink・サイズで公開しないこと、開いている PR の head が変わったら取り直すこと、同じ実行 ID の再開で PR を 2 本作らないテスト）
  - コミット: `feat(deep-latest): プロジェクトの設定を監査して結果ファイルと変更の PR を作る run-one を足す`
  - 結果: `python3 tests/test_install.py` → Ran 179 tests OK（RoutineAuditTest 5 件: 許した本文と設定の変更は通る、allow の外・docs/deep-latest・permissions・hooks・.mcp.json・依存の定義・config.toml の sandbox と承認・フロントマターの allowed-tools・大きすぎる、で止まる、symlink と markdown_body、組み立てた結果ファイルを次の回が読めて持ち主の棄却も読める、層 1 の出力の形の検査）

- [x] T08: `run`・`status`・通知・launchd の登録と解除
  - 種別: 追加
  - 計画: S7
  - 依存: T05（`run` が digest を先に回すため）, T07（`run` が各プロジェクトを回すため）
  - 変更: `deep-latest/routine.py`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/routine.py install-launchd && launchctl print gui/$(id -u)/com.iroha924.deep-latest` → `Weekday = 1`、`Hour = 9`、`Minute = 0`。`python3 deep-latest/routine.py status` → 最後の実行日と段階が出る。`python3 tests/test_install.py` → OK
  - コミット: `feat(deep-latest): 毎週月曜 9 時に launchd から回し、状態と失敗を通知する`
  - 結果: `python3 deep-latest/routine.py install-launchd && launchctl print gui/$(id -u)/com.iroha924.deep-latest` → program は /usr/bin/python3 routine.py run、descriptor は Minute 0・Hour 9・Weekday 1
  - 結果: `python3 deep-latest/routine.py status` → 最後の実行と launchd の登録の有無が出る
  - 結果: `python3 tests/test_install.py` → Ran 182 tests OK（RoutineScheduleTest 3 件）

- [x] T14: T05・T13 のレビューの 8 件（持ち越しの本文を公開していない、直しの往復で層 1 の出力が指示に混ざる、直らない塊をまとめる段で隠す、CI の未決着を完了にする、大きすぎる候補、保存で窓の順が崩れる、取れないページが基準の取得を止める、配列の中身の型）を塞ぐ
  - 種別: 修正
  - 計画: S2, S3, S4
  - 依存: T05（直す対象の run-digest が要る）, T13（直す対象の取得と検査が要る）
  - 変更: `deep-latest/routine.py`、`deep-latest/store.py`、`deep-latest/fetch.py`、`deep-latest/digest.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound3Test` → 足した 8 つのテストが落ちる（failures=6, errors=5）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): 持ち越しを公開し、層 1 の出力を指示に混ぜず、CI の決着まで待つ`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound3Test` → Ran 8 tests, failures=6, errors=5
  - 結果: `python3 tests/test_install.py` → Ran 190 tests OK（前の直しの往復のテストを、違反を入力のデータで渡す形に合わせて直した）

- [x] T09: README に仕組み・ソースの一覧の変え方・登録の手順・承認した 2 つの例外・廃止の経緯との関係・拾えないものを書く
  - 種別: 追加
  - 計画: S8
  - 依存: T08（書く対象の仕組みがそろう）
  - 変更: `README.md`
  - 完了条件: `python3 tests/test_install.py` → OK（`ReferenceTest` がリンクを、`VersionPinTest` がバージョンの番号を、`TermTest` が言葉を見る）
  - コミット: `docs: deep-latest の定期実行の仕組みと、承認した例外、拾えないものを書く`
  - 結果: `python3 tests/test_install.py` → Ran 190 tests OK（ReferenceTest・VersionPinTest・TermTest を含む）

- [x] T16: T07・T08・T14 のレビューの 16 件（基準の symlink、層 1 が相手の設定と指示を読む、TOML と YAML の書き方の違いでのすり抜け、自由文からの偽の採否、rechecked での棄却の回避、持ち越しの本文、開いている PR の結果、push の後の再開、CI の未決着、allow のファイル名、1 件の例外で全体が止まる、隔離の確認の例外、日本時間、切り詰めた候補の全文、配列の中身の型）を塞ぐ
  - 種別: 修正
  - 計画: S4, S5, S6, S7
  - 依存: T08（直す対象の run と launchd が要る）, T14（直す対象の切り詰めと CI の段が要る）
  - 変更: `deep-latest/audit.py`、`deep-latest/result.py`、`deep-latest/digest.py`、`deep-latest/routine.py`、`deep-latest/layer1-audit.md`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound4Test` → 足した 11 のテストが落ちる（failures=9, errors=4）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): 監査の書き換えを安全な形だけに絞り、相手の設定を層 1 に読ませず、日本時間の月曜 9 時に回す`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound4Test` → Ran 11 tests, failures=9, errors=4
  - 結果: `python3 tests/test_install.py` → Ran 201 tests OK（launchd を 1 時間ごとに起こす形、TOML を提案だけにしたこと、採否は記録にある ID だけを読むことに合わせて前のテスト 4 件を直した）
  - 結果: `claude -p ... --setting-sources local` → 空の作業ディレクトリの下に hook・rules・指示を仕込んだ repo/ を置いて流すと、hook は動かず、rules と入れ子の CLAUDE.md の指示も効かず、仕込んだ指示はファイルの中身として扱われた。`claude --bare` はサブスクのトークンで「Not logged in」だったので使わない

- [x] T17: T16 のレビューの 5 件（フロントマターの複数行とエイリアスでの回り込み、digest の公開だけで週を終える、持ち越した実装済みの印の取り違え、既存の PR への追記の後の再開、提案の本文の中の記録の見出し）を塞ぐ
  - 種別: 修正
  - 計画: S5, S6, S7
  - 依存: T16（直す対象の監査と週の判定が要る）
  - 変更: `deep-latest/audit.py`、`deep-latest/result.py`、`deep-latest/routine.py`、`README.md`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound5Test` → 足した 4 つのテストが落ちる（failures=3, errors=1）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): フロントマターの回り込みと記録の取り違えを塞ぎ、週は全部が終わるまで続きから回す`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound5Test` → Ran 4 tests, failures=3, errors=1
  - 結果: `python3 tests/test_install.py` → Ran 205 tests OK（週の判定のテストを、週の記録の形に合わせて直した）

- [x] T18: 全差分のレビューの 14 件（層 1 が自分の設定で hook を仕込める、大文字のファイル名、ホームの外の読み取り、列挙の外の設定のキー、digest の PR を監査の PR と取り違える、状態を失った再開での食い違い、取れなかった新しいページの本文、閉じた PR の採否、PR の head が変わった後の再開、終了コードのまとめ方、リリースの窓での打ち切り、廃止の引き継ぎ、第三者だけの出典、importance の型）を塞ぐ
  - 種別: 修正
  - 計画: S2, S3, S4, S5, S6, S7
  - 依存: T17（直す対象の週の判定と監査の段が要る）
  - 変更: `deep-latest/audit.py`、`deep-latest/digest.py`、`deep-latest/fetch.py`、`deep-latest/store.py`、`deep-latest/routine.py`、`deep-latest/srt-digest.json`、`deep-latest/srt-audit.json`、`deep-latest/layer1-digest.md`、`deep-latest/layer1-audit.md`、`deep-latest/digest_template.html`、`README.md`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound6Test` → 足した 13 のテストが落ちる（failures=15, errors=7。subTest を含む）
  - 完了条件: `python3 tests/test_install.py` → OK、`python3 deep-latest/routine.py verify-isolation` → ✓
  - コミット: `fix(deep-latest): 層 1 の設定と hook を封じ、監査の自動の変更を許すものだけに絞り、再開と取得の取りこぼしを塞ぐ`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound6Test` → Ran 13 tests, failures=15, errors=7
  - 結果: `python3 tests/test_install.py` → Ran 218 tests OK
  - 結果: `python3 deep-latest/routine.py verify-isolation` → ✓（足した settings-write と outside-read も拒否）。初めは claude が --settings の JSON を /tmp/claude-501 に書こうとして EPERM で止まったので、設定はファイルにし、CLAUDE_CODE_TMPDIR を作業ディレクトリの中にした（TMPDIR を変えると sandbox runtime の UNIX ソケットのパスが長すぎて作れない）
  - 結果: `run_isolated(srt-audit.json, ..., claude -p ... layer1_flags(input, "local"))` → 作業ディレクトリの .claude/settings.local.json に仕込んだ UserPromptSubmit の hook は disableAllHooks があると動かず、外すと動いた
  - 結果: `layer1_digest_chunk` → 前回の Claude Code の候補 3 件を新しい隔離のまま流し、86 秒で機能 16、扱い 3、chunk_errors は 0 件

- [x] T10: dev-claude の登録の設定を足し、本物の run-digest を流して、digest の PR と deep-latest-sources の記録、所要時間を確かめる
  - 種別: 追加
  - 計画: S9
  - 依存: T08（`run` と launchd が要る）
  - 変更: `docs/deep-latest/config.json`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/routine.py run-digest` → dev-claude に digest の PR ができ、deep-latest-sources の main に同じ実行 ID の commit と index.jsonl の行がある。`python3 deep-latest/routine.py status` → 段階が sources_published と ci まで出る。`python3 tests/test_install.py` → OK（docs/deep-latest/ を文書の検査から外した。digest の PR の CI は、この PR の merge の後に流し直して pass を確かめる）
  - コミット: `chore(deep-latest): dev-claude を定期実行の対象にする設定を足す`
  - 結果: `python3 deep-latest/routine.py run-digest --date 2026-10-18` → 1027 秒で完走。dev-claude に PR #72（docs/deep-latest/digest/2026-10-18/ の index.html と digest.json、要点 10 件、候補の扱いは機能 80・まとめた 62・対象外 97・持ち越し 0）、deep-latest-sources の main に 46081a7（スナップショット 54・digest の写し・index.jsonl の行）
  - 結果: `gh pr checks 72` → test が fail（TermTest と VersionPinTest が digest を検査した。この PR で docs/deep-latest/ を外したので merge の後に流し直す）
  - 結果: `python3 deep-latest/routine.py status` → 2026-10-18-digest: fetched, written, checked, digest_published, sources_published, ci
  - 結果: `python3 tests/test_install.py` → Ran 201 tests OK

- [-] T15: merge の後に、dev-claude を register して run-one を流し、launchd を本登録する
  - 種別: 追加
  - 計画: S9
  - 依存: T10（digest の記録が要る）
  - 変更: `docs/deep-latest/config.json`
  - 完了条件: `python3 deep-latest/routine.py register ~/Projects/dev-claude && python3 deep-latest/routine.py run-one ~/Projects/dev-claude` → 結果ファイルを含む PR ができ CI が pass。`python3 deep-latest/routine.py install-launchd` → 月曜 9:00 で登録される
  - コミット: `chore(deep-latest): dev-claude を定期実行の対象に登録する`

## 記録
2026-10-18 / T02, T06, T10 / 変更欄と名前の `sources.toml`・`config.toml` を `sources.json`・`config.json` に変えた（前: TOML、後: JSON）/ python3 が 3.9 で tomllib が無い
2026-10-18 / T01 / 専用の CLAUDE_CONFIG_DIR では未ログインになり、ホームを読ませずにサブスクの認証を通すには `claude setup-token` の長期トークンが要る。持ち主に Keychain（サービス名 deep-latest-claude-oauth）へ入れてもらう待ち / 依存の無い T02 を先に進めた
2026-10-18 / T02 / help.openai.com はブラウザと同じ UA でも 403（bot 対策と見られる）。Python 3.9 の urllib が 308 を追わないので転送の処理を足した。GitHub の releases は per_page=100 で 504 になったので 30 にした。codex-action はリリースを作らないので commits の Atom にした / ソースの一覧と取得に反映
2026-10-18 / T04 / `deep-latest-sources` を private で作った。ブランチ保護は「Upgrade to GitHub Pro or make this repository public」（HTTP 403）で掛けられない / 完了条件の欄を変えた（前: protection の allow_force_pushes が false、後: 履歴を書き換える push がコードに無いことをテストで確かめる）。層 2 は早送りの push だけ。サーバー側でも守るなら public にする選択肢を持ち主に出す

2026-10-18 / T11 / T02 7301e80 と T03 f443b03 への Codex のレビューの 14 件を全部採った。T02 の結果行の「61 ソース中 54」は数え違いで、実際は 59（T11 で claude-dev-index を足して 60）/ 修正タスク T11 を足した
2026-10-18 / T05 / 名前と変更欄を変えた（前: 層 1 が Markdown の digest を書く、後: 層 1 は digest.json を出し、スクリプトが dev-com の session-report と同じデザインの HTML に描く。変更欄に digest_template.html と vendor/ を足した）/ 持ち主の追加の指示
2026-10-18 / T05, T12 / T05 から、隔離（T01）に依存しない digest の検査と HTML の描画を T12 として切り出した。T05 の依存に T12 を足し、変更欄から digest_template.html と vendor/ を外した（前: T05 が全部、後: T12 が検査と描画、T05 が層 1 と run-digest）/ T01 がトークン待ちの間に進めるため
2026-10-18 / T01 / 層 1 は専用の CLAUDE_CONFIG_DIR と、キーチェーンの setup-token のトークン（CLAUDE_CODE_OAUTH_TOKEN）で動かす。sandbox runtime は package-lock.json でバージョンを固定し npm ci --ignore-scripts で入れる。推移的な依存の @pondwader/socks5-server は 2022 年からあり週 41 万ダウンロード、Anthropic の package.json が宣言している / 変更欄に package.json と package-lock.json を足した（前: routine.py・srt-*.json・テスト、後: それに 2 つを足す）
2026-10-18 / T13 / T04 1d67318（3 件）・T06 ee1d45c（4 件）・T11 ef3cfbe（4 件）・T12 b0decde（5 件）への Codex のレビューの指摘を全部採った。初回の追跡するページは上限ずつ何回かに分けて埋め、本文の基準が無いページの数を集計に出す（基準ができるまでの追記は拾えないと集計で分かる）/ 修正タスク T13 を足した
2026-10-18 / T05 / 本物の層 1 で公開の手前まで通した。見つけて直したこと: 検査の型の違反が後ろの機能へ連鎖していた、1 つの候補（リリースノートの 1 日分）が複数の機能の根拠になるのを許していなかった、初回に CHANGELOG（日付なし）から Claude Code の今週のリリースを 1 件も拾えなかった（feed.xml を足した）、初回に sitemap の更新日で本文の無い候補を作っていた、タブの並びが ABC 順だった。面ごとの出力をその場で検査し、違反があれば 1 回だけ直させる往復を足した / 変更欄に fetch.py・digest.py・digest_template.html・sources.json を足した（前: layer1-digest.md・routine.py・テスト）
2026-10-18 / T07 / 差分の検査と結果ファイルの組み立てを audit.py に分けた / 変更欄に audit.py を足した（前: layer1-audit.md・routine.py・テスト）。publish と CI の待ちは GitHub を相手にするので、通しの確認は T10 の実走で行う
2026-10-18 / T08 / 確かめた後に `uninstall-launchd` で解除した。翌日（2026-10-19）が月曜で、登録したままだとレビュー前のブランチのコードが 9:00 に本物の PR を作るため / 本登録は PR の merge の後に持ち主と決める
2026-10-18 / T14 / T05 8302afc（5 件）と T13 0f610dd（3 件）への Codex のレビューの指摘を全部採った。直しの往復では、違反の文を指示の文に入れず input/check_errors.json（データ）として渡す。CI は時間切れなら段を終えず、次の実行で待ち直す / 修正タスク T14 を足した
2026-10-18 / T10, T15 / register と run-one は既定のブランチ（main）の config.json を基準に読むので、この PR の merge の前には流せない。T10 を「設定を足して本物の run-digest を流す」にし（前: register と run を両方）、register・run-one・launchd の本登録を T15 として取りやめ（merge の後に持ち主と行う運用。plan と tasks はこの PR で消すので、この計画の中では完了できない）
2026-10-18 / T16 / T07 f6f8502（11 件）・T08 2e7c35c（3 件）・T14 e0535d9（2 件）への Codex のレビューの指摘を全部採った。持ち主に進め方を聞き（修正が新しい欠陥を生むのが 2 回続いたため）、「自動の実装まで今回やり切る」と決まった。TOML の変更とフロントマターの変更（description などの 1 行を除く）は、書き方の違いですり抜けさせないよう、検査で禁止を探すのをやめて全部提案だけにした。launchd は 1 時間ごとに起こし、日本時間の月曜 9:00 を過ぎてその週の digest がまだなら回す / 修正タスク T16 を足した
2026-10-18 / T10 / 本物の run-digest で PR #72 ができたが、CI が TermTest と VersionPinTest で落ちた（digest は外の発表の記録で、バージョンの番号は中身そのもの）。docs/deep-latest/ を両方の検査から外した。#72 は main から切ったので、その CI はこの PR の merge の後に流し直す / 完了条件と変更欄を変えた（前: #72 の CI が pass、後: テストが OK で、#72 の CI は merge の後に確かめる。変更欄に tests/test_install.py を足した）。テストが本物のログ（~/Library/Logs/deep-latest/routine.log）に書いていたのも直した
2026-10-18 / T17 / T16 ff2cb1f への Codex のレビューの 5 件を全部採った。週の完了は weeks/<月曜>.json に持ち、digest・CI・監査が全部終わる（終了コード 0 か、検査で止めた 3）まで毎時続きから回す。失敗が 6 回続いた週はあきらめて知らせる / 修正タスク T17 を足した
2026-10-18 / T18 / 全差分のレビュー（main..c61df26、high）の 14 件を全部採った。監査の自動の変更は、禁止を数えるのをやめて許すもの（Markdown と settings の決まったキー）を数える形にした。隔離はホームの外の読み取りと層 1 の設定の書き込みも止め、hook は disableAllHooks で止める。digest の CI が落ちたときと検査で止めたときは 3（週を終える）、公開に届かないときは 1 にして、監査は digest の公開の後に回す / 修正タスク T18 を足した
