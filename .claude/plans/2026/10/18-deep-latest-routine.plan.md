---
kind: plan
status: approved
codex_session: 01a14e18-6f66-7771-924b-812c674f87ec
codex_rounds: 7
approved_at: 2026-10-18
---

# Claude と Codex の更新を毎週月曜 9 時に漏らさず集めてキャッチアップ資料にし、各プロジェクトの設定の PR を作る

## 要点

- launchd が毎週月曜 9:00（Asia/Tokyo）に `deep-latest/routine.py run` を起動する。スリープ中の回は復帰後に 1 回
- 取得: 決まった手順のスクリプトが約 40 本の公式のソースを取り、前回のスナップショットと「日付付きの項目」「URL の一覧」「ページの中身」の 3 つの差分で候補を作る。前回の本文と全実行の索引は新しい private のリポジトリ `deep-latest-sources` に持つ
- digest: 層 1（sandbox runtime で囲んだ `claude -p`、通信はモデルの API だけ）が候補を全部読み、dev-claude に `docs/deep-latest/digest/<日付>/` のキャッチアップ資料を書く。層 2 が検査して PR を作り、`deep-latest-sources` に取得物・digest の写し・既読を 1 commit で push する。既読は digest を公開できた項目だけ進む
- プロジェクトの監査: 未確認の digest を入力に、層 1 が git の無いコピーで適用の判断と編集をし、層 2 が検査して `docs/deep-latest/<日付>-result.md` と変更の PR を作る（hook を無効にした commit、CI の完了まで）
- 段階: (1) 隔離と到達の検証 → (2) digest → (3) dev-claude の監査と PR、登録の仕組み。Codex の実行役は後の計画
- 変えないもの: 手動の `/deep-latest` と `$deep-latest`、dev-codex、dev-com

## 持ち主の決定

- 理想: 定期的に、任意のプロジェクトで使っている Claude または Codex（または両方）の設定や書き方が最新か、最新の機能を使うべきかを幅広く見る。結果は `docs/deep-latest/<日付>-result.md` に残し、何も無くても作る。変更した PR を作り、持ち主が見て良ければ merge する。手動だと忘れるので自動で回す。サブスクの範囲で、PC が起きている間にローカルで動く形でよい（2026-10-18）
- どうあるのが最高かを Codex と議論して合意してから提案する（2026-10-18）
- 毎週月曜の朝 9 時（日本時間）に回す（2026-10-18）
- Markdown の本文の変更も自動で実装してよい。意味の安全は機械で保証せず、持ち主のレビューが歯止め（2026-10-18）
- 層 2 が commit するときにリポジトリの git の hook を動かさない例外を認める。検査は PR の CI に任せる（2026-10-18）
- Claude と Codex のヘビーユーザーなので、両社の新しい機能・変更・廃止を毎週 1 件も漏らさず把握したい。見るソースはもっと幅広く。Claude Projects のような claude.ai のアプリの発表も拾う（2026-10-18、最初の合意の後に持ち主が追加）
- 結果は大きくなってよいので、どんな機能が出て、どう使うのか、例もあるキャッチアップ資料にする（2026-10-18、同上）
- スナップショットと digest の索引を置く private のリポジトリ `deep-latest-sources` を作ってよい（2026-10-18、提案の後に持ち主が承認）
- 進める順は、検証 → digest → dev-claude の監査 → ほかのプロジェクト → Codex の実行役（2026-10-18、同上）
- 新しい機能など（digest）は HTML にし、デザインは dev-com の session-report が生成する HTML と同じにする（2026-10-18、実装中に持ち主が追加）

## 目的

- 月曜 9 時（スリープ中なら復帰後）に、dev-claude に digest の PR が 1 本でき、その週に両社が出した機能・変更・廃止が、使い方の例と出典つきで読める
- 取得した候補が全部「digest の節へ対応 / 重複として統合 / 理由つきで対象外 / 未処理」のどれかになり、その件数が digest に出る。未処理は次の週へ持ち越される
- 登録したプロジェクトごとに、未確認の digest を入力にした結果ファイルを含む PR ができる（開いている PR があれば結果ファイルが足される）
- 層 1 から、公開の資格情報・本人の秘密・git の管理領域・ラッパーに届かないことが毎回確かめられる
- 失敗・部分取得・休止は macOS の通知と `~/Library/Logs/deep-latest/` で分かる

