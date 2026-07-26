# Git コミットルール

## コミットメッセージ

- **1行のサブジェクトのみ**（本文・概要は不要）
- Co-Authored-By は**付けない**
- **Conventional Commits** 形式: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`, `perf:`, `build:`
- 日本語 OK
- 命令形で書く（「追加した」ではなく「追加」）

## ブランチ操作

- `main` / `master` への `--force` push は**避ける** (reflog なしの完全 force は禁止)
- `--force-with-lease` は **許可** (上流が想定通りなら通り、race があれば reject される — solo dev / 短命 branch には十分安全)
- `--no-verify` で hook をスキップしない
- amend よりも**新規コミット**を優先する
