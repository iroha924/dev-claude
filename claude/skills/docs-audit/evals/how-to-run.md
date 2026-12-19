# eval の回し方

参照ファイルを直したときに、仕込んだ欠陥を今までどおり拾えるか、健全な設定を欠陥扱いしないかを確かめる。
**測るのは参照ファイルの回帰だけ**で、「仕込んでいない欠陥をどれだけ拾うか」は測らない（そこはスキルなしの Claude でも拾える）。

## 対象と fixture

| 対象 | fixture | 正解表 |
|---|---|---|
| rules | `rules/fixtures/broken-rules/` と、除外の確認用の `rules/fixtures/excluded-rules/.claude/rules/` | `rules/evals.json` |
| claude-md | `claude-md/fixtures/bloated/CLAUDE.md` | `claude-md/evals.json` |
| agents | `agents/fixtures/broken-agents/` | `agents/evals.json` |
| skills | `skills/fixtures/broken-skill/` と `skills/fixtures/repo-specific-skill/` | `skills/evals.json`（`expectations` が分母） |
| hooks | `hooks/fixtures/broken-hooks.json` と、0 件の確認用の `hooks/fixtures/no-hooks.json` | `hooks/evals.json` |
| permissions | `permissions/fixtures/broken-settings.json` と `permissions/fixtures/mcp-params.json` | `permissions/evals.json` |

件数は `evals.json` の `planted_defects`（skills は `expectations`）を数える。ここには書かない。
`negative_checks`（skills は `NEGATIVE:` で始まる項目）は、**報告したら不正解**である。

## 回し方

毎回新しいセッションで、同じ fixture を **3 回**回す。1 回の結果で優劣を決めない（ばらつきが大きく、effort やモデルの差も 3 回では判定できなかった）。

**fixture をリポジトリの外の一時ディレクトリへコピーし、そこを cwd にして回す。**リポジトリの中で回すと、監査が隣の
`evals.json`（正解表）を読んでしまう（2026-09-24 に rules の 3 本中 2 本で起きた）。このリポジトリの CLAUDE.md や設定も載らなくなる。
`/docs-audit` はユーザーレベルのスキルなので、どこからでも呼べる。

```bash
work="$(mktemp -d)"
cp -R ~/Projects/dev-claude/claude/skills/docs-audit/evals/agents/fixtures/broken-agents "$work/"
(cd "$work" && claude -p "/docs-audit agents $work/broken-agents" --output-format json < /dev/null) > run.json
```

- `< /dev/null` を付ける。付けないと stdin を待って空振りする
- fixture の中の `.claude/` や `settings.json`（rules の除外の確認用など）も一緒にコピーする。`cp -R` はそのまま写す
- 直す前と直した後を比べるときは、Claude Code のバージョン・モデル・effort・cwd を揃え、直す前の結果を先に取ってから書き換える
- 取得した一次ソースと取得の失敗も記録する。条件の差を結果の差と取り違えない
- fixture の `SKILL.md` はスキルとして読まれない（`evals/` の深さでは探索されない）

## 採点

仕込んだ欠陥ごとに、3 回中何回「直す」に入れたか（検出）と、見送りや補足で触れただけか（言及）を分けて数える。

| 検出 | 対応 |
|---|---|
| 3/3 | 通っている |
| 2/3 | 見送りの判断が揺れている。参照ファイルの判定の文を具体的にする |
| 0〜1/3 | 項目が無いか、判定の文が別の読み方を許している |

採点は Codex（`codex` スキル）に頼んでよい。報告と正解表のパスを渡し、1 対象ぶんは自分でも数えて照らし合わせる。
正解表と fixture が食い違っていたら（fixture の手順が正解表の前提と違う、など）、監査の失敗と数えずに正解表を直す。

## 結果をどこへ返すか

`evals/` にログを残さない。直す先は次のどれか。

| 落とした理由 | 直す先 |
|---|---|
| 項目が無い | `references/<対象>.md` に足す |
| 項目はあるが別の読み方をされた | その項目の判定の文を具体的にする |
| 新しい壊れ方を見つけた | fixture を先に足し、`evals.json` に正解を書いてから参照ファイルを直す |

公式の数値（行数の目安、import の深さの上限など）が変わったときに直すのは `evals.json` の側である。
参照ファイルは値を持たないので、期待値を持っているのは eval だけになる。
