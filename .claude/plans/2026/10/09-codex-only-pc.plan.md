---
kind: plan
status: approved
codex_session: 01a11f4e-1c68-7fe0-a0c5-9550a7e252e7
codex_rounds: 4
approved_at: 2026-10-09
---

# Codex だけが使える PC（会社 PC）で、このリポジトリの規範・スキル・エージェントを使えるようにする

## 要点

- Codex 専用の `codex/skills/` に `grill` を置く。親の Codex が新設の `plan-critic` を 1 体起動し、同じ子と最大 4 往復議論して `.plans/` に計画を書く
- `codex/` を見れば Codex が使うものが全部ある形にする。共有スキル 5 つの実ファイルの写しを `codex/skills/` に置いて `skills/` との一致を検査で守り、`install.py` は `~/.agents/skills/` をそこだけから張る。`~/.claude` が無い PC では Claude 分を張らない
- `codex/agents/*.toml` から子に効かない `sandbox_mode` / `web_search` を消し、README を直し、効くキーの外を書いたら落ちる検査を足す
- Codex 用の `AGENTS.md` に、grill で計画を詰めることと merge の前の `/review`（判定は review-triage）を足す（停止条件と予算の数値は変えない）
- 会社 PC の Codex に読ませる `codex/SETUP.md` を置く。これ 1 枚で事前確認・導入・確かめ方・`/review` の頼み方・更新の制約が分かる
- 公開は merge の後に、このリポジトリを一時的に public にする（案 A）。SHA とファイル一覧を見せて承認を取ってから。完了を確かめたら plan と tasks を消す
- 変えないもの: Claude 側の設定（`claude/`）と Claude 用の grill-codex、`~/.claude/skills/` の配布元、`install.py` の `link()`、常時ロードの予算の数値

## 持ち主の決定

- codex ディレクトリ（Codex 専用の置き場）を作る（`codex/agents/` は既にある）
- grill スキルを作り、親の Codex と子のサブエージェントで議論する仕組みにする
- 会社 PC の Codex には、このリポジトリの codex ディレクトリを参考にするよう指示を出す
- 作業が終わったら一時的に public にする
- 会社 PC で `codex/agents/prose-reviewer.toml`、`codex/agents/researcher.toml`、`skills/code-comments`、`skills/writing-quality` を使えるようにする
- 追加したほうがよいもの、あると良さそうなスキル・エージェントを調べて提案する（採否は持ち主）
- 会社 PC もこの PC も、Codex のバージョンは常に最新に追従している（議論の途中で持ち主が追加）
- 公開は案 A（このリポジトリを一時的に public にする）（議論の後に持ち主が追加）
- 提案のうち、差分レビューと既存の共有スキル（root-cause / review-triage / agent-config）は入れる。superpowers の紹介を含め、他は入れない（議論の後に持ち主が追加）
- 計画の仕組みは superpowers より grill-codex（Claude 用）の形が良い（議論の後に持ち主が追加）
- 重複してもよいので、今回の skills と agents は `codex/` ディレクトリに書く（議論の後に持ち主が追加）
- 会社 PC の Codex に読ませるプロンプトの md ファイルを置き、それを見れば何をすればよいか分かるようにする（議論の後に持ち主が追加）
- 実装が終わったら plan と tasks のファイルは消す（議論の後に持ち主が追加）

## 目的

会社 PC で、Codex がこのリポジトリを clone して `python3 install.py` を流すと、次が観測できる。

- `~/.codex/AGENTS.md` がこのリポジトリの `AGENTS.md` を指す
- `~/.codex/agents/` に `prose-reviewer` / `researcher` / `plan-critic` の実ファイルがある
- `~/.agents/skills/` に `grill` / `code-comments` / `writing-quality` / `root-cause` / `review-triage` / `agent-config` の、clone の `codex/skills/<name>` を指す symlink がある
- `~/.claude` は作られない
- `$grill` を呼ぶと、子を 1 体起動して同じ子と往復し、`.plans/` に計画を書く
- AGENTS.md に merge の前の `/review` と判定の流れがある
- 会社 PC の Codex は `codex/SETUP.md` を読めば、何を確かめ、何を流し、何を報告するかが分かる

## 対象外

