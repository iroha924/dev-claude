---
paths:
  - "**/package.json"
  - "**/package-lock.json"
  - "**/pnpm-lock.yaml"
  - "**/yarn.lock"
  - "**/bun.lock"
  - "**/bun.lockb"
  - "**/pyproject.toml"
  - "**/requirements*.txt"
  - "**/uv.lock"
  - "**/poetry.lock"
  - "**/go.mod"
  - "**/go.sum"
  - "**/Cargo.toml"
  - "**/Cargo.lock"
  - "**/Gemfile"
  - "**/Gemfile.lock"
  - "**/composer.json"
  - "**/composer.lock"
  - "**/pom.xml"
  - "**/build.gradle"
  - "**/build.gradle.kts"
  - "**/Pipfile"
  - "**/Pipfile.lock"
  - "**/setup.py"
  - "**/mix.exs"
  - "**/pubspec.yaml"
---

# 依存を足すときの確認

**この rule は補助である。**`paths` 付きの rule は、Claude が一致するファイルを**読み書きしたとき**にだけ載る
（公式: "A path-scoped rule loads when Claude uses the Read, Write, or Edit tool on a matching file. It also loads when Claude views a matching file with a Bash command that counts as a read, such as `cat` or `head` on a single file."、2026-10-09 に確認）。
`npm install foo` のようにコマンドだけで足す経路では載らず、Codex には `paths` の機構自体が無い。
**両ホストでの被覆は常時規範の 1 項目が担い、ここはその手順を置く場所である。**

## 実在と来歴を確かめる

install する前に、公式レジストリか配布元で次を見る。

- レジストリに実在するか。名前の綴り、scope、ハイフンとアンダースコアの違い
- 初回公開日が不自然に新しくないか。目的の機能に対して実績が短すぎないか
- ダウンロード数と依存元が極端に少なくないか。同名・類似名の本家が別にないか
- リポジトリと issue が実在し、公開されている配布物と対応しているか

**実在するだけでは通さない。**slopsquatting は攻撃者がその名前を先回りして登録する攻撃なので、
悪意あるパッケージもレジストリに実在する。判定の軸は実在ではなく来歴である。

## lockfile

- lockfile を pin し、hash 検証を有効にする（pnpm なら `pnpm-lock.yaml` の integrity、
  npm なら `package-lock.json`）
- lockfile 更新の diff で、**新規に増えたパッケージを目視する**。直接足したもの以外に増えた
  推移依存が、確認していない名前でないか

lockfile の確認は install の後になる。その時点で lifecycle script は既に走り得るので、
これは install 前の来歴確認の代わりにはならない。

## エージェントが出した名前

**LLM は存在しないパッケージ名を高頻度でもっともらしく生成する。**自分が提案した名前も例外ではない。
提案した側と検証する側が同じであることを前提に、レジストリで引いてから書き込む。

関連: エージェント基盤そのものが攻撃面になる問題は [ai-agent-security.md](ai-agent-security.md)。
