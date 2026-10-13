from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, contextmanager
import xml.etree.ElementTree as install_et
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import install

# pre-commit から走ると、Git が渡した GIT_INDEX_FILE などを使い捨てのリポジトリの git まで引き継ぎ、
# 元のリポジトリの index に書く（`git commit -a` では index.lock の絶対パスになり、commit が壊れる）。
# 外のリポジトリを触る前に外すよう Git が求めている <https://git-scm.com/docs/githooks>。
GIT_LOCAL_ENV_VARS = subprocess.run(
    ["git", "rev-parse", "--local-env-vars"], capture_output=True, text=True
).stdout.split()
for variable in GIT_LOCAL_ENV_VARS:
    os.environ.pop(variable, None)


# 実際の HOME へ退避しないための網。個々のテストは isolated_home で一時 HOME の下へ向け直す。
install.BACKUP_ROOT = Path(tempfile.mkdtemp(prefix="hir4ta-test-backup-"))
atexit.register(shutil.rmtree, install.BACKUP_ROOT, True)


@contextmanager
def isolated_home(home: Path):
    """install の配る先と退避先を、一時ディレクトリの HOME の下へ向ける。"""
    targets = {
        "HOME": home,
        "DST": home / ".claude",
        "MANIFEST": home / ".claude" / ".hir4ta-manifest.json",
        "CODEX_DST": home / ".codex",
        "CODEX_AGENT_DST": home / ".codex" / "agents",
        "CODEX_AGENT_MANIFEST": home / ".codex" / ".hir4ta-agents-manifest.json",
        "CODEX_RULE_DST": home / ".codex" / "rules",
        "CODEX_RULE_MANIFEST": home / ".codex" / ".hir4ta-rules-manifest.json",
        "AGENTS_SKILL_DST": home / ".agents" / "skills",
        "BACKUP_ROOT": home / ".hir4ta-backup",
        "backup_run_dir": None,
    }
    with ExitStack() as stack:
        for name, value in targets.items():
            stack.enter_context(patch.object(install, name, value, create=True))
        yield


def links_to(root: Path, target: Path) -> list[Path]:
    """root 以下で target を指す symlink。退避の場所を決め打ちせずに、リンクが残ったかを見る。"""
    return [p for p in root.rglob("*") if p.is_symlink() and Path(os.readlink(p)) == target]


def files_with(root: Path, text: str) -> list[Path]:
    return [p for p in root.rglob("*") if p.is_file() and not p.is_symlink() and p.read_text() == text]


class BackupTest(unittest.TestCase):
    def test_external_symlink_is_kept_in_the_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory, isolated_home(Path(directory) / "home"):
            root = Path(directory)
            company = root / "company" / "settings.json"
            company.parent.mkdir()
            company.write_text("company\n")
            source = root / "source.json"
            source.write_text("ours\n")
            destination = install.DST / "settings.json"
            destination.parent.mkdir(parents=True)
            destination.symlink_to(company)

            install.link(source, destination)

            self.assertEqual(destination.readlink(), source)
            self.assertTrue(links_to(install.HOME, company), "外を指していたリンクが残っていない")
            self.assertEqual(company.read_text(), "company\n")

    def test_own_symlink_is_replaced_without_a_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory, isolated_home(Path(directory) / "home"):
            source = Path(directory) / "source.json"
            source.write_text("ours\n")
            destination = install.DST / "settings.json"
            destination.parent.mkdir(parents=True)
            destination.symlink_to(install.REPO / "claude" / "old-settings.json")

            install.link(source, destination)

            self.assertEqual(destination.readlink(), source)
            self.assertFalse(install.BACKUP_ROOT.exists())

    def test_backups_in_the_same_second_keep_each_other(self) -> None:
        fixed = datetime(2026, 10, 9, 12, 0, 0)
        frozen = type("Frozen", (), {"now": staticmethod(lambda: fixed)})
        with (
            tempfile.TemporaryDirectory() as directory,
            isolated_home(Path(directory) / "home"),
            patch.object(install, "datetime", frozen),
        ):
            source = Path(directory) / "source.json"
            source.write_text("ours\n")
            destination = install.DST / "settings.json"
            destination.parent.mkdir(parents=True)
            for text in ("one\n", "two\n"):
                if destination.is_symlink():
                    destination.unlink()
                destination.write_text(text)
                install.backup_run_dir = None
                install.link(source, destination)

            self.assertTrue(files_with(Path(directory), "one\n"), "1 回目の退避が消えた")
            self.assertTrue(files_with(Path(directory), "two\n"), "2 回目の退避が無い")

    def test_external_symlink_for_a_codex_agent_is_kept(self) -> None:
        with tempfile.TemporaryDirectory() as directory, isolated_home(Path(directory) / "home"):
            root = Path(directory)
            company = root / "company" / "reviewer.toml"
            company.parent.mkdir()
            company.write_text('name = "company"\n')
            source_dir = root / "source"
            source_dir.mkdir()
            (source_dir / "reviewer.toml").write_text('name = "reviewer"\n')
            install.CODEX_AGENT_DST.mkdir(parents=True)
            destination = install.CODEX_AGENT_DST / "reviewer.toml"
            destination.symlink_to(company)

            with patch.object(install, "CODEX_AGENT_SRC", source_dir):
                install.materialize_codex_agents(force=False)

            self.assertFalse(destination.is_symlink())
            self.assertEqual(destination.read_text(), 'name = "reviewer"\n')
            self.assertTrue(links_to(install.HOME, company), "外を指していたリンクが残っていない")
            self.assertEqual(company.read_text(), 'name = "company"\n')

    def test_prune_keeps_a_broken_link_to_a_sibling_clone(self) -> None:
        with tempfile.TemporaryDirectory() as directory, isolated_home(Path(directory) / "home"):
            skills = install.DST / "skills"
            skills.mkdir(parents=True)
            sibling = skills / "old"
            sibling.symlink_to(Path(f"{install.REPO}-old") / "skills" / "old")
            own = skills / "gone"
            own.symlink_to(install.REPO / "skills" / "gone")

            install.prune_broken_links()

            self.assertTrue(sibling.is_symlink(), "別の clone を指すリンクを消した")
            self.assertFalse(own.is_symlink(), "このリポジトリの壊れたリンクが残った")


