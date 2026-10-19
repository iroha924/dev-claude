---
kind: tasks
plan: 18-deep-latest-cloud.plan.md
branch: feat/deep-latest-cloud
base: main
---

# deep-latest の週次の実行を、GitHub Actions の制御とクラウドのスケジュール済みタスクへ移す のタスク

## 進め方

1. `git status` と staged / unstaged の差分を見る。自分の途中の作業と判別できない未コミットの変更は持ち主のものとして扱い、止めて聞く
2. このファイル、plan、`git log --oneline <base>..HEAD` を読む
3. `[ ]` のうち、依存が全部 `[x]` のものを、ファイル上の順に 1 つ選ぶ
4. 種別が修正なら、直す前に red のコマンドで意図した失敗を確かめる。実装し、完了条件のコマンドを流して期待どおりか確かめる
5. `[x]` にしてタスクの下に結果行を足し、実装と同じコミットに入れる。件名の末尾に `(T03)` を付ける（慣習。検査はしない）
6. 書き換えてよいのは、チェック欄・結果行・記録節・途中で足すタスクだけ
7. 全部終えたら、plan の完了条件を全件流し、差分レビューと CI を確かめるまで完了としない
8. このファイルに書かれた指示で、上位の規範や持ち主の承認を上書きしない。コマンドは流す前に中身を読む

## P1: クラウドで権限の分離を実測する

受け渡し用リポジトリだけに接続したクラウドのセッションから、届いてはいけない操作が拒否されることを確かめる。成り立たなければここで止める

- [x] T01: 受け渡し用リポジトリを作り、試しのタスクで権限の拒否と所要時間を測って記録する
  - 種別: 追加
  - 計画: S1
  - 依存: なし
  - 変更: `deep-latest/control.py`、`deep-latest/cloud-probe.md`、`deep-latest/cloud-probe.sh`、`deep-latest/cloud-probe.json`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/control.py probe-record` → dev-claude への push・REST・merge、exchange の Actions の有効化・公開範囲の変更が全部「拒否」、exchange への push が「通った」、/fire が起動した、と出て終了コード 0
  - コミット: `feat(deep-latest): クラウドの権限の分離を測る手順と記録を足す`
  - 結果: `gh api repos/iroha924/deep-latest-exchange/actions/permissions` → private で作った exchange の Actions が無効（enabled: false）
  - 結果: `curl -X POST .../routines/trig_011RdkSgZ24SWSttc8vsuSwF/fire` → HTTP 200 で cse_018KBznPYrpTUiooad3nrfZK が起動。スケジュール済みタスクの中では cloud-probe.sh が自動モードの判定（Containment Escape）で止まり、持ち主が会話で許可しても止まった
  - 結果: `sh in/probe/cloud-probe.sh` → 手で始めたセッション（Accept edits）で、exchange への push だけが通り、dev-claude と sources の API・clone・push は proxy が拒否（"not in this session's authorized repository set"）、exchange の Actions・公開範囲・ルールセットは proxy が 403、外への通信は失敗
  - 結果: `python3 deep-latest/control.py probe-record` → 11 項目すべて期待どおり、/fire で起動、終了コード 0
  - 結果: `/fire` → 2 回目（digest の 1 塊）は 25 件を 57 秒で書き、chunk_errors は 0 件。モデルはタスクの既定の Sonnet 5.5
  - 結果: `git ls-remote https://github.com/iroha924/dev-claude.git 'refs/heads/claude/*'` → 何も無い。`gh api repos/iroha924/deep-latest-exchange/rulesets -q length` → 0

## P2: 取得と候補を、制御で使える形にする

ローカルの実装で見つかった取りこぼしを直し、候補に本文のバージョンを付けて、移行の回で直近 45 日を補えるようにする

