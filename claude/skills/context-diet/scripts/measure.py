#!/usr/bin/env python3
"""何がいつコンテキストへロードされるかを計測する。

主指標は「同時に有効になるルールの数 N」であってトークン数ではない。
指示数と全指示遵守率が p^N に従うという実証（references/evidence.md）に接続する
唯一の指標がこれで、トークン数はその理論と接続しない。

usage:
  measure.py                    # 自動検出したルールディレクトリを計測
  measure.py --dir DIR          # 対象を明示
  measure.py --base REF         # git ref と比較（before/after）
  measure.py --json             # 機械可読出力
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter

CJK = re.compile(r"[　-〿぀-ゟ゠-ヿ一-鿿＀-￯]")


def tokens(text: str) -> int:
    """概算トークン数。CJK は約 1.0 tok/char、他は約 3.7 char/tok。

    tokenizer そのものではないので絶対値は当てにしない。before/after の
    比較に使う。正確な値が要るときは /context で実測する。
    """
    cjk = len(CJK.findall(text))
    return round(cjk * 1.0 + (len(text) - cjk) / 3.7)


def sh(*args: str, required: bool = False) -> str:
    """失敗を握り潰すと、健全なルールを「どこでも発火しない」と誤報する。

    git が何も返さないと未マッチ判定が全ルールに当たるため、呼び出し側が
    「空の結果」と「失敗」を区別できる必要がある。
    """
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        if required:
            print(f"コマンドが失敗した: {' '.join(args)}\n{r.stderr.strip()}", file=sys.stderr)
            sys.exit(1)
        return ""
    return r.stdout


def find_rules_dir(explicit: str | None) -> str | None:
    if explicit:
        return explicit if os.path.isdir(explicit) else None
    # 設定の実体を claude/ に置いて ~/.claude からリンクする構成もあるので両方見る
    for d in (".claude/rules", "claude/rules"):
        if os.path.isdir(d):
            return d
    return None


def expand_braces(pattern: str) -> list[str]:
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    out = []
    for opt in m.group(1).split(","):
        out += expand_braces(pattern[: m.start()] + opt + pattern[m.end():])
    return out


def glob_to_regex(pattern: str) -> re.Pattern:
    r, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            r += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            r += ".*"
            i += 2
        elif pattern[i] == "*":
            r += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            r += "[^/]"
            i += 1
        elif pattern[i] == "[":
            # glob のブラケット式。閉じない [ はパターン全体を無効にする
            j = pattern.find("]", i)
            if j == -1:
                return re.compile(r"(?!)")  # 何にもマッチしない
            r += "[" + pattern[i + 1:j] + "]"
            i = j + 1
        else:
            r += re.escape(pattern[i])
            i += 1
    return re.compile("^" + r + "$")


def parse_rule(text: str) -> tuple[list[str] | None, str]:
    """(paths, 診断) を返す。paths が None なら常時ロード。"""
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None, "frontmatter なし"
    fm = m.group(1)

    try:
        import yaml
        data = yaml.safe_load(fm)
    except ImportError:
        data = None
    except Exception:
        # YAML として不正 -> paths ごと無効化され常時ロードに落ちる。
        # `paths: "a/**", "b/**"` のようにクォート済みをカンマで並べた形がこれ。
        return None, "frontmatter が YAML として不正 -> 常時ロード"

    if data is None:
        # PyYAML が無い環境向けの最小パース
        pm = re.search(r"^paths:[ \t]*(.*)$((?:\n[ \t]+-[ \t].*)*)", fm, re.M)
        if not pm:
            return None, "paths なし"
        listed = re.findall(r"-[ \t]+(.+)", pm.group(2))
        if listed:
            return [x.strip().strip("\"'") for x in listed], ""
        inline = pm.group(1).strip()
        if not inline:
            return None, "paths が空"
        return [x.strip().strip("\"'") for x in inline.split(",")], "paths が文字列形式"

    if not isinstance(data, dict) or "paths" not in data:
        return None, "paths なし"
    val = data["paths"]
    if isinstance(val, list):
        return [str(x) for x in val], ""
    if isinstance(val, str):
        return [x.strip() for x in val.split(",")], "paths が文字列形式（リスト推奨）"
    return None, "paths の型が不正"


def load_rules(rules_dir: str, ref: str | None) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if ref:
        # ref が解決できないまま空 dict を返すと、比較を頼まれたのに
        # before 列が黙って消えた表が出る
        names = sh("git", "ls-tree", "--name-only", f"{ref}:{rules_dir}", required=True).split()
    else:
        names = sorted(os.listdir(rules_dir)) if os.path.isdir(rules_dir) else []

    for name in names:
        if not name.endswith(".md"):
            continue
        path = f"{rules_dir}/{name}"
        text = sh("git", "show", f"{ref}:{path}") if ref else open(path, encoding="utf-8").read()
        if not text:
            continue
        paths, note = parse_rule(text)
        out[name] = {"paths": paths, "note": note, "tokens": tokens(text),
                     "lines": len(text.split("\n"))}
    return out


def repo_files() -> list[str]:
    return [f for f in sh("git", "ls-files").split("\n") if f]


def pick_scenarios(files: list[str], rules: dict, limit: int) -> list[tuple[str, str]]:
    """ルールが実際に効く場面の代表ファイルを選ぶ。

    リポジトリ構成を仮定せず、「どの paths パターンがどのファイルに当たるか」から
    逆算する。パターンごとにマッチする実ファイルを 1 つ拾えば、そのルールが
    効く場面の代表になる。
    """
    hit_by_dir_ext: Counter = Counter()
    sample: dict[tuple[str, str], str] = {}
    for f in files:
        top = f.split("/")[0] if "/" in f else "."
        ext = os.path.splitext(f)[1] or "(noext)"
        key = (top, ext)
        hit_by_dir_ext[key] += 1
        sample.setdefault(key, f)

    # ルールの paths が 1 つでも当たる組み合わせだけ残す（当たらない場面を測っても意味がない）
    scored = []
    for key, count in hit_by_dir_ext.most_common():
        f = sample[key]
        n = sum(1 for r in rules.values()
                if r["paths"] and matches(r["paths"], f))
        if n:
            scored.append((count, n, key, f))
    scored.sort(key=lambda x: (-x[1], -x[0]))
    return [(f"{k[0]}/*{k[1]}", f) for _, _, k, f in scored[:limit]]


def matches(patterns: list[str], file_path: str) -> bool:
    for p in patterns:
        for e in expand_braces(p):
            if glob_to_regex(e).match(file_path):
                return True
    return False


def loaded_for(rules: dict, file_path: str | None) -> tuple[list[str], int]:
    names, tok = [], 0
    for name, r in rules.items():
        hit = r["paths"] is None or (file_path is not None and matches(r["paths"], file_path))
        if hit:
            names.append(name)
            tok += r["tokens"]
    return names, tok


def claude_md_excludes(read) -> list[str]:
    """`claudeMdExcludes` は user / project / local のどの層にも書け、配列はマージされる。

    user 層は git の履歴を持たないので、--base のときも作業ツリーのものを使う。
    """
    texts = [read(".claude/settings.json"), read(".claude/settings.local.json")]
    user = os.path.expanduser("~/.claude/settings.json")
    if os.path.exists(user):
        texts.append(open(user, encoding="utf-8").read())

    pats: list[str] = []
    for text in texts:
        if not text.strip():
            continue
        try:
            value = json.loads(text).get("claudeMdExcludes")
        except json.JSONDecodeError:
            print("警告: settings を JSON として読めず claudeMdExcludes を一部無視した",
                  file=sys.stderr)
            continue
        if isinstance(value, list):
            pats += [p for p in value if isinstance(p, str)]
    return pats


def claude_md_files(ref: str | None) -> tuple[list[str], int]:
    """プロジェクト指示として載るファイルと、その概算トークン数を返す。

    数えないもの: user scope の ~/.claude/CLAUDE.md、作業ディレクトリより上の階層、
    gitignore される CLAUDE.local.md。上の階層に CLAUDE.md があると実機は AGENTS.md を
    読まないが、ここでは検出できない（リポジトリの根で実行する前提）。

    `instructionFiles` が既定の `claude-md-or-agents-md` である前提。
    `claude-md-and-agents-md` では両方が載るので、この数字は過小になる。

    ref を渡したときは、どのファイルが載るかも ref 時点で判定する。作業ツリーで判定して
    内容だけ ref から読むと、改名や除外の追加が実体の変化として出てしまう。
    """
    def read(path: str) -> str:
        if ref:
            return sh("git", "show", f"{ref}:{path}")
        return open(path, encoding="utf-8").read() if os.path.exists(path) else ""

    excludes = claude_md_excludes(read)

    def loaded(path: str) -> bool:
        if matches(excludes, os.path.abspath(path)):
            return False
        # 空ファイルと空白だけのファイルは無いものとして扱われ、AGENTS.md 側へ倒れる
        # （実測 2026-09-19 / v2.1.278）
        return bool(read(path).strip())

    claude_md = [p for p in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md") if loaded(p)]
    # CLAUDE.md 系が 1 つも無いときだけ AGENTS.md がプロジェクト指示として載る（v2.1.277 以降）
    counted = ([p for p in claude_md if p != "CLAUDE.local.md"] if claude_md
               else [p for p in ("AGENTS.md", ".claude/AGENTS.md") if loaded(p)])
    return counted, sum(tokens(read(p)) for p in counted)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir")
    ap.add_argument("--base", help="比較する git ref")
    ap.add_argument("--scenarios", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    rules_dir = find_rules_dir(args.dir)
    if not rules_dir:
        print("ルールディレクトリが見つからない（探索: .claude/rules, claude/rules）",
              file=sys.stderr)
        print("対象が無いのか、パスが違うのかを切り分けてから再実行する。", file=sys.stderr)
        return 1

    after = load_rules(rules_dir, None)
    if not after:
        print(f"{rules_dir} に .md が 1 つも無い", file=sys.stderr)
        return 1
    before = load_rules(rules_dir, args.base) if args.base else None

    files = repo_files()
    if not files:
        print("警告: git 管理下のファイルが 0 件。ファイルとの突き合わせ（シナリオ別の N、\n"
              "      未マッチ判定）はスキップする。git repo 内で実行しているか確認する。\n",
              file=sys.stderr)
    scenarios = pick_scenarios(files, after, args.scenarios) if files else []
    cmf_a, cma = claude_md_files(None)
    cmf_b, cmb = claude_md_files(args.base) if args.base else ([], 0)

    rows = []
    n_a, t_a = loaded_for(after, None)
    row = {"scenario": "セッション開始時のみ", "file": None,
           "after_n": len(n_a) + len(cmf_a), "after_tok": t_a + cma}
    if before:
        n_b, t_b = loaded_for(before, None)
        row |= {"before_n": len(n_b) + len(cmf_b), "before_tok": t_b + cmb}
    rows.append(row)

    for label, f in scenarios:
        n_a, t_a = loaded_for(after, f)
        row = {"scenario": label, "file": f,
               "after_n": len(n_a) + len(cmf_a), "after_tok": t_a + cma}
        if before:
            n_b, t_b = loaded_for(before, f)
            row |= {"before_n": len(n_b) + len(cmf_b), "before_tok": t_b + cmb}
        rows.append(row)

    always = [n for n, r in after.items() if r["paths"] is None]
    broken = {n: r["note"] for n, r in after.items() if r["note"]}
    wildcard = [n for n, r in after.items()
                if r["paths"] and any(p in ("**/*", "**") for p in r["paths"])]
    # 「rule 全体が発火しない」と「一部パターンだけ未使用」は重さが違う。前者は
    # そのルールが存在しないのと同じで、後者は将来のディレクトリを先取りしただけのことが多い。
    dead_all, dead_some = {}, {}
    for n, r in (after.items() if files else []):
        if not r["paths"]:
            continue
        unused = [p for p in r["paths"] if not any(matches([p], f) for f in files)]
        if not unused:
            continue
        (dead_all if len(unused) == len(r["paths"]) else dead_some)[n] = unused

    if args.json:
        print(json.dumps({"rules_dir": rules_dir, "rows": rows, "always": always,
                          "broken": broken, "wildcard": wildcard,
                          "never_fires": dead_all, "unused_patterns": dead_some},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"対象: {rules_dir}（{len(after)} ファイル）\n")
    has_before = bool(before)
    if has_before:
        print(f"{'シナリオ':<26}{'before N':>9}{'after N':>9}{'before tok':>12}{'after tok':>11}")
    else:
        print(f"{'シナリオ':<26}{'N':>6}{'tok':>10}")
    print("-" * (67 if has_before else 42))
    for r in rows:
        if has_before:
            print(f"{r['scenario']:<26}{r['before_n']:>9}{r['after_n']:>9}"
                  f"{r['before_tok']:>12,}{r['after_tok']:>11,}")
        else:
            print(f"{r['scenario']:<26}{r['after_n']:>6}{r['after_tok']:>10,}")

    print(f"\n常時ロード（paths なし）: {len(always)} ファイル")
    for n in always:
        print(f"  {n} ({after[n]['lines']} 行 / {after[n]['tokens']:,} tok)")

    if broken:
        print(f"\n要確認の frontmatter: {len(broken)} 件")
        for n, note in broken.items():
            print(f"  {n}: {note}")
    if wildcard:
        print(f"\npaths が全ファイル対象: {len(wildcard)} 件")
        print("  最初にファイルを 1 つ読んだ時点で載る。compaction 後は再注入されない。")
        for n in wildcard:
            print(f"  {n} ({after[n]['tokens']:,} tok)")
    if dead_all:
        print(f"\nどのファイルにも当たらない: {len(dead_all)} 件")
        print("  このルールは実質どこでも発火しない。生成物・別リポジトリ・"
              "gitignore 対象を指していないか確認する。")
        for n, pats in dead_all.items():
            print(f"  {n}: {', '.join(pats)}")
    if dead_some:
        print(f"\n一部パターンが未使用: {len(dead_some)} 件")
        for n, pats in dead_some.items():
            print(f"  {n}: {', '.join(pats)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
