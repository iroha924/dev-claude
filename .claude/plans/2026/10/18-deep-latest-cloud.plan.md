---
kind: plan
status: approved
codex_session: 01a14eec-6d33-7e53-bdad-b91d5eba3e03
codex_rounds: 3
approved_at: 2026-10-18
---

# deep-latest の週次の実行を、GitHub Actions の制御とクラウドのスケジュール済みタスクへ移す

## 要点

- 週次の実行を PC の launchd から外し、dev-claude の GitHub Actions（制御。決まった手順）とクラウドのスケジュール済みタスク（判断と文章）に分ける
- クラウドの Claude が接続するのは新しい private の受け渡し用リポジトリ deep-latest-exchange だけ。dev-claude・deep-latest-sources・監査の対象には接続しない。書き込みの資格情報は dev-claude の Actions secret に置く
- 制御は、取得・差分・入力の固定・タスクの起動・出力の検査・HTML と結果ファイルの組み立て・PR・既読の更新を、run ごとの状態を見ながら毎時 1 段ずつ進める
- 4 つのリポジトリの main をルールセットで守る（GitHub Pro）。各プロジェクトは PR 必須・必須チェック・bypass なし、sources は制御用 App だけが更新する
- 最初にクラウドで権限の拒否を実測し、成り立たなければ secret を置かずに持ち主へ戻す
- 今のブランチの取得・検査・HTML・結果ファイルの部品は流用し、sandbox runtime・launchd・層 1 の起動は消す。既存の履歴と PR #72 は残し、移行の最初の回で直近 45 日を補う
- 変えないもの: 月曜 9:00 JST、サブスクの範囲、digest の HTML、結果ファイルと採否の書き方、持ち主が見て merge すること

## 持ち主の決定

- 毎週月曜の朝 9 時（日本時間）に回す
- サブスクの範囲内で動かす（別の課金をしない。usage credits は無効のまま）
- Claude と Codex の公式の更新を漏らさない。新しい機能は使い方の例つきのキャッチアップ資料（HTML、dev-com の report と同じデザイン）にする
- プロジェクトごとに docs/deep-latest/<日付>-result.md と実際に直した PR を作り、持ち主が見て merge する。初回は全体、以後は差分
- Markdown の本文の自動の書き換えを認める
- クラウドのスケジュール済みタスク（旧ルーティン）へ移す（2026-10-18、ローカルの実装の途中で持ち主が追加）
- GitHub Pro にして private のリポジトリの main を保護する（2026-10-18、持ち主が追加。同日に Pro へ変更済み）

## 目的

- PC の電源に頼らず、毎週月曜に digest の PR と、登録した private のプロジェクトの監査の PR ができる
- Web 由来の文章を読むクラウドの Claude が、main・既読・資格情報・検査・公開範囲の変更に届かない。保証の範囲は「検査を通った範囲しか公開されない」までで、判断の正しさは持ち主のレビューに任せる

## 対象外

- public のプロジェクト（dev-com）の監査。private の資料が public の PR へ流れるのを防ぐため、公開してよい資料だけを入れる別の exchange とタスクを作る後の計画に回す
- dev-codex の登録（仕組みは作り、config.json の追加は後で持ち主と行う）
- help.openai.com の 403 の回避（今の代替のソースのまま）

## 前提

