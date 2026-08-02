#!/usr/bin/env bash
# 引き継ぎドキュメントの品質検証を自動化する。
# VALIDATION.md のチェックリストを機械的に適用。
#
# 使い方:
#   bash "${CLAUDE_SKILL_DIR}/scripts/validate.sh" <handover-dir>
#
# 出力: 合格/不合格のスコア + 詳細理由

set -e

HANDOVER_DIR="${1:-.}"

if [ ! -d "$HANDOVER_DIR" ]; then
  echo "エラー: ディレクトリが見つかりません: $HANDOVER_DIR" >&2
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
    echo "○ $desc"
  elif [ "$severity" = "warn" ]; then
    WARN=$((WARN + 1))
    echo "△  $desc"
    ISSUES+=("警告: $desc")
  else
    FAIL=$((FAIL + 1))
    echo "× $desc"
    ISSUES+=("不合格: $desc")
  fi
}

echo "=== 検証中: $HANDOVER_DIR ==="
echo ""

# ====== A. エントリポイント ======
echo "[A] エントリポイント (README.md)"
if [ -f "$HANDOVER_DIR/README.md" ]; then
  check "README.md が存在する" "ok"
  README="$HANDOVER_DIR/README.md"

  # 検索パターンは検証対象ドキュメント側の表記なので日英どちらも許容する（変更しないこと）
  grep -q "次回セッション推奨読み順\|Recommended Reading Order\|Reading Order" "$README" \
    && check "読み順が明記されている" "ok" \
    || check "読み順が明記されている" "fail"

  grep -q "更新履歴\|Update History\|Changelog" "$README" \
    && check "更新履歴セクションがある" "ok" \
    || check "更新履歴セクションがある" "warn" warn

  grep -qi "slack\|notion\|github\|issue\|pr" "$README" \
    && check "関連リンクがある" "ok" \
    || check "関連リンクがある" "warn" warn
else
  check "README.md が存在する" "fail"
fi

echo ""

# ====== B. 背景 ======
echo "[B] 背景 (01-background.md)"
if [ -f "$HANDOVER_DIR/01-background.md" ]; then
  check "01-background.md が存在する" "ok"
  BG="$HANDOVER_DIR/01-background.md"

  grep -qi "why\|なぜ\|理由\|rationale\|目的" "$BG" \
    && check "Why / 理由が書かれている" "ok" \
    || check "Why / 理由が書かれている" "fail"
else
  check "01-background.md が存在する" "warn" warn
fi

echo ""

# ====== C. 決定事項（最重要）======
echo "[C] 決定事項 (02-decisions.md) ★ 最重要"
if [ -f "$HANDOVER_DIR/02-decisions.md" ]; then
  check "02-decisions.md が存在する" "ok"
  DEC="$HANDOVER_DIR/02-decisions.md"

  grep -qi "why\|rationale\|理由\|なぜ" "$DEC" \
    && check "各決定に Why がある" "ok" \
    || check "各決定に Why がある" "fail"

  grep -qi "却下\|rejected\|alternatives\|代替案\|検討した" "$DEC" \
    && check "却下した代替案が記録されている" "ok" \
    || check "却下した代替案が記録されている" "fail"

  grep -qi "失敗\|failed\|didn't work\|fail" "$DEC" \
    && check "失敗したアプローチが記録されている" "ok" \
    || check "失敗したアプローチが記録されている" "warn" warn
else
  check "02-decisions.md が存在する" "warn" warn
fi

echo ""

# ====== D. 進捗 ======
echo "[D] 進捗 (03-progress.md)"
if [ -f "$HANDOVER_DIR/03-progress.md" ]; then
  check "03-progress.md が存在する" "ok"
else
  check "03-progress.md が存在する" "warn" warn
fi

echo ""

