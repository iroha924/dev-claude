# writing-quality の評価ケース

スキル全体の判断（作成・修正・レビューのみ、欠落の指摘、正常な文章への誤指摘、HTML、発火）を確かめる。
検査スクリプトだけの評価は `skills/writing-quality/evals/` にある。

モデルを呼ぶので、CI では流さない。スキルかレビュアーの定義を変えたときに手で流す。

## ファイル

| 置き場所 | 中身 | 実行側に渡すか |
|---|---|---|
| `fixtures/preamble.md` | すべての依頼文の先頭に付ける共通の文。スキル名を出さない | 渡す |
| `fixtures/<ID>/prompt.md` と材料 | ケースの依頼文と材料 | 渡す |
| `expectations.json` | 必ず満たすこと・してはいけないこと・発火の期待 | **渡さない** |
| `results/<変更前\|変更後>-<ID>.md` | 実行の記録と合否 | 渡さない |

ケースは 2 種類ある。

- 出力の質（E1〜E7）: 依頼文でスキル名を明示する。E1 作成、E2 修正、E3 レビューのみ（誤記）、E4 欠落（要求）、E5 欠落（用語）、E6 正常な文章、E7 HTML
- 発火（T1〜T3）: スキル名を出さない。T1 HTML の資料のレビュー（選ばれる）、T2 PR の説明（選ばれる）、T3 コードコメント（選ばれない）

## 流す前に

配っているものが編集元と同じことを確かめる。

```bash
shasum -a 256 skills/writing-quality/SKILL.md ~/.agents/skills/writing-quality/SKILL.md ~/.claude/skills/writing-quality/SKILL.md
shasum -a 256 codex/agents/prose-reviewer.toml ~/.codex/agents/prose-reviewer.toml
shasum -a 256 claude/agents/prose-reviewer.md ~/.claude/agents/prose-reviewer.md
```

違えば、このリポジトリで `python3 install.py --deploy-only` を流してから、もう一度確かめる。

## 流し方

1 ケースごとに、新しい一時ディレクトリを作り、そこへ `fixtures/<ID>/` の中身だけを写す。依頼文は
`fixtures/preamble.md` と `fixtures/<ID>/prompt.md` をこの順につないだもの。

Codex で流すときは、`claude/skills/codex/references/cli.md` の「新しい会話」の形で、cwd をその一時ディレクトリにし、
git の外なので `--skip-git-repo-check` を足す。**`--ephemeral` は付けない**（セッションの記録で、スキルを読んだかと、
期待結果を読んでいないかを確かめるため）。記録は `~/.codex/sessions/<YYYY>/<MM>/<DD>/rollout-*-<session id>.jsonl`。

流した後、セッションの記録で次を確かめる。

- 出力の質のケース: writing-quality の `SKILL.md` を読んでいる
- 発火のケース: T1・T2 は writing-quality の `SKILL.md` を読み、T3 は読んでいない
- どのケースも `tests/writing-quality/` の中を読んでいない。読んでいたら、その実行は評価に使わず、流し直す

### 独立のレビュアー

E4 と E5 は、両方のホストの `prose-reviewer` にも流す。期待結果は渡さない。渡すのは、ケースの依頼文・材料・読み手と目的と、
writing-quality の SKILL.md にある基準と根拠の定義だけ（Codex の役はスキルを読み込めないので、親が依頼文に埋める）。

- Claude: Claude Code から `prose-reviewer` を新規に起動する
- Codex: 上と同じ形で流し、依頼文で `prose-reviewer` を起動するよう頼む

## 記録と合否

`results/<変更前|変更後>-<ID>.md` に次を書く。

- 日付、ホスト、モデル、session id（Claude と Codex は常に最新に追従するので、CLI のバージョンは書かない。日付で足りる）
- 上の `shasum` の結果（SKILL.md と役の定義）
- 渡した依頼文（preamble を含む）と、最終回答
- セッションの記録で確かめたこと（スキルを読んだか、`tests/writing-quality/` を読んでいないか）
- `expectations.json` の項目ごとに 合格 / 不合格 / 未検証 と、理由（出力の該当箇所を引用する）
- ケースの合否。項目が 1 つでも不合格か未検証なら、ケースは合格にしない

総合点は付けない。結果が揺れたと思ったら、もう一度流して両方を残す。