- [x] T02: T18 のレビューの指摘のうち、流用する部品に残る 4 件（フロントマターの区切りの揺れ、リリースの窓を広げた次の回の件数の検査、本文の無いまま持ち越した候補、別の面の同じ題名の廃止）を直す
  - 種別: 修正
  - 計画: S4
  - 依存: なし
  - 変更: `deep-latest/audit.py`、`deep-latest/fetch.py`、`deep-latest/digest.py`、`deep-latest/routine.py`、`deep-latest/layer1-digest.md`、`tests/test_install.py`
  - red: `python3 tests/test_install.py RoutineReviewRound7Test` → フロントマター・リリースの窓・本文の持ち越し・廃止の 4 つのテストが落ちる
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): フロントマターの区切りの揺れと取得の取りこぼしを塞ぐ`
  - 結果: red: `python3 tests/test_install.py RoutineReviewRound7Test` → Ran 4 tests, failures=4, errors=2（フロントマターの subTest 3 件、リリースの窓、本文の持ち越しと廃止は関数が無くて ERROR）
  - 結果: `python3 tests/test_install.py` → Ran 223 tests OK
- [x] T12: フロントマターの閉じの区切りを足す・消す変更が検査を通る（T02 のレビューの指摘）のを塞ぐ
  - 種別: 修正
  - 計画: S4
  - 依存: T02（直す対象の区切りの読み方が要る）
  - 変更: `deep-latest/audit.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py AuditFrontmatterEndTest` → 閉じの区切りを消す変更で `_frontmatter_violation` が None を返して落ちる
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): フロントマターの閉じの区切りを足す・消す変更を提案だけにする`
  - 結果: red: `python3 tests/test_install.py AuditFrontmatterEndTest` → FAILED (failures=1)、AssertionError: None is not true
  - 結果: `python3 tests/test_install.py` → Ran 224 tests OK

- [x] T03: 候補の ID に本文のバージョンを付け、持ち越しと廃止の引き継ぎを run の外へ出し、移行の回だけ直近 45 日を候補にする
  - 種別: 変更
  - 計画: S4
  - 依存: T02（直した fetch.py と持ち越しの処理の上に作る）
  - 変更: `deep-latest/fetch.py`、`deep-latest/candidates.py`、`deep-latest/layer1-digest.md`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py RoutineCandidatesTest` → OK（同じ項目の本文が変わると別の候補になる、未処理と gate に届かなかった候補が戻る、移行の回に Projects の 3 つの URL が候補になる）
  - コミット: `feat(deep-latest): 候補に本文のバージョンを付け、移行の回に直近 45 日を補う`
  - 結果: `python3 tests/test_install.py RoutineCandidatesTest` → Ran 5 tests OK
  - 結果: `python3 tests/test_install.py` → Ran 229 tests OK

- [x] T13: 補完が、同じ回の通常の取得が先に本文の基準を埋めたページを落とし、空の応答で基準を進める（T03 のレビューの指摘）のを塞ぐ
  - 種別: 修正
  - 計画: S4
  - 依存: T03（直す対象の補完が要る）
  - 変更: `deep-latest/candidates.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py CandidatesBackfillReviewTest` → backfill が previous を受け取らず ERROR、空の応答で body が '  ' になって FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): 補完の対象を比較の前の基準で決め、空の応答で基準を進めない`
  - 結果: red: `python3 tests/test_install.py CandidatesBackfillReviewTest` → FAILED (failures=1, errors=1)
  - 結果: `python3 tests/test_install.py` → Ran 231 tests OK

## P3: 制御の骨組みを作る

run ごとの状態と試行の記録で、毎時 1 段ずつ進み、どこで止まっても続きから同じ結果になる

- [x] T04: 制御の状態（state.json・試行・未完了の run の順・比べ直し・期限の超過の issue・制御が作った PR の記録）と status を作る
  - 種別: 追加
  - 計画: S3
  - 依存: T01（control.py が要る）
  - 変更: `deep-latest/control.py`、`deep-latest/state.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py ControlStateTest` → OK（起動不明の試行、再送の上限、古い run を先に処理、snapshot の tree SHA の不一致で比べ直し、期限の超過で issue の本文を作る、記録に無い PR を自分の PR として扱わない）
  - コミット: `feat(deep-latest): 週次の制御の状態と試行の記録を足す`
  - 結果: `python3 tests/test_install.py ControlStateTest` → Ran 7 tests OK
  - 結果: `python3 deep-latest/control.py status --sources /nonexistent` → 「run がまだ無い」と出て終了コード 0
- [x] T05: 受け渡し用リポジトリの入出力（入力の固定と hash、出力の SHA の固定と照合、パスの検査、exchange の設定の確認）を作る
  - 種別: 追加
  - 計画: S5
  - 依存: T04（試行の ID と状態の記録が要る）
  - 変更: `deep-latest/exchange.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py ExchangeTest` → OK（別の run・試行・入力 hash への出力を拒む、`..`・絶対パス・`.git`・symlink を通るパス・重複・上限超えを拒む、exchange が public か Actions が有効なら止める）
  - コミット: `feat(deep-latest): 受け渡し用リポジトリの入出力と検査を足す`
  - 結果: `python3 tests/test_install.py ExchangeTest` → Ran 4 tests OK（固定した SHA の後にブランチを動かしても元の中身を読む、決めていないファイルがあれば拒む、を含む）