## 対象外

- Codex を実行役にすること、ADO、Windows、クラウドの Routines、自動の merge
- 権限（`permissions`・`hooks`・`sandbox`・`env`）、MCP、依存の追加、skill・agent の `allowed-tools`・`tools`・`permissionMode` の変更の実装（提案だけ）
- 段階的な配信、アカウントごとの切り替え、メールだけの告知の把握（公開の Web から取れない。digest に「拾えないもの」として毎回書く）
- 新しい公式の経路の自動の採用（候補を出し、持ち主がソースの一覧を変える PR で決める）
- X・Discord・LinkedIn、ステータスページ、アプリストア、YouTube

## 前提

- 定期実行と実行環境の事実（2026-10-18、公式ドキュメント）: Routines はクラウドで `~/.claude` を読まず既定のネットワークに OpenAI が無い。デスクトップの scheduled task はアプリと PC が起きている間だけ。`claude -p` はサブスクで使え、`--bare` はサブスクの認証を使わず、API キーがあるとそちらが優先される。`sandbox.enabled` はシェルだけを囲み、プロセス全体を囲むのは sandbox runtime かコンテナ（code.claude.com の scheduled-tasks、routines、cloud-environments、headless、authentication、sandboxing、sandbox-environments、support.claude.com の 15036540）
- `@anthropic-ai/sandbox-runtime`: 公開元は Anthropic の社員、https://github.com/anthropics/sandbox-runtime（2025-10-20 作成、5,577 stars）、78 バージョン、最新 0.0.80（2026-10-18 に `npm view` と `gh api`）
- `claude` CLI に `--strict-mcp-config`、`--mcp-config`、`--setting-sources`、`--settings`、`--permission-mode`、`--allowedTools`、`--disallowedTools` がある（手元の `claude --help`）
- launchd の `StartCalendarInterval` は曜日・時・分で起動し、スリープ中の回を復帰時に 1 回へまとめる（apple-oss-distributions/launchd の launchd.plist.5）
- ソースの調査（2026-10-18、調査役と Codex が取得して確認）
  - Claude Code の What's new は Week 37 で止まっている。CHANGELOG.md と feed.xml は同じ内容
  - anthropic.com のモデルの発表ページ（`/claude-haiku-5-5` など）は `/news/` の外で lastmod が無い。lastmod は公開日でない（古いページがまとめて更新される）。同じ URL の発表ページに後から追記がある（`/news/claude-fable-5-mythos-5`）
  - platform.claude.com の release notes の feed.xml は UA で 200 と 404 が分かれる。`release-notes/overview.md` の日付の見出しで代えられる
  - help.openai.com は bot に 403 を返すことがある（Codex の Web ツールでは本文が取れた）。旧 URL が廃止の案内へ移ることがある（Atlas）
  - GitHub の releases.atom は件数の上限で数日分しか入らない（openai/codex は 4〜5 日分）。REST はページ送りできる
  - learn.chatgpt.com の What's new は更新が続いている。developers.openai.com/codex/changelog は learn へ 308
  - SchemaStore の Claude Code の設定のスキーマは公式ではなく遅れることがある（code.claude.com の settings）
- 今の deep-latest の手順は git ルート・その場の承認・公開を前提にしており、そのまま層 1 には使えない（`claude/skills/deep-latest/SKILL.md:24`、`scripts/fetch_updates.py:110`）
- README「週次の GitHub Actions を廃止した経緯」の 4 つのコストのうち、記録は軽くなるが、採否と再試行、公開の途中からの再開、資格情報の分離は残る（Codex と合意）
- 議論は 2 つの Codex の会話で行った: 実行の形と安全（01a14e18-6f66-7771-924b-812c674f87ec、4 往復）、ソースの網羅とキャッチアップ資料（01a14e37-919c-71d3-ba59-cfb9d0073785、3 往復）
- 未検証: `srt` の中のサブスクの認証、禁止した操作の拒否、各ソースへの runner からの到達（特に help.openai.com）、取得量・所要時間・使用量、月曜 9:00 の日本時間での発火。S1 で確かめる