# ====== E. 次のアクション ======
echo "[E] 次のアクション (04-next-actions.md)"
if [ -f "$HANDOVER_DIR/04-next-actions.md" ]; then
  check "04-next-actions.md が存在する" "ok"
  NEXT="$HANDOVER_DIR/04-next-actions.md"

  grep -qE '(優先度|Priority|優先順位)[[:space:]]*[1-9]|P[0-9]' "$NEXT" \
    && check "優先度が付いている" "ok" \
    || check "優先度が付いている" "warn" warn

  grep -qiE '(apps/|src/|packages/|path/to/|lib/|pkg/|\.[jt]s|\.vue|\.py|\.go|\.rs)' "$NEXT" \
    && check "具体的なファイルパスが挙がっている" "ok" \
    || check "具体的なファイルパスが挙がっている" "fail"
else
  check "04-next-actions.md が存在する" "fail"
fi

echo ""

# ====== F. 未解決の論点 ======
echo "[F] 未解決の論点 (05-open-questions.md)"
if [ -f "$HANDOVER_DIR/05-open-questions.md" ]; then
  check "05-open-questions.md が存在する" "ok"
else
  check "05-open-questions.md が存在する" "warn" warn
fi

echo ""

# ====== G. 安全性（シークレット検出）======
echo "[G] 安全性（シークレット検出）"
# 文字クラスは POSIX の [[:space:]] を使う。ERE の \s は GNU 拡張で、BSD grep(macOS 既定)
# ではリテラルの s になり検査が丸ごと空振りする。同じ理由でブラケット式に \x27 を書かない
# ("\x27" は単一引用符ではなく \ x 2 7 の 4 文字として解釈され、'...' で囲んだ値を取り逃がす)。
SECRET_PATTERNS="(api[_-]?key|secret|token|password|passwd|bearer|authorization|aws_access)[[:space:]]*[=:][[:space:]]*[\"']?[A-Za-z0-9+/=]{10,}"

if grep -rEiq "$SECRET_PATTERNS" "$HANDOVER_DIR" 2>/dev/null; then
  check "シークレットが検出されない" "fail"
  echo "    △  シークレットの疑いがあるファイル:"
  grep -rElI "$SECRET_PATTERNS" "$HANDOVER_DIR" 2>/dev/null | head -5 | sed 's/^/      /'
else
  check "シークレットが検出されない" "ok"
fi

# MongoDB / Redis 接続文字列
if grep -rEiq 'mongodb(\+srv)?://[^/[:space:]]+:[^@]+@|redis://[^@[:space:]]*:[^@]+@' "$HANDOVER_DIR" 2>/dev/null; then
  check "認証情報を含む接続文字列がない" "fail"
else
  check "認証情報を含む接続文字列がない" "ok"
fi

echo ""

# ====== H. サイズ ======
echo "[H] ファイルサイズ（各 500 行未満を推奨）"
LARGE_FILES=$(find "$HANDOVER_DIR" -name "*.md" -type f 2>/dev/null | while read f; do
  LINES=$(wc -l < "$f")
  if [ "$LINES" -gt 500 ]; then
    echo "$f: $LINES 行"
  fi
done)

if [ -z "$LARGE_FILES" ]; then
  check "全ファイルが 500 行未満" "ok"
else
  check "全ファイルが 500 行未満" "warn" warn
  echo "$LARGE_FILES" | sed 's/^/    /'
fi

echo ""

# ====== サマリー ======
TOTAL=$((PASS + FAIL + WARN))
echo "==============================="
echo "合格: $PASS / 不合格: $FAIL / 警告: $WARN (合計: $TOTAL)"

if [ $FAIL -gt 0 ]; then
  echo ""
  echo "× 検証不合格"
  echo ""
  echo "重大な問題:"
  for issue in "${ISSUES[@]}"; do
    case "$issue" in
      不合格:*) echo "  $issue" ;;
    esac
  done
  exit 1
elif [ $WARN -gt 3 ]; then
  echo ""
  echo "△  警告あり（品質改善を推奨）"
  echo ""
  for issue in "${ISSUES[@]}"; do
    echo "  $issue"
  done
  exit 0
else
  echo ""
  echo "○ 検証合格"
  exit 0
fi