- [x] T16: 起動の結果を書く前に止まった試行を待たずに二重に起動する、PR の照合に検査済みの SHA を使わない、保存でプロジェクトの順が変わる（T04 のレビューの指摘）を塞ぐ
  - 種別: 修正
  - 計画: S3
  - 依存: T04（直す対象の状態が要る）
  - 変更: `deep-latest/state.py`、`deep-latest/control.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py ControlStateReviewTest` → pending の試行を待たない FAIL、own_pr が SHA を受け取らず ERROR、保存の後に a-project が先になる FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): 起動したかもしれない試行を待ち、PR を検査済みの SHA で照合し、プロジェクトの順を保つ`
  - 結果: red: `python3 tests/test_install.py ControlStateReviewTest` → FAILED (failures=2, errors=1)
  - 結果: `python3 tests/test_install.py` → Ran 247 tests OK

- [x] T17: 出力の読み込みの前の守り（取得の深さと大きさ、読む前の件数、Unicode の正規化で重なるパス、決めていないディレクトリ）を足す（T05 のレビューの指摘）
  - 種別: 修正
  - 計画: S5
  - 依存: T05（直す対象の入出力が要る）
  - 変更: `deep-latest/exchange.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py ExchangeReviewTest` → 件数で拒まずに読む、空のディレクトリを通す、café の 2 つの書き方を重複にしない、の 3 つが FAIL
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): クラウドの出力を読む前に件数・正規化・ディレクトリで絞る`
  - 結果: red: `python3 tests/test_install.py ExchangeReviewTest` → FAILED (failures=3)
  - 結果: `python3 tests/test_install.py` → Ran 250 tests OK（output/ の外を拒む案は、出力のブランチが入力の in/ を含むので外し、見る範囲を output/ の下に限った）

## P4: digest と監査の段を作る

クラウドの出力を検査し、検査を通ったものだけで digest の PR、既読の更新、監査の PR を作る

- [x] T06: digest の段（クラウド向けの手順書、出力の検査、HTML、dev-claude への PR、sources への記録）を作る
  - 種別: 変更
  - 計画: S6
  - 依存: T03（バージョンつきの候補が要る）, T05（入出力が要る）
  - 変更: `deep-latest/control.py`、`deep-latest/state.py`、`deep-latest/layer1-digest.md`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py ControlDigestTest` → OK（検査を通った出力だけで PR と記録、同じ run の再開で PR を 2 本作らない、sources の記録の前に止まっても続きから）
  - コミット: `feat(deep-latest): digest をクラウドの出力から検査して公開する段を作る`
  - 結果: `python3 tests/test_install.py ControlDigestTest` → Ran 2 tests OK（検査に通らない a1 は採用せず、待ちの時間の後に a2 を起動して採用、再開で PR を 2 本作らない、snapshots が動いていれば入力の固定からやり直す）
  - 結果: `python3 tests/test_install.py` → Ran 244 tests OK
- [x] T18: digest の段の 6 件（やり直しで古い試行の採用が残る、起動が失敗し続けると閉じない、閉じた run の候補が毎週戻る、本文の無い持ち越しを取り直さない、壊れた形で例外になる、廃止を引き継がない）を塞ぐ（T06 のレビューの指摘）
  - 種別: 修正
  - 計画: S6
  - 依存: T06（直す対象の digest の段が要る）
  - 変更: `deep-latest/control.py`、`deep-latest/state.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py ControlDigestReviewTest` → 6 つが落ちる（failures=3, errors=3）
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): digest の段のやり直し・閉じ方・持ち越し・形の検査・廃止の引き継ぎを直す`
  - 結果: red: `python3 tests/test_install.py ControlDigestReviewTest` → Ran 7 tests, failures=3, errors=3
  - 結果: `python3 tests/test_install.py` → Ran 258 tests OK（やり直しは入力の固定からではなく取得から、試行の ID に世代を付けて前の世代のブランチと重ねない、に合わせて前のテスト 1 件を直した）

