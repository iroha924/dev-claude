---
name: docs-deep-audit
description: 週次ディープ監査。rules/skills/agents/CLAUDE.md全体を公式ドキュメントの最新仕様と突き合わせ、修正を1本のPRにまとめる
---

# docs-deep-audit — 週次ディープ監査

<!-- nameは表示ラベルにすぎず、コマンド名はディレクトリ名から決まるので呼び出しは
`/claude-docs-deep-audit`のまま。nameから`claude`を外してあるのはAgent Skills仕様の予約語制約。 -->

毎週日曜の実行で、`claude-docs-watch`の**後に**走る。watchが「新着への追従」を担うのに対し、こちらは「リポジトリ全体の網羅的な突き合わせ」を担う。
**順序は時刻差ではなく`needs`で保証されている。**`.github/workflows/weekly-docs.yml`はcronを1本しか持たず（日曜8:00 JST）、auditジョブが`needs: watch`でwatchの完了を待つ。「1時間空けているから順序が担保される」と読まないこと — 時刻に依存した前提を手順に持ち込むと、実行が遅れたときに誤った分岐をする。watchがジョブとして失敗しても監査は走る（`if: always()`）。突き合わせ先は公式ドキュメントなので、watchの成否は監査の成立に影響しない。

書き込み権限の区分はclaude-docs-watchと同じ: `claude/scheduled-tasks/claude-docs-deep-audit/freshness.json`、`claude/scheduled-tasks/claude-docs-watch/history.json`はmainへ直接、`claude/rules/` `skills/` `agents/` `hooks/` `CLAUDE.md` `settings.json`の変更は必ずPR。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. **今日の日付をJSTで1回だけ決める**: `TODAY="$(TZ=Asia/Tokyo date +%F)"`。実行環境はUTCなので、日付がJSTと1日ずれる時間帯がある。**必ず`TZ=Asia/Tokyo`を付ける**。`scorecards[].date`、`proposals[].date`、`freshness.json`の日付、コミットメッセージ、ブランチ名はすべてこの値を使う
3. `claude/scheduled-tasks/claude-docs-deep-audit/freshness.json`を読む

### 1. 構造監査(既存スキルの活用)

以下の監査スキルを実行し、指摘を収集する。**明示パスを渡すこと** — 対象が確定するうえ、`skill-audit claude/scheduled-tasks/`のように既定スキャンに含まれない対象もある:

- `rules-audit claude/rules/`
- `claude-md-audit claude/CLAUDE.md`(~/.claude/CLAUDE.md相当)
- `skill-audit claude/skills/`
- `skill-audit claude/scheduled-tasks/`(配下のSKILL.md。スコアカードで採点する領域なので、監査対象から外さない)
- `permissions-audit claude/settings.json`(permissionsセクション)
- `agents-audit claude/agents/`

**`hooks-audit`は呼ばない。** `settings.json`に`hooks`キーを置いていないため、対象ゼロで毎回「空振り」として記録され、本物の空振りと区別できなくなる。代わりに**`hooks`キーが現れていないかを目視で確認し、あればREADME「フックを置かない方針」に反するものとして指摘する**。フックを1つでも置いた回は、この一覧に`hooks-audit claude/settings.json`を戻す。

スキルが直接呼べない環境なら、各SKILL.mdを読んでチェックリストを自分で適用する。

**対象0件が返ってきたら、同じ明示パスで1回だけ呼び直す。それでも0件なら「空振り」としてスコアカードの`note`と手順6の通知に記録し、次のスキルへ進む。原因の切り分けに入らないこと。** 渡した引数が無視されて既定スキャンに落ちることがあり(2026-08-09の実行で6種中2種が該当。引数自体は届いていることを検証済みで、無視するかはモデル側の判断)、このとき原因を追って再実行を重ねると**ジョブのtimeoutに達して監査の成果が丸ごと失われる**(同実行で50分を使い切り、PRもスコアカードも残らなかった)。各監査スキルの既定スキャン先には`claude/`も入れてあるので、この構成での0件は「対象が無い」ではなく「呼び出しが空振りした」を意味する。1本の空振りより、残りの結果を残す方が価値が高い。

GitHub Actionsでの実行に必要な条件は2つあり、どちらも`.github/actions/run-routine/action.yml`にある: `claude/skills/`を`.claude/skills/`へ写していること（写さないと`/name`で解決できない）と、`claude_args`の`--allowedTools`に`Skill`が入っていること（無いと呼び出しが毎回失敗する）。**両方が現在入っている。**

