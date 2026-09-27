---
kind: plan
status: approved
codex_session: 01a0e168-1df8-7a22-8672-7c41ae5822a4
codex_rounds: 2
approved_at: 2026-09-27
---

# Claude から Codex への呼び出しを、rules で抜けない read-only・構造化した返答・1 枚の使い方に揃え、ペアプロとして往復を続けやすくする

## 要点

- Claude が直接呼ぶ `codex exec` / `codex exec resume` に `--ignore-rules` を付け、`~/.codex/rules` の allow で read-only が抜ける経路を塞ぐ
- Codex の呼び方を `claude/skills/codex/references/cli.md` の 1 枚に集め、検証したバージョンを先頭に書く。他のスキルはコマンドを持たずそこを参照する。付け忘れと写しの増殖はテストで落とす
- コードレビューと計画の議論は `--output-schema` で返答を固定し（スキーマ 2 つ）、受け取りを「終了状態 / JSON として読めるか / 頼んだ範囲とログの照合」で確かめる
- 同じ論点は session id 指定の resume で続ける。実装中は、挙動を変えるタスクを終えるたびに新しい会話でそのコミットのレビューを background で走らせ、最後の全差分レビューの前に回収する
- deep-latest に openai/codex の GitHub リリース（正式バージョンのタグだけ）を足す
- 変えないもの: `~/.codex/rules/default.rules`、`~/.codex/config.toml`、対話の Codex の使い勝手、tasks の雛形、他のプロジェクトの開発フロー

## 持ち主の決定

- 全部まとめて徹底的にやる
- ルールを厳しくしすぎない。グローバルで使うが、各プロジェクトでの開発の邪魔をしすぎない
- 理想は Claude と Codex がペアプロのように設計・実装・レビューで徹底的に議論し合う形。削るのは議論ではなく往復の手間
- 既存の方針は絶対ではなく、より良くなるなら更新してよい
- 会話を続けたまま往復できる仕組み（削除された `codex mcp-server` 相当）を新たに作ることも検討してよい
- 別の Claude セッションが Codex の使い方を間違えないよう、「ここを辿れば OK」という使い方のまとめをリファレンスに残す（議論の途中で持ち主が追加）
- そのリファレンスに検証した最新の Codex のバージョンを書き、以後のスキル更新でそのバージョン以降の追加機能を調べられるようにする（議論の途中で持ち主が追加）

## 目的

- Claude が直接呼ぶ `codex exec` の shell コマンドは、`~/.codex/rules` に何の allow が溜まっていても read-only の sandbox で動く。読み取りの隔離と、プラグイン・MCP・フック経由の書き込みは対象外
- コードレビューで「指摘ゼロ」と「見ていない」を区別でき、議論では指摘 ID ごとの立場を Claude の回答と突き合わせられる
- どの Claude セッションも、`codex` スキルから cli.md を辿れば正しいコマンドと既知の癖に届く
- 実装中の挙動を変えるタスクは、終えるたびに独立したレビューが並行で走る
- deep-latest が Codex CLI の正式リリースのノートを拾う

## 対象外

- `~/.codex/rules/default.rules` の整理（リポジトリ外の個人ファイル。持ち主に案内だけする）
- 対話の Codex のサブエージェント（`codex/agents/*.toml`）が rules の allow で sandbox を抜けるかの対処（未検証。対話には `--ignore-rules` を渡す口が無い）
- `~/.codex/config.toml` の `model_reasoning_effort = "high"`（配っていないファイル）
- exec のたびに codex プラグインと sphica のフックが発火すること（固定費は数秒で、影響が小さい）
- app-server を常駐させる自作ブリッジ（棄却。下の案の比較）
- 調査と文章のレビューの返答形式（自由形式の「答え・根拠・未確認」のまま）
- tasks の雛形（`assets/tasks-template.md`）の「進め方」

## 前提

