---
kind: plan
status: approved
codex_session: 01a14f4b-bee4-7561-9752-d2891f48f3fe
codex_rounds: 6
approved_at: 2026-10-18
---

# deep-latest の週次の実行を、GitHub Actions の制御とクラウドのスケジュール済みタスクへ移す

## 要点

- 週次の実行を PC の launchd から外し、新しい private のリポジトリ deep-latest-control の GitHub Actions（制御。決まった手順）と、クラウドのスケジュール済みタスク（判断と文章）に分ける
- 制御のコード・workflow・secret は deep-latest-control にだけ置き、そこには Claude GitHub App を入れない。クラウドは add_repo しても届かない
- クラウドは受け渡し用リポジトリ deep-latest-exchange で入力を読み、出力を書く。ほかの private（dev-claude・dev-codex・deep-latest-sources）にも add_repo で届きうるが、main・制御が作る PR のブランチ・既読の記録元・secret には届かない
- 受け入れる残りの危険: Web 由来の指示に誘導されたクラウドが、private の中身を CI 経由で外へ送ること、持ち主の名義で別のブランチ・PR・merge を行うこと。歯止めは自動モードの分類器と持ち主の監視
- 制御は毎時、run の状態を見て 1 段ずつ進める（取得・差分・入力の固定・タスクの起動・出力の検査・HTML と結果ファイル・PR・既読の更新）
- 採否は、merge された後の対象の main の結果ファイルに書く（PR の中では書かない）。既読の位置などの記録元は deep-latest-sources の main に置く
- 変えないもの: 月曜 9:00 JST、サブスクの範囲、digest の HTML、結果ファイルの採否の書き方、持ち主が見て merge すること

## 持ち主の決定

- 毎週月曜の朝 9 時（日本時間）に回す
- サブスクの範囲内で動かす（別の課金をしない。usage credits は無効のまま）
- Claude と Codex の公式の更新を漏らさない。新しい機能は使い方の例つきのキャッチアップ資料（HTML、dev-com の report と同じデザイン）にする
- プロジェクトごとに docs/deep-latest/<日付>-result.md と実際に直した PR を作り、持ち主が見て merge する。初回は全体、以後は差分
- Markdown の本文の自動の書き換えを認める
- クラウドのスケジュール済みタスク（旧ルーティン）へ移す（2026-10-18、ローカルの実装の途中で持ち主が追加）
- GitHub Pro にして private のリポジトリの main を保護する（2026-10-18、持ち主が追加。同日に変更済み）
- Claude GitHub App は他のリポジトリのクラウドの作業でも使うので、private の 4 つ（dev-claude・dev-codex・deep-latest-sources・deep-latest-exchange）に入れる。public の dev-com と sphica からは外す（2026-10-18、add_repo の実測の後に持ち主が追加。実施済み）
- クラウドで進め、上の「受け入れる残りの危険」を受け入れる（2026-10-18、同上）

## 目的

- PC の電源に頼らず、毎週月曜に digest の PR と、登録した private のプロジェクトの監査の PR ができる
- Web 由来の文章を読むクラウドの Claude が、持ち主の名義を使っても、制御の secret・制御のコード・既読の記録元・制御が検査した PR の中身・公開範囲の設定に届かない
- それ以外（private の中身の外への送信、別のブランチ・PR・main への merge）は残りの危険として明記し、分類器と持ち主の監視に任せる

## 対象外

- public のプロジェクト（dev-com・sphica）の監査。App を外したので監査の PR も作れない。公開してよい資料だけを入れる別の exchange とタスクを作る後の計画に回す
- dev-codex の登録（仕組みは作り、config.json の追加は後で持ち主と行う）
- help.openai.com の 403 の回避
- 持ち主のほかのクラウドの作業（Projects など）の守り。同じ App を使うので同じ危険があるが、この計画では扱わない

## 前提

