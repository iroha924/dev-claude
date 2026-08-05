---
name: claude-docs-deep-audit
description: 週次ディープ監査。rules/skills/agents/CLAUDE.md 全体を knowledge/ の最新プラクティスと突き合わせ、修正を 1 本の PR にまとめる
---

# claude-docs-deep-audit — 週次ディープ監査

毎週日曜 9:00 JST に新規セッションで実行される。同じ日曜 8:00 JST の `claude-docs-watch` が「新着への追従」を担うのに対し、こちらは「リポジトリ全体の網羅的な突き合わせ」を担う。**watch が 1 時間先に走って `knowledge/` を更新している前提**で、その最新の蓄積に対して突き合わせる。

書き込み権限の区分は claude-docs-watch と同じ: `claude/scheduled-tasks/claude-docs-deep-audit/freshness.json`、`claude/scheduled-tasks/claude-docs-watch/history.json`、`docs/audit-<日付>.html` は main へ直接、`claude/rules/` `skills/` `agents/` `hooks/` `CLAUDE.md` `settings.json` の変更は必ず PR。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. **今日の日付を JST で 1 回だけ決める**: `TODAY="$(TZ=Asia/Tokyo date +%F)"`。実行環境は UTC で、9:00 JST の時点ではまだ前日になっている。`scorecards[].date`、`proposals[].date`、`freshness.json` の日付、コミットメッセージ、ブランチ名はすべてこの値を使う
3. `knowledge/` 全ファイルと `claude/scheduled-tasks/claude-docs-deep-audit/freshness.json` を読む
4. **watch の完了を確認する**: `claude/scheduled-tasks/claude-docs-watch/state.json` の `last_checked` を読み、`${TODAY}` と一致するか確かめる

   一致しなければ、その週の watch がまだ終わっていない(遅延した、新着とバックログの処理に 1 時間以上かかっている、失敗した)。**1 時間の時差は開始順を決めるだけで、完了を保証しない。** このまま進むと 1 週間前のスナップショットを監査することになる。

   - `git pull origin main` をもう一度だけ実行して、その間に push されていないか確かめる
   - それでも `last_checked` が `${TODAY}` でなければ、**待たずに監査を進めてよい**。ただし「今週の新着が `knowledge/` に入っていない状態で監査した」ことを、スコアカードの `note` と手順 7 の通知の両方に必ず書く。書かなければ、今週追加されたはずの知見を「反映漏れ」として指摘し損ねたことが誰にも見えない

   待ち合わせを実装しないのは意図的。無人セッションでのポーリングは失敗モード(watch が落ちた日に監査ごと止まる)を増やすだけで、監査の内容自体は先週分の knowledge に対しても成立する。**問題は監査が古いことではなく、古いと気づけないこと**なので、可視化で足りる。

### 1. 構造監査(既存スキルの活用)

以下の監査スキルを実行し、指摘を収集する:

- `rules-audit --all`
- `claude-md-audit`(~/.claude/CLAUDE.md 相当として claude/CLAUDE.md)
- `skill-audit`(claude/skills/ 配下)
- `skill-audit`(claude/scheduled-tasks/ 配下の SKILL.md。スコアカードで採点する領域なので、監査対象から外さない)
- `permissions-audit`(settings.json の permissions)
- `agents-audit`(claude/agents/ 配下)
- `hooks-audit`(settings.json の `hooks` と `claude/hooks/` 配下の本体。フック廃止時代にこの一覧から外れており、2026-08-05 に `SessionStart` を 1 つ置いた後も戻っていなかった。フックは 1 つでも設定を誤ると静かに失敗するので外さない)

スキルが直接呼べない環境なら、各 SKILL.md を読んでチェックリストを自分で適用する。

**この手順が依存している制約**: 上記の監査スキルには `disable-model-invocation: true` を付けてはいけない。このフラグは Claude からスキルを不可視にするため、付けるとこのルーティンが監査スキルを呼び出せなくなり、**構造監査が丸ごと空振りする**(しかもエラーにならず、静かに指摘ゼロになる)。「監査スキルは手動で叩くものだから」という理由で付けたくなるが、ここが唯一の自動呼び出し元である。同じ理由で `paths` フロントマターも付けない(自動ロードの条件が絞られ、対象ファイルを開いていない状態で呼べるか公式仕様では確定できない)。

