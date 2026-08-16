---
name: docs-watch
description: 公式情報の週次ウォッチ。新着を検出し、要約・トリアージし、rules/skills/agentsへの反映をPRで提案する
---

# docs-watch — 週次ウォッチ

<!-- nameは表示ラベルにすぎず、コマンド名はディレクトリ名から決まる(公式: personal / project skill
では "name sets only the display label ... the command still comes from the directory or file name")。
したがって呼び出しは`/claude-docs-watch`のまま。nameから`claude`を外してあるのは、
Agent Skills仕様がnameの予約語として`claude`と`anthropic`を禁じているため。 -->

毎週日曜8:00 JSTに新規セッションで実行される。この回の**後段**で`claude-docs-deep-audit`が走り、その週の新着を`knowledge/`に入れてから監査に渡す。目的は2つ:

1. Claude関連の公式情報の新着を検出し、要約して`history.json`とナレッジベースに反映する
2. 新着が本リポジトリのrules/skills/agents/CLAUDE.mdに影響するなら、具体的な変更をPRで提案する

新着ゼロの回は静かに終わること。無理に提案をひねり出さない。「本当に価値のある提案だけ」が絶対条件。

## 書き込み権限の区分

| 対象 | 方法 |
| --- | --- |
| `claude/scheduled-tasks/claude-docs-watch/state.json`・`history.json`、`knowledge/` | mainへ直接commit & push(帳簿・蓄積) |
| `claude/rules/` `skills/` `agents/` `hooks/` `CLAUDE.md` `settings.json` | 必ずPR。直接push禁止 |

`history.json`は**追記専用の全履歴**(timeline / proposals / scorecards)。エントリの削除・要約圧縮は禁止。過去の結果を後から見返せることが目的なので、古いからという理由で消さない。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. **今日の日付をJSTで1回だけ決める**: `TODAY="$(TZ=Asia/Tokyo date +%F)"`。実行環境はUTCで、8:00 JSTの時点ではまだ前日になっている。以降に日付を書き込むフィールドは**すべてこの値を使う**(`history.timeline[].date`、`proposals[].date`、`state.last_checked`、`source_health[].last_success`、`knowledge/`の「追加日」、コミットメッセージ、ブランチ名)。個別に`date`を呼ぶとUTCの前日が混ざり、その日の新着が前日の日付で記録される
3. `claude/scheduled-tasks/claude-docs-watch/state.json`(`seen`、`backlog`、`source_health`)と`history.json`(`timeline`、`proposals`、`scorecards`)を読む

### 1. ソース巡回

各ソースの新着一覧を取得し、`state.seen`に記録がないものを新着とする。個別記事の本文はこの段階では取らない。

**既読判定**: ソースごとに次のいずれかで判定する。

| ソース種別 | 判定 |
| --- | --- |
| Platformリリースノート | `latest_date`より新しい日付は新着。`latest_date`と**同じ日付**のエントリは、`seen_on_latest_date`(その日に処理済みのエントリ見出しの配列)に無ければ新着 |
| Claude Codeリリース | `latest_version`より新しいバージョンが新着 |
| その他(記事・動画) | `seen.<source>.urls`のURL完全一致、**または** `seen.<source>.titles`の正規化タイトル一致のどちらにも当たらなければ新着 |

タイトルの正規化は「小文字化し、**Unicodeの文字と数字以外**(記号・空白)を除去」した文字列同士の比較。日本語など非ASCIIのタイトルを英数字だけで絞ると全体が消えて空文字になり、以後すべての非ASCIIタイトルが既読と誤判定されるので、ASCII英数字ではなくUnicodeの字類で判定する。WebSearch経由でURLが確認できなかった記事は`titles`側に記録されており、後日URL付きで再出現しても正規化タイトルで既読と判定される(URLだけで比較すると同じ記事を新着として処理してしまう)。