class ForeignClaudeTest(unittest.TestCase):
    """~/.claude に元からある、このリポジトリが配っていない CLAUDE.md と rules を守る。"""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.home = isolated_home(self.root / "home")
        self.home.__enter__()
        (install.DST / "rules").mkdir(parents=True)
        self.shared_rule = sorted((install.SRC / "rules").glob("*.md"))[0].name

    def tearDown(self) -> None:
        self.home.__exit__(None, None, None)
        self.directory.cleanup()

    def test_unrecorded_claude_md_is_backed_up(self) -> None:
        (install.DST / "CLAUDE.md").write_text("company\n")
        install.materialize(force=False)
        self.assertEqual((install.DST / "CLAUDE.md").read_text(), install.render_claude_md())
        self.assertTrue(files_with(self.root, "company\n"), "元の CLAUDE.md が残っていない")

    def test_unrecorded_claude_md_with_other_line_endings_is_backed_up(self) -> None:
        crlf = install.render_claude_md().replace("\n", "\r\n")
        (install.DST / "CLAUDE.md").write_bytes(crlf.encode())
        install.materialize(force=False)
        kept = [p for p in self.root.rglob("CLAUDE.md") if p.read_bytes() == crlf.encode()]
        self.assertTrue(kept, "改行だけ違う元の CLAUDE.md が残っていない")

    def test_rule_identical_to_a_crlf_source_is_not_backed_up(self) -> None:
        source = self.root / "claude"
        (source / "rules").mkdir(parents=True)
        shutil.copyfile(install.SRC / "CLAUDE.md", source / "CLAUDE.md")
        crlf = b"# rule\r\nbody\r\n"
        (source / "rules" / "crlf.md").write_bytes(crlf)
        (install.DST / "rules" / "crlf.md").write_bytes(crlf)
        (install.DST / "rules" / "lf.md").write_bytes(b"# rule\nbody\n")
        (source / "rules" / "lf.md").write_bytes(crlf)
        with patch.object(install, "SRC", source):
            install.materialize(force=False)
        backed_up = sorted(p.name for p in install.BACKUP_ROOT.rglob("*.md"))
        self.assertEqual(backed_up, ["lf.md"], "同じバイト列を退避したか、改行だけ違う rule を退避しなかった")

    def test_unrecorded_rule_missing_from_source_stays(self) -> None:
        company = install.DST / "rules" / "company.md"
        company.write_text("company rule\n")
        install.materialize(force=False)
        self.assertEqual(company.read_text(), "company rule\n")

    def test_unrecorded_rule_with_the_same_name_is_backed_up(self) -> None:
        (install.DST / "rules" / self.shared_rule).write_text("company rule\n")
        install.materialize(force=False)
        self.assertTrue(files_with(self.root, "company rule\n"), "同名の元の rule が残っていない")

    def test_external_rules_directory_is_kept(self) -> None:
        company = self.root / "company-rules"
        company.mkdir()
        (company / "company.md").write_text("company rule\n")
        (install.DST / "rules").rmdir()
        (install.DST / "rules").symlink_to(company)
        install.materialize(force=False)
        self.assertFalse((install.DST / "rules").is_symlink())
        self.assertTrue(links_to(install.HOME, company), "外の rules へのリンクが残っていない")
        self.assertEqual((company / "company.md").read_text(), "company rule\n")
        self.assertFalse((company / self.shared_rule).exists(), "外のディレクトリへ書いた")

    def test_recorded_rule_replaced_by_an_external_link_stays(self) -> None:
        company = self.root / "company.md"
        company.write_text("company rule\n")
        stale = install.DST / "rules" / "old.md"
        stale.symlink_to(company)
        install.MANIFEST.write_text(json.dumps({"deployed": {"rules/old.md": install.digest(company)}}))
        install.materialize(force=False)
        self.assertTrue(stale.is_symlink(), "外へのリンクを消した")
        self.assertNotIn("rules/old.md", install.load_manifest())

    def test_recorded_edit_still_stops(self) -> None:
        install.materialize(force=False)
        (install.DST / "CLAUDE.md").write_text("local edit\n")
        with self.assertRaises(SystemExit):
            install.materialize(force=False)
        self.assertEqual((install.DST / "CLAUDE.md").read_text(), "local edit\n")


@unittest.skipUnless((install.REPO / ".git").exists(), "git の履歴が無い（pre-commit が index を書き出した先）")
class HookTest(unittest.TestCase):
    """hook を入れた使い捨ての clone で、worktree と既存の core.hooksPath を見る。"""

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.repo = self.root / "repo"
        # clone でも global の hook が走りうるので、一時 HOME を渡し、hook を外す。
        clone_home = self.root / "clone-home"
        clone_home.mkdir()
        subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", "clone", "-q", str(install.REPO), str(self.repo)],
            check=True, env={**os.environ, "HOME": str(clone_home)},
        )
        # 作業ツリーの install.py で試す。clone はコミット済みのものしか持たない。
        shutil.copyfile(install.REPO / "install.py", self.repo / "install.py")

    def tearDown(self) -> None:
        self.directory.cleanup()

    def run_in_repo(self, args: list[str], home: Path, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            args, cwd=self.repo, capture_output=True, text=True,
            env={**os.environ, "HOME": str(home), **env},
        )

    def test_worktree_of_an_old_commit_does_not_deploy(self) -> None:
        setup_home, observed_home = self.root / "setup-home", self.root / "observed-home"
        setup_home.mkdir()
        observed_home.mkdir()
        installed = self.run_in_repo([sys.executable, "install.py"], setup_home)
        self.assertEqual(installed.returncode, 0, installed.stderr)

        # a44bf22 は worktree の判定を持たない hook のコミット
        added = self.run_in_repo(
            ["git", "worktree", "add", "-q", "--detach", str(self.root / "wt"), "a44bf22"], observed_home
        )

        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(list(observed_home.iterdir()), [], "worktree の作成で配り直した")

    def test_keeps_a_foreign_hooks_path(self) -> None:
        home = self.root / "home"
        home.mkdir()
        global_config = self.root / "gitconfig"
        global_config.write_text("[core]\n\thooksPath = /company/hooks\n")

        installed = self.run_in_repo([sys.executable, "install.py"], home, GIT_CONFIG_GLOBAL=str(global_config))

        self.assertEqual(installed.returncode, 0, installed.stderr)
        local = subprocess.run(
            ["git", "-C", str(self.repo), "config", "--local", "--get", "core.hooksPath"],
            capture_output=True, text=True,
        )
        self.assertEqual(local.stdout.strip(), "", "既存の core.hooksPath を上書きした")
        self.assertIn("/company/hooks", installed.stdout)


class GitEnvironmentTest(unittest.TestCase):
    def test_git_location_variables_are_cleared(self) -> None:
        self.assertIn("GIT_INDEX_FILE", GIT_LOCAL_ENV_VARS)
        self.assertFalse(set(GIT_LOCAL_ENV_VARS) & set(os.environ))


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
        # Codex は ~/.codex/rules の symlink を読まない（2026-09-26 に実測）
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


