#!/usr/bin/env python3
"""シンボルの出現箇所を grep で網羅し、LSP の参照集合と突き合わせて漏れ候補を分類する。

LSP は文字列リテラル・コメント・非コードファイルを参照と見なさない。grep は別名 import や
re-export 経由の参照を見つけられない。どちらか一方だけで置換すると、その一方が見ない側が漏れる。
差分を名指しするのがこのスクリプトの仕事であり、置換はしない。
"""

import argparse
import os
import re
import subprocess
import sys

CODE_EXT = {
    ".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs",
    ".py", ".pyi", ".go", ".rs", ".java", ".kt", ".kts", ".rb", ".php",
    ".cs", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".m", ".mm", ".scala", ".ex", ".exs",
}

# git がない場合のフォールバック用。git grep は .gitignore を尊重するので不要。
FALLBACK_EXCLUDES = [
    ".git", "node_modules", "dist", "build", "out", "target", "vendor",
    ".venv", "venv", "__pycache__", ".next", ".turbo", "coverage",
]


def run_grep(root, symbol):
    """symbol を含む行を大文字小文字を無視して全部集める。固定文字列検索なので正規表現の方言に依存しない。"""
    in_git = subprocess.run(
        ["git", "-C", root, "rev-parse", "--git-dir"],
        capture_output=True, text=True,
    ).returncode == 0

    if in_git:
        cmd = ["git", "-C", root, "grep", "-nIiF", "--untracked", "-e", symbol]
    else:
        cmd = ["grep", "-rnIiF"]
        cmd += [f"--exclude-dir={d}" for d in FALLBACK_EXCLUDES]
        cmd += ["-e", symbol, "."]

    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
    # grep の終了コード 1 はヒットなし。エラーではない。
    if proc.returncode > 1:
        sys.exit(f"grep failed: {proc.stderr.strip()}")
    return proc.stdout.splitlines()


def parse_grep(lines, root):
    """'path:line:content' を (relpath, lineno, content) に分解する。content に ':' があるので 3 分割。"""
    out = []
    for raw in lines:
        parts = raw.split(":", 2)
        if len(parts) < 3 or not parts[1].isdigit():
            continue
        path, lineno, content = parts[0], int(parts[1]), parts[2]
        out.append((normalize(path, root), lineno, content))
    return out


def normalize(path, root):
    """LSP の返すパスと grep の返すパスを root 相対に揃える。片方が絶対でもう片方が相対だと突き合わせが空振りする。"""
    abs_path = path if os.path.isabs(path) else os.path.join(root, path)
    return os.path.relpath(os.path.realpath(abs_path), os.path.realpath(root))


def parse_lsp_hits(spec, root):
    """'path:line,path:line,...' を {(relpath, lineno)} に。列は無視する（同一行の複数参照は 1 件として扱う）。"""
    hits = set()
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        path, _, rest = item.rpartition(":")
        lineno = rest.split(":")[0]
        if not path or not lineno.isdigit():
            sys.exit(f"--lsp-hits の形式が不正: {item!r} (期待: path:line)")
        hits.add((normalize(path, root), int(lineno)))
    return hits


def is_code(relpath):
    return os.path.splitext(relpath)[1] in CODE_EXT