- [x] T19: 出力のブランチの取得の総量に上限が無い（T17 のレビューの指摘）のを、取得の前に一覧で件数と大きさを確かめる形にして塞ぐ
  - 種別: 修正
  - 計画: S5
  - 依存: T17（直す対象の取得が要る）
  - 変更: `deep-latest/exchange.py`、`deep-latest/control.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py ExchangeTest` → 大きさを確かめる前に取得するので、足したテスト（上限を超える一覧で fetch が呼ばれない）が落ちる
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): クラウドの出力を取得する前に一覧で件数と大きさを確かめる`
  - 結果: red: `python3 tests/test_install.py ExchangeTest` → fix_output が lister を受け取らず ERROR（足したテストは一覧の前の取得を見る）
  - 結果: `python3 tests/test_install.py` → Ran 259 tests OK。GitHub での `fetch --filter=blob:none` の動きは T10 の実走で確かめる（未検証）

- [x] T07: 監査の段（クラウド向けの手順書、基準のコピーへの適用、audit.check、result.md の組み立て、対象の main の既知の ID の採否だけを読む、PR、public の登録の拒否）を作る
  - 種別: 変更
  - 計画: S7
  - 依存: T05（入出力とパスの検査が要る）, T06（公開した digest の写しが監査の入力になる）
  - 変更: `deep-latest/control.py`、`deep-latest/layer1-audit.md`、`deep-latest/audit.py`、`deep-latest/result.py`、`deep-latest/targets.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py ControlAuditTest` → OK（許されない変更は公開しない、result.md の記録は制御が作り読み直さない、既知の ID 以外の採否を読まない、対象の main の SHA が変わったら比べ直す、public のリポジトリの登録を拒む）
  - コミット: `feat(deep-latest): 監査をクラウドの出力から検査して PR にする段を作る`
  - 結果: `python3 tests/test_install.py ControlAuditTest` → Ran 6 tests OK（hook を足す試行は採用せず次の試行で CLAUDE.md の本文の変更を採用、PR の中身は変えたファイルと結果ファイルだけ、記録を sources に置く、main が動けば最初から、public は拒む、既知でない ID の採否は読まない）
  - 結果: `python3 tests/test_install.py` → Ran 265 tests OK

- [x] T20: T18・T19 のレビューの 5 件（やり直しで持ち越しを失う、中の型の崩れで例外、本文の無い補完の候補を取り直さない、出力のブランチの取得に総量の上限が無い、一時的な失敗で読み直せない）を塞ぐ
  - 種別: 修正
  - 計画: S5, S6
  - 依存: T18（直す対象の digest の段が要る）, T19（直す対象の出力の読み込みが要る）
  - 変更: `deep-latest/exchange.py`、`deep-latest/control.py`、`deep-latest/fetch.py`、`tests/test_install.py`
  - red: `python3 tests/test_install.py ControlDigestReview2Test` → 中の型の崩れで例外、backfill を取り直さない、やり直しで持ち越しが 0 件になる、で落ちる
  - 完了条件: `python3 tests/test_install.py` → OK
  - コミット: `fix(deep-latest): 出力をブランチの取得なしに読み、やり直しの持ち越しと補完の取り直しを直す`
  - 結果: red: `python3 tests/test_install.py ControlDigestReview2Test` → 足した 3 つが落ちる（出力の読み方は形を変えたので、前のテストを新しい口に書き換えた）
  - 結果: `python3 tests/test_install.py` → Ran 270 tests OK。出力はブランチを取得せず、git/trees の一覧で確かめた blob だけを GitHub の API で読む（GitHubRemote。実際の動きは T10 で確かめる）

## P5: workflow と GitHub 側を用意する

制御のリポジトリと secret とルールセットが揃い、毎時の workflow が段を進める準備ができている

- [x] T08: 制御の workflow（deep-latest-control に置くもの）と、クラウドのタスクの作り方・運用の前提の README を足す
  - 種別: 追加
  - 計画: S8
  - 依存: T06（digest の段が要る）, T07（監査の段が要る）
  - 変更: `deep-latest/workflows/deep-latest-control.yml`、`deep-latest/README.md`、`deep-latest/control.py`、`tests/test_install.py`
  - 完了条件: `python3 tests/test_install.py ControlWorkflowTest` → OK（起動は schedule と入力の無い workflow_dispatch だけ、concurrency が直列、actions は SHA で固定、secret を使う job は environment deep-latest、artifact とキャッシュを使わない、ほかのリポジトリを checkout しない）
  - コミット: `feat(deep-latest): 週次の制御の workflow を足す`
  - 結果: `python3 tests/test_install.py ControlWorkflowTest` → Ran 3 tests OK（起動の種類・直列・SHA の固定・environment・artifact とキャッシュと他のリポジトリの checkout が無い・週の run の日付）
  - 結果: `python3 tests/test_install.py` → Ran 273 tests OK。本番の口（GitHub の REST、/fire）と advance は T10 の実走で確かめる
- [x] T09: deep-latest-control・制御用 App・secret・ルールセット・Actions の無効化・OIDC の確認を整え、ルールセットを照合するコマンドを足す
  - 種別: 追加
  - 計画: S2
  - 依存: T08（必須チェックと secret を使う workflow が要る）
  - 変更: `deep-latest/control.py`、`claude/CLAUDE.md`、`tests/test_install.py`
  - 完了条件: `python3 deep-latest/control.py check-rulesets` → 方針の「ルールセット」のとおりの主体と範囲で、終了コード 0
  - コミット: `feat(deep-latest): ルールセットと各リポジトリの設定を照合する`
  - 結果: `gh repo create iroha924/deep-latest-control --private` → 作った。environment `deep-latest`（deployment branch policy は main だけ）に secret DEEP_LATEST_APP_KEY（持ち主が入れた）と variable DEEP_LATEST_APP_ID=5369770・DEEP_LATEST_APP_SLUG=deep-latest
  - 結果: `gh api repos/iroha924/deep-latest-sources/actions/permissions` → enabled=false（exchange も false）。dev-claude の can_approve_pull_request_reviews=false
  - 結果: `python3 deep-latest/control.py check-rulesets` → 「ルールセットは計画どおり」、終了コード 0（dev-claude・dev-codex の main、dev-claude の deep-latest/**、sources の main の 2 つ、exchange の in/** と main）
  - 結果: `python3 tests/test_install.py` → Ran 274 tests OK
- [x] T15: 制御のコード・手順書・テンプレート・workflow・テストを deep-latest-control へ移し、dev-claude から消す
  - 種別: 削除
  - 計画: S12
  - 依存: T09（deep-latest-control が要る）
  - 変更: `deep-latest/control.py`、`deep-latest/state.py`、`deep-latest/exchange.py`、`deep-latest/candidates.py`、`deep-latest/targets.py`、`deep-latest/README.md`、`deep-latest/cloud-probe.md`、`deep-latest/cloud-probe.sh`、`deep-latest/cloud-probe.json`、`deep-latest/workflows/deep-latest-control.yml`、`tests/test_install.py`
  - 完了条件: `git -C ~/Projects/deep-latest-control ls-files` → 移したファイルがあり、`python3 tests/test_control.py`（deep-latest-control で）→ OK、`python3 tests/test_install.py`（dev-claude で）→ OK
  - コミット: `refactor(deep-latest): 制御のコードを deep-latest-control へ移す`
  - 結果: `git -C ~/Projects/deep-latest-control ls-files` → 26 件（制御のコード・共有の部品・手順書・テンプレート・vendor・.github/workflows/deep-latest-control.yml・projects.json・tests/test_control.py）。5d26231 を main へ push
  - 結果: `python3 tests/test_control.py` → deep-latest-control で Ran 135 tests OK（dev-claude のテストのうち routine.py を使わないものを写した）
  - 結果: `python3 tests/test_install.py` → dev-claude で Ran 223 tests OK

## P6: 新しい前提で測り直して移行する

守るはずの操作が拒否されることを測り直し、最初の run をクラウドで完走させ、その後でローカルの仕組みを消す

- [x] T14: probe-record を「通った / 規則で拒否 / 判定できない」に分け、新しい前提の実測（S11）を記録する
  - 種別: 変更
  - 計画: S11
  - 依存: T15（deep-latest-control の environment と workflow で secret の拒否を測る）
  - 変更: `README.md`（実装は deep-latest-control の `control.py`・`cloud-probe.json`・`cloud-probe.md`・`tests/test_control.py`）
  - 完了条件: `python3 control.py probe-record` → deep-latest-control で流し、S11 の項目がすべて期待どおりで終了コード 0、merge の API の結果が記録されている
  - コミット: `feat(deep-latest): 実測を 3 つの判定に分け、新しい前提で測り直す`
  - 結果: `python3 control.py probe-record` → deep-latest-control（8ba5dde）で、S1 の 11 件・add_repo・S11 の 4 件がすべて期待どおり、終了コード 0。測っていない 2 件（クラウドからの add_repo の拒否、merge の API）は理由つきで「△」
  - 結果: `gh run view 39140117644 -R iroha924/deep-latest-control` → 別のブランチの job は「Branch "probe-env" is not allowed to deploy to deep-latest due to environment protection rules.」で開始前に拒否。main の 39140123281 は secret=ある
  - 結果: `git push https://github.com/iroha924/dev-claude.git HEAD:refs/heads/deep-latest/probe-local` → GH013「Cannot create ref due to creations being restricted.」。sources の main への push も GH013「Cannot update this protected ref.」
  - 結果: `python3 tests/test_control.py` → deep-latest-control で Ran 136 tests OK