# ロール TOML のうち、子のエージェントに実際に効くキー。openai/codex の d27764b82f71 の
# codex-rs/core/src/agent/role.rs の AgentRoleOverrides（2026-10-09 に確認）と、
# ロールのメタデータ（agent-roles の agent_role_config.rs）。sandbox_mode・web_search・
# mcp_servers は読み込めても子に効かず、子は親の sandbox と設定を継ぐ。公式の subagents
# ページは sandbox_mode を書けると説明しており、ソースと食い違う。features と skills は
# 無効化の向きにだけ効く。Codex の新しいリリースが出たら role.rs を見直す（cli.md）。
CODEX_ROLE_KEYS = {
    "name",
    "description",
    "nickname_candidates",
    "developer_instructions",
    "model",
    "model_reasoning_effort",
    "model_reasoning_summary",
    "model_verbosity",
    "personality",
    "service_tier",
    "features",
    "skills",
}


TOML_TABLE = re.compile(r"\[\[?[ \t]*([A-Za-z0-9_-]+)[ \t]*\]\]?")
TOML_KEY = re.compile(r"([A-Za-z0-9_-]+)[ \t]*=")


def toml_top_level_keys(text: str) -> set[str]:
    """トップレベルのキーと表の名前。tomllib は 3.11 からで、macOS の python3 は 3.9 のため。

    文字単位で、文字列（ダブルクオート 1 つと 3 つ、シングルクオート 1 つ）とコメントを読み飛ばす。
    行頭に来てよいのは、裸のキーの `key =`、`[table]`、コメント、空行だけで、それ以外
    （引用符付きのキー、ドット付きのキー、複数行にまたがる配列、シングルクオート 3 つの文字列、
    閉じていない文字列）は ValueError で落とす。読めない形を黙って飛ばすと、効かないキーが検査をすり抜ける。
    """

    def closing(quote: str, start: int, multiline: bool) -> int:
        pos = start
        while True:
            found = text.find(quote, pos)
            newline = text.find("\n", pos)
            if found == -1 or (not multiline and newline != -1 and newline < found):
                raise ValueError(f"閉じていない文字列: {text[start - len(quote):start + 20]!r}")
            backslashes = 0
            while quote != "'" and found - backslashes - 1 >= start and text[found - backslashes - 1] == "\\":
                backslashes += 1
            if backslashes % 2 == 0:
                return found + len(quote)
            pos = found + 1

    keys: set[str] = set()
    in_table = False
    line_start = True
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\n":
            line_start = True
            i += 1
        elif c in " \t\r":
            i += 1
        elif c == "#":
            newline = text.find("\n", i)
            i = len(text) if newline == -1 else newline
        elif line_start:
            line_start = False
            table = TOML_TABLE.match(text, i)
            key = TOML_KEY.match(text, i)
            if table:
                keys.add(table.group(1))
                in_table = True
                i = table.end()
            elif key:
                if not in_table:
                    keys.add(key.group(1))
                i = key.end()
            else:
                raise ValueError(f"行頭が読めない形: {text[i:text.find(chr(10), i)]!r}")
        elif text.startswith("'''", i):
            raise ValueError("シングルクオート 3 つの文字列は読まない")
        elif text.startswith('"""', i):
            i = closing('"""', i + 3, multiline=True)
        elif c in "\"'":
            i = closing(c, i + 1, multiline=False)
        else:
            i += 1
    return keys


class CodexAgentKeysTest(unittest.TestCase):
    def test_roles_use_only_keys_that_reach_the_child(self) -> None:
        for path in sorted(install.CODEX_AGENT_SRC.glob("*.toml")):
            extra = toml_top_level_keys(path.read_text()) - CODEX_ROLE_KEYS
            self.assertFalse(extra, f"{path.name}: 子に効かないキー {sorted(extra)}")

    def test_reads_keys_outside_strings_and_tables(self) -> None:
        text = 'name = "x"\ndeveloper_instructions = """\nsandbox_mode = "no"\n"""\n[features]\nshell_tool = false\n'
        self.assertEqual(toml_top_level_keys(text), {"name", "developer_instructions", "features"})

    def test_comment_with_triple_quotes_does_not_hide_keys(self) -> None:
        text = 'name = "x"\n# 例: """\nsandbox_mode = "read-only"\n'
        self.assertIn("sandbox_mode", toml_top_level_keys(text))

    def test_escaped_quotes_stay_inside_the_string(self) -> None:
        text = 'developer_instructions = """\n例: \\"""\nsandbox_mode = "no"\n"""\nname = "x"\n'
        self.assertEqual(toml_top_level_keys(text), {"developer_instructions", "name"})

    def test_trailing_comment_after_closing_quotes_does_not_hide_keys(self) -> None:
        text = 'developer_instructions = """\n本文\n""" # 例: """\nsandbox_mode = "read-only"\n'
        self.assertEqual(toml_top_level_keys(text), {"developer_instructions", "sandbox_mode"})

    def test_comment_after_value_does_not_open_a_string(self) -> None:
        text = 'name = "x" # 例: """\nsandbox_mode = "read-only"\n'
        self.assertEqual(toml_top_level_keys(text), {"name", "sandbox_mode"})

    def test_unterminated_string_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            toml_top_level_keys('developer_instructions = """\nsandbox_mode = "read-only"\n')

    def test_unsupported_syntax_is_rejected(self) -> None:
        for text in ('"sandbox_mode" = "read-only"\n', "sandbox.mode = 1\n", "x = '''\n'''\n"):
            with self.assertRaises(ValueError, msg=text):
                toml_top_level_keys(text)


