---
name: claude-docs-watch
description: Claude 公式情報の週次ウォッチ。新着を検出し、要約・トリアージし、rules/skills/agents への反映を PR で提案する
---

# claude-docs-watch — 週次ウォッチ

毎週日曜 8:00 JST に新規セッションで実行される。同じ日曜 9:00 JST の `claude-docs-deep-audit` の 1 時間前に走り、その週の新着を `knowledge/` に入れてから監査に渡す。目的は 2 つ:

1. Claude 関連の公式情報の新着を検出し、要約してダッシュボードとナレッジベースに反映する
2. 新着が本リポジトリの rules/skills/agents/CLAUDE.md に影響するなら、具体的な変更を PR で提案する

新着ゼロの回は静かに終わること。無理に提案をひねり出さない。「本当に価値のある提案だけ」が絶対条件。

## 書き込み権限の区分

| 対象 | 方法 |
| --- | --- |
| `claude/scheduled-tasks/claude-docs-watch/state.json`・`history.json`、`knowledge/`、`docs/watch-<日付>.html` | main へ直接 commit & push(帳簿・蓄積と、その投影) |
| `claude/rules/` `skills/` `agents/` `hooks/` `CLAUDE.md` `settings.json` | 必ず PR。直接 push 禁止 |

`history.json` は**追記専用の全履歴**(timeline / proposals / scorecards)。エントリの削除・要約圧縮は禁止。過去の結果を後から見返せることが目的なので、古いからという理由で消さない。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. **今日の日付を JST で 1 回だけ決める**: `TODAY="$(TZ=Asia/Tokyo date +%F)"`。実行環境は UTC で、8:00 JST の時点ではまだ前日になっている。以降に日付を書き込むフィールドは**すべてこの値を使う**(`history.timeline[].date`、`proposals[].date`、`state.last_checked`、`source_health[].last_success`、`knowledge/` の「追加日」、コミットメッセージ、ブランチ名)。個別に `date` を呼ぶと UTC の前日が混ざり、ダッシュボードの「今日の新着」が空に見える
3. `claude/scheduled-tasks/claude-docs-watch/state.json`(`seen`、`backlog`、`source_health`)と `history.json`(`timeline`、`proposals`、`scorecards`)を読む

### 1. ソース巡回

各ソースの新着一覧を取得し、`state.seen` に記録がないものを新着とする。個別記事の本文はこの段階では取らない。

**既読判定**: ソースごとに次のいずれかで判定する。

| ソース種別 | 判定 |
| --- | --- |
| Platform リリースノート | `latest_date` より新しい日付は新着。`latest_date` と**同じ日付**のエントリは、`seen_on_latest_date`(その日に処理済みのエントリ見出しの配列)に無ければ新着 |
| Claude Code リリース | `latest_version` より新しいバージョンが新着 |
| その他(記事・動画) | `seen.<source>.urls` の URL 完全一致、**または** `seen.<source>.titles` の正規化タイトル一致のどちらにも当たらなければ新着 |

タイトルの正規化は「小文字化し、**Unicode の文字と数字以外**(記号・空白)を除去」した文字列同士の比較。日本語など非 ASCII のタイトルを英数字だけで絞ると全体が消えて空文字になり、以後すべての非 ASCII タイトルが既読と誤判定されるので、ASCII 英数字ではなく Unicode の字類で判定する。WebSearch 経由で URL が確認できなかった記事は `titles` 側に記録されており、後日 URL 付きで再出現しても正規化タイトルで既読と判定される(URL だけで比較すると同じ記事を新着として処理してしまう)。

新しく記録するときも同じ規則に従う。URL が確定しているものは `urls` へ、確定していないものは `titles` へ入れる(`title:` のような接頭辞を `urls` に混ぜない)。

リリースノートは 1 ページに日付付きエントリが積まれる形式で、同じ日に後からエントリが増えることがある。`latest_date` だけを進めると、その日の追加分を永久に取りこぼす。`latest_date` を更新するときは `seen_on_latest_date` をその日に処理したエントリ見出しで置き換え、`latest_date` が変わらない日は既存の配列に追記する。

※ この実行環境のプロキシは **anthropic.com / claude.com / youtube.com への直接アクセスを 403 で拒否する**(2026-07-27 確認)。それらのソースは最初から WebSearch を使うこと。platform.claude.com と github.com は WebFetch 可能。

