# Codex の呼び方

検証: codex-cli 0.157.1（2026-09-27）

Claude から Codex（`codex exec`）を呼ぶコマンドは、このファイルにだけ置く。他のスキルはここを参照する
（`tests/test_install.py` の `CodexCliTest` が、コードブロックの写しと付け忘れを落とす）。

## コマンド

依頼文と出力は実行ごとの一時ディレクトリ `<dir>` に置く。Bash の呼び出しをまたいでシェル変数は残らないので、パスは実際の値で書く。
cwd は対象のリポジトリにする。git リポジトリの外なら `--skip-git-repo-check` を足す。モデルは渡さない（`~/.codex/config.toml` に従う）。effort は下の「effort」の表で決める。

```bash
# 新しい会話
codex exec -s read-only --ignore-rules -o <dir>/out1.md - < <dir>/prompt1.md > <dir>/log1 2>&1
# 同じ会話の続き。<session id> は <dir>/log1 の `session id:` の行
codex exec resume <session id> -c 'sandbox_mode="read-only"' --ignore-rules -o <dir>/outN.md - < <dir>/promptN.md > <dir>/logN 2>&1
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
codex exec -s read-only --ignore-rules -c model_reasoning_effort="high" --output-schema ~/.claude/skills/codex/assets/review.schema.json -o <dir>/out1.json - < <dir>/prompt1.md > <dir>/log1 2>&1
# 同じ会話の続きでスキーマを使う
codex exec resume <session id> -c 'sandbox_mode="read-only"' --ignore-rules -c model_reasoning_effort="high" --output-schema ~/.claude/skills/codex/assets/discuss.schema.json -o <dir>/outN.json - < <dir>/promptN.md > <dir>/logN 2>&1
```

受け取りの 2 段目（JSON として読めて top-level の required が揃う）はこの 1 行で見る。0 で終われば通っている。

```bash
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); s=json.load(open(sys.argv[2])); sys.exit(0 if set(s['required']) <= set(d) else 1)" <dir>/out1.json <schema>
```

- `--output-schema` は strict で送られる。スキーマの全 object に `additionalProperties: false`、全プロパティを `required`、
  値が無いことがある欄は `["integer", "null"]` のように null との union で書く（openai/codex rust-v0.157.1 の
  `codex-rs/exec/tests/suite/output_schema.rs`、https://developers.openai.com/api/docs/guides/structured-outputs）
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
| 上に当たらない議論・タスクごとのレビュー・修正の差分の再レビュー、一次情報の調査、文章のレビュー | 既定（`medium`） | 渡さない |
| `xhigh` 以上 | 使わない | `high` でも決着しない判断に限り、持ち主に聞いてから |

- gpt-6.1-sol の既定は `low`（この PC の `~/.codex/models_cache.json` の `default_reasoning_level`、codex-cli 0.160.0、2026-10-02）。
  API の既定は `medium`（https://developers.openai.com/api/docs/guides/latest-model 、2026-10-02 閲覧）で、両者は一致しない
- 公式の案内: medium は直す前提の複雑な技術作業、high は hard reasoning・complex debugging・deep planning、xhigh は demanding review と
  deep research で評価が効果を示したとき（https://learn.chatgpt.com/codex/model-selection 、https://developers.openai.com/api/docs/guides/reasoning 、2026-10-02 閲覧）
- 第三者の測定（Artificial Analysis、2026-10-02 取得）: gpt-6.1-sol の medium → high で Intelligence Index 48 → 50、推論トークン約 2 倍、
  1 タスクの費用 $0.21 → $0.32、最初の回答トークンまで約 5.5 秒 → 約 57 秒。6.1-sol の medium は 6-sol の high を全体の指数で上回る（48 対 42）
- 実測（sphica PR #247、2026-10-02、high）: タスクごとのレビューで本物の欠陥が出たのはマイグレーションと capture の書き込み経路のタスクで、
  テスト・文面のタスクは指摘なし。medium で同じ指摘が出るかは測っていない