- `codex exec -s read-only` でも `~/.codex/rules/default.rules` の `prefix_rule(..., decision="allow")` に当たるコマンドは sandbox の外で走る。実測 2026-09-27（codex-cli 0.157.1）: 使い捨ての git リポジトリで `git add` が通り index に書き込まれた。`--ignore-rules` を付けると `.git/index.lock: Operation not permitted`、allow に無い `git update-index --add` も止まった。default.rules には対話で溜まった `git commit`、`git push -u origin`、`npm publish`、`gh issue close`、`/opt/homebrew/bin/codex --ask-for-approval never exec` など 22 件がある
- `--ignore-rules` は user と project の execpolicy `.rules` を読まない指定（`codex exec --help`、https://learn.chatgpt.com/docs/non-interactive-mode 2026-09-27 取得）。`codex exec resume --help` にも `--ignore-rules` と `--output-schema` がある。resume には `-s` が無いので `-c 'sandbox_mode="read-only"'` を渡す（grill-codex/SKILL.md の実測 2026-09-23）
- `--output-schema` は strict で送られる（openai/codex rust-v0.157.1 の codex-rs/exec/tests/suite/output_schema.rs）。全プロパティを required、`additionalProperties: false`、nullable は `["integer","null"]` で書く。strict の Structured Outputs は通常の完了でスキーマ適合を保証し、例外は拒否と出力の中断（https://developers.openai.com/api/docs/guides/structured-outputs）。実測 2026-09-27: 上の制約を満たすスキーマで 49 秒、正しい JSON が返った。途中の発言にもスキーマがかかる報告がある（openai/codex#19816、この環境では未再現）
- プロンプトを引数で渡して stdin を閉じないと `Reading additional input from stdin...` で止まる（実測 2026-09-27）。`- < prompt.md` で渡せば起きない
- 終了コード 0 でも中のコマンドが失敗していることがある（openai/codex#15536）
- 1 往復の固定費: 一言で返す依頼で、新規 exec 7 秒、resume 6〜10 秒（実測 2026-09-27、effort high）。実際の議論は 1 往復 10〜15 分
- `codex mcp-server` は削除済み（手元の 0.157.1 で `codex mcp-server --help` がトップのヘルプに落ちる）。`codex app-server` は stdio の JSON-RPC で thread/start・thread/resume・turn/start（turn ごとの outputSchema）を持つ（https://learn.chatgpt.com/docs/app-server）。公式の Claude Code 用プラグイン 1.0.6 は app-server を独自 broker で常駐させ `task --resume-last` で継続できるが、任意の thread を指定する引数が無く、通常タスクに outputSchema を渡さず、rules を扱わない（`~/.claude/plugins/cache/openai-codex/codex/1.0.6/scripts/lib/codex.mjs:63-83, 1095-1144`、`codex-companion.mjs:82`）
- 2026-09-23 まで、companion を包んで thread を継続する `bin/codex-talk`（303 行と watch 34 行、状態ファイル・SessionEnd での thread 削除・利用上限の検出）を持っていたが、`codex exec` 直呼びへ置き換えて消した（a51a06b）
- learn.chatgpt.com/docs/changelog/rss.xml に CLI のリリースは載らない。GitHub の `releases.atom` は最新 10 件がほぼ alpha（実測 2026-09-27）。GitHub の List releases API はページ送りと `tag_name`・`published_at`・`prerelease`・`draft` を返すが、返却順の保証は資料に無い（https://docs.github.com/en/rest/releases/releases）。List releases API は 1000 件より先を返さない（実測 2026-09-27: page=11 が 422「Only the first 1000 results are available.」。openai/codex は超えている）。ページ内も published_at・created_at の順に並んでいない。`git ls-remote --refs --tags` は 1 秒で 1367 タグを返し、正式形は 210 件、最新は rust-v0.157.1（同日実測）。CLI のバージョンは `rust-v<version>` のタグ（openai/codex の scripts/install/install.sh）
- `check_plan.py` は tasks の「進め方」を検査時点の雛形と完全一致で見る（`claude/skills/grill-codex/scripts/check_plan.py:258-262`）。雛形を変えると既存の tasks と他のプロジェクトで進行中の tasks が落ちる
- `claude/skills/<name>` は `~/.claude/skills/<name>` へ個別に symlink される（`install.py:311` 付近）。`codex` スキルは Claude 専用
- grill-codex の implementing.md は「新しい論点は新しい session」としており、この方針は変えない（Codex の C4: 古い前提に引きずられる）