| ソース | 取得方法 |
| --- | --- |
| Platform リリースノート | WebFetch: <https://platform.claude.com/docs/en/release-notes/overview>(このページ自体が日付付きリリースノート) |
| Claude Code リリース | WebFetch: <https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md>(日付付き見出しで構成されている) |
| Anthropic News | WebSearch(例: `site:anthropic.com/news` を今週日付で) |
| Anthropic Engineering | WebSearch(`site:anthropic.com/engineering`) |
| Claude Blog | WebSearch(`site:claude.com/blog`) |
| YouTube(Anthropic 公式) | WebSearch(`Anthropic YouTube` + 週内日付。ベストエフォート) |

**WebSearch 依存の 4 ソースは 1 クエリで済ませない。** 検索は上位 10 件程度しか返さないため、間隔が 7 日空くと、その週に出たものが結果窓から押し出されて一度も見えないまま既読にもならず、恒久的に取りこぼす。anthropic.com/news・anthropic.com/engineering・claude.com/blog・YouTube の 4 つは、素のクエリに加えて**トピック語か日付を変えたクエリをもう 1 本以上**投げ、結果を突き合わせる。

実例はどちらも 2026-08-02 の巡回で観測したもの:

- `claude.com/blog/agent-identity-access-model` は `site:claude.com/blog` の一覧には出ず、別クエリの関連リンクからしか拾えなかった
- YouTube は結果の大半が第三者チャンネルで埋まり、公式チャンネルの新着が 1 件も確認できなかった。言及のあった 2026-07-21 のフォーサイドチャットも公式動画 URL を特定できず記録できていない

**YouTube は特に効きやすい。** 公式チャンネルに絞る `site:` 相当の指定が使えず、第三者の解説動画が常に結果を占めるため、7 日分の候補が 1 クエリの窓に収まらない。チャンネル名・登壇者名・イベント名など軸を変えて投げる。ベストエフォート扱いは変えないが、「1 クエリが空だった」を「新着なし」と読み替えないこと。

WebFetch できる platform.claude.com と CHANGELOG は累積ページなのでこの問題を持たない。

**Claude Code リリースに GitHub MCP を使わないのは意図的**(`mcp__github__list_releases` の方が構造化データで扱いやすいが、採らない)。このルーティンのセッションのリポジトリスコープは `iroha924/hir4ta-developer` だけで、`anthropics/claude-code` への MCP 呼び出しは**必ず拒否される**。スコープに足せば通るようになるが、**無人で毎週動く自律エージェントに他人のリポジトリへの恒久的な API 権限を与えることになる**ため足さない。欲しいのは CHANGELOG 1 ファイルで、それは認証もスコープも要らない raw 取得で足りる。GitHub MCP は自リポジトリ(手順 2 の PR 照会、手順 6 の PR 作成)にだけ使う。

取得の成否を `source_health` に記録する(`last_success` / `last_error`)。失敗したソースはリトライ 1 回、それでも失敗なら諦めて先へ進む。WebSearch 経由の情報は一次ソースを直接確認できていないため、日付・URL が未確認の場合はその旨を要約に付記する。

### 2. 提案ステータスの更新

`history.proposals` の未解決エントリについて GitHub で現状を確認して更新する。

- `status: "open"` — マージ済みなら `"merged"`、マージされず close されたなら `"rejected"` に更新する。rejected には close 時のコメントから理由を一行で `"reason"` に記録する(これがリジェクト記憶の実体になる)
- `status: "pending"` — PR 未作成のままブランチだけがある状態。`branch` の名前で PR を検索し、見つかったら `pr_url` を埋めて `"open"` に昇格させる。見つからなければ `pending` のまま据え置く。ブランチ自体が消えていれば `"rejected"`(理由: ブランチ削除)にして決着させる
- `status: "planned"` — S 判定または監査の指摘を登録したが、ブランチも PR も作れないまま終わった状態(前回の実行が途中で落ちた)。既に `state.seen` に入っていて新着としては再検出されないので、ここで拾い直さないと永久に失われる。**今回の手順 6 の対象に加える**

  復元の仕方はエントリの出自で分かれる:

  - `source_url` があるもの(週次ウォッチ由来): その URL から本文を取り直す
  - `source_url` が空のもの(週次監査由来): `findings` に保存された指摘の要約から提案内容を再構成する。ここを見ないと監査由来の提案は毎回空振りし、3 回で棄却されて失われる

  **再構成する前に、その提案の PR が既に存在しないか確認する**。PR 作成後・帳簿更新前に落ちた場合、帳簿は `planned` のままだが PR は実在する。確認せずに再構成すると、ブランチ名の衝突回避で `-2` が付いた別ブランチに同じ内容の PR を二重に作ってしまう(リジェクト記憶は open な PR を見ないので止められない)。

  - `claude/docs-watch-*` / `claude/deep-audit-*` の open な PR とリモートブランチを検索し、タイトルまたは内容が一致するものがあれば、そのエントリは `pr_url` を埋めて `"open"`(ブランチのみなら `"pending"`)に更新して**手順 6 の対象から外す**
  - 一致するものがなければ、下記の方法で再構成して手順 6 に回す

  拾い直すたびに `attempts` を 1 増やして帳簿に書き戻す(backlog と同じ方式)。`attempts` が 3 に達したら `"rejected"`(理由: 再試行 3 回失敗)にして決着させ、通知の要点に載せる。カウンタを持たないと、新規セッションには何回目の試行か知る手段がなく「3 回」を判定できない

