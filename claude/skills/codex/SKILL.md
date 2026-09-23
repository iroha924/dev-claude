---
name: codex
description: 調査・文章のレビュー・差分のレビュー・判断の突き合わせを Codex（codex exec）に頼み、結果を受け取る。researcher や prose-reviewer を振るとき（同じ依頼を Codex にも並行で出す）、一次情報で決まらない判断や規範どうしの衝突を別のモデルと突き合わせるとき、PR を merge する前に使う。Codex に実装や修正を任せるときには使わない（codex プラグインの `codex:rescue` を使う）。
---

# Codex に頼む

## 頼み方

依頼文と出力は実行ごとに別の一時ディレクトリに置く。前回の出力を今回の結果と取り違えないため。
Bash の呼び出しをまたいでシェル変数は残らないので、パスは実際の値で書く。

1. `mktemp -d`（scratchpad があれば `mktemp -d <scratchpad>/codex.XXXXXX`）を流し、出たパスを `<dir>` とする
2. `<dir>/prompt.md` に依頼文を書く
3. Bash の `run_in_background` で投げ、完了の通知を待つ。途中で止めない

```bash
codex exec -s read-only --ephemeral -o <dir>/out.md - < <dir>/prompt.md > <dir>/log 2>&1
```

- モデルと effort は渡さない。`~/.codex/config.toml` に従う
- cwd は対象のリポジトリにする。git リポジトリの外で頼むなら `--skip-git-repo-check` を足す

依頼文に入れるもの:

- 範囲（`git diff <base>..<head>`、ファイル、問い）
- 持ち主が決めたこと。指摘の対象にしないと書く
- 受け入れ条件
- 返す形。レビューなら重い順・`file:line`・確かさ（再現済み / 読んで確定 / 推測）、調査なら答え・根拠（URL と引用）・未確認
- ファイルを書き換えないこと、別の AI（`claude`、`codex exec`）を起動しないこと
- 文章のレビューなら、下書きの本文・rubric・確認済みの事実・テンプレートを本文に埋める。
  素の `codex exec` は writing-quality を読み込んでいない

**Claude 側の結論と自分の見立ては渡さない。**渡すと独立した判断ではなくなる。

## 並行で出すとき

`researcher` や `prose-reviewer` を振るときは、同じ依頼を Codex にも同時に出し、両方が返ってから突き合わせる。
Claude 側の役（`researcher` と `prose-reviewer`）は `Bash` を持たないので、Codex を起動するのは親である。
**Codex の `read-only` は書き込みを止めるが、読み取りは隔離しない**（README「委任の構成（素の claude で始める）」の実測）ので、隔離の根拠にしない。

## 受け取り方

- `<dir>/out.md` が最終の答え。読んだら `<dir>` を消す
- 終了コードが 0 でない、または `out.md` が空なら `<dir>/log` を読む。利用上限・障害で返らなかったら
  「Codex のレビュー未完了」と明示する。**Codex の沈黙を合意に読み替えない**
- 指摘は主張として扱う。コードか再現で裏を取ってから受け入れる。採否は `review-triage` スキル
- 議論を続けるときは、前回の要点と受け入れた点を依頼文に書いて新しく投げる（`--ephemeral` なので継続できない）
