"""プロジェクトの監査の層 2: 層 1 が直した作業用のコピーと基準 commit の差分を検査し、結果ファイルを組み立てる。

検査で外れた変更は公開しない。機械で判定するのは、許可したパスか・禁止したキーや種類に触れていないか・通常のファイルか・大きさだけで、
Markdown の本文の意味（承認の手順を緩めていないかなど）は判定しない（持ち主のレビューが歯止め。持ち主の承認による）。
"""

from __future__ import annotations

import difflib
import fnmatch
import json
import re
from pathlib import Path

OUT_DIR = ".deep-latest-out"
MAX_FILE = 200 * 1024
MAX_TOTAL = 2 * 1024 * 1024
# settings*.json で層 1 が自動で変えてよいキー。値は JSON のスカラーだけ。ほかのキー（hook・権限・プラグイン・statusLine など、
# 実行や読み込みにつながるもの）は全部提案だけ。新しい設定のキーが増えても、ここに足すまでは自動で変えない。
SAFE_SETTINGS_KEYS = ("$schema", "model", "outputStyle", "language", "cleanupPeriodDays", "alwaysThinkingEnabled", "effortLevel",
                      "includeCoAuthoredBy", "spinnerTipsEnabled")
# フロントマターで層 1 が変えてよいのは、この素直な書き方のキーだけ（引用符つきのキー、ほかのキー、構造の変更は全部止める）。
# 値は素直な 1 行（引用符・アンカー・エイリアス・ブロック・フロー・タグで始まらない）に限る。複数行に延びたり、ほかのキーを巻き込んだりさせない。
SAFE_FRONTMATTER = re.compile(r"^(description|argument-hint|when_to_use|when-to-use): [^\"'&*!|>{}\[\]%@`\s][^\n]*$")


def walk(root: Path) -> dict[str, Path]:
    out = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        if rel == OUT_DIR or rel.startswith(OUT_DIR + "/"):
            continue
        if path.is_symlink() or path.is_file():
            out[rel] = path
    return out


def changed_files(base: Path, work: Path) -> dict[str, str]:
    """基準のコピーと作業用のコピーの差。パス → added / modified / deleted。"""
    before, after = walk(base), walk(work)
    out = {}
    for rel in sorted(set(before) | set(after)):
        if rel not in after:
            out[rel] = "deleted"
        elif rel not in before:
            out[rel] = "added"
        elif after[rel].is_symlink() or before[rel].is_symlink() or after[rel].read_bytes() != before[rel].read_bytes():
            out[rel] = "modified"
    return out


def allowed(rel: str, patterns: list[str]) -> bool:
    """fnmatch の * は / もまたぐので、「.claude/**」は .claude の下の全部に当たる。ファイル名のパターンは、その下には広げない。"""
    for p in patterns:
        if fnmatch.fnmatchcase(rel, p):
            return True
        if p.endswith("/**") and rel.startswith(p[:-3] + "/"):
            return True
    return False


class _Duplicate(ValueError):
    pass


def _no_duplicates(pairs: list) -> dict:
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise _Duplicate("キーが重なっている")
    return dict(pairs)