新しく記録するときも同じ規則に従う。URLが確定しているものは`urls`へ、確定していないものは`titles`へ入れる(`title:`のような接頭辞を`urls`に混ぜない)。

リリースノートは1ページに日付付きエントリが積まれる形式で、同じ日に後からエントリが増えることがある。`latest_date`だけを進めると、その日の追加分を永久に取りこぼす。`latest_date`を更新するときは`seen_on_latest_date`をその日に処理したエントリ見出しで置き換え、`latest_date`が変わらない日は既存の配列に追記する。

※ この実行環境のプロキシは **anthropic.com / claude.com / youtube.comへの直接アクセスを403で拒否する**(2026-07-27確認)。それらのソースは最初からWebSearchを使うこと。platform.claude.comとgithub.comはWebFetch可能。

| ソース | 取得方法 |
| --- | --- |
| Platformリリースノート | WebFetch: <https://platform.claude.com/docs/en/release-notes/overview>(このページ自体が日付付きリリースノート) |
| Claude Codeリリース | WebFetch: <https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md>(日付付き見出しで構成されている) |
| Anthropic News | WebSearch(例: `site:anthropic.com/news`を今週日付で) |
| Anthropic Engineering | WebSearch(`site:anthropic.com/engineering`) |
| Claude Blog | WebSearch(`site:claude.com/blog`) |
| YouTube(Anthropic公式) | WebSearch(`Anthropic YouTube` + 週内日付。ベストエフォート) |

**WebSearch依存の4ソースは1クエリで済ませない。** 検索は上位10件程度しか返さないため、間隔が7日空くと、その週に出たものが結果窓から押し出されて一度も見えないまま既読にもならず、恒久的に取りこぼす。anthropic.com/news・anthropic.com/engineering・claude.com/blog・YouTubeの4つは、素のクエリに加えて**トピック語か日付を変えたクエリをもう1本以上**投げ、結果を突き合わせる。

実例はどちらも2026-08-02の巡回で観測したもの:

- `claude.com/blog/agent-identity-access-model`は`site:claude.com/blog`の一覧には出ず、別クエリの関連リンクからしか拾えなかった
- YouTubeは結果の大半が第三者チャンネルで埋まり、公式チャンネルの新着が1件も確認できなかった。言及のあった2026-07-21のフォーサイドチャットも公式動画URLを特定できず記録できていない

**YouTubeは特に効きやすい。** 公式チャンネルに絞る`site:`相当の指定が使えず、第三者の解説動画が常に結果を占めるため、7日分の候補が1クエリの窓に収まらない。チャンネル名・登壇者名・イベント名など軸を変えて投げる。ベストエフォート扱いは変えないが、「1クエリが空だった」を「新着なし」と読み替えないこと。

WebFetchできるplatform.claude.comとCHANGELOGは累積ページなのでこの問題を持たない。

**Claude CodeリリースにGitHub MCPを使わないのは意図的**(`mcp__github__list_releases`の方が構造化データで扱いやすいが、採らない)。このルーティンのセッションのリポジトリスコープは`iroha924/hir4ta-developer`だけで、`anthropics/claude-code`へのMCP呼び出しは**必ず拒否される**。スコープに足せば通るようになるが、**無人で毎週動く自律エージェントに他人のリポジトリへの恒久的なAPI権限を与えることになる**ため足さない。欲しいのはCHANGELOG 1ファイルで、それは認証もスコープも要らないraw取得で足りる。GitHub MCPは自リポジトリ(手順2のPR照会、手順6のPR作成)にだけ使う。

取得の成否を`source_health`に記録する(`last_success` / `last_error`)。失敗したソースはリトライ1回、それでも失敗なら諦めて先へ進む。WebSearch経由の情報は一次ソースを直接確認できていないため、日付・URLが未確認の場合はその旨を要約に付記する。

### 2. 提案ステータスの更新

`history.proposals`の未解決エントリについてGitHubで現状を確認して更新する。