新着の有無に関わらず毎回実行する。新着がない回に PR がマージ・close されてもステータスが追従するようにするため。

### 3. 新着の要約とトリアージ

新着がなければこの手順は何もしない(飛ばすのではなく、対象ゼロとして進む)。

各新着の本文を取得して要約し、トリアージする。取得方法は手順 1 と同じ制約に従う:

- platform.claude.com / github.com は WebFetch で本文を取得する
- **anthropic.com / claude.com / youtube.com は WebFetch が 403 になる**ため、WebSearch で記事タイトルを検索し、検索結果のスニペットと引用元(要約記事・ミラー)から要点を集める。本文を直接読めていないので、knowledge/ に書くときは「未検証注記」欄にその旨を残す(`knowledge/README.md` の項目フォーマット)
- 一次ソースの本文が取れなかった記事は **S 判定にしない**。二次情報だけを根拠に rules を書き換える提案はしない(CLAUDE.md「評価・分析の誠実性」)。A 止まりにして、後日本文が取れたら再評価する
- YouTube はトランスクリプトが取れる範囲で。取れなければタイトルと説明文のみで B 扱い

トリアージ:

- **S: 直接影響** — rules/skills/agents/CLAUDE.md の記述と矛盾する、または明確な欠落を埋める知見。例: 新モデルの推奨プロンプト形式、skills の新仕様、deprecated 告知
- **A: 蓄積価値** — 今すぐ反映するものはないが、開発プラクティスとして重要な知見
- **B: 記録のみ** — タイムラインに載せるだけ(製品発表、事例紹介、自リポジトリに関係しない話題)

判断に迷ったら低い方に倒す。S を乱発しない。

### 4. ナレッジベース更新とバックログ消化

A 判定のものを `knowledge/README.md` のフォーマットに従って該当トピックのファイルに追記する。出典リンクのない要点を書かない。既存項目と重複する場合は追記ではなく既存項目を更新する。

**バックログ消化**: `state.backlog` に未処理の記事があれば、新着処理とは別に毎回 3〜5 件を取得・要約して knowledge/ に反映し、backlog から外す(実行が週 1 回なので、日次時代の 1〜2 件のままだと消化が 7 倍遅くなる)。取得できなかったものは `attempts` を増やし、3 回失敗したら「取得不能」として backlog から外して timeline に記録する。

backlog からエントリを外す変更と、それに対応する `knowledge/` への追記は**必ず同じコミットに入れる**(手順 5 でまとめて commit される)。片方だけが残ると、消化済み扱いなのに知見が残っていない状態になる。

**タイムラインの追記もここで行う**: 今回処理した全アイテム(S/A/B とバックログ消化分)のエントリを `history.timeline` に追記する。`state.seen` の更新と同じコミットに入れるため。既読マークだけが先に push され、その後セッションが落ちると、そのアイテムは二度と新着として現れずタイムラインからも永久に欠落する(history.json は追記専用で後から復元する手段がない)。

**S 判定は先に `history.proposals` へ予約する**: S 判定したアイテムは、PR を作る前にこの時点で `{"date", "title", "source_url", "status": "planned", "attempts": 0}` として `history.proposals` に登録する。理由は既読マークと同じで、`state.seen` を push した後・PR を作る前にセッションが落ちると、そのアイテムは新着として再検出されないまま提案も残らず、rules に反映すべき知見が永久に失われるため。`planned` が残っていれば手順 2 が拾い直せる。

### 5. 帳簿を main に確定させる

ここまでの `knowledge/`・`state.json`・`history.json` の変更を **main で commit & push する**。新着の有無に関わらず毎回通る手順。提案ブランチを切る前にここを通すことで、帳簿と提案が同じコミットに混ざらない、提案ブランチに帳簿が置き去りにならない、を機構で担保する。

```bash
git add knowledge/ \
  claude/scheduled-tasks/claude-docs-watch/state.json \
  claude/scheduled-tasks/claude-docs-watch/history.json
git commit -m "chore(docs-watch): ${TODAY} の巡回結果"
git push origin main
```