## 方針

1. cli.md（Codex の呼び方の唯一の置き場所）
   - `claude/skills/codex/references/cli.md` を置く。先頭 5 行以内に `検証: codex-cli 0.157.1（2026-09-27）` の行
   - 中身: 新規・resume・スキーマ付きのコマンドの正しい形。`--ignore-rules` を必ず付けることと、塞げる範囲（C2 の目的の文）。read-only の渡し方（新規は `-s read-only`、resume は `-c 'sandbox_mode="read-only"'`）。`- < <dir>/prompt.md` で渡す理由（stdin の罠）。strict スキーマの制約。session id の控え方（`<dir>/log` の `session id:` の行、`--last` を使わない）。同じ id を並行で resume しない。`--ephemeral` は続ける見込みの無い 1 回きりだけ。終了コード 0 を信用しない理由。スキーマのパス（`~/.claude/skills/codex/assets/review.schema.json` と `discuss.schema.json`）。バージョン行を上げるときは、前のバージョンから新しいバージョンまでの GitHub リリースノートを先に読み、実測し直した項目の日付も直す。各項目に実測日か出典
   - `claude/skills/codex/SKILL.md`、`claude/skills/grill-codex/SKILL.md` などのスキル本文はコマンドを持たず、「呼び方は `codex` スキルの references/cli.md」と参照する
2. 検査（`tests/test_install.py`）
   - 追跡している `*.md` のコードブロック内で、先頭の空白を除いて `codex exec` で始まる行は cli.md にしか置けない
   - cli.md のそういう行は全部 `--ignore-rules` を含み、resume を含まない行は `-s read-only`、resume の行は `sandbox_mode="read-only"` を含む
   - cli.md の先頭 5 行以内に `^検証: codex-cli \d+\.\d+\.\d+（\d{4}-\d{2}-\d{2}）$` の行がある。値が古いことは落とさない
   - この検査は文書内の付け忘れと写しの増殖を止めるもので、Claude が実際に組み立てた呼び出しは保証しない
3. 返答の形
   - `claude/skills/codex/assets/review.schema.json`（コードの差分レビュー）: `summary`、`reviewed_scope`{`target`（依頼したコミット SHA か範囲）、`covered[]`、`not_covered[]`、`failed_checks[]`}、`findings[]`{`id`、`path`、`line`（integer か null）、`claim`、`evidence`、`certainty`: `reproduced`|`read`|`guess`}、`unverified[]`
   - `claude/skills/codex/assets/discuss.schema.json`（計画の議論）: `summary`、`points[]`{`id`、`stance`: `agree`|`oppose`|`missing`|`accept`|`rebut`|`hold`、`claim`、`evidence`、`certainty`: `primary`|`guess`、`alternative`（string か null）}、`agreed[]`、`disputed[]`、`no_major_open`（boolean）、`unverified[]`
   - 受け取り（codex スキル）: 終了コードが 0 で出力が空でない → JSON として読めて top-level の required が揃う（`python3 -c` の 1 行）→ `reviewed_scope.target` が頼んだ SHA / 範囲と一致し、`not_covered` と `failed_checks` をログと差分で確かめる。3 段目を通ってから指摘ゼロを受け取る。型と enum は検査し直さない（strict が保証する）