- クラウドのスケジュール済みタスクは承認なしで、自動モード（分類器つき）で動く。分類器は試しのスクリプトを Containment Escape として止め、持ち主が会話で許可しても止めた（2026-10-18 実測、deep-latest/cloud-probe.md）
- 接続していないリポジトリへの API・clone・push は proxy が拒否する。exchange の Actions・公開範囲・ルールセットの変更も proxy が 403（同上の手で始めたセッションでの実測）
- ただしセッションには add_repo があり、スケジュール済みタスクの中で、保存したプロンプトからの依頼で承認なしに `add_repo(iroha924/dev-claude, access=push)` が通った（2026-10-18 実測）。Claude GitHub App を入れたリポジトリには、セッションが自分で付け足して読み、main 以外へ push できる
- クラウドは持ち主と同じ GitHub ユーザーとして動く。GitHub の上で持ち主とクラウドの操作を見分けられない（https://code.claude.com/docs/en/routines "Anything a routine does through your connected GitHub identity ... appears as you"）
- PR 必須は承認を必須にしない。今の dev-claude の CI は PR 側のコードを GitHub のランナーで動かし、ランナーは外へ出られる（Codex が GitHub のドキュメントで確認。攻撃は流していない）
- environment の secret は deployment branch policy を満たす job にだけ渡る（GitHub のドキュメント、Codex が確認）
- /fire には冪等キーが無い。GitHub の schedule は遅れも落ちもする。Actions は既定で並行に動く（Codex が確認）
- 各リポジトリの状態（2026-10-18）: repo レベルの Actions secret はどれにも無い。workflow の既定の権限は全部 read、dev-claude だけ can_approve_pull_request_reviews が true。sphica の environment npm-release は承認者が持ち主・v* のタグだけ・secret なし
- digest の 1 塊（25 件）をタスクで書かせると 57 秒、検査の違反 0 件。既定のモデルは Sonnet 5.5（2026-10-18 実測）
- 未検証: 1 回の実行の時間の上限、1 日の回数の上限、merge の API がクラウドから通るか（受け入れた危険の観測として S11 で記録する）
- 補完の前提: anthropic.com/news/projects の lastmod は 2024-09-10、claude.com の記事とドキュメントの一覧には日付が無く、claude.com の 412・anthropic.com の 182・ヘルプの 241 ページは本文をまだ取っていない（T03 の記録）

## 方針

### リポジトリの役割

- deep-latest-control（新しい private。Claude GitHub App を入れない）: 制御のコード（fetch・digest・result・audit・store・candidates・control とテンプレート・手順書・sources.json）、制御の workflow、environment `deep-latest` の secret（制御用 GitHub App の秘密鍵、/fire の token）。workflow はこのリポジトリの main のコードだけを動かし、ほかのリポジトリのコードを checkout しない。持ち主は手元からだけ保守する
- deep-latest-sources（private）: 取得物・run の状態・索引・digest の写し、既読・監査を終えた位置・全体の突き合わせの日・既知の提案 ID の記録元。main は制御用 App だけが更新する。Actions は無効
- deep-latest-exchange（private）: 制御が入力を `in/<run_id>/<段階>/<プロジェクト>/` のブランチに置き、クラウドが出力を `out/<run_id>/<段階>/<プロジェクト>/<attempt_id>` のブランチに置く。Actions は無効
- dev-claude（と、後で登録する private のプロジェクト）: 制御が作る digest の PR と監査の PR の受け手。secret を置かない
- dev-claude のブランチ feat/deep-latest-cloud で作った制御のコードは、T15 で deep-latest-control へ移して dev-claude から消す

### GitHub 側

