import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
    "approval-before-send",
    "scope-change-needs-go",
)

# 生成後の常時ロードの上限。行数だけだと複数の規範を長い 1 行へ詰めて達成できるので
# byte 数も併せて見る。測る対象は正本ではなく、実際に配備される payload。
#
# 値は実測に合わせてある。余裕を持たせると、その分だけ黙って増える。上げるときは
# 「最初の 1 手を打つ前に無いと取り返しがつかない」に当たる理由を添えて上げる。
CLAUDE_MAX_LINES = 72
CLAUDE_MAX_BYTES = 7258
CODEX_MAX_LINES = 65
CODEX_MAX_BYTES = 6557

MARKER = re.compile(r"<!--\s*invariant:\s*([a-z0-9-]+)\s*-->")
HAS_PATHS = re.compile(r"\A---\s*$.*?^paths:", re.MULTILINE | re.DOTALL)
RELATIVE_LINK = re.compile(r"\[[^\]]*\]\((?!https?:|mailto:|#)([^)#]+)")

# 正本から消えた後も残っていた参照。同じ形の再発を止める。相対リンク検査では
# 拾えない（リンクではなく地の文の識別子として書かれていた）ので文字列で見る。
DEAD_REFERENCES = ("codex-collaboration", "grill-with-codex")


def always_loaded_rules() -> list[Path]:
    """`paths` を持たない rule。Claude がセッション開始時に丸ごと読む。"""
    return [
        rule
        for rule in sorted((install.SRC / "rules").glob("*.md"))
        if not HAS_PATHS.match(rule.read_text())
    ]


def codex_payload() -> str:
    """Codex が読むもの。install.py が ~/.codex/AGENTS.md へ張る実体。"""
    return (install.REPO / "AGENTS.md").read_text()


def claude_payload() -> str:
    """Claude が読むもの。@import 展開後の CLAUDE.md と、`paths` 無しの rule。"""
    parts = [install.expand_imports(install.SRC / "CLAUDE.md")]
    parts.extend(rule.read_text() for rule in always_loaded_rules())
    return "\n".join(parts)


def nonempty_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def norm_files() -> list[Path]:
    """規範の正本。相対リンクと死んだ参照を検査する対象。"""
    return [
        install.REPO / "AGENTS.md",
        install.SRC / "CLAUDE.md",
        *sorted((install.SRC / "rules").glob("*.md")),
    ]


class InvariantTest(unittest.TestCase):
    """規範から不変条件が黙って消えないことを見る。

    826710d で「外部から足すものは配布元と来歴を確かめる」が書き直しに紛れて消え、
    気付かれないまま残った。同じ経路を塞ぐための検査。
    """

    def test_each_invariant_appears_once_in_shared_core(self) -> None:
        core = codex_payload()
        found = MARKER.findall(core)
        for invariant in REQUIRED_INVARIANTS:
            self.assertEqual(
                found.count(invariant),
                1,
                f"不変条件 {invariant} が共有コアにちょうど 1 回ない（{found.count(invariant)} 回）",
            )

    def test_marked_items_have_body(self) -> None:
        """marker だけ残して本文が消える形の劣化を止める。"""
        for path in norm_files():
            for line in path.read_text().splitlines():
                if not MARKER.search(line):
                    continue
                body = MARKER.sub("", line).strip().lstrip("-*# ").strip()
                self.assertTrue(
                    body,
                    f"{path.name}: marker はあるが本文が無い: {line!r}",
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
    """常時ロードの量。正本ではなく、実際に配備される payload を測る。"""

    def test_claude_payload_within_budget(self) -> None:
        payload = claude_payload()
        lines = len(nonempty_lines(payload))
        size = len(payload.encode())
        self.assertLessEqual(lines, CLAUDE_MAX_LINES, f"Claude 常時ロード {lines} 非空行")
        self.assertLessEqual(size, CLAUDE_MAX_BYTES, f"Claude 常時ロード {size} bytes")

    def test_codex_payload_within_budget(self) -> None:
        payload = codex_payload()
        lines = len(nonempty_lines(payload))
        size = len(payload.encode())
        self.assertLessEqual(lines, CODEX_MAX_LINES, f"Codex 常時ロード {lines} 非空行")
        self.assertLessEqual(size, CODEX_MAX_BYTES, f"Codex 常時ロード {size} bytes")


class ReferenceTest(unittest.TestCase):
    """規範が指す先が実在すること。

    バッククォート内の文字列は分類しない（配備先パス・glob・コマンド名・単なる例が
    混在しており、判別しようとすると Markdown パーサになる）。相対リンクだけを見る。
    """

    def test_relative_links_resolve(self) -> None:
        for path in norm_files():
            for target in RELATIVE_LINK.findall(path.read_text()):
                resolved = (path.parent / target).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"{path.name}: 相対リンクの先が無い: {target}",
                )

    def test_dead_references_absent(self) -> None:
        scanned = [*norm_files(), install.REPO / "README.md"]
        scanned.extend(p for p in sorted((install.REPO / "bin").iterdir()) if p.is_file())
        for path in scanned:
            text = path.read_text()
            for dead in DEAD_REFERENCES:
                # assertNotIn は失敗時に対象の全文を出す。規範やスクリプト 1 本ぶんが
                # 流れて読めなくなるので、真偽だけ渡して行番号を自分で示す。
                hits = [
                    i for i, line in enumerate(text.splitlines(), 1) if dead in line
                ]
                self.assertFalse(
                    hits,
                    f"{path.name}: 消えた正本への参照が残っている: {dead}（{hits} 行目）",
                )


if __name__ == "__main__":
    unittest.main()