- `status: "open"` — マージ済みなら`"merged"`、マージされずcloseされたなら`"rejected"`に更新する。rejectedにはclose時のコメントから理由を一行で`"reason"`に記録する(これがリジェクト記憶の実体になる)
- `status: "pending"` — PR未作成のままブランチだけがある状態。`branch`の名前でPRを検索し、見つかったら`pr_url`を埋めて`"open"`に昇格させる。見つからなければ`pending`のまま据え置く。ブランチ自体が消えていれば`"rejected"`(理由: ブランチ削除)にして決着させる
- `status: "planned"` — 提案を予約したが、PRが作られないまま終わった状態。既に`state.seen`に入っていて新着としては再検出されないので、ここで拾い直さないと永久に失われる。**今回の手順6の対象に加える**

  **`branch`と`pr_url`を自分で埋めようとしないこと。** この2つを書き込むのはワークフローである
  (`.github/actions/run-routine/record-pr.py`)。ブランチとPRを作るのはこのセッションが終了した後の
  ステップなので、**セッション中にこの値は存在しない**。予約時は空のままにしておく。

  **ただし「`planned`ならPRは無い」とは読まないこと。** 書き戻しは`gh pr create`の後に走るので、
  その間にステップが落ちれば**PRは実在して`planned`が残る**（ワークフローはリトライしたうえで
  fail-closedで落ちるが、窓が閉じるわけではない）。下の「再構成する前にPRが既に存在しないか確認する」は
  この状態のためにあるので、省かないこと

  復元の仕方はエントリの出自で分かれる:

  - `source_url`があるもの(週次ウォッチ由来): そのURLから本文を取り直す
  - `source_url`が空のもの(週次監査由来): `findings`に保存された指摘の要約から提案内容を再構成する。ここを見ないと監査由来の提案は毎回空振りし、3回で棄却されて失われる

  **再構成する前に、その提案のPRが既に存在しないか確認する**。PR作成後・帳簿更新前に落ちた場合、帳簿は`planned`のままだがPRは実在する。確認せずに再構成すると、ブランチ名の衝突回避で`-2`が付いた別ブランチに同じ内容のPRを二重に作ってしまう(リジェクト記憶はopenなPRを見ないので止められない)。

  - `claude/docs-watch-*` / `claude/deep-audit-*`のopenなPRとリモートブランチを検索し、タイトルまたは内容が一致するものがあれば、そのエントリは`pr_url`を埋めて`"open"`(ブランチのみなら`"pending"`)に更新して**手順6の対象から外す**
  - 一致するものがなければ、下記の方法で再構成して手順6に回す

  拾い直すたびに`attempts`を1増やして帳簿に書き戻す(backlogと同じ方式)。`attempts`が3に達したら`"rejected"`(理由: 再試行3回失敗)にして決着させ、通知の要点に載せる。カウンタを持たないと、新規セッションには何回目の試行か知る手段がなく「3回」を判定できない

新着の有無に関わらず毎回実行する。新着がない回にPRがマージ・closeされてもステータスが追従するようにするため。

### 3. 新着の要約とトリアージ

新着がなければこの手順は何もしない(飛ばすのではなく、対象ゼロとして進む)。

各新着の本文を取得して要約し、トリアージする。取得方法は手順1と同じ制約に従う:

- platform.claude.com / github.comはWebFetchで本文を取得する
- **anthropic.com / claude.com / youtube.comはWebFetchが403になる**ため、WebSearchで記事タイトルを検索し、検索結果のスニペットと引用元(要約記事・ミラー)から要点を集める。本文を直接読めていないので、knowledge/ に書くときは「未検証注記」欄にその旨を残す(`knowledge/README.md`の項目フォーマット)
- 一次ソースの本文が取れなかった記事は **S判定にしない**。二次情報だけを根拠にrulesを書き換える提案はしない(CLAUDE.md「評価・分析の誠実性」)。A止まりにして、後日本文が取れたら再評価する
- YouTubeはトランスクリプトが取れる範囲で。取れなければタイトルと説明文のみでB扱い