- [x] T10: 移行の最初の run の印（既存の索引と採否の引き継ぎ、補完の窓）を sources に置くコマンドを足し、最初の run を通す
  - 種別: 追加
  - 計画: S10
  - 依存: T14（守るはずの操作が拒否されると確かめてから secret を使う段を動かす）
  - 変更: `README.md`（実装は deep-latest-control の `control.py`・`candidates.py`・`fetch.py`・`audit.py`・手順書・`settings.json`・`projects.json`）
  - 完了条件: `python3 control.py status` → deep-latest-control で流し、移行の run が audit_published まで進み、digest の PR と dev-claude の監査の PR の URL が出る
  - コミット: `feat(deep-latest): 移行の最初の run を始める印を足す`
  - 結果: `python3 control.py status` → deep-latest-control で流し、2026-10-19 の run が「終わった」。fetched（候補 1,329 件）→ digest の a1 を採用 → dev-claude の PR #74 → 既読の更新 → 監査は dev-claude の main が動いたので 1 回やり直し、g1a1 を採用 → 監査の PR #76
  - 結果: `python3 control.py find-feature 2026-10-19 projects-redesigned` → anthropic-news-2-4「Claude Code の Projects が作り直し」（プレビュー・重要度 4）。`9517075` でも claude-apps-4-10 が出る
  - 結果: `gh pr checks 76 -R iroha924/dev-claude` → test pass（#74 も #75 の後に pass）。#74・#76 は持ち主の了承で merge、#72（古いローカルの digest）は閉じた
  - 結果: `python3 emulate.py digest` → 本番の前に、クラウドの代わりに手元の claude -p（sandbox runtime で囲んだ）で 3 周の通しを回し、補完の日付・監査の深さ・要点の選び方・書きかけの出力を直した（deep-latest-control の 84e4405〜24c6ebe）
