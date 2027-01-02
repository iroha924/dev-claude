from __future__ import annotations

import atexit
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from contextlib import ExitStack, contextmanager
from datetime import datetime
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
        "BACKUP_ROOT": home / ".hir4ta-backup",
        "backup_run_dir": None,
    }
    with ExitStack() as stack:
        for name, value in targets.items():
            stack.enter_context(patch.object(install, name, value))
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
        (setup_home / ".claude").mkdir(parents=True)
        (observed_home / ".claude").mkdir(parents=True)
        installed = self.run_in_repo([sys.executable, "install.py"], setup_home)
        self.assertEqual(installed.returncode, 0, installed.stderr)

        # a44bf22 は worktree の判定を持たない hook のコミット
        added = self.run_in_repo(
            ["git", "worktree", "add", "-q", "--detach", str(self.root / "wt"), "a44bf22"], observed_home
        )

        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertEqual(list((observed_home / ".claude").iterdir()), [], "worktree の作成で配り直した")

    def test_keeps_a_foreign_hooks_path(self) -> None:
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True)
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


class DeployTest(unittest.TestCase):
    """git hook が呼ぶ --deploy-only を一時 HOME で流す。通常の実行は hook を入れるので使い捨ての clone で見る。"""

    def deploy(self, home: Path, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(install.REPO / "install.py"), "--deploy-only"],
            env={"HOME": str(home), "PATH": "/usr/bin:/bin", **env},
            capture_output=True,
            text=True,
        )

    def test_deploys_only_the_claude_side(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".claude").mkdir()
            (home / ".codex").mkdir()
            result = self.deploy(home)
            self.assertEqual(result.returncode, 0, result.stderr)
            for skill in (p.parent for p in (install.SRC / "skills").glob("*/SKILL.md")):
                self.assertEqual((home / ".claude" / "skills" / skill.name).readlink(), skill)
            self.assertEqual(list((home / ".codex").iterdir()), [], "~/.codex へ配った")
            self.assertFalse((home / ".agents").exists(), "~/.agents へ配った")

    def test_leftover_dependencies_do_not_install_a_skill(self) -> None:
        with tempfile.TemporaryDirectory() as directory, isolated_home(Path(directory)):
            src = Path(directory) / "src"
            skills = install.DST / "skills"
            skills.mkdir(parents=True)
            for name in ("old", "fresh", "external"):
                (src / "skills" / name / "node_modules").mkdir(parents=True)
            (src / "statusline.py").touch()
            (skills / "old").symlink_to(src / "skills/old")
            (skills / "external").symlink_to(src)
            with patch.object(install, "SRC", src):
                install.deploy_claude_links()
                install.prune_broken_links()
            self.assertFalse((skills / "old").is_symlink())
            self.assertFalse((skills / "fresh").is_symlink())
            self.assertEqual((skills / "external").readlink(), src)
            self.assertTrue((src / "skills/old/node_modules").is_dir())

    def test_stops_without_claude(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            result = self.deploy(home)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((home / ".claude").exists(), "~/.claude が無いのに作った")

    def test_warns_when_the_config_dir_is_elsewhere(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / ".claude").mkdir()
            # `~` は展開されないので、~/.claude と書いても別のディレクトリになる
            for value in (str(home / "other"), "~/.claude"):
                with self.subTest(value=value):
                    result = self.deploy(home, CLAUDE_CONFIG_DIR=value)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("CLAUDE_CONFIG_DIR", result.stderr)
                    self.assertTrue((home / ".claude" / "CLAUDE.md").is_file(), "デプロイを止めた")
            for env in ({}, {"CLAUDE_CONFIG_DIR": ""}, {"CLAUDE_CONFIG_DIR": f"{home}/.claude/"}):
                with self.subTest(env=env):
                    self.assertNotIn("CLAUDE_CONFIG_DIR", self.deploy(home, **env).stderr)

    def test_moving_skill_to_project_retires_only_our_link(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            old = skills / "proposal-challenge"
            old.symlink_to(install.SRC / "skills" / old.name)
            external = skills / "external"
            external.symlink_to(home / "external")
            result = self.deploy(home)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(old.is_symlink())
            self.assertTrue(external.is_symlink())
            self.assertTrue((install.REPO / ".claude/skills" / old.name / "SKILL.md").is_file())

    def test_replaces_links_left_by_an_old_layout(self) -> None:
        # 2026-10-18 まで、Codex と共有する skill はリポジトリ直下の skills/ にあった。
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "code-comments").symlink_to(install.REPO / "skills" / "code-comments")
            (skills / "external").symlink_to("/nonexistent/external-skill")

            result = self.deploy(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((skills / "code-comments").readlink(), install.SRC / "skills" / "code-comments")
            self.assertTrue((skills / "external").is_symlink(), "外部の壊れたリンクを消した")
            self.assertNotIn("link :", self.deploy(home).stdout, "2 回目で張り直した")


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
    "open-policy-needs-owner",
    "edit-the-real-path",
    "temp-cleanup-needs-approval",
)

# `paths` 付きの rule に置いてよいもの。Codex の設定集（dev-codex）の AGENTS.md にも同じ名前で書いてあるが、
# 突き合わせない（2026-10-18 に設定集を分けた）。
RULE_INVARIANTS = (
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
# 2026-09-23 に、Codex を通す場面（Go の前・merge の前・実装中に迷ったとき・規模によらない調べもの）を
# 足した。Skill の description にしか無いと、思い出さなければ発火しないため（持ち主の判断）。
# 同じ日に硬い言葉や直訳調の言葉を置き換え（下の UNCOMMON_TERMS）、それを使わない規範を 2 行足した（持ち主の判断）。
# 2026-09-24 に、挙動を変えない小さな変更は PR を作らず main へ直接 push すると「強度」へ足した。ブランチを切るかは
# 最初の commit の前に決まるため（持ち主の判断。改名に PR を立てかけて「直接 main に push でよかった」と言われた）。
# 2026-10-11 に、Codex を通す場面を戻しにくい領域の計画とレビューへ絞り、規模によらない調べものの並行を外した
# （持ち主の判断。docs/decisions.md「Codex を必ず通すのは戻しにくい領域だけ」）。
# 一時データは作成時から所有するセッションを区別し、別セッションを巻き込む削除を防ぐ必要がある。
# 2027-01-02 に、返答の段落と言葉の決まりを足した。対話の返答ではスキルが読まれない（持ち主の指摘）。
# 2027-01-03 に、資料で決まらない業務の方針は持ち主に聞く、を足した。モデルは「決められない」と書いても
# 仮の値で実装し、自分では止まらないため（持ち主の判断。docs/decisions.md「業務の方針は仮定で埋めず、持ち主に聞く」）。
CLAUDE_MAX_LINES = 104
CLAUDE_MAX_BYTES = 11334

MARKER = re.compile(r"<!--\s*invariant:\s*([a-z0-9-]+)\s*-->")
# frontmatter の内側だけを見る。閉じの `---` を跨ぐと、本文に現れた `paths:` で
# 常時ロードの rule を path-scoped と誤判定し、予算からも payload からも黙って外れる。
FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*$", re.DOTALL | re.MULTILINE)
# 相対リンク。`[x](path "title")` のタイトルと、囲みの <> を取り除く。
RELATIVE_LINK = re.compile(r"\[[^\]]*\]\(\s*<?(?!https?:|mailto:|#)([^)>\s]+)")
# 規範どうしの参照。`rules/<name>.md` と、`<file>「<節名>」`。README は拡張子を省いた形でも書かれる。
RULE_REF = re.compile(r"(?:claude/)?rules/([a-z0-9-]+\.md)")
SECTION_REF = re.compile(
    r"`?(README(?:\.md)?|docs/decisions\.md|claude/CLAUDE\.md)`?[ \t]{0,4}(?:の[ \t]{0,4})?「([^」]{2,40})」"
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
    """規範から不変条件が黙って消えないことを見る。"""

    def test_required_invariants_appear_once_in_claude_md(self) -> None:
        # rule は一致するファイルを読み書きしたときにしか載らないので、CLAUDE.md だけを数える。
        found = MARKER.findall(install.render_claude_md())
        for invariant in REQUIRED_INVARIANTS:
            self.assertEqual(
                found.count(invariant),
                1,
                f"不変条件 {invariant} が CLAUDE.md にちょうど 1 回ない（{found.count(invariant)} 回）",
            )

    def test_every_invariant_appears_once(self) -> None:
        found = [i for path in claude_norm_files() for i in MARKER.findall(path.read_text())]
        duplicated = sorted({i for i in found if found.count(i) > 1})
        self.assertFalse(duplicated, f"marker が重複している: {duplicated}")
        self.assertEqual(
            set(found),
            set(REQUIRED_INVARIANTS) | set(RULE_INVARIANTS),
            "登録されていない marker があるか、登録した不変条件が消えている",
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


class WorkflowTest(unittest.TestCase):
    def test_audit_skills_stay_in_this_project(self) -> None:
        for name in ("proposal-challenge", "deep-audit"):
            self.assertTrue((install.REPO / ".claude/skills" / name / "SKILL.md").is_file())
            self.assertFalse((install.SRC / "skills" / name).exists())

    def test_cleanup_waits_for_approval(self) -> None:
        for filename in ("codex/references/cli.md", "grill-codex/references/planning.md",
                         "grill-codex/references/implementing.md", "root-cause/SKILL.md"):
            with self.subTest(filename=filename):
                text = (install.SRC / "skills" / filename).read_text()
                self.assertNotRegex(text, r"読み終えた.*消す|worktree remove --force")
                self.assertIn("一時データ", text)

    def test_evaluation_continues_after_a_failed_case(self) -> None:
        path = install.REPO / "tests/eval_workflow.py"
        spec = importlib.util.spec_from_file_location("eval_workflow", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        failures = (subprocess.CalledProcessError(1, "claude", output="", stderr="usage limit"),
                    subprocess.TimeoutExpired("claude", 120))
        for failure in failures:
            with self.subTest(failure=type(failure).__name__):
                out = io.StringIO()
                with patch.object(module.subprocess, "run", side_effect=failure), contextlib.redirect_stdout(out):
                    results = [module.evaluate(name, "medium", install.REPO) for name in module.CASES]
                self.assertEqual(results, [False] * len(module.CASES))
                rows = [json.loads(line) for line in out.getvalue().splitlines()]
                self.assertTrue(all(row["error"] for row in rows))
                if isinstance(failure, subprocess.CalledProcessError):
                    self.assertIn("usage limit", rows[0]["error"])

    def test_bun_lockfiles_trigger_dependency_checks(self) -> None:
        paths = (install.SRC / "rules/dependency-security.md").read_text().split("---")[1]
        for name in ("bun.lock", "bun.lockb"):
            self.assertIn(f'"**/{name}"', paths)

    def test_plugin_table_covers_enabled_plugins(self) -> None:
        settings = json.loads((install.SRC / "settings.json").read_text())
        readme = (install.REPO / "README.md").read_text()
        table = readme.split("## プラグインと権限")[1].split("## ")[0]
        for plugin, enabled in settings["enabledPlugins"].items():
            if enabled:
                self.assertIn(f"| {plugin.split('@')[0]} |", table)


class StatusLineTest(unittest.TestCase):
    def render(self, **fields) -> str:
        with tempfile.TemporaryDirectory() as folder:
            fields["workspace"] = {"current_dir": folder}
            return subprocess.run([sys.executable, str(install.SRC / "statusline.py")],
                                  input=json.dumps(fields), text=True, capture_output=True,
                                  check=True).stdout

    def test_model_and_effort_share_the_context_row(self) -> None:
        row = self.render(model={"display_name": "Example"}, effort={"level": "medium"},
                          context_window={"used_percentage": 38})
        self.assertEqual(len(row.splitlines()), 1)
        for item in ("Example", "medium", "38%"):
            self.assertIn(item, row)

    def test_partial_or_missing_session_fields(self) -> None:
        self.assertEqual(self.render(), "")
        self.assertIn("example-id", self.render(model={"id": "example-id"}, effort=None))
        self.assertIn("high", self.render(model=None, effort={"level": "high"}))
        self.assertNotIn("None", self.render(context_window={"used_percentage": 0}))

    def test_display_name_cannot_insert_terminal_controls(self) -> None:
        row = self.render(model={"display_name": "x\n\x1b[2Jtest"})
        self.assertNotIn("\x1b[2J", row)
        self.assertNotIn("\n", row)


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
        # "$defaults" なしで書かれると既定の信頼先を丸ごと置き換える（docs/decisions.md「Bash のサンドボックスを使わない」）。
        settings = json.loads((install.SRC / "settings.json").read_text())
        self.assertFalse("autoMode" in settings, "autoMode は置かず、組み込みの既定を使う")


# 開発者がふだん使わない硬い言葉や直訳調の言葉。読み手が普段使う言葉へ置き換えた（2026-09-23、持ち主の指示）。戻さないために見る。
# 言葉の中身で判定するので、別の意味で使う言葉は入れない。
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
# 当時の事実の記録（計画）と記事は書き換えない。fixtures はわざと作った材料。
# 除外はこれだけにする。text_files() の除外（results・icons の場所を問わない、大きいファイル）は使わない。
VERSION_PIN_EXEMPT = (".claude/plans/", "zenn/")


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
                     "zenn/a.md", "docs/a.md")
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
        for text in ("`@<sha>  # v1.2.3`", "Python 3.9", "gpt-6.1-sol", "2026-10-09", "node 20.11.1", "Opus 5.6"):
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
        elif opened and re.match(r"(.*\|\s*)?codex exec\b", line.lstrip()):  # cat ... | codex exec の形も数える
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
            self.assertIn("--effort <effort>", line, f"{where} --effort で表の値を渡す")
            self.assertNotIn("model_reasoning_effort", line, f"{where} effort を二重に指定しない")
            self.assertIn("assets/non-interactive.md", line, f"{where} 依頼文の前に非対話の前置きをつないでいない（作業フォルダの AGENTS.md の、返事を待つ案内で止まり、返答が空になる）")
            if " resume " in line:
                self.assertIn("sandbox_mode=\"read-only\"", line, f"{where} resume は -c 'sandbox_mode=\"read-only\"' を渡す")
            else:
                self.assertIn("-s read-only", line, f"{where} -s read-only が無い")

    def test_skills_do_not_record_whether_codex_is_available(self) -> None:
        # 使えるかは契約や障害で変わる。スキルに書くと、戻った後も必須のレビューが飛ばされる。
        for name in ("codex", "grill-codex"):
            text = (install.SRC / "skills" / name / "SKILL.md").read_text()
            self.assertNotRegex(text, r"今は使えない|無料プラン", f"{name} に一時的な利用状況を書いている")

    def test_irreversible_reviews_use_high_effort(self) -> None:
        section = CODEX_CLI.read_text().split("## effort")[1].split("\n## ")[0]
        rows = [line for line in section.splitlines()
                if line.startswith("|") and ("計画・判断の議論" in line or "タスクごとの差分レビュー" in line)]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("| `high` |", row)
            for area in ("schema", "マイグレーション", "書き込みの経路", "権限", "公開契約", "リリース", "セキュリティ"):
                self.assertIn(area, row)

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
        for path in claude_norm_files():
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
        readme = headings_of(install.REPO / "README.md")
        known = {
            "README": readme,
            "README.md": readme,
            "docs/decisions.md": headings_of(install.REPO / "docs" / "decisions.md"),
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


# README は入れ方・何があるか・いつ動くか・更新の仕方だけを書く。判断の理由や実測は docs/decisions.md へ置く。
README_MAX_LINES = 150


class ReadmeTest(unittest.TestCase):
    """README が短いまま、配るものを全部載せていること。"""

    def test_stays_short(self) -> None:
        lines = len((install.REPO / "README.md").read_text().splitlines())
        self.assertLessEqual(
            lines, README_MAX_LINES, f"README が {lines} 行。理由や実測は docs/decisions.md へ置く"
        )

    def test_lists_every_skill_agent_and_rule(self) -> None:
        text = (install.REPO / "README.md").read_text()
        names = [p.parent.name for p in (install.SRC / "skills").glob("*/SKILL.md")]
        names += [p.parent.name for p in (install.REPO / ".claude" / "skills").glob("*/SKILL.md")]
        names += [p.stem for p in (install.SRC / "agents").glob("*.md")]
        names += [p.stem for p in (install.SRC / "rules").glob("*.md")]
        self.assertTrue(names)
        missing = sorted(n for n in names if not re.search(rf"^\| `/?{re.escape(n)}` \|", text, re.MULTILINE))
        self.assertFalse(missing, f"README の表に無い: {missing}")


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