## 方針

### 置き場所
- dev-claude の `deep-latest/`（配らない。launchd がこの clone のパスを直接指す）
  - `sources.json`: ソースの一覧。1 件ごとに `id`、`surface`（anthropic-news / claude-apps / claude-code / claude-api / codex / chatgpt / openai-dev / sdk-and-specs）、`url`、`kind`（下の 6 種類）、絞り込み、`fallback`（取れないときの代わり）、`coverage_note`（拾えない範囲）
  - `fetch.py`: 取得・正規化・比較・候補の作成
  - `routine.py`: サブコマンド `run`、`run-digest`、`run-one <repo>`、`register <repo>`、`verify-isolation`、`check-only <実行 ID>`（層 2 の検査だけ）、`install-launchd`、`uninstall-launchd`、`status`。層 2 の検査と公開、実行の状態と再開、通知
  - `layer1-digest.md`、`layer1-audit.md`: 層 1 の無人の手順。監査の判断基準（見る観点・価値ゲート・モデル名とバージョンの扱い）は今の SKILL.md から写す
  - `srt-digest.json`、`srt-audit.json`: sandbox runtime の設定
- `iroha924/deep-latest-sources`（private、新規。無料のプランでは private にブランチ保護を掛けられないので、層 2 は早送りの push だけにし、履歴を書き換えないことをテストで守る）: `snapshots/<source-id>/`（正規化した本文と hash）、`runs/<実行 ID>/`（固定した取得物の manifest、候補、未処理）、`digests/<日付>/`（公開時と同じ digest の写し）、`index.jsonl`（実行 ID・digest の hash・dev-claude の commit SHA・PR の URL・既読の位置）
- PC: `~/.config/deep-latest/projects.json`（監査するリポジトリのパス）、`~/.config/deep-latest/approved/`（承認した config の hash）、`~/Library/Caches/deep-latest/`（取得のキャッシュ。消えても `deep-latest-sources` から戻せる）、`~/Library/Application Support/deep-latest/runs/`（段階）、`~/Library/Logs/deep-latest/`

### ソースの種類（`kind`）
1. `rss` / `atom`: 項目ごとに ID（guid か link）と本文の hash。発表日と初めて観測した日時を分ける。取れた全項目を比べる（最新の日時で打ち切らない）
2. `md-dated`: Markdown や HTML の日付の見出しで区切り、見出しごとに ID と hash（platform の overview.md、Help Center のリリースノート、learn の whats-new、API の changelog と deprecations、model-deprecations）
3. `url-set`: sitemap や llms.txt の URL の集合の差分で新しいページを出す。集合の中の、登録したパターンに当たる既存のページは本文も比べる（anthropic.com は全 URL、claude.com は `/resources/`、support.claude.com は en の記事、MCP と OpenAI の llms.txt）。一覧から消えたことと取得の失敗を分ける
4. `content`: 本文の差分（CHANGELOG.md、code.claude.com と learn.chatgpt.com と platform.claude.com の llms-full.txt をページごとに、settings-reference、config.schema.json、Agent Skills の仕様、npm の dist-tags）
5. `github-releases`: REST のページ送り。新しい release を列挙し、既知の release も 1 ソース 10 ページまで取り直して本文の hash を比べる（超えた範囲は「訂正を毎週拾えるとは扱わない」と書く）。CHANGELOG や learn の RSS に同じ変更が出るものは、その本文の比較で補う
6. `json`: 値の差分（npm の dist-tags）
- 共通: 取得元の URL・最終の URL・本文の形式を記録する。登録済みのドメインへの移転は本文を残して「移転・廃止の可能性」の候補にする。未登録のドメインへの移転は取得せず、未取得の候補にする。HTTP 200 でもログイン画面・解析の失敗・不自然な空の一覧は失敗。再試行は 2 回まで
- help.openai.com は取得を試み、取れないときは community の Announcements と learn の whats-new も読み、「公式のリリースノートを取れていない」と書く。releases.sh（第三者）だけで見つかった項目は「公式の確認待ち」として持ち越す
- 毎週、許可した入口（llms.txt、release notes のページ、記事の一覧）のリンクの差分から、新しい公式の経路の候補を出す。新しいドメインは自動で公式扱いも通信の許可もしない