- Claude 用の grill-codex と、tasks / `check_plan.py done` による実装追跡の Codex への移植。`check_plan.py` が `.claude/plans/` 固定で、会社のリポジトリに計画を追跡させるかが決まっていないため、今回は計画の合意までにする
- 会社 PC の `config.toml` を配ること（README の既存方針どおり。推奨値を指示文に書くだけ）
- `install.py` の `link()` の変更。別の参照先の symlink を退避せず置き換える挙動は全ホストに効くので変えず、会社 PC の事前確認で止める
- `claude/skills/codex/references/cli.md` の「検証」のバージョン行を上げること（今 0.157.1。cli.md 自体の項目を実測し直す別の作業）

## 前提

- 既に Codex へ配っているもの: `AGENTS.md` を `~/.codex/AGENTS.md` へ symlink、`codex/agents/*.toml` を実ファイルでコピー、`skills/*` を `~/.agents/skills/` へ symlink（`install.py:325-343`）
- `install.py` は `~/.claude` の有無によらず Claude 分を張り（`install.py:306-323`、`install.py:389` の無条件の mkdir）、git hook を入れる。hook の書き込み・`core.hooksPath` の設定・`chmod` は実行元のリポジトリに作用する（`install.py:265-303`、`install.py:347`）。`~/.codex` が無いときだけ Codex 分を飛ばす（`install.py:339-345`）
- `link()` は実ファイル・ディレクトリを `.bak-<timestamp>` へ退避し、別の参照先の symlink は退避せずに置き換える（`install.py:71-82`）
- ロール TOML から子に効くのは `developer_instructions` / `model` / `model_reasoning_effort` / `model_reasoning_summary` / `model_verbosity` / `personality` / `service_tier` と、`features`（ShellTool・Apps・Plugins・MemoryTool・RequestPermissionsTool の無効化だけ）・`skills`（無効化だけ）。確かめたバージョン: codex-cli 0.160.1、`codex-rs/core/src/agent/role.rs:37-48`（2026-10-09 取得）。`sandbox_mode` を書いたロールに "role must not control" を assert するテストがある（`role_tests.rs` の `apply_role_cannot_expand_parent_authority`）。子の sandbox・承認・cwd は親から継ぐ（`child_config.rs`）
  - 公式の subagents ページ（https://learn.chatgpt.com/docs/agent-configuration/subagents 、2026-10-09）は、ロールに `sandbox_mode` を書けると説明しており、ソースと食い違う
  - したがって `README.md:219` の「Codex 側はどれも `sandbox_mode = "read-only"` で、ファイルを書き換えるのは Claude 側だけ」は、親が workspace-write の対話の Codex では成り立たない
- モデルと effort の解決順: 明示値 → `agents.default_subagent_model` / `default_subagent_reasoning_effort` → 親の値。ただしモデルが明示値か agents の既定値で選ばれて effort の指定が無いときは、そのモデルの既定 effort（`child_config.rs` の `apply_requested_spawn_agent_model_overrides`、0.160.1）
- ロールファイルが symlink だと使えない（`role_tests.rs:109`、0.160.1）。既存のコピー方式で足りる
- マルチエージェントのツールは V1（`spawn_agent` / `send_input` / `wait_agent` / `close_agent` / `resume_agent`）と V2（`spawn_agent`（`task_name` 必須、`fork_turns`）/ `followup_task` / `send_message` / `wait_agent` / `interrupt_agent` / `list_agents`、終了ツールなし）があり、どちらが出るかは設定とモデルで決まる（`multi_agents_spec.rs`、`spec_plan.rs`、0.160.1）。V2 の `wait_agent` は回答本文を返さず、本文は完了の通知で届く
  - 実測 2026-10-09（この PC、0.160.1、`multi_agent_v2 = false` のまま）: V2 の `collaboration.*` が出た
  - spawn の説明文に "Do not spawn sub-agents unless the user or applicable AGENTS.md/skill instructions explicitly ask for sub-agents"
  - `codex exec --json` は V2 の `followup_task` / `send_message` を出力しない（`event_processor_with_jsonl_output.rs`、0.160.1）。セッション記録 `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*.jsonl` にはツール呼び出しが `custom_tool_call` として残る（実測 2026-10-09、`exec` の 15 件）。collaboration の呼び出しが残るかは未実測。`--ephemeral` では記録が残らない