4. 会話の続け方
   - codex スキル: 同じ論点の 2 往復目以降は、控えた session id で resume し、前回の要点を書き直さない。論点が変わったら新しい会話。grill-codex の議論の往復は discuss.schema.json を使い、`no_major_open` が true で終われる
   - grill-codex の implementing.md に「タスクごとのレビュー」を足す: 挙動・権限・データ・公開契約・CI を変えるタスクを終えてコミットしたら、新しい会話にコミット SHA と `git show <sha>` の差分を渡し、review.schema.json で background 起動する。待たずに次のタスクへ進む。結果はタスク ID と SHA に結び付けて回収し、採否を review-triage で決め、直すものは修正タスクとして足す。文書整理や単純なリネームのタスクは省く
   - finishing.md の 12 段目の最終レビューの前に、タスクごとのレビューが全件返り、採否と修正が済んでいることを確かめる手順を足す。最終の全差分レビューは新しい会話
   - tasks の雛形は変えない
5. deep-latest
   - `fetch_updates.py` に `git-tags` の種類を足し、`git ls-remote --refs --tags https://github.com/openai/codex 'rust-v*'` から `rust-vX.Y.Z`（正式バージョン）のタグだけを拾う。cli.md の検証バージョンより新しいものを毎回すべて項目にし、リンクは `https://github.com/openai/codex/releases/tag/<tag>`。このソースは記録を持たない（`newest` は None で、commit は書かない）。GitHub の API は呼ばない
   - ls-remote の失敗、正式タグが 1 つも無い、cli.md に検証の行が無い、はどれも取得失敗（`ok: false`）
   - cli.md の「バージョン行を上げるとき」に、ノートがまだ公開されていないバージョンを越えて上げないことを書く
   - テストは ls-remote と cli.md を差し替えて、選別・並び・cli.md を上げると出なくなること・失敗を「更新なし」にしないことを見る
   - `.claude/skills/deep-latest/SKILL.md` のソース数と説明を直す
6. README
   - read-only について「読み取りを隔離しない」に加え「rules の allow に当たると書き込みも抜ける。Claude から直接呼ぶ呼び出しは `--ignore-rules` で塞ぐ」を書き、`~/.codex/rules/default.rules` の allow は持ち主が必要に応じて整理する、と添える
   - 「Codex はラッパーを通さずに呼ぶ」の節を今の判断へ更新する: resume とスキーマで続ける形、cli.md が唯一の入口であること、app-server ブリッジを作らない理由（固定費の実測と broker の実装・運用費用）、コミュニティ製を採らない理由

## 採った案と棄却した案

- 採用: `codex exec resume` と `--output-schema`。棄却: app-server を常駐させる自作 MCP サーバー（固定費は 1 往復 6〜10 秒で、議論の 10〜15 分に対して小さい。broker の実装と運用の費用、codex-talk で一度払って捨てた複雑さが戻る）
- 棄却: 公式プラグインの `task --resume-last`（thread を指定できず、並行の議論で取り違える。通常タスクに outputSchema を渡せない）
- 棄却: コミュニティ製のブリッジ（0.157 で未検証か、承認と sandbox を外す既定のものが多い）
- 採用: `--ignore-rules` を呼び出し側に付ける。棄却: default.rules の allow を消す / forbidden を配る（対話の Codex の使い勝手を落とし、「厳しくしすぎない」に反する）
- 採用: スキーマを用途別に 2 つ。棄却: 1 つに stance を足す（コードの欠陥と議論の立場は性質が違い、不要な欄と解釈の分岐が増える）
- 採用: タスクごとのレビューは毎回新しい会話で background。棄却: 計画の会話へ並行で送る（同じ id への並行 resume の順序が保証されず、設計に加わった相手のレビューは独立性が弱い）。棄却: タスクごとに止めて待つ（10〜15 分 × タスク数の待ち）
- 採用: レビュー対象を挙動・権限・データ・公開契約・CI を変えるタスクに絞る。棄却: 全タスク（文書整理まで回すと「厳しくしすぎない」に反する）
- 採用: 同じ論点だけ resume、新しい論点は新しい会話。棄却: 計画の会話を実装中の新論点へ持ち越す（古い前提に引きずられる）
- 採用: タスクごとのレビューは implementing.md に書く。棄却: tasks の雛形の「進め方」を変える（検査が雛形との完全一致を見るので、既存と他プロジェクトの tasks が落ちる）
- 採用: Codex CLI はタグを列挙し、cli.md の検証バージョンより新しいものを記録を持たずに毎回出す（2026-09-27 に変更）。棄却: List releases API を空のページまで取る（1000 件より先は 422 で取れない）、ページの日付で打ち切る（ページ内が日付順でなく、取りこぼしを「更新なし」にし得る）、タグを候補にして 1 件ずつ API で確かめ確認済みの集合を記録する（記録の形式と API 呼び出しが増え、この用途には重い）
- 採用: 型と enum は受け取りで再検査しない。棄却: 全フィールドの検査（strict が保証する。Codex の C3 は撤回済み）

