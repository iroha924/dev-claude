---
name: claude-docs-watch
description: Claude 公式情報の日次ウォッチ。新着を検出し、要約・トリアージし、rules/skills/hooks への反映を PR で提案する
---

# claude-docs-watch — 日次ウォッチ

毎朝 8:00 JST に新規セッションで実行される。目的は 2 つ:

1. Claude 関連の公式情報の新着を検出し、要約してダッシュボードとナレッジベースに反映する
2. 新着が本リポジトリの rules/skills/hooks/agents/CLAUDE.md に影響するなら、具体的な変更を PR で提案する

新着ゼロの日は静かに終わること。無理に提案をひねり出さない。「本当に価値のある提案だけ」が絶対条件。

## 書き込み権限の区分

| 対象 | 方法 |
| --- | --- |
| `claude/scheduled-tasks/claude-docs-watch/state.json`・`history.json`、`knowledge/` | main へ直接 commit & push(帳簿・蓄積) |
| `claude/rules/` `skills/` `hooks/` `agents/` `CLAUDE.md` `settings.json` | 必ず PR。直接 push 禁止 |

`history.json` は**追記専用の全履歴**(timeline / proposals / scorecards)。エントリの削除・要約圧縮は禁止。過去の結果を後から見返せることが目的なので、古いからという理由で消さない。

## 手順

### 0. 準備

1. `git checkout main && git pull origin main`
2. `claude/scheduled-tasks/claude-docs-watch/state.json`(`seen`、`backlog`、`dashboard_url`、`source_health`)と `history.json`(`timeline`、`proposals`、`scorecards`)を読む

### 1. ソース巡回

各ソースの新着一覧を取得し、`state.seen` に記録がないものを新着とする。個別記事の本文はこの段階では取らない。

**既読判定**: ソースごとに次のいずれかで判定する。

| ソース種別 | 判定 |
| --- | --- |
| Platform リリースノート | `latest_date` より新しい日付のエントリが新着 |
| Claude Code リリース | `latest_version` より新しいバージョンが新着 |
| その他(記事・動画) | `seen.<source>.urls` の URL 完全一致、**または** `seen.<source>.titles` の正規化タイトル一致のどちらにも当たらなければ新着 |

タイトルの正規化は「小文字化し、英数字以外(記号・空白)を除去」した文字列同士の比較。WebSearch 経由で URL が確認できなかった記事は `titles` 側に記録されており、後日 URL 付きで再出現しても正規化タイトルで既読と判定される(URL だけで比較すると同じ記事を新着として処理してしまう)。

新しく記録するときも同じ規則に従う。URL が確定しているものは `urls` へ、確定していないものは `titles` へ入れる(`title:` のような接頭辞を `urls` に混ぜない)。

※ この実行環境のプロキシは **anthropic.com / claude.com / youtube.com への直接アクセスを 403 で拒否する**(2026-07-27 確認)。それらのソースは最初から WebSearch を使うこと。platform.claude.com と github.com は WebFetch 可能。

| ソース | 取得方法 |
| --- | --- |
| Platform リリースノート | WebFetch: <https://platform.claude.com/docs/en/release-notes/overview>(このページ自体が日付付きリリースノート) |
| Claude Code リリース | `mcp__github__list_releases`(anthropics/claude-code)。使えなければ raw の CHANGELOG.md を WebFetch |
| Anthropic News | WebSearch(例: `site:anthropic.com/news` を今週日付で) |
| Anthropic Engineering | WebSearch(`site:anthropic.com/engineering`) |
| Claude Blog | WebSearch(`site:claude.com/blog`) |
| YouTube(Anthropic 公式) | WebSearch(`Anthropic YouTube` + 週内日付。ベストエフォート) |

取得の成否を `source_health` に記録する(`last_success` / `last_error`)。失敗したソースはリトライ 1 回、それでも失敗なら諦めて先へ進む。WebSearch 経由の情報は一次ソースを直接確認できていないため、日付・URL が未確認の場合はその旨を要約に付記する。

### 2. 新着ゼロの場合

`state.backlog` が空なら、`state.last_checked` と `source_health` を更新して main に commit & push し、ダッシュボードの健全性欄だけ更新して終了する。PR なし、通知に載せる内容も「新着なし」の一行だけでよい。5 分以内に終えること。

`state.backlog` に残件があるなら終了せず、手順 4 のバックログ消化だけを実行してから手順 6 以降に進む(新着がない日こそバックログが進む)。

### 3. 新着ありの場合: 要約とトリアージ

各新着の本文を WebFetch で取得し(YouTube はトランスクリプトが取れる範囲で。取れなければタイトルと説明文のみで B 扱い)、要約した上でトリアージする:

- **S: 直接影響** — rules/skills/hooks/agents/CLAUDE.md の記述と矛盾する、または明確な欠落を埋める知見。例: 新モデルの推奨プロンプト形式、hooks の新イベント、skills の新仕様、deprecated 告知
- **A: 蓄積価値** — 今すぐ反映するものはないが、開発プラクティスとして重要な知見
- **B: 記録のみ** — タイムラインに載せるだけ(製品発表、事例紹介、自リポジトリに関係しない話題)

判断に迷ったら低い方に倒す。S を乱発しない。