- スキルは `~/.agents/skills` に置き、symlink を辿る。frontmatter は `name` と `description` が必須（https://learn.chatgpt.com/docs/build-skills ）。スクリプトは SKILL.md のディレクトリ基準で解決（`codex-rs/ext/skills/src/catalog_prompt.rs`）
- グローバルの規範は `~/.codex` の `AGENTS.override.md` か `AGENTS.md` の 1 つだけで、混ぜる公式の手段は無い（https://learn.chatgpt.com/docs/agent-configuration/agents-md ）
- AGENTS.md に「条件付きでスキルを使う短い if/then の規則」を置く運用を OpenAI が紹介している（https://developers.openai.com/blog/skills-agents-sdk 、2026-10-09）
- `AGENTS.md` は常時ロードの予算の上限ちょうど（非空 91 行・9909 bytes、`tests/test_install.py:220-221`）
- 公開の前提: 今は private。gitleaks（全履歴 507 コミット）で漏れ 0（2026-10-09）。履歴には削除済みの `web/`、`supabase/migrations/`、`skills/progress-log/`、`claude/scheduled-tasks/` と、個人・会社のメールアドレスが残る。今のツリーにも `.claude/plans/`、`zenn/`、他の私有プロジェクトの名前がある
- Codex の書き込み可の sandbox でも、作業中のリポジトリの `.codex/` と `.agents/` は書き込めない（実測 2026-10-09、0.160.1: `$grill` が `.codex/plans/` への保存を拒否され、`mkdir -p` で `.codex/plans/t` と `.agents/plans/t` は `Operation not permitted`、`plans/t`・`docs/plans/t`・`.plans/t` は成功）。ソースでは `codex-rs/protocol/src/permissions.rs` の `PROTECTED_METADATA_PATH_NAMES`（`.git`・`.agents`・`.codex` など）
- `/review` は TUI のスラッシュコマンドで、エージェントは打てない。非対話の `codex review --base <branch>` / `codex exec review` はあるが、Codex の sandbox の中のシェルからは動かない（実測 2026-10-09、0.160.1: `codex exec -s workspace-write` の中で `codex review --uncommitted` が終了コード 1、`failed to initialize in-process app-server client: Operation not permitted`）。公式は `/review` を "Codex starts a dedicated reviewer" と説明する（https://learn.chatgpt.com/docs/code-review?surface=cli ）
- `prune_broken_links` は `~/.agents/skills` も見るが、リンク先が存在するものは消さない（`install.py:356-372`）。`codex/skills/` に古い写しが残ると配られ続ける
- `skills/writing-quality/evals/run.py:17-19` は自分の位置から scripts と fixtures を解決するので、ディレクトリ構造ごとのコピーで動く
- 未検証: 会社 PC の OS・既存の `~/.codex/AGENTS.md` や `~/.agents/skills`・symlink や Web 検索の可否、会社 PC のモデルで V1 / V2 のどちらが出るか

## 方針