### 2. ナレッジ突き合わせ

`knowledge/` の全項目について適用状況を検証する:

- 「反映済み」の項目: 参照先ファイルに実際にその内容があるか。消えていたら不整合として指摘
- 「検討中」の項目: 反映すべきか改めて判断。価値があれば今回の PR に含める。3 週以上「検討中」のままの項目は「見送り(理由)」に倒すか反映するか決める
- 「見送り」の項目: 理由が今も成立しているか

### 3. 陳腐化スキャン

- **モデル名**: rules/skills/agents/CLAUDE.md にモデル名・モデル ID が現れていないか。現行世代かどうかを問わず、**新しい名前に置き換えるのではなく除去する**。このリポジトリはモデル非依存を保つ方針で、置き換えは次の世代でまた陳腐化する参照を増やすだけ。モデル固有の事実は `knowledge/models.md` に移し、rules 側にはモデルが変わっても成立する原則だけを残す(翻訳できないならルールごと落とす)。skills フロントマターの `model:` はティア別名(sonnet 等)のみ可
- **リンク切れ**: ドキュメント内の URL を確認(HEAD 相当の軽い取得で可)。リダイレクトは新 URL へ更新、404 は代替を探す
- **仕様変更**: settings.json のキー、skills のフロントマターが現行仕様か。判断には記憶を使わず公式ドキュメント(<https://code.claude.com/docs/llms.txt> から辿る)を参照する。特にフロントマターは**新しいフィールドが追加されても既存ファイルは何もエラーを出さない**ので、使えるのに使っていないフィールドは能動的に探さないと見つからない
- **常駐コンテキスト量の実測**: `claude/CLAUDE.md` の語数と、`claude/rules/` のうち `paths` フロントマターを持たないファイルの語数合計を数える。目安は CLAUDE.md が 200 行未満。増えていたら `paths` でスコープするか skills へ移す候補を挙げる。`/doctor` が使える環境なら、その CLAUDE.md trim 提案も突き合わせる(コードから導ける記述を削り、ツール既定と異なる規約や落とし穴は残す方針)
- **スキル一覧の可視性**: `~/.claude/skills/` には外部インストールのスキルが同居する。使っていないスキルが毎ターン description 分の context を食っていないか確認する。畳みたいものがあれば、相手のファイルを編集せず `settings.json` の `skillOverrides` で制御する(値は `on` / `name-only` / `user-invocable-only` / `off`。プラグイン由来のスキルには効かない)
- **参照元のないファイル**: スクリプト・SKILL.md・フックが、呼び出し元を失ったまま残っていないか。呼び出し元はそれぞれ、`claude/scheduled-tasks/` はルーティンのプロンプト、`claude/skills/` はスキル機構(`~/.claude/skills/` への symlink)、`claude/hooks/` は `settings.json` の `hooks`、`*.sh` は `install.sh` か手順書。リポジトリ全体を `grep` して呼び出し元が見つからないものを指摘する。**構造監査は個々のファイルの正しさしか見ないので、正しく書かれた死んだファイルは指摘ゼロで通過する** — 2026-08-05 に参照元ゼロの `scheduled-tasks` 4 件が 2 回の監査を通り、`freshness.json` には「検証済み」として記録されていた

### 4. freshness.json 更新

**対象は `git ls-files` の全追跡ファイルから下記を除いたもの。個別列挙を維持しない。** 列挙方式は新規ファイルを取りこぼす — 2026-08-05 時点で `README.md` `install.sh` `claude/statusline.sh` `claude/hooks/` が一度も対象に入っておらず、そこから実害のあるバグが 2 件出た(`install.sh` が `hooks` の symlink を張っておらず他 PC でフックが動かない、README の構成が実態と食い違う)。

| 除外 | 理由 |
| --- | --- |
| `history.json` `state.json` `freshness.json` | 帳簿。毎回変わるので検証対象ではない |
| `knowledge/` | 手順 2 で適用状況として別途検証する |
| `claude/skills/skill-audit/evals/` | **意図的に壊したフィクスチャ**。監査すると毎回大量の指摘が出る |
| `zenn/` | 外部公開用の記事。このリポジトリの設定ではない |
| `.gitignore` | 監査の観点を持たない |

今回検証した各ファイルについて `{"<repo相対パス>": "YYYY-MM-DD"}` を更新する。監査できなかったファイルは日付を進めない。**`freshness.json` に無いパスは未検証として扱い、追跡から消えたパスはエントリを削除する**(削除しないと存在しないファイルが「検証済み」として残り続ける)。90 日以上検証されていないファイルがあれば通知の要点に含める。

### 5. スコアカード

**算出方法 (method: `area-avg-v3`)**: 領域ごとにスコアを出し、その単純平均を総合スコアとする。領域は rules+CLAUDE.md / settings / agents+scheduled-tasks+knowledge / skills の 4 つ。

- 領域スコア = `max(0, 100 - CRITICAL 件数 x 20 - HIGH 件数 x 4 - MEDIUM 件数 x 1.5 - LOW 件数 x 0.5)`
- 総合スコア = 4 領域スコアの平均(小数第 1 位を四捨五入)

全指摘を一括で減点しないのは、指摘は領域内に偏って出るため一括だと領域の広さで機械的に低スコアになるから。領域平均なら「どの領域が弱いか」も同時に見える。算出方法を変えるときは `method` の値も変え、過去エントリを遡って書き換えない(推移の比較可能性は `method` が同じエントリ同士でのみ成立する)。

`area-avg-v1` は第 2 領域が `hooks+settings` だった。フック廃止に伴い `settings` 単独になったため `v2` に上げた。`v3` は式に CRITICAL の項を足したもの — 手順 1 が呼ぶ監査スキル 6 種はいずれも CRITICAL を出すのに項が無く、**CRITICAL だけが出た領域が満点 100 になっていた**。重みは HIGH の 5 倍で、1 件で 80 点まで落ちる。異なる `method` のエントリ同士でスコアを比較しない。

`SessionStart` を 1 つだけ例外で置いてあるが(README「フックを置かない方針」)、領域は `settings` に含めて扱い `hooks+settings` には戻さない。1 ファイルのために領域定義を変えない。

結果を `claude/scheduled-tasks/claude-docs-watch/history.json`(リポジトリルートからの相対パス)の `scorecards` 配列に**追記**する(置き換え禁止): `{"date", "method", "score", "prev_score", "open_findings", "area_scores": {...}, "highlights": [一行 x 最大3]}`。`prev_score` は `method` が同じ直前エントリの `score`(なければ null)。

ダッシュボードの再生成はここでは行わない。手順 6 で PR を作ると `history.proposals` が増えるため、その後(手順 6.5)にまとめて生成する。

### 5.5. 帳簿を main に確定させる

修正 PR のブランチを切る前に、帳簿の更新を main で commit & push する(claude-docs-watch の手順 5 と同じ理由: 帳簿と提案を同じコミットに混ぜない、提案ブランチに帳簿を置き去りにしない)。

対象は次の 3 つ。**`knowledge/` を忘れないこと** — 手順 2 で「検討中」を「見送り(理由)」に倒すなど適用状況を書き換えており、これも main 直行の帳簿である。

```bash
git add knowledge/ \
  claude/scheduled-tasks/claude-docs-deep-audit/freshness.json \
  claude/scheduled-tasks/claude-docs-watch/history.json
git commit -m "chore(deep-audit): ${TODAY} の監査結果"
git push origin main
```

`git status` がクリーンになったことを確認してから次に進む。

**push が rejected されたら、`git pull --rebase origin main` してから push し直す。** `history.json` は watch と共有の帳簿で、同じ日曜に watch が遅れて push してくることがある(手順 0.4 で `last_checked` が古かった回はまさにそれ)。`--force` は使わない。watch の巡回結果を丸ごと消すことになり、`history.json` は追記専用で復元手段がない。rebase 後は自分の追記が watch のエントリの後ろに乗っているかを目で確かめる。

### 6. 修正 PR

価値ゲートとリジェクト記憶、敵対的セルフレビュー、PR 作成ツールが使えない場合のフォールバック、**ブランチ名の衝突回避**は claude-docs-watch の手順 6 と同一基準(ベース名は `claude/deep-audit-${TODAY//-/}`。手順 0 で決めた JST の日付を使い、個別に `date` を呼ばない)。クリーンな main からブランチを切り、修正だけをコミットして PR を 1 本作成し、作成後は `git checkout main` で戻る。指摘ゼロなら PR は作らないが、**手順 6.5 は必ず通る**。監査を実行した以上スコアカードは追加されており、ダッシュボードを再生成しないと先週のスコアが表示されたままになる。

**PR を作る前に予約する**: 手順 5.5 の帳簿コミットに、今回提案する修正を `{"date", "title", "status": "planned", "attempts": 0, "source_url": "", "findings": [指摘の要約を一行 x 必要数]}` として `history.proposals` に含めておく。`claude-docs-watch` の手順 2 が `planned` を拾い直すとき、監査由来の提案には出典 URL がないので、代わりに `findings` から内容を復元できるようにしておく(タイトルだけでは何を直す提案だったか再構成できず、再試行が空振りして 3 回で棄却されてしまう)。PR 作成後・帳簿コミット前にセッションが落ちると、PR が存在するのに帳簿に記録がなく、ダッシュボードにも載らず次回の監査が同じ変更を再提出してしまう(claude-docs-watch の手順 4 と同じ失敗窓)。

PR を作ったら **予約したエントリを更新する**: `{"date", "title", "branch", "pr_url", "status"}`。PR を実際に作成できた場合のみ `"open"`、ブランチ push だけで PR 化を人に委ねた場合は `"pending"`(claude-docs-watch の手順 6 と同一基準)。`claude-docs-watch` の手順 2 がこの配列の未解決エントリを見てステータスを追従させるので、ここに載せないと deep-audit の PR はダッシュボードのパイプラインに現れず、close されてもリジェクト記憶に残らない(同じ提案を再提出してしまう)。更新後に main で commit & push する。提案を作らないと決めた場合も `planned` を放置せず `"rejected"`(理由: 価値ゲートで棄却)にして決着させる。

### 6.5. ダッシュボード更新

**このディレクトリの** `references/dashboard.md` の仕様に従って、`history.json` の `scorecards` と `proposals`、`freshness.json` から `docs/audit-${TODAY}.html` を生成する。手順 5 ではなくここで生成するのは、手順 6 で追加した PR をパイプライン欄に反映させるため。

**巡回のダッシュボード(`docs/watch-<日付>.html`)は触らない。** watch が自分の仕様で生成するので、2 本が別のファイルを書くことになり衝突しない。生成に失敗したら手順 7 の通知に出す(`source_health` は watch の帳簿なので、こちらからは書かない)。

**生成したら main で commit & push して締める。** 帳簿を確定させる手順 5.5 と手順 6 はどちらもこれより前にあり、この後に commit する手順が無い。放置すると作業ツリーに残ったまま、次回の `git checkout main && git pull` で失われる。

```bash
git add "docs/audit-${TODAY}.html"
git commit -m "chore(deep-audit): ${TODAY} のダッシュボードを追加"
git push origin main
```

push が rejected されたら手順 5.5 と同じく `git pull --rebase origin main` してから push し直す(新規ファイルなので内容の衝突は起きない)。

`git status` がクリーンになったことを確認してから手順 7 へ進む。

### 7. 通知

最後の応答に要点をまとめる: スコアと前回比、指摘件数の内訳、PR の URL(作った場合)、90 日以上未検証のファイル。

**できなかったことを必ず書く**(claude-docs-watch の手順 8 と同じ理由。成功だけを並べた通知は、静かに壊れたルーティンと正常なルーティンを見分けられなくする):

- **ダッシュボードを更新できなかった**(手順 6.5 が失敗した)
- 実行できなかった監査スキルと、その理由(スキルが呼べずチェックリストを手で当てた場合も含む)
- 公式ドキュメントを取得できず、記憶や埋め込み一覧で代用した判断
- PR 化を人に委ねた場合の PR 作成 URL

これらがゼロなら「すべて正常」と明記する。**書かないことで正常を表現しない。**

`method` を変えた回(領域定義または算出式の変更時)は、`prev_score` が `null` になりスコア推移が途切れることを通知に明記する。ダッシュボードのグラフが切れて見えるのは仕様であって障害ではない。