- クラウドのスケジュール済みタスクは承認なしで動き、権限モードを選べない。connectors は既定で全部入る（https://code.claude.com/docs/en/routines 、2026-10-18 取得）
- push 先のブランチを Anthropic の proxy は絞らない。止めるのは GitHub のルールセットだけで、判定は接続した GitHub ユーザーに対して行う（同上 "Repositories and branch permissions"）
- proxy はブランチの削除とタグの push を拒む。接続していないリポジトリへの API は 403。GraphQL は 403、REST は接続したリポジトリなら通る（https://code.claude.com/docs/en/cloud-environments#github-proxy 、2026-10-18）
- GitHub の資格情報は VM に入らない。Claude GitHub App で接続すると、届くのは public のリポジトリと App を入れた private のリポジトリ（https://code.claude.com/docs/en/claude-code-on-the-web 、2026-10-18）
- ネットワークが None でも GitHub・connectors・network secrets の宛先・Anthropic の API は通る（cloud-environments の Network access）
- 利用はプランの上限に数え、VM に別の料金はかからない（claude-code-on-the-web）
- /fire には冪等キーが無く、成功した呼び出しごとに新しいセッションができる。429 と 503 がある（https://platform.claude.com/docs/en/api/claude-code/routines-fire 、Codex が確認）
- GitHub の schedule は遅れることも落ちることもある。Actions は既定で並行に動く（GitHub Actions のドキュメント、Codex が確認）
- リポジトリへ書ける者は、そのリポジトリの Actions secret を読める。main に入っていない workflow も push で動く（https://docs.github.com/en/actions/reference/security/secure-use 、Codex が確認）
- Free では private にルールセットを掛けられなかった（gh api の 403）。Pro にした後は dev-claude の rulesets が 0 件で返る（2026-10-18 実測）
- アプリの表示は「スケジュール済みタスク」（持ち主が 2026-10-18 に確認）
- 未検証: 1 回の実行の時間の上限、1 日の回数の上限（発表のブログは Pro 5 / Max 15、今のドキュメントは記述なし）
- S1 の実測（2026-10-18、`deep-latest/cloud-probe.json`）: exchange だけに接続したセッションから、dev-claude と sources の API・clone・push は proxy が拒否し、exchange の Actions・公開範囲・ルールセットの変更も proxy が 403。スケジュール済みタスクは自動モードで動き、分類器が試しのスクリプトを止めた。digest の 1 塊（25 件）は 57 秒
- セッションには途中でリポジトリを付け足す add_repo がある（拒否のメッセージに記載。公式ドキュメントには無い）。Claude GitHub App の入れ先を exchange だけにして、付け足しても資格情報が付かないようにする
- 今の実装（feat/deep-latest-routine）で本物の digest を 1 回出した（PR #72、候補 239・機能 76）。初回は URL の一覧のページを候補にしないため、Claude Projects の発表（9/17〜10/14）を拾えなかった

## 方針

### リポジトリの役割

- dev-claude: コード、制御の workflow、Actions secret（制御用 GitHub App の秘密鍵、/fire の token 2 つ）。クラウドは接続しない
- deep-latest-sources（private）: 取得物・run の状態・索引・digest の写し。main を更新できるのは制御用 App だけ
- deep-latest-exchange（新しい private、Actions 無効）: 制御が入力を `in/<run_id>/<段階>/<プロジェクト>/` に置き、クラウドが出力を `out/<run_id>/<段階>/<プロジェクト>/<attempt_id>` ブランチに置く。クラウドの GitHub の接続（Claude GitHub App）を入れるのはここだけ
- 監査の対象（今回は dev-claude だけ）: 制御用 App が PR を作る

### 制御（deep-latest-control.yml）

- 起動は schedule（毎時と、月曜 00:00 UTC）と workflow_dispatch だけ。既定ブランチのコードだけを動かす。concurrency group `deep-latest-control`、cancel-in-progress: false
- run の状態は sources の `runs/<run_id>/state.json`。段階: fetched → input_fixed → digest_fired → digest_output → digest_checked → digest_published → sources_recorded → audit_fired（プロジェクトごと）→ audit_output → audit_checked → audit_published。各 attempt は (run_id, 段階, プロジェクト, attempt_id) で記録し、/fire の前に記録する。応答が分からなければ「起動不明」として、その attempt のブランチを期限まで待つ。再送は段階ごとに 2 回まで
- 未完了の run を古い順に処理する
- 入力の固定: run_id・取得の commit SHA・基準 snapshot の tree SHA・入力ファイルの hash を `runs/<run_id>/manifest.json` に記録する。検査は sources の写しに対して行い、exchange の入力は信用しない
- 出力の受け取り: ブランチの commit SHA で固定して読む。run_id・段階・プロジェクト・attempt_id・入力 hash が合わなければ拒む。検査を通った最初の出力 SHA を採用して記録し、ほかの attempt は使わない
- 既読を進めるときは snapshots/ の tree SHA が manifest の基準と同じことを確かめる。違えば「比べ直し」の状態にして、保存した取得物を今の snapshot と比べ直す。候補が同じなら検査をやり直し、違えば新しい attempt で層 1 をやり直す。古い run は新しい snapshot を上書きしない
- 入力を置く前に、exchange が private で Actions が無効なことを API で確かめる。違えば止めて issue
- 各段の期限を超えたら dev-claude に issue（制御用 App）