class ModDeploymentTest(unittest.TestCase):
    def test_links_each_mod_and_prunes_a_removed_one(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            deployed = home / ".claude" / "hir4ta-mods"
            deployed.mkdir(parents=True)
            (deployed / "gone").symlink_to(install.MOD_SRC / "gone")
            (deployed / "external").symlink_to("/nonexistent/external-mod")

            result = subprocess.run(
                [sys.executable, str(install.REPO / "install.py"), "--deploy-only"],
                env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            mods = [p for p in install.MOD_SRC.iterdir() if p.is_dir()]
            self.assertTrue(mods)
            for mod in mods:
                self.assertEqual((deployed / mod.name).readlink(), mod)
            self.assertFalse((deployed / "gone").is_symlink(), "消えた mod の壊れたリンクが残った")
            self.assertTrue((deployed / "external").is_symlink(), "このリポジトリのものでないリンクを消した")


class DriftCheckTest(unittest.TestCase):
    def run_install(self, home: Path, flag: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(install.REPO / "install.py"), flag],
            env={"HOME": str(home), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True,
        )

    def test_check_names_what_differs_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".claude").mkdir()
            self.assertEqual(self.run_install(home, "--deploy-only").returncode, 0)

            same = self.run_install(home, "--check")
            self.assertEqual((same.returncode, same.stdout), (0, ""), same.stderr)

            # 編集元を書き換える代わりに、デプロイ先を古い内容にして、ずれた状態を作る
            deployed = home / ".claude" / "CLAUDE.md"
            deployed.write_text("old\n")
            rule = sorted((home / ".claude" / "rules").glob("*.md"))[0]
            rule.unlink()

            differs = self.run_install(home, "--check")
            self.assertEqual(differs.returncode, 1, differs.stderr)
            self.assertEqual(differs.stdout.splitlines(), ["CLAUDE.md", f"rules/{rule.name}"])
            self.assertEqual(deployed.read_text(), "old\n", "--check がデプロイ先を書き換えた")
            self.assertFalse(rule.exists(), "--check がデプロイ先を書き換えた")

    def test_check_without_a_claude_home_reports_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_install(Path(directory), "--check")
            self.assertEqual((result.returncode, result.stdout), (0, ""), result.stderr)
            self.assertFalse((Path(directory) / ".claude").exists())


class CodexOnlyHomeTest(unittest.TestCase):
    """git hook が呼ぶ --deploy-only を一時 HOME で流す。通常の実行は hook を入れるので使い捨ての clone で見る。"""

    def deploy(self, home: Path) -> str:
        result = subprocess.run(
            [sys.executable, str(install.REPO / "install.py"), "--deploy-only"],
            env={"HOME": str(home), "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def assert_codex_side(self, home: Path) -> None:
        agents_md = home / ".codex" / "AGENTS.md"
        self.assertEqual(agents_md.readlink(), install.REPO / "AGENTS.md")
        for role in install.CODEX_AGENT_SRC.glob("*.toml"):
            deployed = home / ".codex" / "agents" / role.name
            self.assertTrue(deployed.is_file() and not deployed.is_symlink(), deployed)
        for skill in (p for p in (install.REPO / "skills").iterdir() if p.is_dir()):
            self.assertEqual((home / ".agents" / "skills" / skill.name).readlink(), skill)

    def test_codex_only_home_gets_no_claude_side(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".codex").mkdir()
            self.deploy(home)
            self.assertFalse((home / ".claude").exists(), "~/.claude が無い PC に作った")
            self.assert_codex_side(home)

    def test_replaces_links_left_by_an_old_layout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".codex").mkdir()
            (home / ".claude").mkdir()
            agents_skills = home / ".agents" / "skills"
            agents_skills.mkdir(parents=True)
            (agents_skills / "code-comments").symlink_to(install.REPO / "codex" / "skills" / "code-comments")
            (agents_skills / "gone").symlink_to(install.REPO / "skills" / "gone")
            (agents_skills / "external").symlink_to("/nonexistent/external-skill")

            self.deploy(home)

            self.assert_codex_side(home)
            self.assertFalse((agents_skills / "gone").is_symlink(), "消えたスキルの壊れたリンクが残った")
            self.assertTrue((agents_skills / "external").is_symlink(), "外部の壊れたリンクを消した")
            self.assertEqual(
                (home / ".claude" / "skills" / "code-comments").readlink(),
                install.REPO / "skills" / "code-comments",
            )
            self.assertNotIn("link :", self.deploy(home), "2 回目で張り直した")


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
# 同じ日に硬い言葉や直訳調の言葉を置き換え（下の UNCOMMON_TERMS）、それを使わない規範を両側へ 2 行足した（持ち主の判断）。
# 2026-09-24 に、挙動を変えない小さな変更は PR を作らず main へ直接 push すると「強度」へ足した。ブランチを切るかは
# 最初の commit の前に決まるため（持ち主の判断。改名に PR を立てかけて「直接 main に push でよかった」と言われた）。
# 2026-10-11 に、Codex を通す場面を戻しにくい領域の計画とレビューへ絞り、規模によらない調べものの並行を外した
# （持ち主の判断。README「Codex を必ず通す場面を絞った（2026-10-11）」）。
CLAUDE_MAX_LINES = 95
CLAUDE_MAX_BYTES = 10264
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

    def test_plugin_dirs_point_at_deployed_mods(self) -> None:
        # clone の場所を書くと、別の場所や別名の clone ではパスが無くなり、読み込まれない。install.py が張る先だけを指す。
        settings = json.loads((install.SRC / "settings.json").read_text())
        listed = settings.get("env", {}).get("CLAUDE_CODE_PLUGIN_DIRS", "")
        for entry in filter(None, listed.split(":")):
            prefix = "~/.claude/hir4ta-mods/"
            self.assertTrue(entry.startswith(prefix), f"{prefix}<名前> の形で書く: {entry}")
            manifest = install.MOD_SRC / entry[len(prefix):] / ".claude-plugin" / "plugin.json"
            self.assertTrue(manifest.is_file(), f"リポジトリに無い mod を指している: {entry}")

    def test_auto_mode_uses_builtin_defaults(self) -> None:
        # `/auto-mode-setup` は ~/.claude/settings.json へ書き、そこは claude/settings.json への symlink。
        # "$defaults" なしで書かれると既定の信頼先を丸ごと置き換える（README「Bash のサンドボックスを使わない方針」）。
        settings = json.loads((install.SRC / "settings.json").read_text())
        self.assertFalse("autoMode" in settings, "autoMode は置かず、組み込みの既定を使う")


# 開発者がふだん使わない硬い言葉や直訳調の言葉。読み手が普段使う言葉へ置き換えた（2026-09-23、持ち主の指示）。戻さないために見る。
# 言葉の中身で判定するので、別の意味で使う言葉（atlas の XML の「実体宣言」など）は入れない。
# 正規表現で持つのは、同じ字を含む別の言葉（出版、図版、版画、版元、日本語、単語、語彙、予約語）を止めないため。
UNCOMMON_TERMS = {
    r"(?<![出図])版(?![画元])": "バージョン",
    r"正本": "編集元 / 参照ファイル / 判定基準",
    r"配備": "デプロイ",
    r"帳簿": "記録",
    r"裁定": "判定",
    r"既決": "決めてある",
    # 単体の「語」（2026-09-28、持ち主の指示: 検索語ではなく検索ワード）
    r"(?<![本英単言用逐敬物主述類熟国母約])語(?![彙調り尾句学])": "ワード / 言葉 / 単語",
}
TEXT_SUFFIXES = {".md", ".py", ".toml", ".json", ".mjs", ".js", ".sh", ".yml", ".yaml", ".html", ""}


def text_files() -> list[Path]:
    """人が読む文字列を持つ追跡中のファイル。記事・フィクスチャ・外部の依存と、図の素材は見ない。

    git が使えれば追跡中のファイルだけを見る。.env のような無視対象を読まないため。
    pre-commit は index を書き出した先で走り、そこには追跡中のファイルしか無い。
    """
    # results/ はモデルの出力の記録で、fixtures/ はわざと欠陥を仕込んだ文章。どちらもこのリポジトリの文章ではない。
    skip = {".git", "node_modules", "zenn", "fixtures", "results", "icons", "__pycache__", ".pytest_cache"}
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


# Claude Code と Codex CLI のバージョンの番号。どちらも常に最新に追従するので、文書にバージョンを書かない
# （2026-10-09、持ち主の判断）。いつ確かめたかは日付で、今の挙動は今の挙動として書く。
# 拾うのは、ツール名に続く番号、Codex のタグ、ツール名の無いまま使われてきた形（Claude Code の 2.x.yyy、
# Codex CLI の 0.1yy.z）。他の製品が同じ形の番号を使うと誤って拾い、ツール名の無い別の形は拾えない。
VERSION_PINS = (
    re.compile(r"(?:Claude Code|Codex CLI|codex-cli|Codex)\s*v?\d+\.\d+(?:\.\d+)?"),
    re.compile(r"rust-v\d+\.\d+\.\d+"),
    # 前後は英数字と記号だけで区切る。\w は日本語も含むので、「v2.x.yyy以降」を取り逃がす。
    re.compile(r"(?<![0-9A-Za-z_.])v?2\.\d+\.\d{3}(?![0-9A-Za-z_.])"),
    re.compile(r"(?<![0-9A-Za-z_.])v?0\.1\d{2}\.\d+(?![0-9A-Za-z_.])"),
)
# 当時の事実の記録（計画と評価の実行記録）と記事は書き換えない。fixtures はわざと作った材料。
# 除外はこれだけにする。text_files() の除外（results・icons の場所を問わない、大きいファイル）は使わない。
VERSION_PIN_EXEMPT = (".claude/plans/", "tests/writing-quality/results/", "zenn/")


def version_pin_files() -> list[Path]:
    """git で追跡中（書き出し先では書き出された全部）の、TEXT_SUFFIXES のファイル。"""
    listed = subprocess.run(
        ["git", "-C", str(install.REPO), "ls-files", "-z"], capture_output=True, text=True,
    )
    if listed.returncode == 0:
        candidates = [install.REPO / name for name in listed.stdout.split("\0") if name]
    else:
        candidates = [p for p in install.REPO.rglob("*") if ".git" not in p.relative_to(install.REPO).parts]
    out = []
    for path in sorted(candidates):
        rel = path.relative_to(install.REPO)
        if rel.as_posix().startswith(VERSION_PIN_EXEMPT) or "fixtures" in rel.parts:
            continue
        if path.suffix in TEXT_SUFFIXES and path.is_file() and not path.is_symlink():
            out.append(path)
    return out


def version_pins(text: str) -> list[str]:
    return [m.group(0) for pattern in VERSION_PINS for m in pattern.finditer(text)]


class VersionPinTest(unittest.TestCase):
    def test_no_tool_versions_in_documents(self) -> None:
        for path in version_pin_files():
            rel = path.relative_to(install.REPO).as_posix()
            try:
                text = path.read_text()
            except UnicodeDecodeError:
                continue
            for i, line in enumerate(text.splitlines(), 1):
                found = version_pins(line)
                self.assertFalse(
                    found, f"{rel}:{i} に {found}。バージョンではなく、確認した日付か今の挙動で書く"
                )

    def test_finds_the_forms_used_so_far(self) -> None:
        # 番号をソースに書くとこの検査自体に当たるので、組み立てる
        for text in (
            "Claude Code v" + "2.2.0", "Codex CLI " + "0." + "160.1", "codex-cli v" + "0." + "160.1",
            "rust-v" + "0." + "158.0", "2." + "1.280 で LSP が加わった", "v2." + "1.271以降", "v2." + "1.280 より前",
            "0." + "160.1 で実測", "Codex " + "0." + "149.0 以降",
        ):
            self.assertTrue(version_pins(text), text)

    def test_excludes_only_the_records(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            names = ("docs/results/a.md", "docs/icons/a.md", "skills/x/fixtures/a.md", ".claude/plans/a.md",
                     "tests/writing-quality/results/a.md", "zenn/a.md", "docs/a.md")
            for name in names:
                (repo / name).parent.mkdir(parents=True, exist_ok=True)
                (repo / name).write_text("x\n")
            subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            for listed in (True, False):
                with self.subTest(git=listed), patch.object(install, "REPO", repo):
                    if not listed:
                        shutil.rmtree(repo / ".git")
                    found = {p.relative_to(repo).as_posix() for p in version_pin_files()}
                    self.assertEqual(found, {"docs/results/a.md", "docs/icons/a.md", "docs/a.md"})

    def test_leaves_other_numbers(self) -> None:
        for text in ("`@<sha>  # v1.2.3`", "Python 3.9", "gpt-6.1-sol", "2026-10-09", "node 20.11.1", "Opus 5.5"):
            self.assertEqual(version_pins(text), [], text)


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
        for word in ("出版", "図版", "版画", "版元", "日本語", "英語", "単語", "言語", "用語", "逐語", "語彙", "予約語"):
            self.assertFalse(any(re.search(p, word) for p in UNCOMMON_TERMS), word)


CODEX_CLI = install.SRC / "skills" / "codex" / "references" / "cli.md"


FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def fenced_codex_exec_lines(path: Path) -> list[tuple[int, str]]:
    """コードブロック内の codex exec の行。閉じるのは開いたのと同じ記号で、同じ長さ以上の行だけ（CommonMark）。"""
    out = []
    opened = ""
    for i, line in enumerate(path.read_text().splitlines(), 1):
        fence = FENCE.match(line)
        if fence and not opened:
            opened = fence.group(1)
        elif fence and fence.group(1)[0] == opened[0] and len(fence.group(1)) >= len(opened) and not line.strip().strip(opened[0]):
            opened = ""
        elif opened and line.lstrip().startswith("codex exec"):
            out.append((i, line))
    return out


def command_part(line: str) -> str:
    """シェルのコメントを落とす。コメントに書いたフラグは効かない。"""
    return re.split(r"\s#", line, maxsplit=1)[0]


class CodexCliTest(unittest.TestCase):
    """Claude から Codex を呼ぶコマンドは cli.md の 1 か所に置き、rules の allow で read-only を抜けさせない。

    文書に書いたコマンドの付け忘れと写しの増殖を止める。Claude が実際に組み立てた呼び出しまでは保証しない。
    plans/ は過去の記録なので見ない。
    """

    def test_codex_exec_commands_live_only_in_cli_md(self) -> None:
        for path in text_files():
            if path.suffix != ".md" or path == CODEX_CLI or ".claude/plans/" in path.as_posix():
                continue
            for i, line in fenced_codex_exec_lines(path):
                self.fail(
                    f"{path.relative_to(install.REPO)}:{i} codex exec のコマンドは "
                    f"{CODEX_CLI.relative_to(install.REPO)} にだけ書き、ここからは参照する: {line.strip()}"
                )

    def test_codex_exec_commands_ignore_rules_and_stay_read_only(self) -> None:
        lines = fenced_codex_exec_lines(CODEX_CLI)
        self.assertTrue(lines, "cli.md にコマンドが無い")
        for i, line in lines:
            line = command_part(line)
            where = f"cli.md:{i}"
            self.assertIn("--ignore-rules", line, f"{where} --ignore-rules が無い（rules の allow で sandbox を抜ける）")
            if " resume " in line:
                self.assertIn("sandbox_mode=\"read-only\"", line, f"{where} resume は -c 'sandbox_mode=\"read-only\"' を渡す")
            else:
                self.assertIn("-s read-only", line, f"{where} -s read-only が無い")

    def test_tilde_fence_is_a_code_block(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.md"
            path.write_text("~~~bash\ncodex exec -s read-only - < p\n~~~\n")
            self.assertEqual([i for i, _ in fenced_codex_exec_lines(path)], [2])

    def test_longer_fence_keeps_an_inner_fence_as_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.md"
            path.write_text("````markdown\n```bash\ncodex exec -s read-only - < p\n```\n````\n")
            self.assertEqual([i for i, _ in fenced_codex_exec_lines(path)], [3])

    def test_flag_in_a_shell_comment_does_not_count(self) -> None:
        self.assertNotIn("--ignore-rules", command_part("codex exec -s read-only - < p  # --ignore-rules"))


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
        # check() は 7 日の窓の中の記事だけを数えるので、日付を今日から数える
        now = datetime.now(timezone.utc)
        self.pages = [(f"p{i}", format_datetime(now - timedelta(hours=1, minutes=i), usegmt=True)) for i in range(60)]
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


def fake_tag(*numbers: int, suffix: str = "") -> str:
    """偽のタグ。番号をソースに書くと VersionPinTest に当たるので、数値から組み立てる。"""
    return "rust-v" + ".".join(map(str, numbers)) + suffix


class CodexCliTagsTest(unittest.TestCase):
    """codex-cli のソースは、ほかのソースと同じく既読記録で前回からの新しい正式タグを出す。ネットワークには出ない。"""

    def setUp(self) -> None:
        self.fu = load_fetch_updates()
        self.dir = tempfile.TemporaryDirectory()
        self.state = Path(self.dir.name) / "seen.json"
        self.tags = [fake_tag(0, n, 0) for n in range(150, 157)] + [
            fake_tag(0, 157, 9), fake_tag(0, 157, 10), fake_tag(0, 159, 0, suffix="-alpha.8"), "v1.0.0",
        ]
        self.ls_remote_failed = False
        self.patches = [
            patch.object(self.fu, "SOURCES", [("codex-cli", "git-tags", "https://github.com/openai/codex")]),
            patch.object(self.fu.subprocess, "run", self.fake_ls_remote),
        ]
        for p_ in self.patches:
            p_.start()

    def fake_ls_remote(self, *args, **kwargs) -> subprocess.CompletedProcess:
        if self.ls_remote_failed:
            return subprocess.CompletedProcess([], 128, "", "fatal: unable to access")
        return subprocess.CompletedProcess([], 0, "".join(f"{'0' * 40}\trefs/tags/{t}\n" for t in self.tags), "")

    def tearDown(self) -> None:
        for p_ in self.patches:
            p_.stop()
        self.dir.cleanup()

    def check(self) -> dict:
        return self.fu.check(7, self.state)

    def commit(self, result: dict, hold: list[str] | None = None) -> None:
        path = Path(self.dir.name) / "result.json"
        path.write_text(json.dumps(result))
        self.fu.commit(path, self.state, hold or [])

    def titles(self, result: dict) -> list[str]:
        return [i["title"] for i in result["sources"][0]["new_items"]]

    def test_first_run_lists_the_five_newest_stable_tags(self) -> None:
        # 末尾が 10 のタグと 9 のタグは、文字列で比べると逆に並ぶ。プレリリースと別の形のタグは出さない
        self.assertEqual(self.titles(self.check()), [
            fake_tag(0, 157, 10), fake_tag(0, 157, 9), fake_tag(0, 156, 0), fake_tag(0, 155, 0), fake_tag(0, 154, 0),
        ])

    def test_commit_marks_checked_tags_as_seen(self) -> None:
        self.commit(self.check())
        self.assertEqual(self.titles(self.check()), [], "初回に出さなかった古いタグも含め、既読にしたタグを出した")

    def test_tag_added_after_check_is_reported_later(self) -> None:
        result = self.check()
        self.tags.append(fake_tag(0, 158, 0))
        self.commit(result)
        self.assertEqual(self.titles(self.check()), [fake_tag(0, 158, 0)])

    def test_hold_keeps_the_record(self) -> None:
        self.commit(self.check())
        self.tags.append(fake_tag(0, 158, 0))
        self.commit(self.check(), hold=["codex-cli"])
        self.assertEqual(self.titles(self.check()), [fake_tag(0, 158, 0)], "ノートを読み切れなかった回に記録を進めた")

    def test_tag_that_disappears_and_returns_is_not_reported_again(self) -> None:
        self.commit(self.check())
        removed = self.tags.pop(0)
        self.commit(self.check())
        self.tags.insert(0, removed)
        self.assertEqual(self.titles(self.check()), [])

    def test_broken_record_falls_back_to_the_first_run(self) -> None:
        self.state.write_text(json.dumps({"sources": {"codex-cli": {"seen_tags": "broken"}}}))
        self.assertEqual(len(self.titles(self.check())), 5)

    def test_failures_are_not_reported_as_no_updates_and_keep_the_record(self) -> None:
        self.commit(self.check())
        before = self.state.read_text()
        for broken in ("ls-remote", "no-stable-tag"):
            with self.subTest(broken=broken):
                kept, self.tags = self.tags, [fake_tag(0, 159, 0, suffix="-alpha.8")] if broken == "no-stable-tag" else self.tags
                self.ls_remote_failed = broken == "ls-remote"
                result = self.check()
                self.assertFalse(result["sources"][0]["ok"])
                self.assertNotIn("new_count", result["sources"][0])
                self.commit(result)
                self.assertEqual(json.loads(self.state.read_text())["sources"], json.loads(before)["sources"])
                self.tags, self.ls_remote_failed = kept, False

    def test_other_sources_keep_their_records(self) -> None:
        self.state.write_text(json.dumps({"sources": {"codex": {"newest": "2026-10-01T00:00:00+00:00", "links_at_newest": ["x"]}}}))
        self.commit(self.check(), hold=["codex-cli"])
        self.commit(self.check())
        self.assertIn("codex", json.loads(self.state.read_text())["sources"])


def load_check_plan():
    import importlib.util
    path = install.SRC / "skills" / "grill-codex" / "scripts" / "check_plan.py"
    spec = importlib.util.spec_from_file_location("check_plan", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclass が型注釈を解くときに自分のモジュールを引く
    spec.loader.exec_module(module)
    return module


VALID_PLAN = """---
kind: plan
status: approved
codex_session: 01a0dec0-0000-0000-0000-000000000000
codex_rounds: 2
approved_at: 2026-09-27
---

# 例の計画

## 要点

- a を足す
- b を直す
- c は変えない

## 持ち主の決定

## 目的

## 対象外

## 前提

## 方針

```markdown
## コードブロックの中の見出しは数えない
- [ ] T09: コードブロックの中のタスクも数えない
```

## 採った案と棄却した案

## 手順

- S1: a を足す
- S2: b を直す

## 完了条件

- A1: `make test` → exit 0

## リスク

## 未解決

なし

## 変更履歴
"""


def valid_tasks(cp) -> str:
    steps = "\n".join(
        l for l, _ in cp.section(cp.mask((cp.ASSETS / "tasks-template.md").read_text()), "進め方") if l.strip()
    )
    return f"""---
kind: tasks
plan: 27-example.plan.md
branch: feat/example
base: main
---

# 例の計画 のタスク

## 進め方

{steps}

## P1: 足す

a を足す。

- [ ] T01: a を足す
  - 種別: 追加
  - 計画: S1
  - 依存: なし
  - 変更: `a.py`
  - 完了条件: `python3 a.py` → exit 0
  - コミット: `feat(a): a を足す`

## P2: 直す

- [ ] T02: b を直す
  - 種別: 修正
  - 計画: S2
  - 依存: T01（a の関数を呼ぶ）
  - 変更: `b.py`
  - red: `python3 b.py` → exit 1
  - 完了条件: `python3 b.py` → exit 0
  - コミット: `fix(b): b を直す`

## 記録
"""


class CheckPlanTest(unittest.TestCase):
    """grill-codex の検査器が、正常例を通し、壊した例をそれぞれ期待した理由で落とすこと。"""

    def setUp(self) -> None:
        self.cp = load_check_plan()
        self.dir = tempfile.TemporaryDirectory()
        self.plans = Path(self.dir.name) / ".claude" / "plans" / "2026" / "09"
        self.plans.mkdir(parents=True)
        self.plan = self.plans / "27-example.plan.md"
        self.tasks = self.plans / "27-example.tasks.md"
        self.plan.write_text(VALID_PLAN)
        self.tasks.write_text(valid_tasks(self.cp))

    def tearDown(self) -> None:
        self.dir.cleanup()

    def errors(self, kind: str) -> list[str]:
        check = {"plan": lambda p: self.cp.check_plan(p)[0], "tasks": lambda p: self.cp.check_tasks(p)[0]}
        return check[kind](self.plan if kind == "plan" else self.tasks).errors

    def edit(self, path: Path, old: str, new: str) -> None:
        text = path.read_text()
        self.assertEqual(text.count(old), 1, old)
        path.write_text(text.replace(old, new))

    def assert_fails(self, kind: str, message: str) -> None:
        errors = self.errors(kind)
        self.assertTrue(any(message in e for e in errors), f"「{message}」で落ちるはず: {errors}")

    def test_template_sections_are_pinned(self) -> None:
        # 雛形の見出しを変えたら、検査器と、それを使う SKILL.md と references も見直す
        self.assertEqual(
            self.cp.template_headings("plan-template.md"),
            ["要点", "持ち主の決定", "目的", "対象外", "前提", "方針", "採った案と棄却した案",
             "手順", "完了条件", "リスク", "未解決", "変更履歴"],
        )
        self.assertEqual(self.cp.template_headings("tasks-template.md"), ["進め方", "P1: <フェーズ名>", "記録"])

    def test_valid_examples_pass(self) -> None:
        self.assertEqual(self.errors("plan"), [])
        self.assertEqual(self.errors("tasks"), [])

    def test_missing_field(self) -> None:
        self.edit(self.tasks, "  - 完了条件: `python3 a.py` → exit 0\n", "")
        self.assert_fails("tasks", "T01 に「完了条件」欄が無い")

    def test_dependency_must_come_first(self) -> None:
        self.edit(self.tasks, "  - 依存: なし\n", "  - 依存: T02（b が要る）\n")
        self.assert_fails("tasks", "T01 の依存先 T02 が自分より前に無い")

    def test_dependency_needs_reason(self) -> None:
        self.edit(self.tasks, "T01（a の関数を呼ぶ）", "T01")
        self.assert_fails("tasks", "依存先ごとに理由を書く")

    def test_every_step_has_a_task(self) -> None:
        self.edit(self.tasks, "  - 計画: S2\n", "  - 計画: S1\n")
        self.assert_fails("tasks", "plan の S2 を担うタスクが無い")

    def test_cancelled_task_does_not_cover_a_step(self) -> None:
        self.edit(self.tasks, "- [ ] T02:", "- [-] T02:")
        self.edit(self.tasks, "## 記録\n", "## 記録\n\n2026-09-27 / T02 / 不要になった / 取りやめ\n")
        self.assert_fails("tasks", "plan の S2 を担うタスクが無い")

    def test_cancel_needs_reason_text(self) -> None:
        self.edit(self.tasks, "- [ ] T01:", "- [-] T01:")
        self.edit(self.tasks, "## 記録\n", "## 記録\n\n2026-09-27 / T01：\n")
        self.assert_fails("tasks", "T01 を取りやめたのに記録節に理由が無い")

    def test_done_task_needs_result(self) -> None:
        self.edit(self.tasks, "- [ ] T01:", "- [x] T01:")
        self.assert_fails("tasks", "T01 は [x] なのに結果行が無い")

    def test_fix_needs_red(self) -> None:
        self.edit(self.tasks, "  - red: `python3 b.py` → exit 1\n", "")
        self.assert_fails("tasks", "T02 は修正なのに red 欄が無い")

    def test_fixed_steps_must_not_change(self) -> None:
        self.edit(self.tasks, "止めて聞く", "進める")
        self.assert_fails("tasks", "「進め方」の本文が雛形と違う")

    def test_approved_plan_has_nothing_open(self) -> None:
        self.edit(self.plan, "## 未解決\n\nなし\n", "## 未解決\n\n- どちらにするか\n")
        self.assert_fails("plan", "approved なのに未解決が「なし」でない")

    def test_comment_marker_inside_code_block(self) -> None:
        # コードブロックの中の `<!--` と `-->` はコメントではない。間の見出しを消さない
        self.edit(self.plan, "## 採った案と棄却した案\n", "```html\n<!--\n```\n\n## 採った案と棄却した案\n")
        self.edit(self.plan, "## リスク\n", "```\n```python\n## 見出しではない\n-->\n```\n\n## リスク\n")
        self.assertEqual(self.errors("plan"), [])

    def test_acceptance_needs_command(self) -> None:
        self.edit(self.plan, "- A1: `make test` → exit 0", "- A1: 何となく正しい")
        self.assert_fails("plan", "完了条件に「`<command>` → <期待する結果>」が無い")

    def test_missing_section(self) -> None:
        self.edit(self.plan, "## リスク\n", "")
        self.assert_fails("plan", "節の見出しと順序が雛形と違う")


class CheckPlanDoneTest(unittest.TestCase):
    """done が、チェックと実装が同じコミットにあることを git の履歴で確かめること。"""

    def setUp(self) -> None:
        self.cp = load_check_plan()
        self.dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.dir.name)
        self.git("init", "-q", "-b", "main")
        (self.repo / "README").write_text("x\n")
        self.commit("chore: init")
        self.git("switch", "-q", "-c", "feat/example")
        plans = self.repo / ".claude" / "plans" / "2026" / "09"
        plans.mkdir(parents=True)
        (plans / "27-example.plan.md").write_text(VALID_PLAN)
        self.tasks = plans / "27-example.tasks.md"
        self.tasks.write_text(valid_tasks(self.cp))
        self.commit("docs: 計画を置く")

    def tearDown(self) -> None:
        self.dir.cleanup()

    def git(self, *args: str) -> None:
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=/dev/null", *args],
            cwd=self.repo, check=True, capture_output=True,
        )

    def commit(self, subject: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", subject)

    def finish(self, tid: str, impl: str | None) -> None:
        text = self.tasks.read_text().replace(f"- [ ] {tid}:", f"- [x] {tid}:")
        anchor = f"  - コミット: `{'feat(a): a を足す' if tid == 'T01' else 'fix(b): b を直す'}`\n"
        self.tasks.write_text(text.replace(anchor, anchor + "  - 結果: `python3 x.py` → exit 0\n"))
        if impl:
            (self.repo / impl).write_text("pass\n")
        self.commit(f"feat: {tid} を終える")  # 件名に ID が無くても、差分で対応が決まる

    def errors(self) -> list[str]:
        return self.cp.check_done(self.tasks).errors

    def test_check_with_implementation_passes(self) -> None:
        self.finish("T01", "a.py")
        self.finish("T02", "b.py")
        self.assertEqual(self.errors(), [])

    def test_unfinished_task_fails(self) -> None:
        self.finish("T01", "a.py")
        self.assertTrue(any("T02 が完了していない" in e for e in self.errors()))

    def test_check_without_implementation_fails(self) -> None:
        self.finish("T01", "a.py")
        self.finish("T02", None)
        self.assertTrue(any("T02 にチェックを付けたコミット" in e and "外を変えていない" in e for e in self.errors()))

    def test_task_added_and_finished_in_one_commit_passes(self) -> None:
        # 途中で足したタスクを、足したコミットでそのまま終える。[ ] の状態は履歴に残らない
        self.finish("T01", "a.py")
        self.finish("T02", "b.py")
        added = (
            "- [x] T03: c を足す\n  - 種別: 追加\n  - 計画: S1\n  - 依存: なし\n  - 変更: `c.py`\n"
            "  - 完了条件: `python3 c.py` → exit 0\n  - コミット: `feat(c): c を足す`\n"
            "  - 結果: `python3 c.py` → exit 0\n\n## 記録\n"
        )
        self.tasks.write_text(self.tasks.read_text().replace("## 記録\n", added))
        (self.repo / "c.py").write_text("pass\n")
        self.commit("feat(c): c を足す")
        self.assertEqual(self.errors(), [])

    def test_copied_check_line_is_not_a_new_check(self) -> None:
        # チェックだけのコミットの後に、[x] の行を写して別の変更と一緒に入れても、切り替えに数えない
        self.finish("T01", None)
        self.finish("T02", "b.py")
        line = next(l for l in self.tasks.read_text().splitlines() if l.startswith("- [x] T01:"))
        self.tasks.write_text(self.tasks.read_text().replace("## 記録\n", f"{line}\n\n## 記録\n"))
        (self.repo / "a.py").write_text("pass\n")
        self.commit("chore: 写す")
        text = self.tasks.read_text()
        self.tasks.write_text(text.replace(f"{line}\n\n## 記録\n", "## 記録\n"))
        self.commit("chore: 写した行を消す")
        self.assertTrue(any("T01 にチェックを付けたコミット" in e for e in self.errors()), self.errors())

    def test_duplicate_id_in_history_fails(self) -> None:
        self.finish("T01", None)
        text = self.tasks.read_text()
        self.tasks.write_text(text.replace("- [x] T01:", "- [ ] T01: 写し\n\n- [x] T01:", 1))
        self.commit("chore: 同じ ID を 2 行にする")
        self.tasks.write_text(text)
        (self.repo / "a.py").write_text("pass\n")
        self.commit("feat(a): a を足す")
        self.finish("T02", "b.py")
        self.assertTrue(any("T01 が 2 行ある" in e for e in self.errors()), self.errors())

    def test_check_with_another_tasks_files_fails(self) -> None:
        # T01 の実装を先にコミットし、T01 のチェックを T02 の実装と一緒に入れる
        (self.repo / "a.py").write_text("pass\n")
        self.commit("feat(a): a を足す")
        (self.repo / "b.py").write_text("pass\n")
        self.finish("T01", None)
        (self.repo / "b.py").write_text("pass  # T02 の続き\n")
        self.finish("T02", None)
        errors = self.errors()
        self.assertTrue(any("T01" in e and "変更欄のファイルを変えていない" in e for e in errors), errors)
        self.assertFalse(any("T02" in e for e in errors), errors)

    def test_non_ascii_path_in_changes_passes(self) -> None:
        # git は日本語や空白を含むパスを既定で引用符付きで出す。生のパスで照合する
        self.tasks.write_text(self.tasks.read_text().replace("  - 変更: `a.py`\n", "  - 変更: `日本語 の.py`\n"))
        self.commit("docs: 変更欄を直す")
        self.finish("T01", "日本語 の.py")
        self.finish("T02", "b.py")
        self.assertEqual(self.errors(), [])

    def test_changes_are_matched_outside_plans(self) -> None:
        # plans の外の変更と、変更欄との一致を、別々のファイルで満たさない
        self.tasks.write_text(self.tasks.read_text().replace("  - 変更: `a.py`\n", "  - 変更: `.claude/plans/notes.md`\n"))
        self.commit("docs: 変更欄を直す")
        (self.repo / ".claude" / "plans" / "notes.md").write_text("x\n")
        self.finish("T01", "unrelated.py")
        self.finish("T02", "b.py")
        self.assertTrue(any("T01" in e and "変更欄のファイルを変えていない" in e for e in self.errors()), self.errors())

    def test_unknown_base_is_unverifiable(self) -> None:
        self.finish("T01", "a.py")
        self.finish("T02", "b.py")
        text = self.tasks.read_text().replace("base: main", "base: no-such-branch")
        self.tasks.write_text(text)
        self.commit("docs: base を壊す")
        with self.assertRaises(self.cp.Unverifiable):
            self.cp.check_done(self.tasks)


if __name__ == "__main__":
    unittest.main()