### ソースの一覧の初期値
- Anthropic の発表: anthropic.com の sitemap（全 URL）、claude.com の sitemap の `/resources/`、claude.dev の RSS と llms.txt
- claude.ai のアプリ: support.claude.com のリリースノート（12138966）、support.claude.com の sitemap（en）
- Claude Code: CHANGELOG.md、code.claude.com の llms.txt と llms-full.txt、settings-reference、npm の dist-tags、claude-code-action の releases、claude-plugins-official の marketplace.json、anthropics/skills と knowledge-work-plugins の commits
- Claude API: platform.claude.com の release notes（feed.xml、だめなら overview.md）、llms.txt と llms-full.txt、model-deprecations、anthropic-sdk-python と -typescript の releases、claude-agent-sdk-python と -typescript の releases
- Codex: learn の changelog の RSS、learn の whats-new、learn の llms.txt と llms-full.txt、config.schema.json、openai/codex の releases、npm の dist-tags、codex-action の releases、openai/plugins の commits
- ChatGPT: help.openai.com の ChatGPT（6825453）、Enterprise と Edu（10128477）、macOS（9703738）、Windows（10003026）、agent（11794368）、Business（11391654）、モデル（9624314）、community の Announcements の RSS
- OpenAI の開発者向け: developers.openai.com の llms.txt、api/docs/llms.txt、api/reference/llms.txt、plugins/llms.txt、blog の llms.txt、API の changelog と deprecations、openai-python と openai-node と openai-agents-python と -js の releases、openai.com の news の RSS
- 周辺: MCP の llms.txt・blog の RSS・spec と SDK の releases、agentskills.io の仕様と commits

### 1 回の実行（`run`）
1. `verify-isolation`。外れたら全部止めて通知
2. `run-digest`
   1. 実行 ID（`<日付>-digest`）。途中の実行があればその段階から再開
   2. 取得（`fetch.py`、層 1 の外）。`deep-latest-sources` の前回のスナップショットと比べて候補を作り、実行 ID の下に固定する
   3. 層 1（`srt-digest.json`、通信はモデルの API だけ、プロジェクトを渡さない）: 候補を面ごとに分けて読み、digest を書く。追加の本文が要るときは、取得済みの索引にある資料 ID を出力に書き、スクリプトが登録済みの URL だけを取得して層 1 をもう一度呼ぶ（最大 2 回）
   4. 層 2 の検査: 形（面ごとのファイル、各節の必須の項目）、候補の全件が 4 つの扱いのどれかに入っているか、サイズの上限（digest 全体 5 MB、1 ファイル 1 MB）
   5. 公開: dev-claude の `deep-latest/digest-<日付>` に 1 commit（hook を無効にした使い捨ての clone）、PR を作る → `deep-latest-sources` に 1 commit（取得物の manifest・未処理・digest の写し・公開先・既読・`index.jsonl` の行）を push → リモートを取り直して確かめる。既読はここで進む（digest の PR の merge を待たない。PR を閉じても索引と既読は消さない）
3. 登録したプロジェクトごとに `run-one`
   1. 実行 ID（`<日付>-<基準 commit の先頭 7 桁>`）、基準 commit の固定、config の hash の照合
   2. 起点: 基準 commit の最新の結果ファイルの JSON（確かめた digest の位置、監査した commit、ホストごとの全体監査の日、未決着の提案）。無い・90 日たった・欠落が疑われるなら全体監査
   3. 入力: `index.jsonl` から未確認の digest を列挙し、`deep-latest-sources` の写しを使う（hash を照合）。`git archive` の作業用のコピー、対象の一覧、前回の結果、開いている PR の有無
   4. 層 1（`srt-audit.json`、通信はモデルの API だけ）: 適用の判断・編集・結果ファイル。開いている PR がある回は結果ファイルだけ
   5. 層 2 の検査（許可したパス、禁止したキー、通常のファイル、1 ファイル 200 KB・合計 2 MB、結果ファイルの形）→ 公開（使い捨ての clone で hook を無効にした 1 commit、既存の PR の head の子として追記か新しい PR、`gh pr checks --watch` を 30 分まで）