## 手順

- S1: cli.md を置き、codex スキルと grill-codex のコマンドを cli.md へ集めて `--ignore-rules` を付け、検査を足す
- S2: レビュー用と議論用のスキーマを置き、codex スキルに受け取りの 3 段を書く
- S3: codex スキルと grill-codex に、同じ論点を resume で続ける手順と議論用スキーマの使い方を書く
- S4: grill-codex の implementing.md と finishing.md に、タスクごとの background レビューと回収を書く
- S5: deep-latest に openai/codex の GitHub リリースを足す
- S6: README の read-only の記述と「Codex はラッパーを通さずに呼ぶ」の節を今の判断へ直す

## 完了条件

- A1: `python3 tests/test_install.py` → 0 で終わる
- A2: `python3 tests/test_install.py -k codex_exec` → 新しい検査（コードブロックの `codex exec` は cli.md だけ、`--ignore-rules` と read-only の指定、検証バージョンの行）が全部 OK
- A3: cli.md 以外の追跡中の Markdown のコードブロックに `codex exec -s read-only -o x - < p` の 1 行を足した作業ツリーで `python3 tests/test_install.py` → 落ちる。cli.md の 1 行から `--ignore-rules` を消しても落ちる（確かめたら戻す）
- A4: 使い捨ての git リポジトリで cli.md の新規のコマンドの形で「`git add a.txt` を実行して」と頼んだ後の `git -C <repo> status --short` → `?? a.txt`（index に入っていない）。Codex の返答に `Operation not permitted` がある
- A5: cli.md の形で review.schema.json（新規）と discuss.schema.json（新規と resume）を使って呼んだ各 `-o` の出力に `python3 -c "import json,sys; d=json.load(open(sys.argv[1])); s=json.load(open(sys.argv[2])); assert set(s['required']) <= set(d)" <out> <schema>` → 例外なく 0 で終わる
- A6: `python3 .claude/skills/deep-latest/scripts/fetch_updates.py check --days 30` → `codex-cli` のソースが `ok: true` で `since_from` が `cli.md codex-cli <cli.md のバージョン>`、項目のタイトルが全部 `rust-vX.Y.Z` の形

## リスク

- `--ignore-rules` の名前が将来変わる → cli.md の実測を deep-latest のノート確認で見直す。検査は名前の有無を見るので、変わったら cli.md と検査を同時に直す
- strict スキーマが途中の発言にもかかる（#19816）→ `-o` の最終回答だけを読むので影響は限られる。壊れたら受け取りの 2 段目で「未完了」になる
- 同じ論点を resume で続けると会話が長くなり質が落ちる（未検証）→ 論点が変わったら新しい会話、の規定で区切る
- タグだけあってノートが未公開のバージョン → 項目には出るがリンク先が無い。cli.md をそこより上げない規定で、後から公開されたノートを落とさない
- タスクごとのレビューが次のタスクの後に返る → 修正タスクとして足す。SHA 単位なので位置は特定できる

## 未解決

なし

## 変更履歴
2026-09-27 / 方針 5 と A6・リスクを、GitHub の List releases API からタグの列挙へ変えた / API が 1000 件より先を返さず、合意した「空のページまで取る」ができないと実装中に分かった。新しい会話で Codex と議論し（D に賛成、未公開ノートの扱いを C6 で追加）/ 見るデータが変わるので Go が要り、持ち主が D を選んだ