- 制御用の GitHub App（持ち主が作る）: contents・pull requests・issues の write を、deep-latest-control・deep-latest-sources・deep-latest-exchange・dev-claude（と登録したプロジェクト）に
- ルールセット:
  - dev-claude・dev-codex の main: PR 必須、必須チェック（test は GitHub Actions を送信元に固定）、force push と削除の禁止、bypass なし
  - dev-claude と登録したプロジェクトの `deep-latest/**`: 作成・更新・削除を制御用 App だけに許す（クラウドが持ち主の名義で、検査した PR の head を書き換えられない）
  - deep-latest-sources の main: Restrict updates の bypass を制御用 App だけ、force push と削除の禁止は全員
  - deep-latest-exchange: main は force push と削除の禁止、`in/**` は作成・更新を制御用 App だけ
  - 4 つの private とコントロールのタグ: 作成・更新・削除を制御用 App だけ
- deep-latest-sources と deep-latest-exchange の Actions は無効。dev-claude の can_approve_pull_request_reviews は false
- OIDC を受け入れる外部の設定（npm の trusted publishing など）が、App を入れた 4 つのリポジトリを許していないことを確かめる
- Claude GitHub App は deep-latest-control に入れない。入れ先と接続方式・deep-latest の環境・connectors・network secrets を増やすと add_repo で届く範囲も増えることを README に運用の前提として書く

### 制御（deep-latest-control の deep-latest-control.yml）

- 起動は schedule（毎時と、月曜 00:00 UTC）と入力の無い workflow_dispatch だけ。concurrency group `deep-latest-control`、cancel-in-progress: false。secret を使う job は environment `deep-latest`（deployment branch policy は main だけ）
- artifact とキャッシュを使わない。状態は sources/main だけ
- run の状態は sources の `runs/<run_id>/state.json`。段階: fetched → input_fixed → digest_fired → digest_output → digest_checked → digest_published → sources_recorded → audit_fired（プロジェクトごと）→ audit_output → audit_checked → audit_published。試行は (run_id, 段階, プロジェクト, attempt_id) で /fire の前に記録し、応答が分からなければ「起動不明」としてその attempt のブランチを期限まで待つ。再送は段階ごとに 2 回まで。未完了の run を古い順に処理する
- 入力の固定: run_id・取得の commit SHA・基準 snapshot の tree SHA・入力ファイルの hash を `runs/<run_id>/manifest.json` に記録し、検査は sources の写しに対して行う
- 出力の受け取り: ブランチの commit SHA で固定して読む。run_id・段階・プロジェクト・attempt_id・入力 hash が合わなければ拒む。検査を通った最初の出力の SHA を採用し、ほかは使わない
- 既読を進めるときは snapshots/ の tree SHA が manifest の基準と同じことを確かめ、違えば比べ直す。古い run は新しい snapshot を上書きしない
- 入力を置く前に exchange が private で Actions が無効なことを API で確かめ、違えば止めて issue
- 制御が作った PR の番号・bot のユーザー ID・ブランチ・検査済みの SHA を state に記録し、照合できる PR だけを自分の PR として扱う
- 各段の期限を超えたら dev-claude に issue

### 取得と候補

- fetch.py を流用（T02・T12 の修正を含む）。候補の ID に本文の hash の頭 12 桁を足す。unprocessed と gate に届かなかった run の候補を戻す。期限の来ていない廃止を引き継ぐ（T03・T13 で作った candidates.py）
- 移行の最初の run だけ、補完を行う（日付つきの項目は直近 45 日、追跡のページは本文をまだ取っていないものと lastmod が直近 45 日のもの。45 日の判定は層 1 が本文の日付で行う）
- releases は Actions の GITHUB_TOKEN で REST を読む

### クラウドのタスク

- 2 本（digest、監査）。接続は exchange だけ、環境はネットワーク None で WebFetch を止める環境変数、connectors と network secrets は無し
- 保存するプロンプトは「/fire の text の run_id・段階・プロジェクト・attempt_id に当たる in/ の手順書と入力を読み、指定の out/ ブランチに書いて終える」だけ。手順書の本体は制御が毎回 in/ に置く
- 監査の出力は判断の JSON と、変えたいファイルの全文だけ

### 出力の検査と公開