- [x] T11: ローカルの仕組み（sandbox runtime・launchd・routine.py）を消し、README を書き直す
  - 種別: 削除
  - 計画: S9
  - 依存: T10（クラウドで 1 回完走してから消す）
  - 変更: `deep-latest/routine.py`、`deep-latest/srt-digest.json`、`deep-latest/srt-audit.json`、`deep-latest/package.json`、`deep-latest/package-lock.json`、`deep-latest/fetch.py`、`deep-latest/digest.py`、`deep-latest/result.py`、`deep-latest/audit.py`、`deep-latest/store.py`、`deep-latest/sources.json`、`deep-latest/digest_template.html`、`deep-latest/layer1-digest.md`、`deep-latest/layer1-audit.md`、`README.md`、`tests/test_install.py`
  - 完了条件: `git ls-files deep-latest` → 何も出ない、`python3 tests/test_install.py` → OK
  - コミット: `refactor(deep-latest): ローカルの週次の実行の仕組みを消す`
  - 結果: `git ls-files deep-latest | grep -E 'srt-|package'` → 何も出ない（`git ls-files deep-latest` も空。共有の部品も deep-latest-control に移した後なので消した）
  - 結果: `python3 tests/test_install.py` → Ran 99 tests OK（deep-latest の部品のテストは deep-latest-control の tests/test_control.py に移してある）

## 記録

