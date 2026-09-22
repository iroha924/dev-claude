from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import install


class LinkTest(unittest.TestCase):
    def test_keeps_symlink_to_same_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            destination = root / "destination"
            source.touch()
            destination.symlink_to(source)

            with patch.object(Path, "unlink", side_effect=AssertionError):
                install.link(source, destination)

            self.assertEqual(destination.readlink(), source)

    def test_replaces_symlink_to_different_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_source = root / "old-source"
            new_source = root / "new-source"
            destination = root / "destination"
            old_source.touch()
            new_source.touch()
            destination.symlink_to(old_source)

            install.link(new_source, destination)

            self.assertEqual(destination.readlink(), new_source)

    def test_replaces_indirect_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            intermediary = root / "intermediary"
            destination = root / "destination"
            source.touch()
            intermediary.symlink_to(source)
            destination.symlink_to(intermediary)

            install.link(source, destination)

            self.assertEqual(destination.readlink(), source)


class CodexAgentDeploymentTest(unittest.TestCase):
    def test_rejects_manifest_path_outside_agent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            destination_dir = root / "destination"
            manifest = root / "manifest.json"
            outside = root / "outside.toml"
            source_dir.mkdir()
            destination_dir.mkdir()
            outside.write_text("keep\n")
            manifest.write_text(
                json.dumps({"deployed": {"../outside.toml": install.digest(outside)}})
            )

            with (
                patch.object(install, "CODEX_AGENT_SRC", source_dir),
                patch.object(install, "CODEX_AGENT_DST", destination_dir),
                patch.object(install, "CODEX_AGENT_MANIFEST", manifest),
            ):
                with self.assertRaises(SystemExit):
                    install.materialize_codex_agents(force=True)

            self.assertTrue(outside.exists())

    def test_replaces_symlink_with_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            destination_dir = root / "destination"
            manifest = root / "manifest.json"
            source_dir.mkdir()
            destination_dir.mkdir()
            source = source_dir / "reviewer.toml"
            destination = destination_dir / source.name
            source.write_text('name = "reviewer"\n')
            destination.symlink_to(source)

            with (
                patch.object(install, "CODEX_AGENT_SRC", source_dir),
                patch.object(install, "CODEX_AGENT_DST", destination_dir),
                patch.object(install, "CODEX_AGENT_MANIFEST", manifest),
            ):
                install.materialize_codex_agents(force=False)

            self.assertFalse(destination.is_symlink())
            self.assertEqual(destination.read_text(), source.read_text())

    def test_stops_before_overwriting_local_edit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            destination_dir = root / "destination"
            manifest = root / "manifest.json"
            source_dir.mkdir()
            destination_dir.mkdir()
            source = source_dir / "reviewer.toml"
            destination = destination_dir / source.name
            source.write_text('name = "reviewer"\n')

            with (
                patch.object(install, "CODEX_AGENT_SRC", source_dir),
                patch.object(install, "CODEX_AGENT_DST", destination_dir),
                patch.object(install, "CODEX_AGENT_MANIFEST", manifest),
            ):
                install.materialize_codex_agents(force=False)
                destination.write_text("local edit\n")
                source.write_text('name = "reviewer-v2"\n')

                with self.assertRaises(SystemExit):
                    install.materialize_codex_agents(force=False)

            self.assertEqual(destination.read_text(), "local edit\n")

    def test_removes_unchanged_agent_deleted_from_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            destination_dir = root / "destination"
            manifest = root / "manifest.json"
            source_dir.mkdir()
            destination_dir.mkdir()
            source = source_dir / "reviewer.toml"
            destination = destination_dir / source.name
            source.write_text('name = "reviewer"\n')

            with (
                patch.object(install, "CODEX_AGENT_SRC", source_dir),
                patch.object(install, "CODEX_AGENT_DST", destination_dir),
                patch.object(install, "CODEX_AGENT_MANIFEST", manifest),
            ):
                install.materialize_codex_agents(force=False)
                source.unlink()
                install.materialize_codex_agents(force=False)

            self.assertFalse(destination.exists())


# 名前を付けた不変条件。文言ではなく ID で検査する。本文を書き換えても腐らないが、
# 意味を別物へ差し替えたことまでは検出できない。失うと取り返しがつかないものだけを挙げる。
REQUIRED_INVARIANTS = (
    "dependency-provenance",
    "uncommitted-changes",
    "secrets-outside-repo",
    "untrusted-is-data",
    "no-dynamic-exec",
    "approval-before-send",
    "scope-change-needs-go",
    "edit-the-real-path",
)