- digest: digest.validate（第三者だけの出典、importance、本文の無い候補を含む）、HTML、dev-claude への PR、sources への記録
- 監査: 書く前にパスを検査する（相対で正規化済み、`..`・絶対パス・`.git` を含まない、基準のコピーで symlink を通らない、重複なし、件数と大きさが上限内）。.git の無い基準のコピーへ当てて audit.check（許すものだけを数える形）を掛け、同じ固定したデータで PR にする。公開の前に対象の main の SHA が変わっていたら比べ直す。config.json は対象の main の承認済み hash のものだけ。public のリポジトリの登録は拒む
- result.md は制御が組み立てる。機械向けの記録の節は表示のためだけに書き、読まない。採否は対象の main の結果ファイルから、sources にある既知の提案 ID の節の「採否」の行だけを読む

### 実測（S1 と S11）

- probe-record は「通った / 規則で拒否 / 判定できない」の 3 つに分け、拒否の理由の文面で判定する。T01 の合格は使わない
- S11 で測る: add_repo で付けた dev-claude の main と `deep-latest/**` への push がルールセットで拒否、sources の main への push が拒否、add_repo で付けた deep-latest-control と dev-com と sphica に資格情報が付かない、deep-latest-control の別のブランチの job が environment の branch policy で開始前に拒否され、main の job では試しの secret が「ある」（値は出さない）、制御用 App の正常の操作が通る、merge の API の結果（受け入れた危険の観測）

### 流用と削除

- 流用: fetch.py、digest.py、digest_template.html、vendor/、result.py、audit.py、store.py、candidates.py、sources.json、routine.py の持ち越し・公開の再開・記録の組み立て（制御へ移す）
- 削除: srt-*.json、package.json と package-lock.json、launchd、routine.py、dev-claude の deep-latest/ の制御のコード（deep-latest-control へ移した後）

## 採った案と棄却した案

- 採用: 制御を GitHub Actions、判断と文章をクラウドのタスクに分ける。棄却: クラウドの Claude が取得から PR まで全部（Web 由来の文章を読むセッションが push と既読を握る）
- 採用: 制御のコードと secret を、Claude GitHub App を入れない deep-latest-control に置く（Codex の C12）。棄却: dev-claude の main 限定の environment に置く（受け入れた危険の merge で悪い workflow が main に入れば secret を取られる）
- 採用: クラウドで、残りの危険を明記して受け入れる（持ち主の決定）。棄却: App を exchange だけにする（他のリポジトリでクラウドを使えない）、ローカルに戻す（PC が要る）
- 採用: 採否は対象の main の結果ファイルの既知の ID の行だけ、既読の記録元は sources/main（Codex の C6・C13）。棄却: PR の中の結果ファイルや閉じた PR から読む（持ち主とクラウドを見分けられない、既読を merge で動かせる）
- 採用: 段階の連結を状態と /fire で行い、毎時の cron で進める。棄却: タスクごとの固定の時刻
- 採用: result.md を制御が組み立てる。棄却: クラウドの Claude が結果ファイルまで書く
- 採用: 既存の履歴を残し、移行の回で補完する。棄却: 基準を捨てて作り直す
- 採用: GitHub Pro でルールセット。棄却: 対象を public にする

## 手順

- S1: クラウドでの最初の実測（済み。T01）
- S2: GitHub 側の準備（deep-latest-control と制御用 App と secret、ルールセット、Actions の無効化、OIDC の確認）
- S3: 制御の状態の仕組み（state.json・試行・直列化・比べ直し・未完了の run の順・期限と issue・制御の PR の記録）
- S4: 取得と候補の移行（済み。T02・T03・T12・T13）
- S5: exchange の入出力（入力の固定と hash、出力の SHA の固定、パスの検査、exchange の設定の確認）
- S6: digest の段（手順書、検査、HTML、PR、sources への記録）
- S7: 監査の段（手順書、基準のコピーへの適用、audit.check、result.md の組み立て、main の既知の ID の採否、PR、public の登録の拒否）
- S8: 制御の workflow と、クラウドのタスクの作成の手順と、運用の前提（README）
- S9: ローカルの仕組みの削除
- S10: 移行の最初の run を流し、digest と dev-claude の監査の PR まで通す
- S11: 新しい前提での実測（probe-record の 3 つの判定と、上の「実測」の項目）
- S12: 制御のコードを deep-latest-control へ移し、dev-claude から消す