トリアージ:

- **S: 直接影響** — rules/skills/agents/CLAUDE.mdの記述と矛盾する、または明確な欠落を埋める知見。例: 新モデルの推奨プロンプト形式、skillsの新仕様、deprecated告知
- **A: 蓄積価値** — 今すぐ反映するものはないが、開発プラクティスとして重要な知見
- **B: 記録のみ** — タイムラインに載せるだけ(製品発表、事例紹介、自リポジトリに関係しない話題)

判断に迷ったら低い方に倒す。Sを乱発しない。

### 4. ナレッジベース更新とバックログ消化

A判定のものを`knowledge/README.md`のフォーマットに従って該当トピックのファイルに追記する。出典リンクのない要点を書かない。既存項目と重複する場合は追記ではなく既存項目を更新する。

**バックログ消化**: `state.backlog`に未処理の記事があれば、新着処理とは別に毎回3〜5件を取得・要約してknowledge/ に反映し、backlogから外す(実行が週1回なので、日次時代の1〜2件のままだと消化が7倍遅くなる)。取得できなかったものは`attempts`を増やし、3回失敗したら「取得不能」としてbacklogから外してtimelineに記録する。

backlogからエントリを外す変更と、それに対応する`knowledge/`への追記は**必ず同じコミットに入れる**(手順5でまとめてcommitされる)。片方だけが残ると、消化済み扱いなのに知見が残っていない状態になる。

**タイムラインの追記もここで行う**: 今回処理した全アイテム(S/A/Bとバックログ消化分)のエントリを`history.timeline`に追記する。`state.seen`の更新と同じコミットに入れるため。既読マークだけが先にpushされ、その後セッションが落ちると、そのアイテムは二度と新着として現れずタイムラインからも永久に欠落する(history.jsonは追記専用で後から復元する手段がない)。

**S判定は先に`history.proposals`へ予約する**: S判定したアイテムは、PRを作る前にこの時点で`{"date", "title", "source_url", "status": "planned", "attempts": 0}`として`history.proposals`に登録する。理由は既読マークと同じで、`state.seen`をpushした後・PRを作る前にセッションが落ちると、そのアイテムは新着として再検出されないまま提案も残らず、rulesに反映すべき知見が永久に失われるため。`planned`が残っていれば手順2が拾い直せる。

### 5. 帳簿をmainに確定させる

ここまでの`knowledge/`・`state.json`・`history.json`の変更を **mainでcommit & pushする**。新着の有無に関わらず毎回通る手順。提案ブランチを切る前にここを通すことで、帳簿と提案が同じコミットに混ざらない、提案ブランチに帳簿が置き去りにならない、を機構で担保する。

```bash
git add knowledge/ \
  claude/scheduled-tasks/claude-docs-watch/state.json \
  claude/scheduled-tasks/claude-docs-watch/history.json
git commit -m "chore(docs-watch): ${TODAY} の巡回結果"
git push origin main
```

**ディレクトリ丸ごと`git add`しないこと。** `claude/scheduled-tasks/claude-docs-watch/`には`SKILL.md`も入っており、丸ごとstagingすると自己更新（下記「自己更新」節でPR経由と定めているもの）がmainへ直行してしまう。main直行が許されているのは`state.json`と`history.json`の2ファイルだけ。GitHub Actions経由の実行では`.github/actions/run-routine/action.yml`のLEDGERが`*/*.json`にスコープされているため、この注意を破っても実害は出ない(2026-08-06修正)。ただしローカルで手動実行する場合はこの手順自体が唯一の歯止めなので、引き続き個別ファイルを列挙する。

変更がなければcommitは不要(`git status`がクリーンなら次へ)。この時点で作業ツリーはクリーンになっている。**`git status`に上記2ファイルと`knowledge/`以外の変更が残っていたら、それはPRに載せるべきもの**なので、手順6で扱う。