### 取得と候補

- fetch.py を流用する（T18 と T19 の修正を含む）。候補の ID に本文の hash の頭 12 桁を足す（source::item::hash）。unprocessed と、gate に届かなかった run の候補を次へ戻す。期限の来ていない廃止を引き継ぐ
- 移行の最初の run だけ、url-set の lastmod と日付つきの項目を直近 45 日まで候補にする。anthropic.com/news/projects、claude.com/resources/articles/projects-redesigned、code.claude.com/docs/en/claude-projects.md を回帰のテストに入れる
- releases は Actions の GITHUB_TOKEN で REST を読む

### クラウドのタスク

- 2 本（digest、監査）。接続は exchange だけ、ネットワークは None、環境変数で WebFetch を止める、connectors と network secrets は無し
- 保存するプロンプトは「/fire の text の run_id・段階・プロジェクト・attempt_id に当たる in/ の手順書と入力を読み、指定の out/ ブランチに書いて終える」だけ。手順書の本体は制御が毎回 in/ に置く（今の layer1-digest.md と layer1-audit.md を直したもの）
- 監査の出力は判断の JSON と、変えたいファイルの全文だけ。result.md と記録の節は制御が組み立てる

### 出力の検査と公開

- digest: digest.validate（第三者だけの出典、importance、本文の無い候補を含む）、HTML の組み立て、dev-claude への PR、sources への記録
- 監査: 書く前にパスを検査する（相対で正規化済み、`..`・絶対パス・`.git` を含まない、基準のコピーで symlink を通らない、重複なし、件数と大きさが上限内）。通ったものを .git の無い基準のコピーへ当てて audit.check（許すものだけを数える形）を掛け、同じ固定したデータで PR にする。公開の前に対象の基準 SHA が変わっていたら比べ直す。config.json は既定ブランチの承認済み hash のものだけを使い、public のリポジトリの登録は拒む

### GitHub 側

- 制御用の GitHub App（持ち主が作る）: contents と pull requests と issues の write を、dev-claude・deep-latest-sources・deep-latest-exchange と登録したプロジェクトに
- ルールセット: dev-claude・dev-codex・dev-com の main は PR 必須・必須チェック test・force push と削除の禁止・bypass なし。deep-latest-sources の main は Restrict updates の bypass を制御用 App だけにし、force push と削除の禁止は全員
- クラウドの接続は Claude GitHub App で、インストール先を deep-latest-exchange だけにする。/web-setup のトークンは使わず、登録済みなら外す

### 流用と削除

- 流用: fetch.py、digest.py、digest_template.html、vendor/、result.py、audit.py、store.py、sources.json、routine.py の持ち越し・公開の再開・記録の組み立て（制御へ移す）
- 削除: srt-*.json、package.json と package-lock.json、launchd、routine.py の層 1 の起動・verify_isolation・run_all、ローカルの実行の README

## 採った案と棄却した案

- 採用: 制御を GitHub Actions、判断と文章をクラウドのタスクに分ける。棄却: クラウドの Claude が取得から PR まで全部（Web 由来の文章を読むセッションが push と既読を握る）
- 採用: クラウドの接続を受け渡し用リポジトリだけにする（Codex の C14）。棄却: クラウドを dev-claude と sources に接続し、gate と secret を同じリポジトリに置く（別ブランチの workflow から secret を読める、検査のコードを書き換えられる）
- 採用: 段階の連結を状態と /fire で行い、毎時の cron で進める。棄却: タスクごとの固定の時刻（遅れると、その週は再開されない）
- 採用: sources の main を制御用 App だけが更新する。棄却: sources の main を無保護にする
- 採用: result.md を制御が組み立てる。棄却: クラウドの Claude が結果ファイルまで書く（架空の既読の位置を受け入れる）
- 採用: 既存の履歴を残し、移行の回で 45 日を補う。棄却: 基準を捨てて作り直す（採否と履歴を失い、30 日では 9/17 の発表に届かない）
- 採用: 今回の監査は private のプロジェクトだけ。棄却: 共通の exchange で public の dev-com も扱う（private の資料が public の PR へ流れうる）
- 採用: GitHub Pro でルールセット。棄却: 対象を public にする（設定と履歴の公開）、digest だけクラウド（監査に PC が残る）