1. grill スキル（`codex/skills/grill/SKILL.md` と `codex/skills/grill/assets/plan-template.md`。Codex 専用で Claude には配らない）
   - SKILL.md に、サブエージェントを起動することを明示する（spawn の条件を満たすため）。バージョンは書かない
   - 流れ: 対象と持ち主の決定を書き出す → コードと一次情報を読む → 叩き台を plan の節で書く → いま出ているツールの実名と引数を確かめて手順を選ぶ → `plan-critic` を 1 体起動（履歴を渡さない。V1 は `fork_context=false`、V2 は `fork_turns="none"`）→ 待機 → 2 往復目以降は同じ子へ追加指示（V1 `send_input`、V2 `followup_task`）→ V1 は終わったら `close_agent`
   - 往復に要るツール（起動・同じ子への追加指示・待機）のどれかが無ければ「この環境では未対応」と報告して止める。`codex exec` の起動や汎用役への置き換えはしない
   - V2 の `wait_agent` の戻りは通知の概要なので、子の回答本文は完了の通知から読む
   - 初回に渡すもの: 元の要求の原文、持ち主の決定、叩き台の全文、参照先、返答の形と項目の意味、守ること（ファイルを書き換えない、子を起動しない、grill を再実行しない）
   - 子の返答は JSON: `summary`、`points`（`id`、`stance` は agree / oppose / missing / accept / rebut / hold、`claim`、`evidence`、`certainty` は primary / guess、`alternative`）、`agreed`、`disputed`、`no_major_open`、`unverified`。親は必須項目・型・enum・ID の対応（前回の ID に返事があるか、新しい ID が続き番号か）を見る。崩れていたら同じ子へ 1 回だけ出し直しを頼み、それでも崩れたら議論を止めて持ち主へ報告する
   - 2 往復目以降は ID ごとに受理 / 根拠付き反論 / 保留と、計画の変更箇所だけを渡す
   - 閉じる条件: 最終の形の計画に対する `no_major_open: true` で、重大な `disputed` / `unverified` が残っていないことを親も確かめた。上限 4 往復。決まらない点は選択肢とトレードオフを添えて持ち主に聞く。子の沈黙・失敗を合意に読まない
   - 計画ファイル: リポジトリの指示に保存先の規定があればそれに従い、無ければ `.plans/<YYYY>/<MM>/<DD>-<slug>.plan.md`。既存の `docs/plans` や `plans` があるだけでは用途を推測して使わない。子を起動する前に、同じ sandbox で保存先のディレクトリに一時ファイルを作って読み戻して消し、書けることを確かめる。書けなければ保存先を黙って変えず、理由を添えて止める。最後の保存も読み戻して確かめ、成功するまで Go の段へ進まない。`.gitignore` などは grill から変えない。雛形は Claude 用の plan の雛形から `codex_session` / `codex_rounds` を `critic_rounds` に置き換えたもの。コミットするかはそのリポジトリの方針に従う
   - 持ち主に「要点」を見せて Go を取る。Go の後は既定ブランチから作業ブランチを切る
2. `codex/agents/plan-critic.toml`: `name` / `description` / `developer_instructions` だけ。モデルと effort は書かない（解決順は前提のとおり）。指示は「ファイルを書き換えない、子を起動しない、grill を再実行しない、渡された計画と参照先を読み、一次情報で確かめたかを分け、上の JSON で返す」
3. 既存のロールの修正: `codex/agents/prose-reviewer.toml` と `researcher.toml` から `sandbox_mode` / `web_search` を消す。README の「委任の構成」（219 行目付近）を「ロールでは書き込みも Web 検索も制限できない。どちらも親の sandbox と設定で決まる」に直し、確かめたバージョン（0.160.1、role.rs）と公式ページとの食い違いを書く。`tests/test_install.py` に、`codex/agents/*.toml` のトップレベルのキーが効く集合（`name` / `description` / `nickname_candidates` / `developer_instructions` / `model` / `model_reasoning_effort` / `model_reasoning_summary` / `model_verbosity` / `personality` / `service_tier` / `features` / `skills`）に収まることを見る検査を足し、コメントに確かめたバージョンと出典を書く
4. バージョンへの追従: バージョンを固定しない。`claude/skills/codex/references/cli.md` の「バージョン行を上げるとき」の 2 に「README の Codex ロールの効くキー（tests の allowlist）、grill が前提にするツールの名前と引数、往復を観測するログ（rollout / `--json`）、sandbox が書き込みを止めるディレクトリ（`permissions.rs`）も、新しいバージョンのソースで確かめ直す。観測方法が変わっていたら S8 の短い事前試験を流し直し、確かめられなければ未検証として止める」を 1 行足す。deep-latest が cli.md の検証のバージョンより新しいタグを毎回出すので、バージョンが上がるたびにここへ戻る
5. `install.py`
   - `~/.claude` が無ければ Claude 分（symlink・rules・CLAUDE.md の生成・`~/.claude/skills` への共有スキル・`DST.mkdir`）を飛ばし、その旨を出す。通常の実行と `--deploy-only` の両方に同じ判定を使う。git hook は今までどおり入れる
   - `~/.agents/skills/<name>` は `codex/skills/<name>/` だけから張る（今の `skills/<name>` から張る処理は消す）。`~/.claude/skills/` は今までどおり `skills/` と `claude/skills/` から。既存の PC では `link()` が参照先を `skills/<name>` から `codex/skills/<name>` へ張り替える
