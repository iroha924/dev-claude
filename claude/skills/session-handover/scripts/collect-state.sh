#!/usr/bin/env bash
# プロジェクト状態を自動収集して JSON 形式で出力する。
# 引き継ぎドキュメント生成時に冒頭で実行し、結果を各ファイルに埋め込む。
#
# 使い方:
#   bash ~/.claude/skills/session-handover/scripts/collect-state.sh
#   bash ~/.claude/skills/session-handover/scripts/collect-state.sh /path/to/repo
#
# 出力: JSON（機械処理可能）+ 人間可読サマリ（stderr）

set -e

TARGET_DIR="${1:-.}"
cd "$TARGET_DIR"

# 全体を JSON で出す（失敗してもキー欠損で続行）
json_field() {
  local key="$1"
  local value="$2"
  value=$(printf '%s' "$value" | tr '\n' ' ' | sed 's/"/\\"/g')
  printf '  "%s": "%s",\n' "$key" "$value"
}

json_array() {
  local key="$1"
  shift
  printf '  "%s": [\n' "$key"
  local first=1
  for v in "$@"; do
    v=$(printf '%s' "$v" | sed 's/"/\\"/g')
    if [ $first -eq 1 ]; then
      printf '    "%s"' "$v"
      first=0
    else
      printf ',\n    "%s"' "$v"
    fi
  done
  printf '\n  ],\n'
}

echo "{"
json_field "timestamp" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
json_field "target_dir" "$(pwd)"

# Git 情報（git リポ外でも落ちない）
if git rev-parse --git-dir > /dev/null 2>&1; then
  json_field "is_git_repo" "true"
  json_field "branch" "$(git branch --show-current 2>/dev/null || echo '')"
  json_field "head_commit" "$(git log -1 --format='%H %s' 2>/dev/null || echo '')"
  json_field "remote_url" "$(git remote get-url origin 2>/dev/null || echo '')"

  # 最近のコミット 10 件（スペース区切り文字列にしてから出力）
  RECENT_COMMITS=$(git log --oneline -10 2>/dev/null | head -10)
  json_field "recent_commits" "$RECENT_COMMITS"

  # 未コミット変更
  UNCOMMITTED=$(git status --short 2>/dev/null | head -20)
  json_field "uncommitted_changes" "$UNCOMMITTED"

  # 直近 5 commits の変更ファイル
  RECENT_FILES=$(git log --name-only --format='' -5 2>/dev/null | grep -v '^$' | sort -u | head -20)
  json_field "recently_modified_files" "$RECENT_FILES"

  # ahead/behind from origin (存在する場合のみ)
  if git rev-parse --verify "origin/$(git branch --show-current)" >/dev/null 2>&1; then
    AHEAD=$(git rev-list --count "origin/$(git branch --show-current)..HEAD" 2>/dev/null || echo 0)
    BEHIND=$(git rev-list --count "HEAD..origin/$(git branch --show-current)" 2>/dev/null || echo 0)
    json_field "ahead" "$AHEAD"
    json_field "behind" "$BEHIND"
  fi
else
  json_field "is_git_repo" "false"
fi

# GitHub PR 情報（gh コマンドがあれば）
if command -v gh >/dev/null 2>&1; then
  PR_INFO=$(gh pr view --json number,state,title,url 2>/dev/null || echo '')
  json_field "pr_info" "$PR_INFO"
else
  json_field "pr_info" ""
fi

# プロジェクトタイプ自動検出
PROJECT_TYPE="unknown"
[ -f "package.json" ] && PROJECT_TYPE="node"
[ -f "Cargo.toml" ] && PROJECT_TYPE="rust"
[ -f "pyproject.toml" ] && PROJECT_TYPE="python"
[ -f "go.mod" ] && PROJECT_TYPE="go"
json_field "project_type" "$PROJECT_TYPE"

# 最後の要素はカンマなしで
printf '  "_end": "marker"\n'
echo "}"

# 人間向けサマリを stderr へ
{
  echo ""
  echo "=== Collected Project State ==="
  echo "Target: $(pwd)"
  if git rev-parse --git-dir > /dev/null 2>&1; then
    echo "Branch: $(git branch --show-current 2>/dev/null)"
    echo "Behind origin: $(git rev-list --count HEAD..origin/$(git branch --show-current) 2>/dev/null || echo N/A)"
    echo "Uncommitted files: $(git status --short 2>/dev/null | wc -l | tr -d ' ')"
  fi
  echo "==============================="
} 1>&2