**それでもフォールバックに落ちたら、まずこの2つが消えていないかを見る。**手で適用したときは、空振りではなく手で適用した旨をスコアカードの`note`に書く。**この段落は、Actions実行のログでスキル呼び出しの成功を一度確認できたら削ってよい** — 条件が満たされていることはaction.ymlを読めば分かるので、経緯を残す意味が無くなる。

上の明示パス指定は、手元でこの手順書を直接読ませて流す場合にも使うので正しくしておく。**`install.sh`は`scheduled-tasks/`をsymlinkしないので、ローカルに`/claude-docs-deep-audit`は存在しない** — 手元で回すときはこのファイルを読ませて手順を追わせる。

**この手順が依存している制約**: 上記の監査スキルには`disable-model-invocation: true`を付けてはいけない。このフラグはClaudeからスキルを不可視にするため、付けるとこのルーティンが監査スキルを呼び出せなくなり、**構造監査が丸ごと空振りする**(しかもエラーにならず、静かに指摘ゼロになる)。「監査スキルは手動で叩くものだから」という理由で付けたくなるが、ここが唯一の自動呼び出し元である。同じ理由で`paths`フロントマターも付けない(自動ロードの条件が絞られ、対象ファイルを開いていない状態で呼べるか公式仕様では確定できない)。

### 2. 陳腐化スキャン