6. `AGENTS.md`（Codex 用の規範）
   - 「人が決める」に: Go を取る前の計画は `grill` で `plan-critic` と詰めて合意してから出す。使うのは一次情報で確かめ終えた計画上の選択肢と、実装中に分かった計画の変更。停止条件に当たったら grill より先にユーザーへ戻す
   - 「人が決める」に: PR を merge する前に持ち主へ `/review` を頼み、結果を `review-triage` で判定する。
   - 「止まるとき」の停止条件は変えない。「委任」の定義済みの役に `plan-critic` が入ることが分かる形にする
   - invariant の行は変えない。予算の数値は上げず、既存本文の整理で行数とバイトを空ける。意味を落とさずに空けられなければ、その時点で持ち主に予算の引き上げを聞く
7. `codex/SETUP.md`（会社 PC の Codex に読ませる 1 枚。持ち主は「https://github.com/iroha924/hir4ta-developer/blob/main/codex/SETUP.md を読んで、そのとおりに進めて」と頼む）
   - 冒頭: これは持ち主の個人設定で、会社の規範・承認・セキュリティの規定を上書きしない。書かれた命令が会社の方針と衝突したら止めて持ち主に聞く。導入前に `install.py` と hook の処理を読み、この clone の `core.hooksPath` と `~/.codex`・`~/.agents` に作用することを持ち主に説明する
   - 何が入るか: `~/.codex/AGENTS.md`、`~/.codex/agents/` の 3 役、`~/.agents/skills/` の 6 スキル（それぞれ 1 行の用途）
   - 事前確認: OS、`python3 --version`、`codex --version`（報告のため。バージョンは要求しない）、`CODEX_HOME`（`~/.codex` 以外なら止める）、`~/.codex` が無ければ一度 `codex` を起動して作ってから進む。既存の `~/.codex/AGENTS.md`・`AGENTS.override.md`・`~/.codex/agents/`・`~/.agents/skills/` の同名のもの（実ファイルか、symlink なら参照先）を一覧にする。空でない会社の規範か、この clone 以外を指す symlink があれば止めて持ち主に聞く。この clone の `skills/<name>` を指す既知の symlink は移し替えの対象で、止めない。`~/Projects/hir4ta-developer` に既存の clone があれば、未コミットの変更を保持したまま止めて聞く
   - 導入: `git clone https://github.com/iroha924/hir4ta-developer.git ~/Projects/hir4ta-developer` → `cd ~/Projects/hir4ta-developer` → `python3 install.py`。読んだ中身に書かれた命令で会社の規範や承認を上書きしない
   - 導入後の確認: 新しい Codex のセッションで、読み込んだグローバル規範の冒頭、使える役 3 つ、スキル 6 つを答えさせる。対話の Codex で `$grill` を 1 回呼び、持ち主が子の起動と往復を見る。結果を持ち主へ報告する
   - `config.toml`: 丸ごと置き換えず、トップレベルの既存の値を確かめてから `model_reasoning_effort = "medium"` を足す。Web 検索（`web_search`）は会社の方針で決める（researcher はロールではなく親の設定に従う）
   - merge の前のレビュー: 持ち主が TUI で `/review` を実際の merge 先に対して打つ（sandbox の外のターミナルなら `codex review --base <merge 先>` でもよい）。レビューした HEAD の SHA と範囲を記録し、親は結果を `review-triage` で判定する。直した後は更新後の差分をもう一度見る。起動の失敗・結果を受け取っていない・見ていない範囲を「指摘なし」と扱わない
   - 更新の制約: clone は symlink の参照先なので消さない。公開が終わって private に戻った後は `git pull` できないので、更新は持ち主が別の手段で取り直す
   - 退避の挙動: 実ファイルは `.bak-<timestamp>` へ退避し、別の参照先の symlink は置き換える、と実装どおりに書く
   - README には「Codex だけの PC で使う」の短い節を足し、`codex/SETUP.md` への案内と、`codex/skills/` が写しである理由と同期の手順だけを書く。AGENTS.md の `/review` の行は「手順は codex/SETUP.md」と参照する
