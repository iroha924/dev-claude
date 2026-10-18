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
FORBIDDEN_JSON_KEYS = ("permissions", "hooks", "sandbox", "env", "apiKeyHelper", "mcpServers", "enabledMcpjsonServers",
                       "disabledMcpjsonServers", "enableAllProjectMcpServers", "awsAuthRefresh", "awsCredentialExport")
FORBIDDEN_FILES = (".mcp.json", "hooks.json")
MANIFESTS = ("package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "requirements.txt", "pyproject.toml", "Pipfile",
             "Pipfile.lock", "poetry.lock", "uv.lock", "go.mod", "go.sum", "Cargo.toml", "Cargo.lock", "Gemfile", "Gemfile.lock")
FORBIDDEN_FRONTMATTER = ("allowed-tools", "tools", "disallowedTools", "permissionMode", "hooks", "mcpServers")
TOML_FORBIDDEN = re.compile(r"^\s*(\[\s*(mcp_servers|sandbox|sandbox_workspace_write|permissions|shell_environment_policy|projects)\b|"
                            r"(approval_policy|sandbox_mode|trust_level)\s*=)")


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
    # fnmatch の * は / もまたぐので、「.claude/**」は .claude の下の全部に当たる。
    return any(fnmatch.fnmatchcase(rel, p) or fnmatch.fnmatchcase(rel, p.rstrip("/") + "/*") for p in patterns)


def _json(path: Path | None):
    if path is None or not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _frontmatter(path: Path | None) -> dict:
    if path is None or not path.is_file():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return {}
    out, key = {}, None
    for line in m.group(1).splitlines():
        top = re.match(r"^([A-Za-z][\w-]*):(.*)$", line)
        if top:
            key = top.group(1)
            out[key] = top.group(2).strip()
        elif key:
            out[key] += "\n" + line
    return out


def _toml_violations(before: Path | None, after: Path | None) -> list[str]:
    old = before.read_text(encoding="utf-8", errors="replace").splitlines() if before and before.is_file() else []
    new = after.read_text(encoding="utf-8", errors="replace").splitlines() if after and after.is_file() else []
    out = []

    def sections(lines):
        cur, result = "", []
        for line in lines:
            if re.match(r"^\s*\[", line):
                cur = line.strip()
            result.append(cur)
        return result

    old_sec, new_sec = sections(old), sections(new)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new).get_opcodes():
        if tag == "equal":
            continue
        touched = [(old[i], old_sec[i]) for i in range(i1, i2)] + [(new[j], new_sec[j]) for j in range(j1, j2)]
        for line, sec in touched:
            if TOML_FORBIDDEN.match(line) or TOML_FORBIDDEN.match(sec):
                out.append(f"承認・sandbox・MCP の節に触れている: {line.strip()[:80]}")
                break
    return out


def check(base: Path, work: Path, config: dict) -> tuple[dict[str, str], list[str]]:
    """差分と違反の一覧を返す。違反が 1 つでもあれば公開しない。"""
    changes = changed_files(base, work)
    errors = []
    total = 0
    for rel, kind in changes.items():
        before = base / rel if (base / rel).exists() or (base / rel).is_symlink() else None
        after = work / rel if kind != "deleted" else None
        name = Path(rel).name
        if after is not None and (after.is_symlink() or not after.is_file()):
            errors.append(f"{rel}: 通常のファイルでない")
            continue
        if rel.startswith("docs/deep-latest/"):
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
        if name in FORBIDDEN_FILES:
            errors.append(f"{rel}: MCP と hook の設定は提案だけ")
        if name in MANIFESTS:
            errors.append(f"{rel}: 依存の定義は提案だけ")
        if re.fullmatch(r"settings.*\.json", name):
            old, new = _json(before), _json(after)
            if old is None or new is None:
                errors.append(f"{rel}: JSON として読めない")
            else:
                touched = [k for k in FORBIDDEN_JSON_KEYS if old.get(k) != new.get(k)]
                if touched:
                    errors.append(f"{rel}: {', '.join(touched)} は提案だけ")
        if name.endswith(".toml"):
            errors.extend(f"{rel}: {e}" for e in _toml_violations(before, after))
        if name.endswith(".md"):
            old, new = _frontmatter(before), _frontmatter(after)
            touched = [k for k in FORBIDDEN_FRONTMATTER if old.get(k) != new.get(k)]
            if touched:
                errors.append(f"{rel}: フロントマターの {', '.join(touched)} は提案だけ")
            if not config["markdown_body"]:
                errors.append(f"{rel}: markdown_body が false なので Markdown は変えない")
    if total > MAX_TOTAL:
        errors.append("変更の合計が 2 MB を超える")
    return changes, errors


