---
name: context-diet
description: >
  .claude/rules/ が毎ターン食っているコンテキストを実測し、削減する。
  何がいつロードされるかを frontmatter から計測し、壊れた paths・どこでも発火しない
  paths・振る舞いがトリガーなのに paths で絞られたルールを検出して是正する。
  削るのは誤り・重複・参照先の消滅に限定し、削減後は参照が切れていないことを機械的に
  検証する。プロジェクト (.claude/rules/) とユーザー (~/.claude/rules/) の両方で使える。
  静的な品質監査には使わない（/rules-audit を使用）。CLAUDE.md 単体の点検にも
  使わない（/claude-md-audit を使用）。
when_to_use: >
  「rules が多すぎてコンテキストが重い」「ルールを棚卸ししたい」「起動時のトークンを減らしたい」
  と言われたとき。ルールが増え続けて手が付けられなくなったとき。ルールを書いたのに守られない
  とき（ロードされていない可能性がある）。監査だけして直さないなら /rules-audit を使う。
argument-hint: "[rules-dir] [--measure-only]"
allowed-tools: Read, Glob, Grep, Edit, Write, WebFetch, Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/*), Bash(grep *), Bash(git *)
---

# /context-diet — ロード量の実測と削減

**N が数えるのは `rules/` のファイル数だけである。**CLAUDE.md と AGENTS.md は含まない —
どれが実際に載るかは版・`instructionFiles`・実行環境で決まり、静的には決まらない。

**目的は行数を減らすことではない。** 任意の 1 タスクで同時に有効になるルールの数 N を下げる。指示数が増えると全指示の同時遵守が大きく落ちるという実証（[references/evidence.md](references/evidence.md) §1）に接続する指標がこれだけで、トークン数はその理論と接続しない。

## フェーズ0: 知識更新

**WebFetch** `https://code.claude.com/docs/en/memory` — 「`.claude/rules/` の節を抽出: `paths` の書式と評価タイミング、`paths` なしの扱い、ブレース展開の予算、glob の `[` の扱い、`/compact` 後の再注入」

**WebFetch** `https://code.claude.com/docs/en/hooks` — 「`SessionStart` の matcher 値と、stdout が context に入るイベントの一覧」

取得した仕様が [references/decision-rules.md](references/decision-rules.md) §4 と食い違っていたら**新しい方を使い**、報告に「今回新たに適用したルール」として書く。`paths` の仕様は細かく、**壊れてもエラーが出ない**種類の欠陥を生む。

WebFetch に失敗したら references 単体で進め、報告に「一次ソース未取得」と明記する。

## フェーズ1: 計測

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py                  # 現状
python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py --base HEAD~10   # 比較する ref がある場合
python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py --dir path/to/rules  # 対象を明示
```

**`--measure-only` が渡されたら、この節の出力を報告して終了する。**以降のフェーズへ進まない。

出力は 3 つ。**この時点では何も直さない。**

| 見るもの | 意味 |
|---|---|
| シナリオ別の N とトークン | 代表ファイルごとに、そのとき何個のルールが載るか |
| 常時ロード（`paths` なし） | 毎セッション必ず載る固定費 |
| 要確認の frontmatter / 全ファイル対象 / 0 件マッチ | 機構が壊れている候補 |

代表シナリオはリポジトリの実ファイルから自動で選ばれる（ルールの `paths` が実際に当たる組み合わせを頻度順に）。**構成を仮定していないので、どのプロジェクトでも動く。**

## フェーズ2: 診断

計測結果を 4 つの観点で読む。**ここで初めて「なぜそうなっているか」を調べる。**

1. **機構の破損** — `paths` が YAML として不正で常時ロードに落ちていないか。0 件マッチのパターンが生成物・gitignore 対象・別リポジトリを指していないか
2. **トリガーの型の取り違え** — 振る舞いがトリガーのルール（コミット、外部投稿、subagent 出力の受領、Bash 実行）が `paths` で絞られていないか。逆にファイルが決まっているルールが常時ロードになっていないか
3. **参照の健全性** — ルールが言及している skill / agent / ファイルが実在するか。`grep` で 1 件ずつ確かめる
4. **実装との矛盾** — ルールに書かれた値・命名・手順が、実際のスクリプトや設定と一致するか。**ここは自動化できないので読む**

判定基準は [references/decision-rules.md](references/decision-rules.md)。

## フェーズ3: 是正案を出して合意する

**削る前に参照の向きを確かめる。** ここを取り違えると、移送した瞬間に大量の参照が切れる。

```bash
grep -rn "rules/<name>.md" --include="*.md" . | grep -v "^./<rules_dir>"
```

被参照が多いルールは移送先ではなく**ハブ**である。skill へ寄せると壊れる。

**立証責任は削る側にある。** 過剰ロードのコストはトークンで、過少ロードのコストはインシデントで支払われる。「量が多い」は削除の理由にならない（[references/decision-rules.md](references/decision-rules.md) §2）。

案は次の粒度で出し、ユーザーの合意を取ってから適用する。

```
| ファイル | 現状 | 変更後 | 理由 |
|---|---|---|---|
| security.md | paths 壊れ（常時ロード） | + `**/prisma/migrations/**` | RLS 規約は migration を書く人に効く必要がある |
```

## フェーズ4: 適用

[references/decision-rules.md](references/decision-rules.md) §5 の順序で進める。特に:

- **`paths` を直すときは「直す」と「広げる」を同時にやる。** 壊れた `paths` を正しい YAML にするだけだと、それまで常時ロードで効いていた節が該当者の目の前から消える
- **振る舞いトリガーの昇格（`paths: "**/*"` → `paths` 記述なし）と、壊れた `paths` の是正は同一コミットにする。** 分けると中間状態で起動時ロードが膨らむ
- `paths` で表現できない条件（worktree か、ブランチ名、他ファイルの存在）は hook へ。**hook を足したらテストも足す** — hook は壊れても無音