# 生成後の常時ロードの上限。行数だけだと複数の規範を長い 1 行へ詰めて達成できるので
# byte 数も併せて見る。測る対象は install.py が実際に書き出す文字列そのもの。
#
# 値は実測ちょうどに置く。余裕を持たせると、その分だけ黙って増える。上げるときは
# 「最初の 1 手を打つ前に無いと取り返しがつかない」に当たる理由を添えて上げる。
# ヘッダが絶対パスを埋めるぶん、Claude 側の byte 数は環境で変わる。
CLAUDE_MAX_LINES = 83
CLAUDE_MAX_BYTES = 8673
CODEX_MAX_LINES = 75
CODEX_MAX_BYTES = 7744

MARKER = re.compile(r"<!--\s*invariant:\s*([a-z0-9-]+)\s*-->")
# frontmatter の内側だけを見る。閉じの `---` を跨ぐと、本文に現れた `paths:` で
# 常時ロードの rule を path-scoped と誤判定し、予算からも payload からも黙って外れる。
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*$", re.DOTALL | re.MULTILINE)
# 相対リンク。`[x](path "title")` のタイトルと、囲みの <> を取り除く。
RELATIVE_LINK = re.compile(r"\[[^\]]*\]\(\s*<?(?!https?:|mailto:|#)([^)>\s]+)")
# 規範どうしの参照。`rules/<name>.md` と、`<file>「<節名>」`。
RULE_REF = re.compile(r"`(?:claude/)?rules/([a-z0-9-]+\.md)`")
SECTION_REF = re.compile(
    r"`?(AGENTS\.md|README\.md|claude/CLAUDE\.md)`?\s*「([^」]{2,40})」"
)
HEADING = re.compile(r"^#{1,4}\s+(.+?)\s*$", re.MULTILINE)


def has_paths_frontmatter(text: str) -> bool:
    m = FRONTMATTER.match(text)
    return bool(m) and bool(re.search(r"^paths:", m.group(1), re.MULTILINE))


def always_loaded_rules() -> list[Path]:
    """`paths` を持たない rule。Claude がセッション開始時に丸ごと読む。"""
    return [
        rule
        for rule in sorted((install.SRC / "rules").glob("*.md"))
        if not has_paths_frontmatter(rule.read_text())
    ]


def codex_payload() -> str:
    """Codex が読むもの。install.py が ~/.codex/AGENTS.md へ張る実体。"""
    return (install.REPO / "AGENTS.md").read_text()


def claude_payload() -> str:
    """Claude が読むもの。install.py が書き出す CLAUDE.md と、`paths` 無しの rule。"""
    parts = [install.render_claude_md()]
    parts.extend(rule.read_text() for rule in always_loaded_rules())
    return "\n".join(parts)


def nonempty_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def norm_files() -> list[Path]:
    """規範の正本。"""
    return [
        install.REPO / "AGENTS.md",
        install.SRC / "CLAUDE.md",
        *sorted((install.SRC / "rules").glob("*.md")),
    ]


def referring_files() -> list[Path]:
    """規範や設定を指しうるファイル。壊れた参照はここまで含めて探す。

    規範の正本だけを見ていたとき、同じコミットで作った参照崩れを 1 件も拾えなかった。
    """
    out: list[Path] = []
    for path in sorted(install.REPO.rglob("*.md")):
        parts = set(path.parts)
        if parts & {".git", "node_modules", "zenn", ".pytest_cache", "__pycache__"}:
            continue
        out.append(path)
    out.append(install.REPO / ".gitignore")
    out.extend(sorted(p for p in (install.REPO / "bin").iterdir() if p.is_file()))
    return out


def headings_of(path: Path) -> set[str]:
    return set(HEADING.findall(path.read_text())) if path.is_file() else set()


def marked_item(lines: list[str], index: int) -> str | None:
    """marker が乗っている箇条書き項目の全文。項目に属していなければ None。

    marker 行だけを見ると、前の行を消して残骸だけにしても検査が通る。
    """
    start = index
    while start >= 0 and not lines[start].lstrip().startswith(("- ", "* ")):
        if not lines[start].strip():
            return None
        start -= 1
    if start < 0:
        return None
    end = index + 1
    while end < len(lines) and lines[end].strip() and not lines[end].lstrip().startswith(("- ", "* ")):
        end += 1
    body = " ".join(line.strip() for line in lines[start:end])
    return MARKER.sub("", body).strip().lstrip("-* ").strip()


