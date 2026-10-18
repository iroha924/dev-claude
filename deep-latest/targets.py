"""監査の対象のファイルを、置き場所で Claude と Codex の設定に分ける。

手動の /deep-latest（dev-claude の claude/skills/deep-latest/scripts/fetch_updates.py）と同じ決まり。制御は deep-latest-control の
コードだけを動かす（ほかのリポジトリのコードを読み込まない）ので、決まりをここに写して持つ。決まりを変えるときは両方を直す。
"""

from __future__ import annotations

from pathlib import PurePosixPath

EXCLUDED_DIRS = {"evals", "fixtures", "vendor", "node_modules"}
PLACEMENT = {
    "claude": ({".claude"}, {"CLAUDE.md", "CLAUDE.local.md", ".mcp.json"}),
    "codex": ({".agents", ".codex"}, {"AGENTS.md", "AGENTS.override.md"}),
}


def is_candidate(path: PurePosixPath, text) -> bool:
    """設定のファイルか。text(path) は TOML の中身を読む関数（Codex の役の TOML は中身で見分ける）。"""
    dirs, name = path.parts[:-1], path.name
    if EXCLUDED_DIRS & set(dirs):
        return False
    if name in {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "AGENTS.override.md", "SKILL.md", ".mcp.json", "hooks.json"}:
        return True
    parent = dirs[-1] if dirs else ""
    if name.endswith(".md"):
        return "rules" in dirs or parent == "agents"
    if name == "openai.yaml":
        return parent == "agents"
    if name.startswith("settings") and name.endswith(".json"):
        return parent in {".claude", "claude"}
    if name.endswith(".toml"):
        return ".codex" in dirs or "developer_instructions" in (text(path) or "")
    return False


def host_by_placement(path: PurePosixPath) -> str | None:
    """置き場所だけで決まるホスト。決まらない・両方に当たるなら None。"""
    hits = {host for host, (dirs, names) in PLACEMENT.items() if dirs & set(path.parts[:-1]) or path.name in names}
    if path.name == "openai.yaml":
        hits.add("codex")
    return hits.pop() if len(hits) == 1 else None


def classify(names: list[str], text) -> dict:
    out = {"claude": [], "codex": [], "unclassified": []}
    for name in sorted(names):
        path = PurePosixPath(name)
        if is_candidate(path, text):
            out[host_by_placement(path) or "unclassified"].append(name)
    return out