**ディレクトリ丸ごと `git add` しないこと。** `claude/scheduled-tasks/claude-docs-watch/` には `SKILL.md` と `references/` も入っており、丸ごと staging すると自己更新（下記「自己更新」節で PR 経由と定めているもの）が main へ直行してしまう。main 直行が許されているのは `state.json` と `history.json` の 2 ファイルだけ。

変更がなければ commit は不要(`git status` がクリーンなら次へ)。この時点で作業ツリーはクリーンになっている。**`git status` に上記 2 ファイルと `knowledge/` 以外の変更が残っていたら、それは PR に載せるべきもの**なので、手順 6 で扱う。

### 6. S 判定: 提案の作成と PR

今回の S 判定と、手順 2 で拾い直した `planned` の提案を対象にする。どちらも無ければこの手順は何もしない。

**成果物は PR だけで、Issue は作らない。** PR は「マージか close」で決着してリジェクト記憶に残るが、Issue には決着の機構がなく open のまま溜まる。代償として「問題は明確だが解決策が複数あり、どれを採るか人の判断が要る」型の指摘は下の 1(具体化)を通れず、ここからは出てこない(実例: 監査のスコア算出式に CRITICAL の項が無い欠陥は 2 回の監査を通過し、人が Issue #13 として起票した)。この型を拾いたくなったときは、Issue を作れるようにする前に「解決策を 1 つ選んで提案してよい」と価値ゲートを緩める方を先に検討する。

1. **具体化**: 「どのファイルのどの記述が、出典のどの記述を根拠に、どう変わるべきか」を書き出す。これが言えない提案は捨てる
2. **モデル非依存の維持**: rules/skills/agents/CLAUDE.md にモデル名・モデル固有挙動を書き込む提案はしない(このリポジトリはモデル依存を意図的に排除している)。モデル固有の知見は knowledge/ に隔離し、rules へ反映する場合はモデルが変わっても成立する原則に翻訳する。翻訳できないならナレッジ止まりが正解。skills フロントマターの `model:` はティア別名(sonnet 等)のみ可、フルモデル ID の固定は不可
3. **フックを追加しない**: このリポジトリは `PreToolUse` フックを意図的に廃止している(理由は README「フックを置かない方針」)。公式に新しいフックイベントが増えても、それ自体はフック導入の根拠にならない。フック関連の知見は `knowledge/claude-code-features.md` に記録するだけに留める。判断を覆すには「ルールのテキストと `permissions` では防げない実害が実際に起きた」という具体的な事実が要る
4. **リジェクト記憶**: `history.proposals` のうち `status: "rejected"` のものと、`claude/docs-watch-` **および `claude/deep-audit-`** で始まる過去の closed(unmerged)PR のタイトルを確認する。同種の提案は再提出しない。週次監査の提案ブランチは `claude/deep-audit-*` なので、片方だけを見ると帳簿に載る前に close された監査由来の提案を取りこぼす
5. **敵対的セルフレビュー**: 提案ごとに subagent に「この変更は不要・有害・時期尚早である」と反論させる(観点: KISS/YAGNI 違反でないか、出典の読み違えでないか、既存ルールで既にカバーされていないか、モデル依存を持ち込んでいないか)。反論に耐えた提案だけ残す
6. 残った提案がなければ PR は作らない。それも正しい結果。ただし手順 4 で `planned` として登録済みのエントリは放置せず、`"rejected"`(理由: 価値ゲートまたはセルフレビューで棄却)にして決着させる
7. 残った提案があれば、手順 5 でクリーンになった main からブランチを切り、提案の変更だけをコミットして push し、PR を 1 本作成する。ブランチ名は `claude/docs-watch-${TODAY//-/}`(手順 0 で決めた JST の日付)を基本とするが、**同名がすでに存在する場合は `-2`、`-3` と連番を足して衝突を避ける**(同じ日に 2 回目の実行があっても止まらないようにするため)。PR 本文には提案ごとに「出典リンク / 変更理由 / セルフレビューで出た反論とその棄却理由」を書く

    ```bash
    # 手順 0 で決めた JST の日付を使う (個別に date を呼ばない)
    base="claude/docs-watch-${TODAY//-/}"; branch="$base"; n=2
    while git show-ref --verify --quiet "refs/heads/$branch" \
      || git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; do
      branch="$base-$n"; n=$((n+1))
    done
    git checkout -b "$branch"
    ```

8. PR 作成ツール(GitHub MCP 等)が使えない環境なら、ブランチを push した上で PR 作成 URL(`https://github.com/iroha924/hir4ta-developer/pull/new/<ブランチ名>`)を通知の要点に含め、PR 化は人に委ねる
9. **main に戻る**: `git checkout main`
10. 手順 4 で `planned` として登録済みのエントリを更新する(新規追記ではない): `{"date", "title", "source_url", "branch", "pr_url", "status", "attempts"}`。**PR を実際に作成できた場合のみ `"open"`**。この手順の 8(ブランチを push しただけで PR 化を人に委ねた場合)は `"pending"` とし、`pr_url` は空にして `branch` を必ず記録する。存在しない PR を `open` として置くと、手順 2 が永久に照会し続けて解決しない(main 側の帳簿なので手順 8 でコミットされる)

### 7. ダッシュボード更新

`references/dashboard.md` の仕様に従って、`history.json` の**全履歴**から `docs/watch-${TODAY}.html` を生成する(タイムラインへの追記は手順 4 で済んでいる)。実行ごとに新しいファイルを作り、過去の版は消さない。生成に失敗したら `source_health.dashboard` にエラーを記録して続行する。

**監査のダッシュボードは触らない。** `docs/audit-<日付>.html` は deep-audit が自分の仕様で生成する。2 本が別のファイルを書くので、同じ日曜に走っても衝突しない。

新着ゼロの日も `last_checked` と `source_health` は更新するので、健全性欄が最新になるようダッシュボードは毎回再生成する。

**帳簿に無い記述を手で足さないこと。** ダッシュボードは帳簿の投影であって独立した情報源ではないので、帳簿から再現できない内容を載せても次の全再生成で消える。前の版にあって帳簿から再現できない内容を見つけたら、それは**ダッシュボード仕様のフィールド取りこぼし**なので、`references/dashboard.md` に描画先を足す変更を手順 6 の PR として提案する。手で埋めて終わらせない。

### 8. 後始末

1. `git branch --show-current` が `main` であることを確認する。違えば `git checkout main`
2. 手順 2・6・7 で生じた `history.json` と `state.json` の変更を main に commit & push(コミットメッセージ例: `chore(docs-watch): 提案ステータスとダッシュボードを更新`)
3. 最後の応答に要点をまとめる(これが通知の本文になる): 新着件数、トリアージ内訳、PR を作った場合はその URL と一行説明

**できなかったことを必ず書く。** 成功した作業だけを並べた通知は、静かに壊れたルーティンと正常なルーティンを見分けられなくする。次のものは 1 行でも触れる:

- **ダッシュボードを更新できなかった**(手順 7 が失敗した)。帳簿の `source_health.dashboard` に記録するだけでは誰も気づかない
- **今回の実行で `last_success` を `${TODAY}` に更新できなかったソース**。判定は `last_success` で行う
- PR 化を人に委ねた提案(手順 6 のフォールバック)と、その PR 作成 URL
- `attempts` が 3 に達して棄却した backlog / 提案

**`last_error` の有無で失敗を判定しない。** `last_error` は「そのソースをどう取得したか」の注記であって失敗記録ではない。プロキシに 403 で弾かれるソース(anthropic.com / claude.com / youtube.com)は WebSearch が**規定の取得方法**なので、`last_success` が今日で、かつ `last_error` に「403 のため WebSearch 経由」と書かれている状態は**正常**である。これを失敗として並べると毎回 4 件が警告欄に載り、「すべて正常」が永久に出ない通知になる。常に鳴る警報は読まれなくなり、本物の故障を隠す。

上記 4 項目がすべてゼロのときだけ「すべて正常」と明記する。**書かないことで正常を表現しない。**

新着ゼロ・バックログ空・提案ステータス変化なしの回は、手順 2〜6 が実質空振りになり短時間で終わる。その回の通知は「新着なし・すべて正常」の一行でよい — **ただし上記 4 項目がすべてゼロの場合に限る**。1 つでも該当すれば、新着がゼロでも短縮せずその内容を書く(静かな故障が最も起きやすいのが、まさにこの「何も無い回」だから)。

**週次では「新着ゼロ」自体を疑う。** 7 日間で 6 ソースすべてに新着が無いのは、日次のときと違って正常とは言い切れない。全ソースが同時にゼロなら、取得経路が壊れている(検索が空を返す、プロキシの挙動が変わった)可能性を先に確認してから「新着なし」と報告する。

## 自己更新

このルーティン自身も改善対象。巡回中に「監視すべき新ソース」「Claude Code の新機能でこのルーティンが簡潔になるもの」を見つけたら、この SKILL.md の変更も S 判定として同じ PR プロセスに載せてよい。