- `~/.codex/config.toml` に `model_reasoning_effort` が無いと、モデルの既定（gpt-6.1-sol では `low`）で動く。各 PC の config.toml には
  `model_reasoning_effort = "medium"` を書く（実測 2026-09-27: 書くと `medium`、`-c` で上書きすると `high`。resume でも効く）

## 必ず守ること

| 項目 | 理由 | 出典 |
|---|---|---|
| `--ignore-rules` を付ける | `~/.codex/rules/*.rules` の `prefix_rule(..., decision="allow")` に当たるコマンドは、`-s read-only` でも sandbox の外で走る。対話で「常に許可」した `git commit`・`git push`・`npm publish` などが溜まっている | 実測 2026-09-27: `git add` が通り index に書き込まれ、`--ignore-rules` を付けると `Operation not permitted` |
| 新しい会話は `-s read-only`、resume は `-c 'sandbox_mode="read-only"'` | `exec resume` には `-s` が無く、渡さずに再開すると `workspace-write` になる | 実測 2026-09-23: 付けないと `touch` が通った |
| 依頼文は `- < <dir>/prompt.md` で渡す | 引数で渡すと stdin を追加の文脈として読みに行き、stdin が閉じないと `Reading additional input from stdin...` で止まる。長文はクォートでも壊れる | 実測 2026-09-27 |
| 再開は `--last` ではなく session id で | `--last` は cwd の直近の会話を選ぶので、並行の依頼と取り違える | https://learn.chatgpt.com/docs/non-interactive-mode |
| 同じ session id を並行で resume しない | 同じ会話への並行の turn の順序は保証が確認できない。並行で頼むなら会話を分ける | 未検証（保証が見つからない） |

塞げる範囲: Claude が直接呼ぶ `codex exec` の shell コマンドについて、rules の allow による sandbox の回避だけ。
**read-only は読み取りを隔離しない**（リポジトリの外も `~/.codex/auth.json` も読める。README「委任の構成（素の claude で始める）」）。
プラグイン・MCP・フック経由の動作と、対話の Codex は対象外。`--ignore-rules` はサブエージェントにも引き継がれる（実測 2026-09-27: 付けずに `researcher` へ `git add` を頼むと通り、付けると `Operation not permitted`。allow に無い `touch` はどちらでも止まる）。

## 受け取り

- `<dir>/out*.md`（`-o` の先）が最終の答え。`-o` は stdout にも同じものを出すので、log にも残る
- 終了コードが 0 でない、または出力が空なら `<dir>/log*` を読む。利用上限・障害で返らなかったら「Codex の返答なし」と明示する
- **終了コード 0 は、Codex の中で走ったコマンドの成功を意味しない**（openai/codex#15536。実測 2026-09-27: 中の `ls` が 1、`git add` が 128 で失敗しても `codex exec` は 0）。検査を流したと書かれていたら、自分で同じコマンドを流して確かめる
- 読み終えた `<dir>` は消す

## バージョン行を上げるとき

1. 手元の `codex --version` と、上の「検証」の行のバージョンの間にある正式リリース（https://github.com/openai/codex/releases の `rust-vX.Y.Z`）のノートを先に読む。
   一覧は deep-latest の `codex-cli` のソースが出す。**ノートがまだ公開されていないバージョンがあれば、そこを越えて上げない**
   （上げると、後でノートが公開されても deep-latest が出さなくなる）
2. このファイルの各項目のうち、変わり得るものを実測し直し、表の日付を直す
   あわせて、Codex の役の TOML で子に効くキー（`tests/test_install.py` の `CODEX_ROLE_KEYS`、`codex-rs/core/src/agent/role.rs`）、
   grill スキル（`codex/skills/grill`）が前提にするサブエージェントのツールの名前と引数、往復を観測するログ（rollout と `--json`）、
   sandbox が書き込みを止めるディレクトリ（`codex-rs/protocol/src/permissions.rs`。grill の保存先に響く）を、新しいバージョンのソースで確かめ直す。観測の方法が変わっていたら、子を 1 体起動して同じ子へ 1 回追加の指示を送る短い試験を流し直し、
   確かめられなければ未検証として止める
3. 同じ変更の中で「検証」の行を上げる
