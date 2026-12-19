# Codex の呼び方

Claude から Codex（`codex exec`）を呼ぶコマンドは、このファイルにだけ置く。他のスキルはここを参照する
（`tests/test_install.py` の `CodexCliTest` が、コードブロックの写しと付け忘れを落とす）。

## コマンド

依頼文と出力は実行ごとの一時ディレクトリ `<dir>` に置く。Bash の呼び出しをまたいでシェル変数は残らないので、パスは実際の値で書く。
cwd は対象のリポジトリにする。git リポジトリの外なら `--skip-git-repo-check` を足す。モデルは渡さない（Codex の既定に従う）。effort は下の「effort」の表で決め、毎回 `-c` で渡す。

```bash
# 新しい会話
cat ~/.claude/skills/codex/assets/non-interactive.md <dir>/prompt1.md | codex exec -s read-only --ignore-rules -c model_reasoning_effort="<effort>" -o <dir>/out1.md - > <dir>/log1 2>&1
# 同じ会話の続き。<session id> は <dir>/log1 の `session id:` の行
cat ~/.claude/skills/codex/assets/non-interactive.md <dir>/promptN.md | codex exec resume <session id> -c 'sandbox_mode="read-only"' --ignore-rules -c model_reasoning_effort="<effort>" -o <dir>/outN.md - > <dir>/logN 2>&1
```

- Bash の `run_in_background` で投げ、完了の通知を待つ。重い依頼は 1 往復 10〜15 分かかる。途中で止めない
- 続ける見込みの無い 1 回きりなら、新しい会話に `--ephemeral` を足してよい（セッションファイルを残さない。付けた会話は resume できない）

## 返答の形

コードの差分レビューと、計画や判断の議論は、返答をスキーマで固定する。調査と文章のレビューは自由形式のまま。

| 用途 | スキーマ | 要点 |
|---|---|---|
| コードの差分レビュー | `~/.claude/skills/codex/assets/review.schema.json` | `reviewed_scope`（target / covered / not_covered / failed_checks）で「指摘ゼロ」と「見ていない」を分ける |
| 計画・判断の議論 | `~/.claude/skills/codex/assets/discuss.schema.json` | 指摘 ID ごとの `stance`、`agreed` / `disputed`、`no_major_open` |

```bash
# 新しい会話でスキーマを使う
cat ~/.claude/skills/codex/assets/non-interactive.md <dir>/prompt1.md | codex exec -s read-only --ignore-rules -c model_reasoning_effort="<effort>" --output-schema ~/.claude/skills/codex/assets/review.schema.json -o <dir>/out1.json - > <dir>/log1 2>&1
# 同じ会話の続きでスキーマを使う
cat ~/.claude/skills/codex/assets/non-interactive.md <dir>/promptN.md | codex exec resume <session id> -c 'sandbox_mode="read-only"' --ignore-rules -c model_reasoning_effort="<effort>" --output-schema ~/.claude/skills/codex/assets/discuss.schema.json -o <dir>/outN.json - > <dir>/logN 2>&1
```

受け取りの 2 段目（JSON として読めて top-level の required が揃う）はこの 1 行で見る。0 で終われば通っている。

```bash
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); s=json.load(open(sys.argv[2])); sys.exit(0 if set(s['required']) <= set(d) else 1)" <dir>/out1.json <schema>
```

- `--output-schema` は strict で送られる。スキーマの全 object に `additionalProperties: false`、全プロパティを `required`、
  値が無いことがある欄は `["integer", "null"]` のように null との union で書く（https://github.com/openai/codex/blob/36650394c5b38c2990ccf2a3457165ca3e9d9726/codex-rs/exec/tests/suite/output_schema.rs 、2026-09-27 に確認。
  今の仕様は `main` の同じパス、https://developers.openai.com/api/docs/guides/structured-outputs）
