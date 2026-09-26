from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as install_et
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


class CodexRuleDeploymentTest(unittest.TestCase):
    def test_deploys_rules_as_regular_files(self) -> None:
        # Codex は ~/.codex/rules の symlink を読まない（2026-09-26 に codex-cli 0.157.1 で実測）
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source_dir = root / "source"
            destination_dir = root / "destination"
            manifest = root / "manifest.json"
            source_dir.mkdir()
            source = source_dir / "package-runners.rules"
            source.write_text('prefix_rule(pattern = ["npx"], decision = "prompt")\n')

            with (
                patch.object(install, "CODEX_RULE_SRC", source_dir),
                patch.object(install, "CODEX_RULE_DST", destination_dir),
                patch.object(install, "CODEX_RULE_MANIFEST", manifest),
            ):
                install.materialize_codex_rules(force=False)

            destination = destination_dir / source.name
            self.assertFalse(destination.is_symlink())
            self.assertEqual(destination.read_text(), source.read_text())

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

# 両ホストに写すが、Claude 側では `paths` 付きの rule に置いてよいもの。Codex には条件ロードが
# 無いので AGENTS.md に置く。名前の集合だけを突き合わせる。
SHARED_INVARIANTS = (
    "plain-terms",
    "action-sha-pin",
    "untrusted-trigger-no-secrets",
    "ci-run-before-merge",
)

# 生成後の常時ロードの上限。行数だけだと複数の規範を長い 1 行へ詰めて達成できるので
# byte 数も併せて見る。測る対象は install.py が実際に書き出す文字列そのもの。
#
# 値は実測に合わせる。上げるときは「最初の 1 手を打つ前に無いと取り返しがつかない」に
# 当たる理由を添えて上げる。これは天井なので、規範を縮めた分の余白はここには現れない。
# 生成ヘッダは絶対パスを含まないので、どの checkout 先でも同じ値になる。
# Codex 側は `paths` 付きの rule に当たる機構が無いので、CI とエージェント基盤の規範を AGENTS.md に持つ。
# Claude 側は 2026-09-23 に、Codex を通す場面（Go の前・merge の前・実装中に迷ったとき・規模によらない調べもの）を
# 足した。Skill の description にしか無いと、思い出さなければ発火しないため（持ち主の判断）。
# 同じ日に硬い語や直訳の語を置き換え（下の UNCOMMON_TERMS）、それを使わない規範を両側へ 2 行足した（持ち主の判断）。
# 2026-09-24 に、挙動を変えない小さな変更は PR を作らず main へ直接 push すると「強度」へ足した。ブランチを切るかは
# 最初の commit の前に決まるため（持ち主の判断。改名に PR を立てかけて「直接 main に push でよかった」と言われた）。
CLAUDE_MAX_LINES = 96
CLAUDE_MAX_BYTES = 10519
CODEX_MAX_LINES = 91
CODEX_MAX_BYTES = 9909