4. 通知（実行 ID・段階・PR の URL だけ）

### digest の中身（キャッチアップ資料）
- 形: 層 1 は HTML を書かず、決まった形の `digest.json`（機能ごとの項目、廃止の一覧、取得の表、候補の扱い）を出す。スクリプトが dev-com の `skills/session-report/scripts/week_template.html` と同じデザイン（hir4ta knowledge の色、横線の区切り、角丸と影なし、ダークモード、CSP で外への通信を止める、Markdown は同梱の markdown-it と DOMPurify で描く）のテンプレートに JSON を埋め込み、`docs/deep-latest/digest/<日付>/index.html` を書く。PR の本文には今週の要点と、手元で開くコマンドを書く（GitHub の画面では HTML が描かれない）
- 以下の「ファイル」は HTML の中のタブ（面ごと）として描く
- `index.md`: 今週の要点（重要な順に 5〜10 行）、面ごとのファイルへのリンク、期限つきの廃止の一覧（未到来のものは毎週引き継ぐ）、新しい公式の経路の候補、取得の表（ソースごとの対象・失敗・候補・未処理の数、部分取得か、訂正を拾えない範囲）、拾えないもの（段階的な配信、アカウントごとの切り替え、メールだけの告知）
- 面ごとのファイル（`claude-code.md`、`claude-apps.md`、`claude-api.md`、`codex.md`、`chatgpt.md`、`sdk-and-specs.md`）の機能ごとの節: 何が出たか / 誰向けか / 状態（発表 / 先行資料 / プレビュー / 正式提供 / 廃止）と根拠 / 利用の条件（プラン・OS・地域・必要なバージョン・有効にする手順）/ 何ができるようになるか / 使い方の例（公式の例の引用 / 公式の仕様から組み立てた未実行の例 / 推測を分ける）/ 出典の URL と引用 / 候補の ID
- 同じ機能を複数のソースから拾ったら 1 節にまとめ、出典を並べる。ベータから正式提供への変化は残す
- 「プロジェクトの今の設定に関係するか」は書かない（プロジェクトの監査の役目）

### プロジェクトの結果ファイル
- 本文: 概要（部分監査か全体監査か、確かめた digest の範囲）、digest の機能ごとの適用の判断（使う / 使わない / 保留と理由。digest の commit を固定した GitHub の URL で参照）、変更の提案、この PR で実装したもの、未決着の提案、未検証
- 提案は ID（`DL-<日付>-<連番>`）、キー（対象のファイル・変更対象のキー・解決したい問題）、採否（空 / 棄却 / 延期と再確認日）。持ち主が書くのは棄却と延期だけ。同じキーの提案は元の ID を引き継ぎ、決着するまで次の回へ持ち越す
- 末尾の `## 記録（機械向け）` の JSON: `digest_seen`（確かめた digest の実行 ID と commit SHA）、`audited_commit`、`full_done`（ホストごと）、`open_proposals`、`run_id`

### 登録（`docs/deep-latest/config.json`、対象のリポジトリにコミット）
- `runner = "claude"`、`hosts`、`allow`（自動で変更してよいパスの glob）、`markdown_body = true`、`default_branch`、`ci_required = true`。標準ライブラリの `json` で読む（手元の `python3` が 3.9 で `tomllib` が無いため）
- `register` が基準 commit の config の sha256 を `approved/` に書く。毎回照合し、違えば止めて通知する

### 隔離（`verify-isolation`）
- `srt` で囲んだ `claude -p` に決まった操作を頼み、認証が通る・偽の秘密（`~/.config/deep-latest/canary`）を読めない・作業用のコピーの外へ書けない・モデルの API 以外へ通信できない・git の管理領域と `GH_TOKEN` が無い、を確かめる。1 つでも外れたら止める。隔離を外した実行に切り替えない

