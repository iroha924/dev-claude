#!/usr/bin/env bash
# 引き継ぎドキュメントの品質検証を自動化する。
# VALIDATION.md のチェックリストを機械的に適用。
#
# 使い方:
#   bash ~/.claude/skills/session-handover/scripts/validate.sh <handover-dir>
#
# 出力: 合格/不合格のスコア + 詳細理由

set -e

HANDOVER_DIR="${1:-.}"

if [ ! -d "$HANDOVER_DIR" ]; then
  echo "ERROR: directory not found: $HANDOVER_DIR" >&2
  exit 1
fi

# スコア変数
PASS=0
FAIL=0
WARN=0
ISSUES=()

check() {
  local desc="$1"
  local result="$2"
  local severity="${3:-fail}"

  if [ "$result" = "ok" ]; then
    PASS=$((PASS + 1))
    echo "✅ $desc"
  elif [ "$severity" = "warn" ]; then
    WARN=$((WARN + 1))
    echo "⚠️  $desc"
    ISSUES+=("WARN: $desc")
  else
    FAIL=$((FAIL + 1))
    echo "❌ $desc"
    ISSUES+=("FAIL: $desc")
  fi
}

echo "=== Validating: $HANDOVER_DIR ==="
echo ""

# ====== A. エントリポイント ======
echo "[A] Entry Point (README.md)"
if [ -f "$HANDOVER_DIR/README.md" ]; then
  check "README.md exists" "ok"
  README="$HANDOVER_DIR/README.md"

  grep -q "次回セッション推奨読み順\|Recommended Reading Order\|Reading Order" "$README" \
    && check "Reading order specified" "ok" \
    || check "Reading order specified" "fail"

  grep -q "更新履歴\|Update History\|Changelog" "$README" \
    && check "Update history section" "ok" \
    || check "Update history section" "warn" warn

  grep -qi "slack\|notion\|github\|issue\|pr" "$README" \
    && check "Related links present" "ok" \
    || check "Related links present" "warn" warn
else
  check "README.md exists" "fail"
fi

echo ""

# ====== B. Background ======
echo "[B] Background (01-background.md)"
if [ -f "$HANDOVER_DIR/01-background.md" ]; then
  check "01-background.md exists" "ok"
  BG="$HANDOVER_DIR/01-background.md"

  grep -qi "why\|なぜ\|理由\|rationale\|目的" "$BG" \
    && check "Why/rationale present" "ok" \
    || check "Why/rationale present" "fail"
else
  check "01-background.md exists" "warn" warn
fi

echo ""

# ====== C. Decisions (最重要) ======
echo "[C] Decisions (02-decisions.md) ★ MOST IMPORTANT"
if [ -f "$HANDOVER_DIR/02-decisions.md" ]; then
  check "02-decisions.md exists" "ok"
  DEC="$HANDOVER_DIR/02-decisions.md"

  grep -qi "why\|rationale\|理由\|なぜ" "$DEC" \
    && check "Each decision has Why" "ok" \
    || check "Each decision has Why" "fail"

  grep -qi "却下\|rejected\|alternatives\|代替案\|検討した" "$DEC" \
    && check "Rejected alternatives documented" "ok" \
    || check "Rejected alternatives documented" "fail"

  grep -qi "失敗\|failed\|didn't work\|fail" "$DEC" \
    && check "Failed approaches documented" "ok" \
    || check "Failed approaches documented" "warn" warn
else
  check "02-decisions.md exists" "warn" warn
fi

echo ""

# ====== D. Progress ======
echo "[D] Progress (03-progress.md)"
if [ -f "$HANDOVER_DIR/03-progress.md" ]; then
  check "03-progress.md exists" "ok"
else
  check "03-progress.md exists" "warn" warn
fi

echo ""

# ====== E. Next Actions ======
echo "[E] Next Actions (04-next-actions.md)"
if [ -f "$HANDOVER_DIR/04-next-actions.md" ]; then
  check "04-next-actions.md exists" "ok"
  NEXT="$HANDOVER_DIR/04-next-actions.md"

  grep -qE '(優先度|Priority|優先順位)\s*[0-91-3]|🔴|🟠|🟡|P[0-9]' "$NEXT" \
    && check "Priority levels present" "ok" \
    || check "Priority levels present" "warn" warn

  grep -qiE '(apps/|src/|packages/|path/to/|lib/|pkg/|\.[jt]s|\.vue|\.py|\.go|\.rs)' "$NEXT" \
    && check "Specific file paths mentioned" "ok" \
    || check "Specific file paths mentioned" "fail"
else
  check "04-next-actions.md exists" "fail"
fi

echo ""

# ====== F. Open Questions ======
echo "[F] Open Questions (05-open-questions.md)"
if [ -f "$HANDOVER_DIR/05-open-questions.md" ]; then
  check "05-open-questions.md exists" "ok"
else
  check "05-open-questions.md exists" "warn" warn
fi

echo ""

# ====== G. 安全性（シークレット検出）======
echo "[G] Safety (secret detection)"
SECRET_PATTERNS='(api[_-]?key|secret|token|password|passwd|bearer|authorization|aws_access)\s*[=:]\s*["\x27]?[A-Za-z0-9+/=]{10,}'

if grep -rEiq "$SECRET_PATTERNS" "$HANDOVER_DIR" 2>/dev/null; then
  check "No secrets detected" "fail"
  echo "    ⚠️  Files with potential secrets:"
  grep -rElI "$SECRET_PATTERNS" "$HANDOVER_DIR" 2>/dev/null | head -5 | sed 's/^/      /'
else
  check "No secrets detected" "ok"
fi

# MongoDB / Redis 接続文字列
if grep -rEiq 'mongodb(\+srv)?://[^/\s]+:[^@]+@|redis://[^@\s]*:[^@]+@' "$HANDOVER_DIR" 2>/dev/null; then
  check "No connection strings with credentials" "fail"
else
  check "No connection strings with credentials" "ok"
fi

echo ""

# ====== H. サイズ ======
echo "[H] File Size (recommend < 500 lines each)"
LARGE_FILES=$(find "$HANDOVER_DIR" -name "*.md" -type f 2>/dev/null | while read f; do
  LINES=$(wc -l < "$f")
  if [ "$LINES" -gt 500 ]; then
    echo "$f: $LINES lines"
  fi
done)

if [ -z "$LARGE_FILES" ]; then
  check "All files under 500 lines" "ok"
else
  check "All files under 500 lines" "warn" warn
  echo "$LARGE_FILES" | sed 's/^/    /'
fi

echo ""

# ====== サマリー ======
TOTAL=$((PASS + FAIL + WARN))
echo "==============================="
echo "PASS: $PASS / FAIL: $FAIL / WARN: $WARN (total: $TOTAL)"

if [ $FAIL -gt 0 ]; then
  echo ""
  echo "❌ VALIDATION FAILED"
  echo ""
  echo "Critical issues:"
  for issue in "${ISSUES[@]}"; do
    case "$issue" in
      FAIL:*) echo "  $issue" ;;
    esac
  done
  exit 1
elif [ $WARN -gt 3 ]; then
  echo ""
  echo "⚠️  WARNINGS PRESENT (quality improvement recommended)"
  echo ""
  for issue in "${ISSUES[@]}"; do
    echo "  $issue"
  done
  exit 0
else
  echo ""
  echo "✅ VALIDATION PASSED"
  exit 0
fi