MARKER = re.compile(r"<!--\s*invariant:\s*([a-z0-9-]+)\s*-->")
# frontmatter の内側だけを見る。閉じの `---` を跨ぐと、本文に現れた `paths:` で
# 常時ロードの rule を path-scoped と誤判定し、予算からも payload からも黙って外れる。
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*$", re.DOTALL | re.MULTILINE)
# 相対リンク。`[x](path "title")` のタイトルと、囲みの <> を取り除く。
RELATIVE_LINK = re.compile(r"\[[^\]]*\]\(\s*<?(?!https?:|mailto:|#)([^)>\s]+)")
# 規範どうしの参照。`rules/<name>.md` と、`<file>「<節名>」`。
RULE_REF = re.compile(r"(?:claude/)?rules/([a-z0-9-]+\.md)")
SECTION_REF = re.compile(
    r"`?(AGENTS\.md|README\.md|claude/CLAUDE\.md)`?[ \t]{0,4}(?:の[ \t]{0,4})?「([^」]{2,40})」"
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
    """Codex が読むもの。install.py が ~/.codex/AGENTS.md へ張る実ファイル。"""
    return (install.REPO / "AGENTS.md").read_text()


def claude_payload() -> str:
    """Claude が読むもの。install.py が書き出す CLAUDE.md と、`paths` 無しの rule。"""
    parts = [install.render_claude_md()]
    parts.extend(rule.read_text() for rule in always_loaded_rules())
    return "\n".join(parts)


def nonempty_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def claude_norm_files() -> list[Path]:
    """Claude の規範の編集元。"""
    return [install.SRC / "CLAUDE.md", *sorted((install.SRC / "rules").glob("*.md"))]


def norm_files() -> list[Path]:
    """規範の編集元。"""
    return [install.REPO / "AGENTS.md", *claude_norm_files()]


def referring_files() -> list[Path]:
    """規範や設定を指しうるファイル。壊れた参照はここまで含めて探す。

    規範の編集元だけを見ていたとき、同じコミットで作った参照崩れを 1 件も拾えなかった。
    """
    # symlink と大きいファイルは読まない。追跡下の symlink を /dev/zero へ向けるだけで
    # commit が止まる。
    def usable(path: Path) -> bool:
        return path.is_file() and not path.is_symlink() and path.stat().st_size <= 512_000

    out: list[Path] = []
    for path in sorted(install.REPO.rglob("*.md")):
        parts = set(path.relative_to(install.REPO).parts)
        if parts & {".git", "node_modules", "zenn", ".pytest_cache", "__pycache__", "fixtures"}:
            continue
        if usable(path):
            out.append(path)
    gitignore = install.REPO / ".gitignore"
    if usable(gitignore):
        out.append(gitignore)
    return out


def headings_of(path: Path) -> set[str]:
    return set(HEADING.findall(path.read_text())) if path.is_file() else set()


class InvariantTest(unittest.TestCase):
    """規範から不変条件が黙って消えないことを見る。

    CLAUDE.md と AGENTS.md は別々に書くので、片方だけ書き直したときの取りこぼしをここで拾う。
    """

    def test_required_invariants_appear_once_per_host(self) -> None:
        # rule は一致するファイルを読んだときにしか載らないので、Claude 側は CLAUDE.md だけを数える。
        for name, payload in (("AGENTS.md", codex_payload()), ("CLAUDE.md", install.render_claude_md())):
            found = MARKER.findall(payload)
            for invariant in REQUIRED_INVARIANTS:
                self.assertEqual(
                    found.count(invariant),
                    1,
                    f"不変条件 {invariant} が {name} にちょうど 1 回ない（{found.count(invariant)} 回）",
                )

    def test_both_hosts_carry_the_same_invariants(self) -> None:
        claude = [i for path in claude_norm_files() for i in MARKER.findall(path.read_text())]
        codex = MARKER.findall(codex_payload())
        for name, found in (("Claude", claude), ("Codex", codex)):
            duplicated = sorted({i for i in found if found.count(i) > 1})
            self.assertFalse(duplicated, f"{name} 側で marker が重複している: {duplicated}")
            unknown = sorted(set(found) - set(REQUIRED_INVARIANTS) - set(SHARED_INVARIANTS))
            self.assertFalse(unknown, f"{name} 側に登録されていない marker: {unknown}")
        self.assertEqual(
            set(claude) ^ set(codex),
            set(),
            "片方のホストにしかない不変条件がある",
        )


class ImportLeftoverTest(unittest.TestCase):
    """import が生成物に残らないこと。

    `@path` を解決するのはデプロイ先を読む Claude Code で、Cowork はリポジトリ外への import をスキップする。
    """

    def _render(self, root: Path, body: str) -> str:
        (root / "claude").mkdir(parents=True, exist_ok=True)
        (root / "claude" / "CLAUDE.md").write_text(body + "\n")
        with patch.object(install, "REPO", root), patch.object(install, "SRC", root / "claude"):
            return install.render_claude_md()

    def test_rejects_an_import_left_in_the_output(self) -> None:
        for body in ("@../AGENTS.md", "- 詳細は @~/.ssh/id_rsa を見よ", "See @/etc/passwd for details."):
            with self.subTest(body=body), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                with self.assertRaises(SystemExit):
                    self._render(root, body)

    def test_ignores_code_spans(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            self.assertIn("`@<sha>`", self._render(root, "pin は `@<sha>` で書く"))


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


class SettingsTest(unittest.TestCase):
    """全プロジェクトに効く設定へ、特定のプロジェクトの前提が入らないこと。"""

    def test_excludes_do_not_depend_on_the_checkout_name(self) -> None:
        # 絶対パスに対して照合されるので、リポジトリの外のディレクトリ名を入れると worktree や別名の clone で外れる。
        # `**/` の後ろが、リポジトリの中の相対パスとして当たるかで見る。
        def to_regex(glob: str) -> re.Pattern[str]:
            out = re.escape(glob).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
            return re.compile(f"(?:^|.*/){out}")
        files = [str(p.relative_to(install.REPO)) for p in install.REPO.rglob("*") if p.is_file()]
        settings = json.loads((install.REPO / ".claude" / "settings.json").read_text())
        for pattern in settings.get("claudeMdExcludes", []):
            self.assertTrue(pattern.startswith("**/"), f"除外のパターンは **/ で始める: {pattern}")
            regex = to_regex(pattern[3:])
            self.assertTrue(
                any(regex.fullmatch(f) for f in files),
                f"除外のパターンがリポジトリの中のファイルに当たらない（外のディレクトリ名に依存していないか）: {pattern}",
            )

    def test_auto_mode_uses_builtin_defaults(self) -> None:
        # `/auto-mode-setup` は ~/.claude/settings.json へ書き、そこは claude/settings.json への symlink。
        # "$defaults" なしで書かれると既定の信頼先を丸ごと置き換える（README「Bash のサンドボックスを使わない方針」）。
        settings = json.loads((install.SRC / "settings.json").read_text())
        self.assertFalse("autoMode" in settings, "autoMode は置かず、組み込みの既定を使う")


# 開発者がふだん使わない硬い語や直訳の語。読み手が普段使う語へ置き換えた（2026-09-23、持ち主の指示）。戻さないために見る。
# 語の中身で判定するので、別の意味で使う語（atlas の XML の「実体宣言」など）は入れない。
# 正規表現で持つのは、同じ字を含む別の語（出版、図版、版画、版元）を止めないため。
UNCOMMON_TERMS = {
    r"(?<![出図])版(?![画元])": "バージョン",
    r"正本": "編集元 / 参照ファイル / 判定基準",
    r"配備": "デプロイ",
    r"帳簿": "記録",
    r"裁定": "判定",
    r"既決": "決めてある",
}
TEXT_SUFFIXES = {".md", ".py", ".toml", ".json", ".mjs", ".js", ".sh", ".yml", ".yaml", ".html", ""}


def text_files() -> list[Path]:
    """人が読む文字列を持つ追跡中のファイル。記事・フィクスチャ・外部の依存と、図の素材は見ない。

    git が使えれば追跡中のファイルだけを見る。.env のような無視対象を読まないため。
    pre-commit は index を書き出した先で走り、そこには追跡中のファイルしか無い。
    """
    skip = {".git", "node_modules", "zenn", "fixtures", "icons", "__pycache__", ".pytest_cache"}
    listed = subprocess.run(
        ["git", "-C", str(install.REPO), "ls-files", "-z"], capture_output=True, text=True,
    )
    if listed.returncode == 0:
        candidates = [install.REPO / name for name in listed.stdout.split("\0") if name]
    else:
        candidates = list(install.REPO.rglob("*"))
    out = []
    for path in sorted(candidates):
        if set(path.relative_to(install.REPO).parts) & skip:
            continue
        if path.name == "package-lock.json" or path.suffix not in TEXT_SUFFIXES:
            continue
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= 512_000:
            out.append(path)
    return out


class TermTest(unittest.TestCase):
    def test_no_uncommon_terms(self) -> None:
        this = Path(__file__).resolve()
        for path in text_files():
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            if path.resolve() == this:
                text = text.split("UNCOMMON_TERMS = {", 1)[0]
            for i, line in enumerate(text.splitlines(), 1):
                for pattern, instead in UNCOMMON_TERMS.items():
                    self.assertIsNone(
                        re.search(pattern, line),
                        f"{path.relative_to(install.REPO)}:{i} 「{pattern}」に当たる。「{instead}」を使う",
                    )

    def test_patterns_allow_other_words(self) -> None:
        for word in ("出版", "図版", "版画", "版元"):
            self.assertFalse(any(re.search(p, word) for p in UNCOMMON_TERMS), word)


class ReferenceTest(unittest.TestCase):
    """規範が指す先が実在すること。

    バッククォート内の文字列を総当たりで分類はしない（デプロイ先パス・glob・コマンド名・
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



def load_fetch_updates():
    import importlib.util
    path = install.REPO / ".claude" / "skills" / "deep-latest" / "scripts" / "fetch_updates.py"
    spec = importlib.util.spec_from_file_location("fetch_updates", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FetchUpdatesTest(unittest.TestCase):
    """deep-latest の記録が、項目を見たことにして落とさないこと。ネットワークには出ない。"""

    def setUp(self) -> None:
        self.fu = load_fetch_updates()
        self.dir = tempfile.TemporaryDirectory()
        self.state = Path(self.dir.name) / "seen.json"
        self.result = Path(self.dir.name) / "result.json"
        self.pages: list[tuple[str, str]] = []
        self.fail = False

        def fake_fetch(url: str):
            if self.fail:
                raise OSError("down")
            body = "".join(f"<item><title>{l}</title><link>{l}</link><pubDate>{d}</pubDate></item>" for l, d in self.pages)
            return install_et.fromstring(f"<rss><channel>{body}</channel></rss>")

        self.patches = [
            patch.object(self.fu, "SOURCES", [("s", "rss", "https://example.invalid/rss")]),
            patch.object(self.fu, "fetch", fake_fetch),
        ]
        for p_ in self.patches:
            p_.start()

    def tearDown(self) -> None:
        for p_ in self.patches:
            p_.stop()
        self.dir.cleanup()

    def run_once(self) -> dict:
        result = self.fu.check(7, self.state)
        self.result.write_text(json.dumps(result))
        self.fu.commit(self.result, self.state)
        return result

    def test_item_added_later_with_the_same_date_is_new(self) -> None:
        date = "Tue, 22 Sep 2026 00:00:00 GMT"
        self.pages = [("a", date)]
        self.run_once()
        self.pages = [("a", date), ("b", date)]
        result = self.fu.check(7, self.state)
        self.assertEqual([i["link"] for i in result["sources"][0]["new_items"]], ["b"])

    def test_every_new_item_is_reported(self) -> None:
        self.pages = [(f"p{i}", f"Tue, 22 Sep 2026 00:{i:02d}:00 GMT") for i in range(60)]
        first = self.run_once()
        self.assertEqual(len(first["sources"][0]["new_items"]), 60)
        self.assertFalse(self.fu.check(7, self.state)["any_new"])

    def test_item_that_disappears_and_returns_is_not_reported_again(self) -> None:
        date = "Tue, 22 Sep 2026 00:00:00 GMT"
        for pages in ([("a", date), ("b", date)], [("b", date)]):
            self.pages = pages
            self.run_once()
        self.pages = [("a", date), ("b", date)]
        self.assertFalse(self.fu.check(7, self.state)["any_new"])

    def test_broken_record_falls_back_to_recent_days(self) -> None:
        for broken in (b'{"sources": []}', b'{"sources": {"s": "not-a-date"}}', b'{"sources": {"s": {"newest": "x"}}}', b"\xff\xfe"):
            with self.subTest(broken=broken):
                self.state.write_bytes(broken)
                self.assertTrue(self.fu.check(7, self.state)["sources"][0]["since_from"].endswith("days"))

    def test_failed_source_does_not_advance(self) -> None:
        self.pages = [("a", "Tue, 22 Sep 2026 00:00:00 GMT")]
        self.run_once()
        before = self.state.read_text()
        self.fail = True
        result = self.run_once()
        self.assertFalse(result["all_ok"])
        self.assertEqual(self.state.read_text().count("newest"), before.count("newest"))
        self.assertIn("2026-09-22", self.state.read_text())


if __name__ == "__main__":
    unittest.main()