- **モデル名**: rules/skills/agents/CLAUDE.mdにモデル名・モデルIDが現れていないか。現行世代かどうかを問わず、**新しい名前に置き換えるのではなく除去する**。このリポジトリはモデル非依存を保つ方針で、置き換えは次の世代でまた陳腐化する参照を増やすだけ。rules側にはモデルが変わっても成立する原則だけを残す(翻訳できないならルールごと落とす)。skillsフロントマターの`model:`はティア別名(sonnet等)のみ可
- **リンク切れ**: ドキュメント内のURLを確認(HEAD相当の軽い取得で可)。リダイレクトは新URLへ更新、404は代替を探す
- **仕様変更**: settings.jsonのキー、skillsのフロントマターが現行仕様か。判断には記憶を使わず公式ドキュメント(<https://code.claude.com/docs/llms.txt> から辿る)を参照する。特にフロントマターは**新しいフィールドが追加されても既存ファイルは何もエラーを出さない**ので、使えるのに使っていないフィールドは能動的に探さないと見つからない
- **常駐コンテキスト量の実測**: `claude/CLAUDE.md`の語数と、`claude/rules/`のうち`paths`フロントマターを持たないファイルの語数合計を数える。目安はCLAUDE.mdが200行未満。増えていたら`paths`でスコープするかskillsへ移す候補を挙げる。`/doctor`が使える環境なら、そのCLAUDE.md trim提案も突き合わせる(コードから導ける記述を削り、ツール既定と異なる規約や落とし穴は残す方針)
- **スキル一覧の可視性**: `~/.claude/skills/`には外部インストールのスキルが同居する。使っていないスキルが毎ターンdescription分のcontextを食っていないか確認する。畳みたいものがあれば、相手のファイルを編集せず`settings.json`の`skillOverrides`で制御する(値は`on` / `name-only` / `user-invocable-only` / `off`。プラグイン由来のスキルには効かない)
- **参照元のないファイル**: スクリプト・SKILL.md・フックが、呼び出し元を失ったまま残っていないか。呼び出し元はそれぞれ、`claude/scheduled-tasks/`はルーティンのプロンプト、`claude/skills/`はスキル機構(`~/.claude/skills/`へのsymlink)、`claude/hooks/`は`settings.json`の`hooks`、`*.sh`は`install.sh`か手順書。リポジトリ全体を`grep`して呼び出し元が見つからないものを指摘する。**構造監査は個々のファイルの正しさしか見ないので、正しく書かれた死んだファイルは指摘ゼロで通過する** — 2026-08-05に参照元ゼロの`scheduled-tasks` 4件が2回の監査を通り、`freshness.json`には「検証済み」として記録されていた

### 3. freshness.json更新

**対象はClaude Codeの設定・運用に関わるファイルだけ。** 次のglobに一致するものを`git ls-files`から取る:

| 対象 | 中身 |
| --- | --- |
| `claude/**` | CLAUDE.md / settings.json / statusline.sh / rules / agents / skills / hooks / scheduled-tasks |
| `.github/**` | **このルーティン自身を走らせている機構**。workflowとcomposite action |
| `README.md` | 配布方式と方針の記述 |
| `install.sh` | symlinkを張る本体 |

**`.github/**`を外さない。**`weekly-docs.yml`と`run-routine/action.yml`はこのルーティンの実行基盤であり、
ここのバグは監査の結果そのものを歪める。2026-08-06の実行で実害が2件出ている（LEDGERのスコープ漏れで
SKILL.mdがPRを経ずmainへ入った、`--allowedTools`に`Skill`が無くスキル呼び出しが毎回失敗した）。
`claude/**`をワイルドカードにした理由（個別列挙は取りこぼす）がそのまま当てはまる。

**`claude/**`をワイルドカードで取るのは、設定側に新規ファイルが増えても自動で対象に入るため。** 個別列挙は取りこぼす — 2026-08-05時点で`README.md` `install.sh` `claude/statusline.sh` `claude/hooks/`が一度も対象に入っておらず、そこから実害のあるバグが2件出た(`install.sh`が`hooks`のsymlinkを張っておらず他PCでフックが動かない、READMEの構成が実態と食い違う)。

対象の中から外すもの:

| 除外 | 理由 |
| --- | --- |
| `claude/scheduled-tasks/**/*.json` | 帳簿(`history.json` `state.json` `freshness.json`)。毎回変わるので検証対象ではない |
| `claude/skills/*/evals/` | **意図的に壊したフィクスチャ**。監査すると毎回大量の指摘が出る。**スキル名で固定しないこと** — evalsを持つスキルは増える（現在7つ）。1パス固定にすると、増えた分だけ壊れたfixtureが毎週スコープに入る |

`claude/**`の外にあるもの(記事の`zenn/`、`.gitignore`等)は**そもそも対象に入らない**。Claude Codeの設定ではないものを監査対象にすると、毎週意味のない指摘が出続ける。

今回検証した各ファイルについて`{"<repo相対パス>": "YYYY-MM-DD"}`を更新する。監査できなかったファイルは日付を進めない。**`freshness.json`に無いパスは未検証として扱い、追跡から消えたパスはエントリを削除する**(削除しないと存在しないファイルが「検証済み」として残り続ける)。90日以上検証されていないファイルがあれば通知の要点に含める。

### 4. スコアカード

**算出方法 (method: `area-avg-v4`)**: 領域ごとにスコアを出し、その単純平均を総合スコアとする。領域はrules+CLAUDE.md / settings / agents+scheduled-tasks / skillsの4つ。

- 領域スコア = `max(0, 100 - CRITICAL 件数 x 20 - HIGH 件数 x 4 - MEDIUM 件数 x 1.5 - LOW 件数 x 0.5)`
- 総合スコア = 4領域スコアの平均(小数第1位を四捨五入)

全指摘を一括で減点しないのは、指摘は領域内に偏って出るため一括だと領域の広さで機械的に低スコアになるから。領域平均なら「どの領域が弱いか」も同時に見える。算出方法を変えるときは`method`の値も変え、過去エントリを遡って書き換えない(推移の比較可能性は`method`が同じエントリ同士でのみ成立する)。

`area-avg-v1`は第2領域が`hooks+settings`だった。フック廃止に伴い`settings`単独になったため`v2`に上げた。`v3`は式にCRITICALの項を足したもの — 手順1が呼ぶ監査スキルはいずれもCRITICALを出すのに項が無く、**CRITICALだけが出た領域が満点100になっていた**。重みはHIGHの5倍で、1件で80点まで落ちる。`v4`は第3領域から`knowledge`を外したもの — knowledge/ を廃止したため。異なる`method`のエントリ同士でスコアを比較しない。

フックは現在1つも置いていない(README「フックを置かない方針」)。領域は`settings`単独のままにし、`hooks+settings`には戻さない。将来フックを1つ置いたとしても、1ファイルのために領域定義を変えない。

結果を`claude/scheduled-tasks/claude-docs-watch/history.json`(リポジトリルートからの相対パス)の`scorecards`配列に**追記**する(置き換え禁止): `{"date", "method", "score", "prev_score", "open_findings", "area_scores": {...}, "highlights": [一行 x 最大3]}`。`prev_score`は`method`が同じ直前エントリの`score`(なければnull)。


### 4.5. 帳簿をmainに確定させる

修正PRのブランチを切る前に、帳簿の更新をmainでcommit & pushする(claude-docs-watchの手順5と同じ理由: 帳簿と提案を同じコミットに混ぜない、提案ブランチに帳簿を置き去りにしない)。

対象は次の2つ。

```bash
git add claude/scheduled-tasks/claude-docs-deep-audit/freshness.json \
  claude/scheduled-tasks/claude-docs-watch/history.json
git commit -m "chore(deep-audit): ${TODAY} の監査結果"
git push origin main
```

`git status`がクリーンになったことを確認してから次に進む。

**pushがrejectedされたら、`git pull --rebase origin main`してからpushし直す。** `history.json`はwatchと共有の帳簿で、同じ日曜にwatchが遅れてpushしてくることがある。`--force`は使わない。watchの巡回結果を丸ごと消すことになり、`history.json`は追記専用で復元手段がない。rebase後は自分の追記がwatchのエントリの後ろに乗っているかを目で確かめる。

### 5. 修正PR

価値ゲートとリジェクト記憶、敵対的セルフレビュー(`proposal-challenge`スキルを使う。`Agent`ツールは両経路に無い)、PR作成ツールが使えない場合のフォールバック、**ブランチ名の衝突回避**は`claude/scheduled-tasks/claude-docs-watch/SKILL.md`の手順6と同一基準(**そのファイルの手順6を全文読むこと。**名前で参照するだけでは基準が届かない)(ベース名は`claude/deep-audit-${TODAY//-/}`。手順0で決めたJSTの日付を使い、個別に`date`を呼ばない)。クリーンなmainからブランチを切り、修正だけをコミットしてPRを1本作成し、作成後は`git checkout main`で戻る。指摘ゼロならPRは作らない。**ただし手順4.5は必ず通っている**こと(監査を実行した以上スコアカードは追加されているので、PRを作らない回でも帳簿はmainに確定させる)。

**PRを作る前に予約する**: 手順4.5の帳簿コミットに、今回提案する修正を`{"date", "title", "status": "planned", "attempts": 0, "source_url": "", "findings": [指摘の要約を一行 x 必要数]}`として`history.proposals`に含めておく。`claude-docs-watch`の手順2が`planned`を拾い直すとき、監査由来の提案には出典URLがないので、代わりに`findings`から内容を復元できるようにしておく(タイトルだけでは何を直す提案だったか再構成できず、再試行が空振りして3回で棄却されてしまう)。PR作成後・帳簿コミット前にセッションが落ちると、PRが存在するのに帳簿に記録がなく、次回の監査が同じ変更を再提出してしまう(claude-docs-watchの手順4と同じ失敗窓)。

**GitHub Actions 経由では`branch` / `pr_url` / `open`への昇格は不要**(ワークフローの`record-pr.py`が行う)。**自分でPRを作った場合のみ** 予約したエントリを更新する: `{"date", "title", "branch", "pr_url", "status"}`。PRを実際に作成できた場合のみ`"open"`、ブランチpushだけでPR化を人に委ねた場合は`"pending"`(claude-docs-watchの手順6と同一基準)。`claude-docs-watch`の手順2がこの配列の未解決エントリを見てステータスを追従させるので、ここに載せないとdeep-auditのPRは追跡から漏れ、closeされてもリジェクト記憶に残らない(同じ提案を再提出してしまう)。更新後にmainでcommit & pushする。提案を作らないと決めた場合も`planned`を放置せず`"rejected"`(理由: 価値ゲートで棄却)にして決着させる。

### 6. 通知

最後の応答に要点をまとめる: スコアと前回比、指摘件数の内訳、PRのURL(作った場合)、90日以上未検証のファイル。

**できなかったことを必ず書く**(claude-docs-watchの手順7と同じ理由。成功だけを並べた通知は、静かに壊れたルーティンと正常なルーティンを見分けられなくする):

- 実行できなかった監査スキルと、その理由(スキルが呼べずチェックリストを手で当てた場合も含む)
- 公式ドキュメントを取得できず、記憶や埋め込み一覧で代用した判断
- PR化を人に委ねた場合のPR作成URL

これらがゼロなら「すべて正常」と明記する。**書かないことで正常を表現しない。**

`method`を変えた回(領域定義または算出式の変更時)は、`prev_score`が`null`になりスコア推移が途切れることを通知に明記する。これは仕様であって障害ではない。