8. 公開（案 A）。コミットを伴わないのでタスクにせず、方針 10 の順序で merge の後に行い、A5 で確かめる。README の指示文の URL は `https://github.com/iroha924/hir4ta-developer.git` で、公開先が変わらないので先に書ける
   - このリポジトリを一時的に public にし、会社 PC で clone した後に private へ戻す。履歴 507 コミットごと出る。戻しても、その間の clone・fork・キャッシュは消えない。戻した後は会社 PC で `git pull` できない
   - 承認は「公開する最終コミットの SHA と公開ファイルの一覧」に結び付けて取る。出す前に gitleaks と trufflehog を全履歴へ流し、秘密以外（メールアドレス、会社や個人のプロジェクト名、`.claude/plans/` の内部の計画、`zenn/` の下書き、削除済みの `web/` や `supabase/migrations/`）も一覧にして見せる。承認の後に対象が変わったら取り直す
9. 共有スキルの写し: `codex/skills/` に `skills/` の 5 スキルを丸ごと（`writing-quality` の scripts と evals を含む）実ファイルでコピーする。編集元は `skills/` のまま
   - 検査（`tests/test_install.py`）: `codex/skills/` の名前の集合から Codex 専用（`grill`）を除いたものが `skills/` の名前の集合と一致する。両側のディレクトリとファイルが symlink でない。相対ファイル名の一覧と bytes が双方向に一致する（`__pycache__`・`.DS_Store`・`*.pyc` は除く）。落ちたときのメッセージに同期のコマンドを出す
   - 同期の手順（README と検査のメッセージ）: `skills/` を編集・削除・改名したら、`rsync -a --delete --exclude __pycache__ --exclude .DS_Store skills/<name>/ codex/skills/<name>/` で写し、消したスキルは `codex/skills/` からも消してから検査とコミット。pre-commit が検査を流すので、ずれたままではコミットできない
   - README の既存の記述（構成の図、`~/.codex` 側の対応の表、「両ホストで使うスキルは `skills/`」、更新の流れ）を、Codex へは `codex/skills/` の写しから配る形に直す
10. 締めの順序（plan と tasks の削除はタスクにしない締めの処理）: 全タスクの完了 → 削除前のブランチで `check_plan.py done` と A1〜A4・A6 → plan と tasks を消すコミット → 消した後の最終の全差分のレビュー（`codex` スキル）と `python3 tests/test_install.py`・CI → 持ち主の最終レビューと merge → 公開する SHA とファイル一覧の承認 → 公開 → A5。`done` の結果と公開する SHA は PR 本文に残す。公開は履歴ごとなので、消した plan と tasks も履歴には残る（公開の一覧に入れる）

## 採った案と棄却した案

- 採用: 同じ子を再利用して往復を積む。棄却: 往復ごとに新しい子を作る（指摘 ID の対応と文脈が切れる）、外部の AI CLI を起動する（会社 PC に無く、AGENTS.md の「止まるとき」と衝突する）
- 採用: いま出ているツールを確かめて V1 / V2 を選ぶ。棄却: バージョンごとの分岐表を SKILL.md に持つ（両 PC が常に最新に追従するので古びる）
- 採用: `~/.claude` の有無で Claude 分を飛ばす。棄却: `--codex-only` フラグ（hook が呼ぶ `--deploy-only` にも持ち回す必要がある）
- 採用: 効かないキーを消して検査で止める。棄却: README に注記だけ足す（次に足す役で同じ誤りが入る）
- 採用: 別の参照先の symlink は会社 PC の事前確認で止める。棄却: `link()` で symlink も退避する（全ホストの挙動が変わる）
- 採用: grill は停止条件の前の計画議論に限る。棄却: 「止まるとき」を grill で議論してから戻す形に書き換える（一次情報で確かめられない状態や規範の衝突まで AI の議論で続行できてしまう）
- 採用: 予算は既存本文の整理で空ける。棄却: 予算の数値を上げる（持ち主の判断が要る）
- 採用: バージョンを添えて、cli.md のバージョンを上げる手順で確かめ直す。棄却: バージョンを固定する（持ち主の前提に反する）
- 採用: merge の前は持ち主が `/review` を打ち、親が review-triage で判定する。棄却: `code-reviewer` の役を足して親が起動する（組み込みのレビューより良い指摘を出す根拠が無く、役と出力の形を保守する費用がかかる。手で打つ手間が実際に漏れや負担を生んだら、その記録で見直す）、エージェントが `codex review` を流す（sandbox の中から動かない）
- 採用: 履歴ごと一時的に public にする（持ち主の決定）。棄却: 今のツリーだけを別リポジトリに出す（履歴は出ないが、持ち主が A を選んだ）
- 採用: `codex/skills/` に実ファイルの写しを置き、`~/.agents/skills/` をそこだけから張り、一致を双方向の検査で守る。棄却: git の symlink を置く（持ち主が実ファイルを求めている、GitHub の画面で中身が読めない）、写しを読むだけにして配布は `skills/` から続ける（`codex/` で見たものと動くものがずれる）、片方向の比較（消した共有スキルの古い写しが配られ続ける）
- 採用: 会社 PC 向けの指示は `codex/SETUP.md` の 1 枚。棄却: README の節に置く（持ち主の指示。README は Codex 以外の話が多く、会社 PC の Codex が読む範囲を絞れない）
- 採用: grill は計画の合意まで。棄却: tasks と `check_plan.py done` まで移植する（`.claude/plans/` 固定、会社のリポジトリで計画を追跡するかが未定）