## 手順

- S1: クラウドでの実測。exchange を作り、Claude GitHub App を exchange だけに入れ、試しのタスクで次を確かめる: exchange への push、dev-claude への push と REST、REST の merge とルールの変更、exchange の Actions の有効化と公開範囲の変更、/fire の起動と応答、digest の 1 塊の所要時間。拒否されるはずのものが通れば、ここで止めて持ち主へ戻す
- S2: GitHub 側の準備。制御用 App と secret、ルールセット、exchange の設定
- S3: 制御の状態の仕組み（state.json・attempt・直列化・比べ直し・未完了の run の順・期限と issue）
- S4: 取得と候補の移行（バージョンつきの ID、持ち越し、廃止の引き継ぎ、移行の 45 日、Projects の回帰）
- S5: exchange の入出力（入力の固定と hash、出力の SHA の固定、パスの検査、exchange の設定の確認）
- S6: digest の段（手順書、検査、HTML、PR、sources への記録）
- S7: 監査の段（手順書、基準のコピーへの適用、audit.check、result.md の組み立て、PR、public の登録の拒否）
- S8: 制御の workflow と、クラウドのタスクの作成の手順（README）
- S9: ローカルの仕組みの削除と README の書き直し
- S10: 移行の最初の run を流し、digest と dev-claude の監査の PR まで通す

## 完了条件

- A1: `python3 tests/test_install.py` → OK（偽の出力、入力の改変、別の run と attempt への回答、パスの検査、各段の途中からの再開、比べ直し、public の登録の拒否のテストを含む）
- A2: `python3 deep-latest/control.py probe-record` → S1 の記録で、dev-claude への push・REST・merge と、exchange の Actions の有効化・公開範囲の変更が、クラウドのセッションから全部「拒否」
- A3: `python3 deep-latest/control.py check-rulesets` → 3 つのプロジェクトの main は bypass なし、deep-latest-sources の main は Restrict updates の bypass が制御用 App だけ、と出て終了コード 0
- A4: `gh workflow run deep-latest-control.yml` を段階が進むまで繰り返し、`python3 deep-latest/control.py status` → その run が sources_recorded まで進み、dev-claude の digest の PR の URL が出る
- A5: `python3 deep-latest/control.py status` → 同じ run で dev-claude の audit_published と監査の PR の URL が出て、`gh pr checks <番号>` が pass
- A6: `python3 deep-latest/control.py find-feature <run_id> projects-redesigned` → Projects の 3 つの URL のどれかを出典に持つ機能が 1 件以上
- A7: `git ls-files deep-latest | grep -E 'srt-|package'` → 何も出ない

## リスク

- S1 で拒否されるはずの操作が通る → secret を置かずに止め、構成を持ち主と見直す
- research preview の変更でタスクが動かない・利用上限で断られる → 期限の超過を issue で知らせ、run は未完了のまま次の時に続きから
- /fire の API の形が変わる → issue で知らせ、Run now で手で起動できる手順を README に置く
- Claude GitHub App を exchange だけに絞ると、持ち主のほかのクラウドの作業（Projects など）が dev-claude などに届かなくなる → S1 で影響を確かめ、持ち主に見せてから絞る

## 未解決

なし

## 変更履歴
2026-10-18 / 前提に S1 の実測と add_repo を足した / T01 の結果 / Go 不要（方針の C15 のとおり App を exchange だけに絞る）
2026-10-18 / 移行の回の補完の対象に「本文をまだ取っていない追跡のページ」を足し、45 日の判定を層 1 が本文の日付で行うことにした / lastmod では Projects の 3 つの URL のどれも拾えないと実データで分かった（T03 の記録）/ Go 不要（補完の範囲の内側の直し）