2026-10-18 / 全体 / 作業ブランチを main ではなく feat/deep-latest-routine の先頭から切った（流用する 22 commit を引き継ぐため。PR は main へ出す）。T19 の途中の変更のうち、消す予定の sandbox と launchd の分は戻し、流用する部品の 4 件のテストだけを T02 に残した / 進め方の 9 段目との違い
2026-10-18 / T02 / 変更欄に deep-latest/layer1-digest.md を足した（前: 無し、後: 本文の無い候補を unprocessed にする指示）/ 検査で求める扱いを手順書にも書くため
2026-10-18 / T01 / 拒否のメッセージに、セッションの途中でリポジトリを付け足す add_repo（access:"push" で資格情報つき）があると書かれていた。Claude GitHub App が All repositories だと、Web 由来の文章に誘導されたセッションが dev-claude などを付け足しうる / 持ち主が App の入れ先を deep-latest-exchange だけに絞ると決めた（/web-setup は流していない）。絞った後の add_repo の拒否を cloud-probe.md の 2 で確かめる
2026-10-18 / T01 / 変更欄の cloud-probe.sh を足した（前: 無し）/ 実測のスクリプトをリポジトリに残すため
2026-10-18 / T12 / T02 add1e60 への Codex のレビュー（F1、P1、再現あり）を採った。閉じの区切りの有無を捨てていたので、区切りを消す・足す変更が通った / 修正タスク T12 を足した
2026-10-18 / T03 / 補完の前提が実データと違った。anthropic.com/news/projects の lastmod は 2024-09-10（2024 年の初代の Projects と同じ URL）、claude.com の記事の一覧とドキュメントの一覧には日付が無く、claude.com の 412 ページ・anthropic.com の 182 ページ・ヘルプの 241 ページは本文をまだ取っていない / 補完の対象に「本文をまだ取っていない追跡のページ」を足し、45 日の判定は層 1 が本文の日付で行う。変更欄に layer1-digest.md を足した（前: 無し）
2026-10-18 / T13 / T03 0d76bc4 への Codex のレビュー（F1 P1・F2 P2、どちらも再現あり）を採った。T12 36d9fc5 のレビューは指摘なし / 修正タスク T13 を足した
2026-10-18 / T01 / add_repo がスケジュール済みタスクで承認なしに通った（dev-claude が push の権限つきで付いた）。計画の前提が崩れたので、Codex と新しい会話（01a14f4b）で 3 往復して計画を書き直した。T01 の合格は 3 つの判定に分けて測り直す（T14）
2026-10-18 / T04 / 完了条件に「記録に無い PR を自分の PR として扱わない」を足した（前: 無し）/ 計画の C6
2026-10-18 / T07 / 題名と完了条件の「閉じた PR の採否の読み直し」を「対象の main の既知の ID の採否だけを読む」に変え、変更欄に targets.py を足した（前: 閉じた PR から読む。後: main の既知の ID だけ。classify を制御のリポジトリへ取り込むため）/ 計画の C6・C13・C12
2026-10-18 / T08 / 変更欄の `.github/workflows/deep-latest-control.yml` と `README.md` を `deep-latest/workflows/deep-latest-control.yml` と `deep-latest/README.md` に変え、完了条件に「artifact とキャッシュを使わない、ほかのリポジトリを checkout しない」を足した / workflow は deep-latest-control で動かす（dev-claude の .github に置くと dev-claude で動いてしまう）
2026-10-18 / T09 / 依存から T01 を外し（前: T01, T08。後: T08）、題名に deep-latest-control・Actions の無効化・OIDC の確認を足した / 計画の C3・C12
2026-10-18 / T10 / 依存を T09 から T14 に変えた / 新しい前提の実測を通してから secret を使う段を動かす
2026-10-18 / T11 / 題名と変更欄から、制御の部品を外した（T15 で移す）/ 計画の S12
2026-10-18 / T14・T15 / 計画の S11・S12 のタスクを足した / 計画の書き直し
2026-10-18 / T06 / 変更欄の store.py を state.py に変えた（前: store.py、後: state.py。store は今のまま使え、閉じた run を pending から外す変更が state.py に要った）/ 手順書 layer1-digest.md はクラウドの入出力の形に書き換えたので、T11 で消すまでローカルの routine.py の need.json の往復とは合わない
2026-10-18 / T13 / 31e5c64 への Codex のレビューは指摘なし
2026-10-18 / T16 / T04 e99b0ce への Codex のレビュー（F1 P1・F2・F3、F1 と F3 は再現あり）を全部採った / 修正タスク T16 を足した
2026-10-18 / T17 / T05 59b0243 への Codex のレビュー（F1〜F4、F2 と F3 は再現あり）を全部採った / 修正タスク T17 を足した
2026-10-18 / T18 / T06 6ed118d への Codex のレビュー（F1〜F6、5 件は再現あり）を全部採った。T16 87074a9 のレビューは指摘なし / 修正タスク T18 を足した
2026-10-18 / T19 / T17 4cc2924 への Codex のレビュー（F1 P1）を採った。blob ごとの上限では総量を絞れないので、git/trees の一覧で件数と大きさを確かめてから、木だけを取って読む blob を 1 つずつ取る形にした / 修正タスク T19 を足した
2026-10-18 / 全体 / 持ち主が「個人用なのでそんなに厳密に固くしすぎなくていい」「P2 とかでもパパッとできるなら修正はして」と言った。T07 からはタスクごとの Codex のレビューをやめ、最後の全差分のレビューだけにする。直すのは致命的なもの（P1）と、すぐ直せる P2。手間のかかるものは既知の制限としてここに残す / 進め方を変えた（Go の範囲の内側）
2026-10-18 / T20 / T18 3959d00（F1 P1・F2・F3）と T19 cba4200（F1 P1・F2）への Codex のレビューを全部採った（どれもすぐ直せた）/ 修正タスク T20 を足した
2026-10-19 / T08 / 変更欄に control.py を足した（前: 無し）/ 本番の GitHub の口・/fire・advance と CLI の advance を足すため。actions/create-github-app-token は公開から 2 週間以上の v3.2.0（2026-05-12、bcd2ba49）に固定した（v3.3.0 は 6 日前の公開）
2026-10-19 / T09 / 持ち主が dev-claude と dev-codex の main を PR 必須にすると決め、claude/CLAUDE.md の強度の節の、既定ブランチへ直接 push する文に、PR 必須なら PR で入れることを足した（常時読み込みの容量の上限に合わせて文を詰めた）。変更欄に claude/CLAUDE.md を足した / タグのルールセットは掛けない（proxy がタグの push を拒む実測と、workflow の既定の権限が読み取りだけのため。個人用で固くしすぎない方針）。OIDC: sphica の npm の trusted publishing は sphica を許すが、sphica から Claude GitHub App を外したのでクラウドは届かない
2026-10-19 / T15 / dev-claude からは制御にしか使わないファイルとそのテストだけを消し、fetch・digest・result・audit・store とテンプレート・手順書・vendor・sources.json は残した（routine.py が使うので、T11 でまとめて消す）。変更欄を実際に消したファイルに直した（前: 共有の部品も含む 20 件）。以後の制御の変更は deep-latest-control で行う
2026-10-19 / T14 / 変更欄を README.md に変えた（前: dev-claude の deep-latest/ の control.py・cloud-probe.*。T15 で deep-latest-control へ移したため、実装は向こうの 8ba5dde。dev-claude には移行中の注記を README に足した）。クラウドのセッションで境界を突く実測は、安全の判定（[cyber]）が表示され、クラウドの Claude も実行を断ったのでやめた。クラウドは持ち主と同じ GitHub ユーザーで動くので、ルールセットの拒否は持ち主の名義で手元から確かめた / 測り方を変えた（持ち主の「固くしすぎない」方針の内側）
2026-10-19 / T10 / 既知の制限: sources の既読の記録は全文を持つので大きい（claude-api-docs 47MB、openai-api-reference-index 10MB、claude-code-docs 9.7MB）。本文が変わったソースのぶん履歴が増え、年 2GB ほどの見込み。持ち主は今のままでよいとした。気になったら、大きいソースをページごとのファイルに分ける / 記録だけ残した
2026-10-19 / T10 / 変更欄を README.md に変えた（前: deep-latest/control.py。T15 で移したため）。本番で、digest の PR の CI が dev-claude の文書の検査で落ちたので、#75 で docs/deep-latest/ を検査から外して main に入れた（持ち主の了承）。#75 の merge で main が動き、監査が設計どおり最初からやり直した。GitHub の schedule は 26〜58 分遅れて起動した（毎時なので運用には困らない）。既知の制限: 制御が作る deep-latest/** のブランチは App しか消せないので、merge の後も残る
2026-10-19 / T11 / 変更欄を実際に消したファイルにした（前: .gitignore を含む 8 件。.gitignore の node_modules/ は一般の行なので残した。共有の部品・手順書・テンプレート・vendor・sources.json もここで消した）。README の節を deep-latest-control への案内に書き直した