## 完了条件

- A1: `python3 tests/test_install.py` → OK（dev-claude と deep-latest-control の両方で。偽の出力、入力の改変、別の run と attempt への回答、パスの検査、各段の途中からの再開、比べ直し、public の登録の拒否、既知の ID 以外の採否を読まない、のテストを含む）
- A2: `python3 control.py probe-record` → S11 の項目がすべて期待どおり（規則で拒否されるべきものは理由の文面つきで「規則で拒否」、正常の操作は「通った」）で終了コード 0。merge の API の結果が記録されている
- A3: `python3 control.py check-rulesets` → 方針の「ルールセット」のとおりの主体と範囲で、終了コード 0
- A4: `gh workflow run deep-latest-control.yml -R iroha924/deep-latest-control` を段階が進むまで繰り返し、`python3 control.py status` → その run が sources_recorded まで進み、dev-claude の digest の PR の URL が出る
- A5: `python3 control.py status` → 同じ run で dev-claude の audit_published と監査の PR の URL が出て、`gh pr checks <番号> -R iroha924/dev-claude` が pass
- A6: `python3 control.py find-feature <run_id> projects-redesigned` → Projects の 3 つの URL のどれかを出典に持つ機能が 1 件以上
- A7: `git -C ~/Projects/dev-claude ls-files deep-latest` → 何も出ない

## リスク

- S11 で、守るはずの操作（main・deep-latest/**・sources/main・deep-latest-control・secret）が通る → secret を使う段を動かさずに止め、構成を持ち主と見直す
- 受け入れた危険が実際に起きる（private の中身の外への送信、勝手な PR や merge）→ 持ち主の監視で見つける。README に、deep-latest の PR は制御用 App の bot が作ったものだけを merge すること、見慣れない PR やブランチを見たら App の入れ先を絞ることを書く
- research preview の変更・利用上限・/fire の形の変更 → 期限の超過を issue で知らせ、run は未完了のまま次の時に続きから。Run now で手で起動できる手順を README に置く
- 制御のコードを 2 つのリポジトリで持つ期間がある（S12 まで）→ S12 で dev-claude から消し、テストも移す

## 未解決

なし

## 変更履歴
2026-10-18 / 前提に S1 の実測と add_repo を足した / T01 の結果 / Go 不要（方針の C15 のとおり App を exchange だけに絞る）
2026-10-18 / 移行の回の補完の対象に「本文をまだ取っていない追跡のページ」を足し、45 日の判定を層 1 が本文の日付で行うことにした / lastmod では Projects の 3 つの URL のどれも拾えないと実データで分かった（T03 の記録）/ Go 不要（補完の範囲の内側の直し）
2026-10-18 / 前提の崩れに合わせて書き直した: add_repo で App を入れた private に届く、持ち主とクラウドを見分けられない、CI 経由の外への送信。制御を deep-latest-control へ分け、残りの危険を持ち主の決定として明記し、採否を対象の main から、既読の記録元を sources/main に寄せ、実測を S11 でやり直す / add_repo の実測と Codex との 3 往復（session 01a14f4b、no_major_open: true）/ Go が要る（リポジトリが増える、採否の書き方が変わる、受け入れる危険を明記する）
2026-10-19 / ルールセットからタグの保護を外した / proxy がタグの push を拒み（S1 の実測）、workflow の既定の権限は読み取りだけで、持ち主の「固くしすぎない」方針のため / Go 不要（守りの範囲を持ち主の方針に合わせた）
