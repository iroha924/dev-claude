#!/usr/bin/env bash
# dev-flow: 変更ファイルから SEV を機械的に算出し、レビュー規模プロファイルを出力する。
# 「判断」でなく「機構」でレビュー観点数・エージェント tier を決めるための deterministic step。
# 出典: monopoly-source/.claude/rules/sev-classification.md
#
# usage:
#   review-scale.sh [base_ref]         # 既定 base_ref=origin/main。cwd の git repo の diff を見る
#   review-scale.sh --files "a b c"    # ファイル一覧を直接渡す（設計フェーズ等 diff 前でも使える）
#
# 出力: SEV=<1..5> と PROFILE ブロック（設計/実装の観点セット・エージェント tier）。

set -euo pipefail

base_ref="origin/main"
files=""
if [[ "${1:-}" == "--files" ]]; then
  # スペース/改行区切りの複数ファイルを1行1ファイルに正規化
  files="$(printf '%s' "${2:-}" | tr ' ' '\n')"
else
  base_ref="${1:-origin/main}"
  # working tree + committed の両方を拾う（未コミットでも動く）
  files="$(git diff --name-only "${base_ref}...HEAD" 2>/dev/null || true)
$(git diff --name-only 2>/dev/null || true)
$(git diff --name-only --cached 2>/dev/null || true)"
fi
files="$(printf '%s\n' "$files" | sed '/^$/d' | sort -u)"

if [[ -z "$files" ]]; then
  echo "SEV=5"
  echo "REASON=変更ファイルなし（base=${base_ref}）"
  echo "PROFILE=none"
  exit 0
fi

sev=5
reason=""
bump() { # $1=level $2=file
  if (( $1 < sev )); then sev=$1; reason="$2"; fi
}

while IFS= read -r f; do
  [[ -z "$f" ]] && continue
  # 非プロダクト（test/docs/.claude）を最優先で判定（ディレクトリより先）。
  # 出典 sev-classification.md: **/*.test.ts / *.md / .claude/** = SEV-5
  case "$f" in
    *.test.ts|*.e2e-spec.ts|*.md|.claude/*) bump 5 "$f (test/docs/config)"; continue;;
  esac
  case "$f" in
    packages/onetag-database/prisma/migrations/*|packages/onetag-database/prisma/schema.prisma) bump 1 "$f (DB schema/migration)";;
    apps/onetag-tracker/*|packages/onetag-sdk/*) bump 1 "$f (tracker/SDK = CUJ-1)";;
    *.sql)
      # RLS ポリシー / tenant 列を含む SQL は SEV-1
      if grep -qiE "CREATE POLICY|ROW LEVEL SECURITY|\"tenant\"" "$f" 2>/dev/null; then bump 1 "$f (RLS/tenant SQL)"; else bump 2 "$f (SQL)"; fi;;
    packages/onetag-trpc/*|apps/onetag-server/*|apps/onetag-workflow/*|apps/onetag-advertiser-web/*|apps/onetag-publisher-web/*|packages/onetag-cube/*) bump 2 "$f (app/trpc/cube = CUJ-2/5/7)";;
    models/mart/*|models/intermediate/*|models/staging/*|*.yml) bump 2 "$f (dbt model/analytics)";;
    packages/onetag-ui/*) bump 3 "$f (UI component)";;
    *) bump 3 "$f (other app code)";;
  esac
done <<< "$files"

echo "SEV=${sev}"
echo "REASON=${reason}"
echo "FILES=$(printf '%s\n' "$files" | grep -c .) changed"
echo "---PROFILE---"
case "$sev" in
  1)
    echo "設計レビュー: 全6観点（design-review.md 1〜6）"
    echo "実装レビュー: 全6観点（implementation-review.md 1〜6）"
    echo "エージェント: general-purpose（消費者洗い出しの結果を各観点に配布）"
    echo "備考: SEV-1。human review 必須。staging 検証必須。";;
  2)
    echo "設計レビュー: 4観点（1 仕様 / 2 セキュリティ / 5 データ整合・デプロイ順序 / 6 スコープ）"
    echo "実装レビュー: 5観点（1 仕様 / 2 セキュリティ / 3 データ整合 / 5 テスト / 6 影響範囲）"
    echo "エージェント: general-purpose（影響範囲は Explore 可）"
    echo "備考: 消費者洗い出しは共通で1回。";;
  3)
    echo "設計レビュー: 2観点（1 仕様 / 6 スコープ）"
    echo "実装レビュー: 3観点（1 仕様 / 4 コード品質 / 5 テスト）"
    echo "エージェント: Explore 中心（+ 仕様のみ general-purpose）";;
  4|5)
    echo "設計レビュー: スキップ（本体でインライン自己確認）"
    echo "実装レビュー: /code-review のみ（多観点 fleet はスキップ）"
    echo "エージェント: 起動しない（1行/docs/test 変更に fleet は過剰）";;
esac