def read_output(work: Path) -> dict:
    path = work / OUT_DIR / "result.json"
    if not path.is_file():
        raise ValueError("層 1 が .deep-latest-out/result.json を書かなかった")
    value = json.loads(path.read_text(encoding="utf-8"))
    for key, kind in (("summary", str), ("adoption", list), ("proposals", list), ("rechecked", list), ("unverified", list)):
        if not isinstance(value.get(key), kind):
            raise ValueError(f"result.json の {key} が {kind.__name__} でない")
    for n, p in enumerate(value["proposals"]):
        for key in ("file", "target", "problem", "change"):
            if not isinstance(p.get(key), str) or not p.get(key):
                raise ValueError(f"proposals[{n}] の {key} が空")
    return value


def render_result(out: dict, proposals: list[dict], changes: dict[str, str], record_md: str, meta: dict) -> str:
    """結果ファイルの Markdown。持ち主が書き換えてよいのは各提案の「採否」の行だけ。"""
    lines = [f"# deep-latest の結果（{meta['date']}）", "",
             f"- 対象: `{meta['repo']}` の `{meta['branch']}`（基準 commit `{meta['commit'][:12]}`）",
             f"- 見たホスト: {', '.join(meta['hosts'])}。全体を突き合わせたホスト: {', '.join(meta['full_hosts']) or 'なし（前回以降の差分だけ）'}",
             f"- 確かめた digest: {', '.join(meta['digests']) or 'なし'}",
             "- 本文の意味（承認の手順を緩めていないかなど）は機械で検査していない。差分をレビューしてから merge する", "",
             "## 概要", "", out["summary"].strip(), "", "## digest の機能の適用の判断", ""]
    if out["adoption"]:
        for a in out["adoption"]:
            lines.append(f"- **{a.get('decision', '')}**: {a.get('title', '')}（{a.get('digest', '')} の `{a.get('feature', '')}`）— {a.get('reason', '')}")
    else:
        lines.append("- 判断の対象になる機能は無かった")
    lines += ["", "## この PR で変えたファイル", ""]
    lines += [f"- `{rel}`（{kind}）" for rel, kind in changes.items()] or ["- なし"]
    lines += ["", "## 提案", "", "持ち主が書くのは「採否」の行だけ。棄却なら `- 採否: 棄却: 理由`、延期なら `- 採否: 延期 YYYY-MM-DD 理由`。何も書かなければ決着するまで次の回へ持ち越す。", ""]
    if not proposals:
        lines.append("提案は無い。")
    for p in proposals:
        lines += [f"### {p['id']} {p['problem']}", "",
                  f"- キー: `{p['file']}` / `{p['target']}`",
                  f"- 状態: {'この PR で実装した' if p.get('implemented') else '提案だけ（' + (p.get('reason_not_implemented') or '理由なし') + '）'}",
                  f"- 採否: {p.get('decision_line', '')}".rstrip(), "", p["change"].strip(), ""]
        for e in p.get("evidence", []):
            lines.append(f"> {e.get('quote', '')} — {e.get('url', '')}")
        lines.append("")
    lines += ["## 未検証", ""] + ([f"- {u}" for u in out["unverified"]] or ["- なし"]) + ["", record_md]
    return "\n".join(lines).rstrip() + "\n"