### 4. A 判定: ナレッジベース更新

`knowledge/README.md` のフォーマットに従い、該当トピックのファイルに追記する。出典リンクのない要点を書かない。既存項目と重複する場合は追記ではなく既存項目を更新する。

**バックログ消化**: `state.backlog` に未処理の記事があれば、新着処理とは別に毎日 1〜2 件を取得・要約して knowledge/ に反映し、backlog から外す。取得できなかったものは `attempts` を増やし、3 回失敗したら「取得不能」として backlog から外して timeline に記録する。

### 4.5. 帳簿を main に確定させる

提案ブランチを切る前に、ここまでの `knowledge/`・`state.json`・`history.json` の変更を **main で commit & push してしまう**。帳簿と提案を同じコミットに混ぜない、提案ブランチに帳簿を置き去りにしない、を機構で担保するため。

```bash
git add knowledge/ claude/scheduled-tasks/claude-docs-watch/
git commit -m "chore(docs-watch): YYYY-MM-DD の巡回結果"
git push origin main
```

この時点で作業ツリーはクリーンになっている。以降の手順 5 は、この状態から新しいブランチを切る。

### 5. S 判定: 提案の作成と PR

1. **具体化**: 「どのファイルのどの記述が、出典のどの記述を根拠に、どう変わるべきか」を書き出す。これが言えない提案は捨てる
2. **モデル非依存の維持**: rules/skills/hooks/agents/CLAUDE.md にモデル名・モデル固有挙動を書き込む提案はしない(このリポジトリはモデル依存を意図的に排除している)。モデル固有の知見は knowledge/ に隔離し、rules へ反映する場合はモデルが変わっても成立する原則に翻訳する。翻訳できないならナレッジ止まりが正解。skills フロントマターの `model:` はティア別名(sonnet 等)のみ可、フルモデル ID の固定は不可
3. **リジェクト記憶**: `history.proposals` のうち `status: "rejected"` のものと、`claude/docs-watch-` で始まる過去の closed(unmerged)PR のタイトルを確認する。同種の提案は再提出しない
4. **敵対的セルフレビュー**: 提案ごとに subagent に「この変更は不要・有害・時期尚早である」と反論させる(観点: KISS/YAGNI 違反でないか、出典の読み違えでないか、既存ルールで既にカバーされていないか、モデル依存を持ち込んでいないか)。反論に耐えた提案だけ残す
5. 残った提案がなければ PR は作らない。それも正しい結果
6. 残った提案があれば、手順 4.5 でクリーンになった main からブランチを切り、提案の変更だけをコミットして push し、PR を 1 本作成する。ブランチ名は `claude/docs-watch-YYYYMMDD` を基本とするが、**同名がすでに存在する場合は `-2`、`-3` と連番を足して衝突を避ける**(同じ日に 2 回目の実行があっても止まらないようにするため)。PR 本文には提案ごとに「出典リンク / 変更理由 / セルフレビューで出た反論とその棄却理由」を書く

    ```bash
    base="claude/docs-watch-$(date +%Y%m%d)"; branch="$base"; n=2
    while git show-ref --verify --quiet "refs/heads/$branch" \
      || git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; do
      branch="$base-$n"; n=$((n+1))
    done
    git checkout -b "$branch"
    ```
7. PR 作成ツール(GitHub MCP 等)が使えない環境なら、ブランチを push した上で PR 作成 URL(`https://github.com/iroha924/hir4ta-developer/pull/new/<ブランチ名>`)を通知の要点に含め、PR 化は人に委ねる
8. **main に戻る**: `git checkout main`。以降の手順 6・7 は main 上で行う
9. 作成した提案を `history.proposals` に追記する: `{"date", "title", "branch", "pr_url", "status": "open"}`(この追記は main 側の帳簿なので手順 7 でコミットされる)

### 5.5. 提案ステータスの更新

`history.proposals` の `status: "open"` の各エントリについて GitHub で現状を確認し、マージ済みなら `"merged"`、マージされず close されたなら `"rejected"` に更新する。rejected には close 時のコメントから理由を一行で `"reason"` に記録する(これがリジェクト記憶の実体になる)。

### 6. ダッシュボード更新

`history.timeline` に今日のエントリを追記し(削除・圧縮はしない)、`references/dashboard.md` の仕様に従って**全履歴**から HTML を再生成して、`state.dashboard_url` の Artifact を更新する。更新に失敗したら `source_health.dashboard` にエラーを記録して続行する。

### 7. 後始末

1. `git branch --show-current` が `main` であることを確認する。違えば `git checkout main`
2. 手順 5.5・6 で生じた `history.json`(proposals のステータス、timeline)と `state.json` の変更を main に commit & push(コミットメッセージ例: `chore(docs-watch): 提案ステータスとダッシュボードを更新`)
3. 最後の応答に要点をまとめる(これが通知の本文になる): 新着件数、トリアージ内訳、PR を作った場合はその URL と一行説明

## 自己更新

このルーティン自身も改善対象。巡回中に「監視すべき新ソース」「Claude Code の新機能でこのルーティンが簡潔になるもの」を見つけたら、この SKILL.md の変更も S 判定として同じ PR プロセスに載せてよい。