def render(title, note, rows):
    print(f"\n## {title}")
    print(f"   {note}")
    if not rows:
        print("   (なし)")
        return
    for relpath, lineno, content in sorted(rows):
        kind = "" if is_code(relpath) else "  [non-code]"
        print(f"   {relpath}:{lineno}{kind}")
        if content is not None:
            print(f"       {content.strip()[:160]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("symbol", help="調べるシンボル名")
    ap.add_argument("--lsp-hits", default="",
                    help="LSP findReferences が返した 'path:line' のカンマ区切り。省略すると grep のみの縮退モードになる")
    ap.add_argument("--root", default=".", help="検索ルート (既定: カレントディレクトリ)")
    args = ap.parse_args()

    root = os.path.realpath(args.root)
    symbol = args.symbol

    exact_re = re.compile(r"(?<![A-Za-z0-9_$])" + re.escape(symbol) + r"(?![A-Za-z0-9_$])")
    ci_re = re.compile(re.escape(symbol), re.IGNORECASE)

    exact, derived, related = [], [], []
    for relpath, lineno, content in parse_grep(run_grep(root, symbol), root):
        if exact_re.search(content):
            exact.append((relpath, lineno, content))
        elif ci_re.search(content) and symbol in content:
            derived.append((relpath, lineno, content))  # createSchedulerV2 のような同綴りの別シンボル
        else:
            related.append((relpath, lineno, content))  # 大小が違う。SCHEDULER_INTERVAL_MS など

    text_keys = {(p, n) for p, n, _ in exact}
    lsp_keys = parse_lsp_hits(args.lsp_hits, root) if args.lsp_hits else None

    print(f"symbol: {symbol}")
    print(f"root:   {root}")

    if lsp_keys is None:
        print("\n*** LSP 結果なし — grep のみで判定している。別名 import・re-export 経由の参照は")
        print("*** この出力に現れない。縮退していることを必ず報告に書くこと。")
        render("grep exact — 単語境界一致", f"{len(text_keys)} 箇所 / {len({p for p, _ in text_keys})} ファイル", exact)
    else:
        both = [r for r in exact if (r[0], r[1]) in lsp_keys]
        text_only = [r for r in exact if (r[0], r[1]) not in lsp_keys]
        semantic_only = sorted(lsp_keys - text_keys)

        print(f"\ngrep: {len(text_keys)} 箇所 / {len({p for p, _ in text_keys})} ファイル"
              f"    LSP: {len(lsp_keys)} 箇所 / {len({p for p, _ in lsp_keys})} ファイル")

        # 言語サーバーが黙って過少報告する条件が実在する。コードファイル内の参照は本来 LSP が拾うので、
        # それが both を上回るのは「LSP が壊れている」ほうを先に疑う場面である。
        code_text_only = [r for r in text_only if is_code(r[0])]
        if code_text_only and len(code_text_only) > len(both):
            print("\n*** 警告: LSP が機能していない疑いがある。")
            print(f"*** コードファイル内なのに LSP が拾わなかった参照が {len(code_text_only)} 箇所あり、")
            print(f"*** 双方が指す参照 {len(both)} 箇所を上回っている。以下を確認すること:")
            print("***   1. tsconfig/設定ファイルの診断エラー（言語サーバーのバージョンが")
            print("***      プロジェクトの設定を受け付けない場合、解析ごと失敗して定義行しか返らない）")
            print("***   2. monorepo のパッケージ境界（越境 goToDefinition が dist/*.d.ts に飛ぶなら不透明）")
            print("*** この状態の text-only を『LSP が参照と見なさなかったもの』として扱わないこと。")

        render("both — LSP と grep の双方が指す", "意味論的な参照であり文字列としても一致する。置換して安全", both)
        render("text-only — grep のみ", "LSP は参照と見なしていない。文字列リテラル・コメント・非コードファイルの類。"
                                        "置換要否は 1 件ずつ判断する", text_only)
        render("semantic-only — LSP のみ", "grep では見つからない参照（別名 import、re-export、継承経由）。"
                                           "見落とすと確実に壊れる。必ず手当てする",
               [(p, n, None) for p, n in semantic_only])

    if derived:
        files = sorted({p for p, _, _ in derived})
        print(f"\n## 同綴りを含む別シンボル ({len(derived)} 箇所 / {len(files)} ファイル)")
        print(f"   {symbol}Foo のように前後に識別子が続くもの。別物なので通常は触らない")
        for p, n, c in sorted(derived)[:10]:
            print(f"   {p}:{n}  {c.strip()[:120]}")
        if len(derived) > 10:
            print(f"   ... 他 {len(derived) - 10} 箇所")

    if related:
        files = sorted({p for p, _, _ in related})
        print(f"\n## 大小違いの関連名 ({len(related)} 箇所 / {len(files)} ファイル)")
        print("   概念ごとリネームするなら要確認。シンボル単体のリネームなら無関係")
        for f in files[:10]:
            print(f"   {f}")
        if len(files) > 10:
            print(f"   ... 他 {len(files) - 10} ファイル")


if __name__ == "__main__":
    main()