def _settings(path: Path | None):
    """settings の JSON（無ければ {}、読めない・キーが重なる・オブジェクトでなければ None）。"""
    if path is None or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicates)
    except (ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _settings_violation(before: Path | None, after: Path | None) -> str | None:
    old, new = _settings(before), _settings(after)
    if old is None or new is None:
        return "JSON として読めない（キーの重なりを含む）"
    missing = object()
    touched = sorted(k for k in set(old) | set(new) if old.get(k, missing) != new.get(k, missing))
    bad = [k for k in touched if k not in SAFE_SETTINGS_KEYS or isinstance(new.get(k), (dict, list))]
    return f"{', '.join(bad)} は提案だけ（自動で変えるのは {', '.join(SAFE_SETTINGS_KEYS)} の値だけ）" if bad else None


def _frontmatter(path: Path | None) -> tuple[list[str], bool] | None:
    """フロントマターの行と、閉じの区切りがあるか（無ければ None）。YAML を解釈せず、行のまま比べる（書き方の違いで検査をすり抜けさせない）。

    区切りは前後の空白と BOM を許して見る（claude の読み方より狭く見ると、フロントマターを本文と取り違える）。
    閉じの区切りが無ければ、残りを全部フロントマターの行として返す。"""
    if path is None or not path.is_file():
        return None
    lines = path.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff").splitlines()
    if not lines or not re.fullmatch(r"\s*---\s*", lines[0]):
        return None
    for n, line in enumerate(lines[1:], 1):
        if re.fullmatch(r"\s*---\s*", line):
            return lines[1:n], True
    return lines[1:], False


def _frontmatter_violation(before: Path | None, after: Path | None) -> str | None:
    old, new = _frontmatter(before), _frontmatter(after)
    if old is None and new is None:
        return None
    if old is None or new is None:
        return "フロントマターを足す・消す・ファイルを消す変更は提案だけ"
    if not (old[1] and new[1]):
        # 閉じの区切りを足す・消すと、どこまでがフロントマターかが変わる。閉じの無いものは中身を比べずに止める。
        return "閉じの区切りの無いフロントマターに触れる変更は提案だけ"
    old_lines, new_lines = old[0], new[0]
    if len(old_lines) != len(new_lines):
        return "フロントマターの行を足す・消す変更は提案だけ"
    for before_line, after_line in zip(old_lines, new_lines):
        if before_line == after_line:
            continue
        # 同じ位置の同じキーの行どうしで、変更の前も後も素直な 1 行のときだけ通す。
        same_key = before_line.split(":", 1)[0] == after_line.split(":", 1)[0]
        if not (same_key and SAFE_FRONTMATTER.match(before_line) and SAFE_FRONTMATTER.match(after_line)):
            return f"フロントマターの変更は description などの素直な行だけ: {after_line[:60]}"
    return None


def check(base: Path, work: Path, config: dict) -> tuple[dict[str, str], list[str]]:
    """差分と違反の一覧を返す。違反が 1 つでもあれば公開しない。"""
    changes = changed_files(base, work)
    errors = []
    total = 0
    for rel, kind in changes.items():
        if any((base / Path(*Path(rel).parts[:n])).is_symlink() for n in range(1, len(Path(rel).parts) + 1)):
            errors.append(f"{rel}: 基準 commit で symlink を通るパス（置き換えると公開のときにリポジトリの外へ書きうる）")
            continue
        before = base / rel if (base / rel).exists() or (base / rel).is_symlink() else None
        after = work / rel if kind != "deleted" else None
        # macOS のファイルシステムは大文字と小文字を区別しない（SETTINGS.JSON は settings.json と同じファイル）。種類は小文字で判定する。
        lower = rel.lower()
        name = Path(lower).name
        if after is not None and (after.is_symlink() or not after.is_file()):
            errors.append(f"{rel}: 通常のファイルでない")
            continue
        if lower.startswith("docs/deep-latest/"):
            errors.append(f"{rel}: docs/deep-latest/ は層 2 だけが書く")
            continue
        if not allowed(rel, config["allow"]):
            errors.append(f"{rel}: allow の外")
            continue
        if after is not None:
            size = after.stat().st_size
            total += size
            if size > MAX_FILE:
                errors.append(f"{rel}: 200 KB を超える")
        if kind == "deleted":
            errors.append(f"{rel}: ファイルを消す変更は提案だけ")
        elif name.endswith(".md"):
            violation = _frontmatter_violation(before, after)
            if violation:
                errors.append(f"{rel}: {violation}")
            if not config["markdown_body"]:
                errors.append(f"{rel}: markdown_body が false なので Markdown は変えない")
        elif re.fullmatch(r"settings(\.local)?\.json", name):
            violation = _settings_violation(before, after)
            if violation:
                errors.append(f"{rel}: {violation}")
        else:
            # スクリプト・TOML・ほかの JSON・依存の定義などは、書き方の違いで検査をすり抜けさせないよう全部提案だけにする。
            errors.append(f"{rel}: 自動で変えるのは Markdown と settings の決まったキーだけ。ほかは提案だけ")
    if total > MAX_TOTAL:
        errors.append("変更の合計が 2 MB を超える")
    return changes, errors


def read_output(cwd: Path) -> dict:
    path = cwd / OUT_DIR / "result.json"
    if not path.is_file():
        raise ValueError("層 1 が .deep-latest-out/result.json を書かなかった")
    return validate_output(json.loads(path.read_text(encoding="utf-8")))


def validate_output(value) -> dict:
    """層 1 の判断の JSON の形を確かめる（足りなければ ValueError）。"""
    if not isinstance(value, dict):
        raise ValueError("判断の JSON がオブジェクトでない")
    for key, kind in (("summary", str), ("adoption", list), ("proposals", list), ("rechecked", list), ("unverified", list)):
        if not isinstance(value.get(key), kind):
            raise ValueError(f"result.json の {key} が {kind.__name__} でない")
    for n, p in enumerate(value["proposals"]):
        for key in ("file", "target", "problem", "change"):
            if not isinstance(p.get(key), str) or not p.get(key):
                raise ValueError(f"proposals[{n}] の {key} が空")
    return value


def safe(text) -> str:
    """層 1 の自由文を結果ファイルへ入れる前に、見出しと採否の行を作れないようにする（持ち主の採否を偽れないように）。"""
    lines = []
    for line in str(text or "").splitlines():
        if re.match(r"^\s*#", line) or re.match(r"^\s*[-*+]\s*採否", line) or "```" in line:
            line = "\\" + line.lstrip().replace("```", "ˋˋˋ")
        lines.append(line)
    return "\n".join(lines)


def render_result(out: dict, proposals: list[dict], changes: dict[str, str], record_md: str, meta: dict) -> str:
    """結果ファイルの Markdown。持ち主が書き換えてよいのは各提案の「採否」の行だけ。層 1 の自由文は safe() を通す。"""
    lines = [f"# deep-latest の結果（{meta['date']}）", "",
             f"- 対象: `{meta['repo']}` の `{meta['branch']}`（基準 commit `{meta['commit'][:12]}`）",
             f"- 見たホスト: {', '.join(meta['hosts'])}。全体を突き合わせたホスト: {', '.join(meta['full_hosts']) or 'なし（前回以降の差分だけ）'}",
             f"- 確かめた digest: {', '.join(meta['digests']) or 'なし'}",
             "- 本文の意味（承認の手順を緩めていないかなど）は機械で検査していない。差分をレビューしてから merge する", "",
             "## 概要", "", safe(out["summary"]).strip(), "", "## digest の機能の適用の判断", ""]
    if out["adoption"]:
        for a in out["adoption"]:
            lines.append(safe(f"- **{a.get('decision', '')}**: {a.get('title', '')}（{a.get('digest', '')} の `{a.get('feature', '')}`）— {a.get('reason', '')}").replace("\n", " "))
    else:
        lines.append("- 判断の対象になる機能は無かった")
    lines += ["", "## この PR で変えたファイル", ""]
    lines += [f"- `{rel}`（{kind}）" for rel, kind in changes.items()] or ["- なし"]
    lines += ["", "## 提案", "", "持ち主が書くのは「採否」の行だけ。棄却なら `- 採否: 棄却: 理由`、延期なら `- 採否: 延期 YYYY-MM-DD 理由`。何も書かなければ決着するまで次の回へ持ち越す。", ""]
    if not proposals:
        lines.append("提案は無い。")
    for p in proposals:
        one = lambda x: safe(x).replace("\n", " ")  # noqa: E731
        lines += [f"### {p['id']} {one(p.get('problem', ''))}", "",
                  f"- キー: `{one(p.get('file', ''))}` / `{one(p.get('target', ''))}`",
                  f"- 状態: {'この PR で実装した' if p.get('implemented') else '提案だけ（' + one(p.get('reason_not_implemented') or '理由なし') + '）'}",
                  f"- 採否: {p.get('decision_line', '')}".rstrip(), "", safe(p.get("change", "")).strip(), ""]
        for e in p.get("evidence", []):
            lines.append(one(f"> {e.get('quote', '')} — {e.get('url', '')}"))
        lines.append("")
    lines += ["## 未検証", ""] + ([f"- {safe(u).replace(chr(10), ' ')}" for u in out["unverified"]] or ["- なし"]) + ["", record_md]
    return "\n".join(lines).rstrip() + "\n"