## フェーズ5: 検証

```bash
python3 ${CLAUDE_SKILL_DIR}/scripts/verify.py --base <変更前の ref>
```

検査するのは 3 点。**削減で最も起きやすい事故は「他のファイルが節名で参照している見出しを消すこと」**で、参照は grep で解決しているため消した瞬間に無言で切れる。

| 検査 | 落ちたときの意味 |
|---|---|
| 参照されている節の削除 | その参照が解決しなくなる |
| コードフェンスの対応 | 削除でブロックが壊れた |
| frontmatter の YAML 妥当性 | `paths` が無効化され常時ロードに落ちた |

そのうえで `measure.py --base` を再実行し、N が実際に下がったことを確認する。

## フェーズ6: 報告

```
## context-diet: <rules_dir>

**ルール数: {N}** | **常時ロード: {N} ファイル / {N} tok** | **変更: {N} ファイル**

| シナリオ | before N | after N | before tok | after tok |
|---|---|---|---|---|

### 直した
1. <何をどう変えたか> — <それで何が防がれるか>

### 触らなかった
1. <何を> — <なぜ残したか>

### 今回新たに適用したルール
### この作業で測れないこと
```

**末尾 2 節は必須。**

「測れないこと」には最低限これを書く。**静的解析と概算であって、実測ではない。**

| 測れない | 測るには |
|---|---|
| 実際にロードされたか | `/context` の Memory files、`InstructionsLoaded` hook。**直接読まれた `AGENTS.md` はどちらにも出ない**ので、対話セッションの開始時に出る `no CLAUDE.md found; AGENTS.md loaded: <path>` の行を見る |
| ロードされたうえで守られたか | 該当する作業を実際に回す |
| 正確なトークン数 | `/context`（`measure.py` は CJK 1.0 / 他 3.7 char の概算） |
| セッション開始時に実際に載っている総量 | `claude -p "ok" --output-format json` の `usage`（`input_tokens` + `cache_creation_input_tokens` + `cache_read_input_tokens`）。**`measure.py` が数えるのは `rules/` だけ**で、CLAUDE.md と AGENTS.md は含まない。配備物を使う構成では、生成物が更新されるまで編集が反映されない点に注意 |

## トラブルシューティング

- **ルールディレクトリが見つからない**: `.claude/rules` と `claude/rules` を探す。設定の実体を `claude/` に置いて `~/.claude` からリンクする構成があるため両方見ている。それ以外の場所なら引数で渡す
- **0 件マッチなのに実際は効いている**: `git ls-files` に出ないファイル（gitignore 対象、worktree 内、生成物）を指している。実害の有無は人間が判断する
- **`p^N` の N をどう数えるか**: `measure.py` が数えるのはルール**ファイル**数であって指示数ではない。指示数はそれより多い。比較には使えるが、絶対値を遵守率の式へ直接入れない
- **PyYAML が無い**: frontmatter は最小パースにフォールバックする。ただし「YAML として不正」の検出精度が落ちるので、`pip install pyyaml` が望ましい

## このskillを直したとき

`scripts/*.py` を変えたら、**実在するリポジトリで 1 回流してから**コミットする。両スクリプトとも副作用が無いので安全に試せる。特に `measure.py` の glob 実装は Claude Code 本体の実装と別物なので、判定がずれていないかを実ファイルで確かめる（`--json` で差分を取るとよい）。