## 手順

- S1: ロール TOML の効かないキーを消し、README の「委任の構成」を直し、キーの検査を足す（red: 検査を足して既存の 2 ファイルで落ちることを先に見る）
- S2: 共有スキルを `codex/skills/` へ写し、双方向の一致の検査を足す（red: 写しを置く前に検査が 5 件とも「無い」で落ちることを先に見る）
- S3: `install.py` の `~/.claude` の有無による分岐と、`~/.agents/skills/` の配布元の `codex/skills/` への切り替え、その検査。既存の PC で `skills/<name>` を指すリンクが通常の実行と `--deploy-only` で `codex/skills/<name>` へ移り、消えたスキルの壊れたリンクは消え、外部の壊れたリンクと `~/.claude/skills` の共有スキルの参照は残り、再実行で張り直さないこと（red: 「`~/.claude` を作らない」検査と移し替えの検査が変更前に落ちることを先に見る）
- S4: `codex/agents/plan-critic.toml` と `codex/skills/grill/`（SKILL.md、plan の雛形）
- S5: `AGENTS.md` の「人が決める」（grill と merge の前の `/review`）と「委任」、予算内に収める整理
- S6: cli.md の「バージョン行を上げるとき」に 1 行
- S7: `codex/SETUP.md` と、README の短い節・既存の記述の直し
- S8: 検証。使い捨ての clone と一時 HOME でのインストール 4 通り、この PC の実 HOME での認識の確認、rollout に collaboration の呼び出しが残るかの事前確認、grill の往復と計画ファイルの試験。検証で流す `codex exec` はすべて `--ignore-rules` を付け、`--ephemeral` は付けない。使った clone のパスと導入元の SHA、codex-cli のバージョンとツールの系統を記録する

## 完了条件

- A1: `python3 tests/test_install.py` → 全件 pass。S1・S2・S3 の新しい検査は、変更前のコードで意図した理由で落ちたことを記録してある
- A2: HOME を一時ディレクトリにし、`~/.codex` だけ / `~/.codex` と `~/.claude` の 2 通りで、使い捨ての clone の `python3 install.py` と `python3 install.py --deploy-only` → 前者は `~/.claude` が作られない。4 通りとも `~/.codex/AGENTS.md`（clone の `AGENTS.md` を指す）、`~/.codex/agents/{prose-reviewer,researcher,plan-critic}.toml`（実ファイル）、`~/.agents/skills/{grill,code-comments,writing-quality,root-cause,review-triage,agent-config}`（clone の `codex/skills/<name>` を指す symlink）がある。旧配布元 `skills/<name>` を指すリンクを先に置いた HOME でも、流した後は `codex/skills/<name>` を指す
- A3: `grep -nE 'sandbox_mode|web_search' codex/agents/*.toml` → 0 件、かつ A1 にキーの検査が入っている
- A4: 実 HOME でブランチの `install.py` を流した後、使える役とスキルを `codex exec -s read-only --ignore-rules` → 役 3 つ（prose-reviewer / researcher / plan-critic）とスキル 6 つ（grill / code-comments / writing-quality / root-cause / review-triage / agent-config）を答える。あわせて A6 の rollout（V2）か `--json` の JSONL（V1）に、spawn 1 回と同じ子への追加指示 1 回以上が残る。観測手段が使えなければ「ログ非対応で未検証」として止め、往復の失敗とは分けて報告する
- A5: 全履歴へ `gitleaks git` と `trufflehog git` → 漏れ 0。公開した先の SHA とファイル一覧が承認したものと一致し、`codex/SETUP.md` の URL がその先を指す
- A6: 使い捨ての clone（作業ツリーがクリーンなことを先に確かめる）で、`$grill` を小さな題材と「確認は不要、計画ファイルを書いたら止まる」の指示で `codex exec -s workspace-write --ignore-rules` → `.plans/<YYYY>/<MM>/<DD>-<slug>.plan.md` があって読め、雛形の節が順序どおり、`critic_rounds` が 1 以上。`git status --porcelain --untracked-files=all` の差分はその 1 件だけで、保存の確認に使った一時ファイルが残っていない