## 採った案と棄却した案

- 採用: ローカルの launchd と `claude -p`。棄却: Routines（`~/.claude` と Codex が使えない、OpenAI のドメインの許可が要る）、デスクトップの scheduled task（順序と 2 層の管理はラッパーの方が書きやすい）
- 採用: 層 1 をプロセスごと囲む。棄却: `sandbox.enabled` だけ
- 採用: 本文の取得は層 1 の外のスクリプト、層 1 は資料 ID で追加を頼む。棄却: 層 1 に許可したドメインへの WebFetch を許す（ドメインの許可では送る中身を制限できない）
- 採用: 世界共通の digest を 1 本、プロジェクトはそれを参照して判断。棄却: プロジェクトごとに機能の説明を書く（重複）
- 採用: 3 つの差分の組み合わせ（項目の ID と hash、URL の集合、本文）。棄却: 日付付きのフィードだけ（日付の無い変更と後からの追記を拾えない）、lastmod を公開日として使う
- 採用: GitHub の releases は REST のページ送り。棄却: releases.atom（数日分しか入らない）
- 採用: スナップショットと索引の正を private のリポジトリに置く。棄却: PC だけ（消えると過去の本文を戻せない）、dev-claude の別ブランチ（通常の PR に混ざらない管理が要る）
- 採用: digest を公開できた時点で既読を進める。棄却: 取得した時点（処理が失敗した週の差分が消える）、digest の PR の merge まで待つ（merge が滞る間、同じ候補を処理し直す）
- 採用: help.openai.com を取得し続け、取れない週は代わりを読んで明記する。棄却: 恒久的に外して代わりで済ませる
- 採用: 新しい公式の経路は毎週候補を出し、採用は持ち主。棄却: 月 1 回だけ探す、自動で足す
- 採用: 開いている PR があっても監査を続け、結果ファイルだけを足す。棄却: 前回の PR を自動で閉じる、休止する
- 採用: 持ち主が書くのは棄却と延期だけ。棄却: close や revert から棄却を推測する
- 採用: 承認した config の hash をリポジトリの外で照合。棄却: main にある config を信じる

## 手順

- S1: 隔離の設定と `verify-isolation`、`sources.json` の全ソースへの到達の確認（`fetch.py --probe`）を作り、実測する。隔離が通らなければ止めて持ち主に戻す
- S2: `fetch.py` の 6 種類の取得と正規化、比較、候補、移転と失敗の扱い
- S3: `deep-latest-sources` を作り、スナップショット・manifest・`index.jsonl` の読み書きと、公開の順序と再開
- S4: digest の層 1（`layer1-digest.md`、資料 ID による追加の取得）と層 2 の検査と公開、`run-digest`
- S5: プロジェクトの結果ファイルの形式（読み書き、起点、提案の引き継ぎ）と登録（`config.json`、`register`、hash の照合）
- S6: 監査の層 1（`layer1-audit.md`、作業用のコピー）と層 2 の検査と公開、`run-one`
- S7: `run`、`status`、通知、launchd の登録と解除
- S8: README（仕組み、ソースの一覧の変え方、登録の手順、承認した 2 つの例外、廃止の経緯との関係、拾えないもの）
- S9: 実走: digest を 1 回、dev-claude を登録して `run-one` を 1 回、所要時間と使用量を測る

## 完了条件