### 6. S判定: 提案の作成とPR

今回のS判定と、手順2で拾い直した`planned`の提案を対象にする。どちらも無ければこの手順は何もしない。

**成果物はPRだけで、Issueは作らない。** PRは「マージかclose」で決着してリジェクト記憶に残るが、Issueには決着の機構がなくopenのまま溜まる。代償として「問題は明確だが解決策が複数あり、どれを採るか人の判断が要る」型の指摘は下の1(具体化)を通れず、ここからは出てこない(実例: 監査のスコア算出式にCRITICALの項が無い欠陥は2回の監査を通過し、人がIssue #13として起票した)。この型を拾いたくなったときは、Issueを作れるようにする前に「解決策を1つ選んで提案してよい」と価値ゲートを緩める方を先に検討する。

1. **具体化**: 「どのファイルのどの記述が、出典のどの記述を根拠に、どう変わるべきか」を書き出す。これが言えない提案は捨てる
2. **モデル非依存の維持**: rules/skills/agents/CLAUDE.mdにモデル名・モデル固有挙動を書き込む提案はしない(このリポジトリはモデル依存を意図的に排除している)。モデル固有の知見はknowledge/ に隔離し、rulesへ反映する場合はモデルが変わっても成立する原則に翻訳する。翻訳できないならナレッジ止まりが正解。skillsフロントマターの`model:`はティア別名(sonnet等)のみ可、フルモデルIDの固定は不可
3. **フックを追加しない**: このリポジトリは`PreToolUse`フックを意図的に廃止している(理由はREADME「フックを置かない方針」)。公式に新しいフックイベントが増えても、それ自体はフック導入の根拠にならない。フック関連の知見は`knowledge/claude-code-features.md`に記録するだけに留める。判断を覆すには「ルールのテキストと`permissions`では防げない実害が実際に起きた」という具体的な事実が要る
4. **リジェクト記憶**: `history.proposals`のうち`status: "rejected"`のものと、`claude/docs-watch-` **および`claude/deep-audit-`** で始まる過去のclosed(unmerged)PRのタイトルを確認する。同種の提案は再提出しない。週次監査の提案ブランチは`claude/deep-audit-*`なので、片方だけを見ると帳簿に載る前にcloseされた監査由来の提案を取りこぼす
5. **敵対的セルフレビュー**: 提案を1つのファイル(`/tmp/proposals-${TODAY}.md`)へ番号付きで書き出し、`proposal-challenge /tmp/proposals-${TODAY}.md`を実行する。反論に耐えた提案だけ残し、棄却された分は理由ごと`history.proposals`の`findings`へ記録する

    **`Agent`ツールでsubagentを直接起動しないこと。**このツールはどちらの実行経路にも無い — `.github/actions/run-routine/action.yml`の`--allowedTools`に含まれず(同ファイルが「一覧に無いツールは呼び出しが毎回失敗する」と実測付きで書いている)、ローカル手動実行でも制約されて裁定が返らないことがある。**呼んでも静かに空振りし、レビューを経ていない提案がレビュー済みとして通る。**`Skill`は両経路にあるので`proposal-challenge`はどちらでも動く
6. 残った提案がなければPRは作らない。それも正しい結果。ただし手順4で`planned`として登録済みのエントリは放置せず、`"rejected"`(理由: 価値ゲートまたはセルフレビューで棄却)にして決着させる
7. 残った提案があれば、手順5でクリーンになったmainからブランチを切り、提案の変更だけをコミットしてpushし、PRを1本作成する。ブランチ名は`claude/docs-watch-${TODAY//-/}`(手順0で決めたJSTの日付)を基本とするが、**同名がすでに存在する場合は`-2`、`-3`と連番を足して衝突を避ける**(同じ日に2回目の実行があっても止まらないようにするため)。PR本文には提案ごとに「出典リンク / 変更理由 / セルフレビューで出た反論とその棄却理由」を書く

    ```bash
    # 手順 0 で決めた JST の日付を使う (個別に date を呼ばない)
    base="claude/docs-watch-${TODAY//-/}"; branch="$base"; n=2
    while git show-ref --verify --quiet "refs/heads/$branch" \
      || git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; do
      branch="$base-$n"; n=$((n+1))
    done
    git checkout -b "$branch"
    ```

8. PR作成ツール(GitHub MCP等)が使えない環境なら、ブランチをpushした上でPR作成URL(`https://github.com/iroha924/hir4ta-developer/pull/new/<ブランチ名>`)を通知の要点に含め、PR化は人に委ねる
9. **mainに戻る**: `git checkout main`
10. **GitHub Actions 経由ではこの項目は不要**(`--append-system-prompt`が手順6を読み飛ばさせ、`branch` / `pr_url` / `open`への昇格はワークフローの`record-pr.py`が行う)。**自分でブランチを切ってPRを作った場合のみ**、手順4で`planned`として登録済みのエントリを更新する(新規追記ではない): `{"date", "title", "source_url", "branch", "pr_url", "status", "attempts"}`。**PRを実際に作成できた場合のみ`"open"`**。ブランチをpushしただけでPR化を人に委ねた場合は`"pending"`とし、`pr_url`は空にして`branch`を必ず記録する。存在しないPRを`open`として置くと、手順2が永久に照会し続けて解決しない

### 7. 後始末

1. `git branch --show-current`が`main`であることを確認する。違えば`git checkout main`
2. 手順2・6で生じた`history.json`と`state.json`の変更をmainにcommit & push(コミットメッセージ例: `chore(docs-watch): 提案ステータスを更新`)
3. 最後の応答に要点をまとめる(これが通知の本文になる): 新着件数、トリアージ内訳、PRを作った場合はそのURLと一行説明

**できなかったことを必ず書く。** 成功した作業だけを並べた通知は、静かに壊れたルーティンと正常なルーティンを見分けられなくする。次のものは1行でも触れる:

- **今回の実行で`last_success`を`${TODAY}`に更新できなかったソース**。判定は`last_success`で行う
- PR化を人に委ねた提案(手順6のフォールバック)と、そのPR作成URL
- `attempts`が3に達して棄却したbacklog / 提案

**`last_error`の有無で失敗を判定しない。** `last_error`は「そのソースをどう取得したか」の注記であって失敗記録ではない。プロキシに403で弾かれるソース(anthropic.com / claude.com / youtube.com)はWebSearchが**規定の取得方法**なので、`last_success`が今日で、かつ`last_error`に「403のためWebSearch経由」と書かれている状態は**正常**である。これを失敗として並べると毎回4件が警告欄に載り、「すべて正常」が永久に出ない通知になる。常に鳴る警報は読まれなくなり、本物の故障を隠す。

上記4項目がすべてゼロのときだけ「すべて正常」と明記する。**書かないことで正常を表現しない。**

新着ゼロ・バックログ空・提案ステータス変化なしの回は、手順2〜6が実質空振りになり短時間で終わる。その回の通知は「新着なし・すべて正常」の一行でよい — **ただし上記4項目がすべてゼロの場合に限る**。1つでも該当すれば、新着がゼロでも短縮せずその内容を書く(静かな故障が最も起きやすいのが、まさにこの「何も無い回」だから)。

**週次では「新着ゼロ」自体を疑う。** 7日間で6ソースすべてに新着が無いのは、日次のときと違って正常とは言い切れない。全ソースが同時にゼロなら、取得経路が壊れている(検索が空を返す、プロキシの挙動が変わった)可能性を先に確認してから「新着なし」と報告する。

## 自己更新

このルーティン自身も改善対象。巡回中に「監視すべき新ソース」「Claude Codeの新機能でこのルーティンが簡潔になるもの」を見つけたら、このSKILL.mdの変更もS判定として同じPRプロセスに載せてよい。