- strict は通常の完了でスキーマ適合を保証する（例外は拒否と出力の中断）。型と enum を受け取り側で検査し直さない
- 途中の発言にもスキーマがかかるという報告がある（openai/codex#19816、この環境では未再現）。読むのは `-o` の最終回答だけ
- 実測 2026-09-27: review の形のスキーマで 49 秒、正しい JSON が返り、`unverified` に「実行による再現はしていません」が入った

## effort

直すのが難しい失敗（schema・マイグレーション・書き込みの経路・権限・セキュリティ・リリース）に関わるものだけ `high` にする。

| 用途 | effort | 渡し方 |
|---|---|---|
| PR を merge する前の全差分のレビュー | `high` | `-c model_reasoning_effort="high"` |
| 計画・判断の議論のうち、schema・マイグレーション・権限・リリース・セキュリティに関わるもの | `high` | 同上。resume のたびに付ける |
| タスクごとの差分レビューのうち、schema・マイグレーション・書き込みの経路・権限に触れるもの | `high` | 同上 |
| 資料どうしが食い違う調査の決着、元の指摘が重い（P1 相当の）修正の再レビュー | `high` | 同上 |
| 上に当たらない議論・タスクごとのレビュー・修正の差分の再レビュー、一次情報の調査、文章のレビュー | `medium` | `-c model_reasoning_effort="medium"` |
| `xhigh` 以上 | 使わない | `high` でも決着しない判断に限り、持ち主に聞いてから |

- gpt-6.1-sol の既定は `low`（この PC の `~/.codex/models_cache.json` の `default_reasoning_level`、2026-10-02 に確認）。
  API の既定は `medium`（https://developers.openai.com/api/docs/guides/latest-model 、2026-10-02 閲覧）で、両者は一致しない
- 公式の案内: medium は直す前提の複雑な技術作業、high は hard reasoning・complex debugging・deep planning、xhigh は demanding review と
  deep research で評価が効果を示したとき（https://learn.chatgpt.com/codex/model-selection 、https://developers.openai.com/api/docs/guides/reasoning 、2026-10-02 閲覧）
- 第三者の測定（Artificial Analysis、2026-10-02 取得）: gpt-6.1-sol の medium → high で Intelligence Index 48 → 50、推論トークン約 2 倍、
  1 タスクの費用 $0.21 → $0.32、最初の回答トークンまで約 5.5 秒 → 約 57 秒。6.1-sol の medium は 6-sol の high を全体の指数で上回る（48 対 42）
- 実測（sphica PR #247、2026-10-02、high）: タスクごとのレビューで本物の欠陥が出たのはマイグレーションと capture の書き込み経路のタスクで、
  テスト・文面のタスクは指摘なし。medium で同じ指摘が出るかは測っていない
- 個人の PC の `~/.codex/config.toml` には、モデルも effort も書かない（2026-10-18、持ち主の判断。Codex を直接使うときは既定で動かす）。
  書かないと、ログの頭は `reasoning effort: none` になる（実測 2026-10-18。モデルは gpt-6.1-sol。実際に効く値がモデルの一覧の既定の `low` かは未確認）。
  Claude から呼ぶときは、どの行でも effort を `-c` で渡す（実測 2026-10-18: 渡すと `reasoning effort: medium`。2026-09-27 に resume でも効くことを確かめた）。
  渡し忘れは `tests/test_install.py` の `CodexCliTest` が落とす

## 必ず守ること

