---
name: grill-codex
description: 戻しにくい変更の計画を Codex と詰め、計画と依存付きのタスクを検査し、承認後に実装と検証を進める。schema・移行・書き込み経路・権限・公開契約・リリース・セキュリティを扱うとき、計画作成や Codex との議論を頼まれたとき、tasks の続きから再開するときに使う。単発の調査・差分レビューは codex を使う。
allowed-tools: Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/check_plan.py *)
---

# 計画を Codex と詰め、tasks のとおりに実装して完了を確かめる

今は使えない。2026-11-08 から持ち主の Codex は無料プランで、`codex exec` が失敗する（設定のモデルが 400 を返す）。流さずに、流していないことと理由を報告や PR 本文に書く。

1 回きりの依頼は `codex` スキルが持つ。このスキルは、同じ Codex の会話を続けて合意まで議論し、その合意を plan と tasks に落として実装し切る点が違う。
以下で `<skill>` は `${CLAUDE_SKILL_DIR}`（このスキルのディレクトリ）を指す。

## Triggers

- 戻しにくい領域（schema・マイグレーション・書き込みの経路・権限・公開契約・リリース・セキュリティ）に触れる変更に入る前
- 持ち主が「Codex と詰めて」「計画を作って」と言ったとき
- `.claude/plans/` の `<X>.tasks.md` の続きから実装を再開するとき

## Does not trigger

- 実装の後の差分レビュー、1 回で済む調査や判断の突き合わせ（`codex` スキル）
- 文書・設定の整理、リネームなど、挙動を変えない可逆な作業
- 戻しにくい領域に触れない機能追加や修正（計画を直接出して Go を取る）
- plan / tasks を git で追跡しないリポジトリ（コミットの履歴でチェックを確かめるため）

## ファイル

- `.claude/plans/<YYYY>/<MM>/<DD>-<slug>.plan.md` と、同じディレクトリの `<DD>-<slug>.tasks.md`。`<DD>-<slug>` を一致させる（1 件 1 組）
- plan は合意と判断の記録、tasks は実装の順序と進み具合。進み具合は plan に書かない
- 雛形: [assets/plan-template.md](assets/plan-template.md)、[assets/tasks-template.md](assets/tasks-template.md)。見出しと順序を変えない
- 旧名（`.plan.md` の付かない）の計画ファイルは移行せず、検査もしない

## 流れ

各段に入るときに、右の列のファイルを読む。

| 段 | すること | 読むもの |
|---|---|---|
| 1 | 対象と持ち主の決定事項を書き出し、コードと一次情報を読む | [references/planning.md](references/planning.md) |
| 2 | Codex と議論して合意する（上限 4 往復） | 同上 |
| 3 | plan を雛形どおりに書く | 同上 |
| 4 | セルフチェック: `check_plan.py plan` と AI の検査表 | 同上 |
| 5 | 承認を求める範囲を整理する | 同上 |
| 6 | plan から tasks を書く | 同上 |
| 7 | セルフチェック: `check_plan.py tasks` と AI の検査表 | 同上 |
| 8 | 計画の要点とタスクをまとめて提示し、Go を一度だけ取る | 同上 |
| 9 | 作業ブランチを切り、plan と tasks を最初のコミットに入れる | [references/implementing.md](references/implementing.md) |
| 10 | tasks の「進め方」どおりに 1 タスクずつ実装し、終えたコミットの中でチェックを付ける。戻しにくい変更だけ途中でレビューする（implementing.md） | 同上 |
| 11 | 実装作業の終わり（完了の宣言ではない） | [references/finishing.md](references/finishing.md) |
| 12 | `check_plan.py done`、plan の完了条件の全件実行、差分レビュー、CI | 同上 |

- 同じ範囲に Go が出ていれば、8 で再確認しない
- 実装中に範囲・公開インターフェース・依存・データが変わるなら、implementing.md の手順で plan を直して Go を取り直す
- 12 で直すことが出たら、直しもタスクとして足して 9〜12 を回す

## 検査器

```bash
python3 <skill>/scripts/check_plan.py plan  <X>.plan.md
python3 <skill>/scripts/check_plan.py tasks <X>.tasks.md   # 対の plan も検査する
python3 <skill>/scripts/check_plan.py done  <X>.tasks.md   # 全完了と、チェックを付けたコミットに実装が入っているか
```

- 違反は `<file>:<line>: <何が違う>。<どう直す>` で出る。0 で終わるまで直して流し直す
- 見るのは書式と git の履歴だけ。テストの成否と実装の正しさは見ない。記載のコマンドを実行しない
- done が防ぐのは正直な実装者のうっかりまでで、細工した履歴は対象外。チェックを付けたコミットが `.claude/plans/` の外で、そのタスクの変更欄のファイルを変えていることまでを見る。変更欄の重なるタスクどうしは区別できない
- 「検査できなかった」は通っていない扱い

## Codex の起動と再開

コマンドは `codex` スキルの `references/cli.md`（`~/.claude/skills/codex/references/cli.md`）にだけある。呼ぶ前に読み、そこの新しい会話と resume の形をそのまま使う。
依頼文と出力は `<dir>`（planning.md の 2 で作る一時ディレクトリ）に置く。

- 議論の往復は cli.md のスキーマ付きの形で、`discuss.schema.json` を使う。タスクごとのレビューは `review.schema.json`（implementing.md）
- `--ephemeral` を付けない（付けると続きを話せない）。`<dir>/log1` の `session id:` を控え、`--last` ではなくその id で再開する
- 1 往復 10〜15 分かかる。途中で止めない
- 失敗の見分け: 終了コードが 0 でない、出力が空、JSON として読めない、`session id` が無い。同じ依頼文で 1 度だけやり直し、それでも失敗したら
  議論を止めて持ち主へ報告する。**Codex の沈黙を合意に読み替えない**

## 実装の後

最後の全差分のレビューは `codex` スキルで、新しい会話で頼む（finishing.md の 12 段目）。合意した計画の方針を見直す相談だけがこのスキルに入る。
