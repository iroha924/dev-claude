# Gitコミットルール

## コミットメッセージ

- **1行のサブジェクトのみ**（本文・概要は不要）
- Co-Authored-Byは**付けない**
- **Conventional Commits** 形式: `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`, `perf:`, `build:`
- 日本語OK
- 命令形で書く（「追加した」ではなく「追加」）

## ブランチ操作

- `main` / `master`への`--force` pushは**避ける** (reflogなしの完全forceは禁止)
- `--force-with-lease`は **許可** (上流が想定通りなら通り、raceがあればrejectされる — solo dev / 短命branchには十分安全)
- `--no-verify`でhookをスキップしない
- amendよりも**新規コミット**を優先する