| 項目 | 理由 | 出典 |
|---|---|---|
| `--ignore-rules` を付ける | `~/.codex/rules/*.rules` の `prefix_rule(..., decision="allow")` に当たるコマンドは、`-s read-only` でも sandbox の外で走る。対話で「常に許可」した `git commit`・`git push`・`npm publish` などが溜まっている | 実測 2026-10-09: `git add` が通り index に書き込まれ、`--ignore-rules` を付けると `Operation not permitted` |
| 新しい会話は `-s read-only`、resume は `-c 'sandbox_mode="read-only"'` | `exec resume` には `-s` が無い。既定に任せると、各 PC の config.toml の `sandbox_mode` と既定の変化に左右される | 実測 2026-10-09: config.toml に `sandbox_mode` が無ければ、付けなくても新しい会話も resume も read-only だった。2026-09-23 は resume で付けないと `touch` が通った |
| 依頼文は `-` を付けて stdin で渡す（`cat` でつないだパイプ） | 引数で渡すと stdin を追加の文脈として読みに行き、stdin が閉じないと `Reading additional input from stdin...` で止まる。長文はクォートでも壊れる。パイプは `cat` が読み終えると閉じる | 実測 2026-09-27（`- <` で渡す形）、2026-10-19（`cat … \|` の形で終了コード 0 と答えが返った） |
| 依頼文の前に `assets/non-interactive.md` をつなぐ | cwd のプロジェクトの AGENTS.md に、返事を待つ案内（モデルや effort の切り替えなど）があると、Codex がそれを出して止まり、依頼に手を付けないまま返る。スキーマ付きなら中身の空の JSON が返り、終了コードは 0。非対話を知らせるフックが無い PC で起きる。依頼文ごとに書くと書き忘れるので、ファイルにしてコマンドでつなぐ（`tests/test_install.py` の `CodexCliTest` が付け忘れを落とす） | 実測 2026-10-19: その案内を持つリポジトリを cwd にしたレビューが「【設定の切り替え】…」を返し、`reviewed_scope.covered` が空。前置きを付けてやり直すと進んだ |
| 再開は `--last` ではなく session id で | `--last` は cwd の直近の会話を選ぶので、並行の依頼と取り違える | https://learn.chatgpt.com/docs/developer-commands?surface=cli の `codex exec resume`（2026-10-09 に確認） |
| 同じ session id を並行で resume しない | 同じ会話への並行の turn の順序は保証が確認できない。並行で頼むなら会話を分ける | 未検証（保証が見つからない） |

塞げる範囲: Claude が直接呼ぶ `codex exec` の shell コマンドについて、rules の allow による sandbox の回避だけ。
**read-only は読み取りを隔離しない**（リポジトリの外も `~/.codex/auth.json` も読める。README「委任の構成（素の claude で始める）」）。
プラグイン・MCP・フック経由の動作と、対話の Codex は対象外。`--ignore-rules` はサブエージェントにも引き継がれる（実測 2026-09-27: 付けずに `researcher` へ `git add` を頼むと通り、付けると `Operation not permitted`。allow に無い `touch` はどちらでも止まる）。

## 受け取り

- `<dir>/out*.md`（`-o` の先）が最終の答え。`-o` は stdout にも同じものを出すので、log にも残る
- 終了コードが 0 でない、または出力が空なら `<dir>/log*` を読む。利用上限・障害で返らなかったら「Codex の返答なし」と明示する
- **終了コード 0 は、Codex の中で走ったコマンドの成功を意味しない**（openai/codex#15536。実測 2026-10-09: 中の `git add` が 128 で失敗しても `codex exec` は 0）。検査を流したと書かれていたら、自分で同じコマンドを流して確かめる
- 読み終えた `<dir>` は消す

## 新しいリリースが出たら

Claude も Codex も常に最新に追従するので、このファイルにバージョンは書かない。各項目には確かめた日付を書く。

1. deep-latest が Codex CLI の新しい正式リリース（`codex-cli` のソース）を出したら、そのノートを読む
2. このファイルの各項目と、Codex の役の TOML で子に効くキー（dev-codex の `tests/test_install.py` の `CODEX_ROLE_KEYS`、`codex-rs/core/src/agent/role.rs`）のうち、
   ノートから変わりうるものを実測し直し、確かめた日付を直す
3. ノートがまだ公開されていないなどで読み切れなかった回は、deep-latest の記録を進めない（deep-latest の手順 6 の `--hold codex-cli`）