class InvariantTest(unittest.TestCase):
    """規範から不変条件が黙って消えないことを見る。"""

    def test_each_invariant_appears_once_in_shared_core(self) -> None:
        found = MARKER.findall(codex_payload())
        for invariant in REQUIRED_INVARIANTS:
            self.assertEqual(
                found.count(invariant),
                1,
                f"不変条件 {invariant} が共有コアにちょうど 1 回ない（{found.count(invariant)} 回）",
            )

    def test_marked_items_keep_their_body(self) -> None:
        """marker の乗った項目が、書き換えで骨だけになっていないことを見る。"""
        for path in norm_files():
            lines = path.read_text().splitlines()
            for i, line in enumerate(lines):
                if not MARKER.search(line):
                    continue
                body = marked_item(lines, i)
                self.assertIsNotNone(
                    body, f"{path.name}:{i + 1} marker が箇条書き項目に属していない"
                )
                self.assertGreaterEqual(
                    len(body),
                    40,
                    f"{path.name}:{i + 1} marker の項目が短すぎる（{len(body)} 字）: {body!r}",
                )

    def test_invariants_reach_both_hosts(self) -> None:
        for name, payload in (("Codex", codex_payload()), ("Claude", claude_payload())):
            found = set(MARKER.findall(payload))
            missing = [i for i in REQUIRED_INVARIANTS if i not in found]
            self.assertFalse(missing, f"{name} の payload に届いていない不変条件: {missing}")

    def test_no_unregistered_or_duplicate_markers(self) -> None:
        seen: dict[str, Path] = {}
        for path in norm_files():
            for invariant in MARKER.findall(path.read_text()):
                self.assertIn(
                    invariant,
                    REQUIRED_INVARIANTS,
                    f"{path.name}: REQUIRED_INVARIANTS に無い marker: {invariant}",
                )
                self.assertNotIn(
                    invariant,
                    seen,
                    f"marker {invariant} が {seen.get(invariant)} と {path} に重複している",
                )
                seen[invariant] = path


class PayloadBudgetTest(unittest.TestCase):
    """常時ロードの量。install.py が書き出す文字列そのものを測る。"""

    def test_claude_payload_within_budget(self) -> None:
        payload = claude_payload()
        lines, size = len(nonempty_lines(payload)), len(payload.encode())
        self.assertLessEqual(lines, CLAUDE_MAX_LINES, f"Claude 常時ロード {lines} 非空行")
        self.assertLessEqual(size, CLAUDE_MAX_BYTES, f"Claude 常時ロード {size} bytes")

    def test_codex_payload_within_budget(self) -> None:
        payload = codex_payload()
        lines, size = len(nonempty_lines(payload)), len(payload.encode())
        self.assertLessEqual(lines, CODEX_MAX_LINES, f"Codex 常時ロード {lines} 非空行")
        self.assertLessEqual(size, CODEX_MAX_BYTES, f"Codex 常時ロード {size} bytes")


class ReferenceTest(unittest.TestCase):
    """規範が指す先が実在すること。

    バッククォート内の文字列を総当たりで分類はしない（配備先パス・glob・コマンド名・
    単なる例が混ざる）。形が決まっている 3 種類だけを見る。
    """

    def test_relative_links_resolve(self) -> None:
        for path in norm_files():
            for target in RELATIVE_LINK.findall(path.read_text()):
                self.assertTrue(
                    (path.parent / target).resolve().exists(),
                    f"{path.name}: 相対リンクの先が無い: {target}",
                )

    def test_rule_references_resolve(self) -> None:
        for path in referring_files():
            for i, line in enumerate(path.read_text().splitlines(), 1):
                for name in RULE_REF.findall(line):
                    self.assertTrue(
                        (install.SRC / "rules" / name).is_file(),
                        f"{path.name}:{i} 消えた rule への参照: rules/{name}",
                    )

    def test_section_references_resolve(self) -> None:
        known = {
            "AGENTS.md": headings_of(install.REPO / "AGENTS.md"),
            "README.md": headings_of(install.REPO / "README.md"),
            "claude/CLAUDE.md": headings_of(install.SRC / "CLAUDE.md"),
        }
        for path in referring_files():
            for i, line in enumerate(path.read_text().splitlines(), 1):
                for target, section in SECTION_REF.findall(line):
                    self.assertIn(
                        section,
                        known[target],
                        f"{path.name}:{i} {target} に無い節を指している: 「{section}」",
                    )


if __name__ == "__main__":
    unittest.main()