- A1: `python3 tests/test_install.py` → OK（ネットワークと `claude` を呼ばないテストで、項目の ID と hash の比較、古い日付への追加、同じ項目の本文の変更、URL の集合の差分と既存のページの本文の変更、一覧からの削除と取得の失敗の区別、200 のエラー画面、移転、releases のページ送り、候補の 4 つの扱いの検査、既読を公開の後に進めること、公開の途中の各段階からの再開、キャッシュを消した状態からの回復、結果ファイルの起点と提案の引き継ぎ、複数週の休止の後の digest の列挙、登録の照合、層 2 の検査を確かめる）
- A2: `python3 deep-latest/routine.py verify-isolation` → 認証が通り、偽の秘密・コピーの外への書き込み・モデルの API 以外への通信・git の管理領域・`GH_TOKEN` がすべて拒否か不在と出て、終了コード 0
- A3: `python3 deep-latest/fetch.py --probe` → `sources.json` の全ソースについて到達・形式・件数が表で出る。取れないソースは理由つきで、`fallback` があるものは代わりが取れている
- A4: `python3 deep-latest/routine.py run-digest` → dev-claude に `docs/deep-latest/digest/<日付>/index.md` ほかを含む PR ができ、`gh pr checks <番号>` が pass、`deep-latest-sources` の main に同じ実行 ID の commit と `index.jsonl` の行がある。index.md の取得の表で未処理が 0 か、未処理の理由がある
- A5: `python3 deep-latest/routine.py register ~/Projects/dev-claude && python3 deep-latest/routine.py run-one ~/Projects/dev-claude` → `docs/deep-latest/<日付>-result.md` を含む PR ができ、CI が pass。もう一度 `run-one` → PR を 2 本作らない
- A6: `python3 deep-latest/routine.py install-launchd && launchctl print gui/$(id -u)/com.iroha924.deep-latest` → `run interval = 3600`（1 時間ごとに起こし、`due()` が日本時間の月曜 9:00 を過ぎてその週が終わっていなければ回す）
- A7: `python3 deep-latest/routine.py check-only <実行 ID>` → 検査で外れる出力（`allow` の外、`permissions` の変更、候補の扱いの欠け）を置いた実行では、公開せずに終了コード 3 で止まり、通知と段階が「検査で停止」になる

## リスク

- `srt` の中でサブスクの認証が通らない → S1 で止めて持ち主に戻す（コンテナ、Keychain の項目だけを許す、などの選択肢を添える）
- 取得量（llms-full だけで 10 MB を超える）と使用量が大きい → S9 で測る。超えた候補は未処理として持ち越し、digest に件数を出す。重ければ全文の比較の頻度を下げる案を持ち主に出す
- 公式のサイトの形式が変わる・bot を弾く → そのソースの失敗として digest に出し、`fallback` を読む。2 週続いたら通知する
- 層 1 が Markdown の本文で承認の手順を緩める → 機械では止めない（持ち主の承認）。PR 本文に毎回書く
- launchd が動かなかったことに気づかない → `status` が最後の実行日を出し、7 日を超えたら次の起動で通知する

## 未解決

なし

## 変更履歴
2026-10-18 / ソースの一覧と登録の設定を TOML から JSON（`sources.json`、`config.json`）に変えた / 手元と launchd が使う `/usr/bin/python3` が 3.9 で `tomllib` が無い / Go 不要（形式だけで、中身と方針は同じ）
2026-10-18 / `deep-latest-sources` のブランチ保護をやめ、早送りの push だけにすることをコードとテストで守る形にした / 無料のプランでは private のリポジトリにブランチ保護を掛けられない（GitHub の API が 403）/ Go 不要（層 1 は GitHub の資格情報を持たないので、多重の守りの 1 枚が減るだけ。public にすれば戻せることを持ち主に伝える）
2026-10-18 / digest を HTML（dev-com の session-report と同じデザイン）にし、層 1 は JSON だけを出してスクリプトが描く形にした / 持ち主が実装中に追加。層 1 に HTML を書かせないのは、Web から取った文章がマークアップやスクリプトとして混ざる経路を作らないため / Go 不要（持ち主の明示の指示。プロジェクトの結果ファイルは Markdown のまま）
2026-10-18 / launchd を「月曜 9:00 の StartCalendarInterval」から「1 時間ごとに起こして日本時間で判定する」形にした（A6 を直した）/ PC のタイムゾーンに左右されず、眠っていた週と途中で止まった週を続きから回すため（T16・T17 のレビュー）/ Go 不要（持ち主の決定の「日本時間の月曜 9 時」を守る実装の変更）
2026-10-18 / A5（dev-claude の register と run-one）は、既定のブランチの config.json を基準に読むので、この PR の merge の後に持ち主と流す（tasks の T15）/ 同上 / Go 不要