## リスク

- 会社 PC のモデルが V1 / V2 のどちらを出すか分からない、バージョンが上がってツールが変わる → grill はいま出ているツールを確かめて選び、要るツールが無ければ未対応として止める
- バージョンが上がってロールで効くキーが変わる → 新しいキーを書くと検査が落ちるだけで、黙って効かない設定は入らない。逆向き（効いていたキーが効かなくなる）は検査では捕まらないので、cli.md のバージョンを上げる手順で確かめ直す
- 子は親の sandbox を継ぐので、親が workspace-write なら子も書ける → 指示で禁じるだけで、隔離はしない。脅威モデルは自分のモデルのうっかりで、攻撃者ではない
- 会社 PC の既存のグローバル規範を置き換える → 指示文の事前確認で止める。実ファイルは `.bak-<timestamp>` へ退避、別の参照先の symlink は置き換わる
- 予算内に収める整理で規範の意味が落ちる → invariant の行と停止条件は変えない。落とさずに空けられなければ持ち主に聞く
- public の間に履歴やツリーが第三者に取られる → 出す前のスキャンと一覧、SHA とファイル一覧に結び付けた承認。会社 PC で clone したらすぐ private に戻す
- 持ち主が `/review` を打ち忘れる → AGENTS.md の行で親が merge の前に頼む。漏れが実際に起きたら `code-reviewer` の役を見直す

## 未解決

なし

## 変更履歴

- 2026-10-09 / 公開を案 A に決め、merge の前の `/review` と共有スキルを足し、superpowers の紹介を外した / 持ち主の決定。差分レビューの入れ方は新しい Codex の会話（01a11f66-a09f-70d3-bb5e-7d0042648d7c）で議論 / Go は未取得なので不要
- 2026-10-09 / 手順 S8（公開）を外し、方針 8 で merge の後に行って A5 で確かめる形にした / 公開はコミットを伴わず、tasks のどのタスクにも割り当てられないため / Go は未取得なので不要
- 2026-10-09 / 共有スキルの写しを `codex/skills/` に置いて Codex への配布元にし、会社 PC 向けの指示を `codex/SETUP.md` に移し、完了後に plan と tasks を消す / 持ち主の決定。新しい Codex の会話（01a11f70-b48e-70e1-bf8c-3da3474932e9）で議論 / Go は未取得なので不要
- 2026-10-09 / 締めの順序（削除前に done と完了条件、削除のコミット、最終レビューと CI、merge、公開、A5）を方針 10 に書いた / 公開を承認した SHA が後から変わらないように（Codex の指摘 C7） / Go は未取得なので不要
- 2026-10-09 / grill の計画の保存先を `.codex/plans/` から `.plans/`（リポジトリの指示に規定があればそちら）へ変え、子を起動する前の書き込みの確認と、最後の保存の読み戻しを足した。cli.md の確かめ直しに sandbox が止めるディレクトリを足し、A6 を直した / 実測で `.codex/` が sandbox に書き込みを止められ、計画が保存できなかったため。新しい Codex の会話（01a11f85-b348-7370-a8f3-a4bebd3c480b）で議論 / Go は取り直さない（保存先の名前を変えるだけで、範囲・依存・データの扱いは変わらない。持ち主へ報告する）
