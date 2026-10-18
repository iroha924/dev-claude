"""deep-latest-sources（スナップショットと digest の索引を持つ private のリポジトリ）の読み書き。

PC にはこのリポジトリの clone をキャッシュとして持つ。消えても clone し直せば戻る。
push は早送りだけで、--force を使わない（無料のプランでは private のリポジトリにブランチ保護を掛けられないため、
履歴を書き換えないことはこのコードで守る）。
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

REMOTE = "https://github.com/iroha924/deep-latest-sources.git"


class StoreError(Exception):
    """リポジトリの操作の失敗。その実行は止め、段階を残して次に再開する。"""


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    # 本人の git の設定と hook を持ち込まない。認証は gh の credential helper だけ。
    # GIT_DIR・GIT_INDEX_FILE・GIT_CONFIG_COUNT などは -C より優先されるので、GIT_ で始まる環境変数は全部外す。
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0")
    base = ["git", "-c", "core.hooksPath=/dev/null", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
            "-c", "user.name=deep-latest", "-c", "user.email=deep-latest@users.noreply.github.com"]
    return subprocess.run(base + ["-C", str(repo), *args], capture_output=True, env=env, timeout=600)


def git(repo: Path, *args: str) -> str:
    done = run_git(repo, *args)
    if done.returncode != 0:
        raise StoreError(f"git {' '.join(args[:2])}: {done.stderr.decode('utf-8', 'replace').strip()}")
    return done.stdout.decode("utf-8", "replace").strip()


def sync(clone: Path, remote: str = REMOTE) -> str:
    """clone を origin/main に揃え、その commit を返す。無ければ clone する。"""
    if not (clone / ".git").is_dir():
        clone.parent.mkdir(parents=True, exist_ok=True)
        git(clone.parent, "clone", "-q", remote, clone.name)
    git(clone, "fetch", "-q", "origin", "main")
    git(clone, "checkout", "-q", "-B", "main", "origin/main")
    # 途中で止まった回の、commit していない変更（索引の行など）を残さない。残すと公開済みと読む。
    git(clone, "reset", "-q", "--hard", "origin/main")
    git(clone, "clean", "-q", "-fdx")
    return git(clone, "rev-parse", "HEAD")


def snapshot_path(clone: Path, source_id: str) -> Path:
    return clone / "snapshots" / f"{source_id}.json"


def load_snapshots(clone: Path) -> dict:
    out = {}
    folder = clone / "snapshots"
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        out[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return out


def load_index(clone: Path) -> list[dict]:
    path = clone / "index.jsonl"
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def recorded(clone: Path, run_id: str) -> dict | None:
    return next((row for row in load_index(clone) if row.get("run_id") == run_id), None)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def commit_of(clone: Path, run_id: str) -> str:
    """その実行の索引の行を足した commit。"""
    needle = json.dumps({"run_id": run_id}, ensure_ascii=False)[1:-1]
    found = git(clone, "log", "--reverse", "--format=%H", "-S", needle, "--", "index.jsonl").splitlines()
    if not found:
        raise StoreError(f"{run_id} の索引の行を足した commit が見つからない")
    return found[0]


def publish(clone: Path, run_id: str, snapshots: dict, manifest: dict, digest_files: dict, index_row: dict, remote: str = REMOTE,
            run_files: dict | None = None) -> str:
    """1 つの commit に、スナップショット・manifest・digest の写し・索引の行をまとめて push する。

    同じ実行 ID が索引にもうあれば、何もせずにその commit を返す（再開で二重に書かない）。
    push の後にリモートを取り直し、自分の commit が origin/main にあることを確かめる。
    """
    sync(clone, remote)
    row = recorded(clone, run_id)
    if row:
        if row.get("digest_hash") != index_row.get("digest_hash"):
            # 実行の状態を失って作り直した digest を、前に記録したものとして扱わない（公開した中身と写しが食い違う）。
            raise StoreError(f"{run_id} は別の中身の digest で記録済み。手で確かめる")
        return commit_of(clone, run_id)
    for source_id, snapshot in snapshots.items():
        write_json(snapshot_path(clone, source_id), snapshot)
    write_json(clone / "runs" / run_id / "manifest.json", manifest)
    for name, value in (run_files or {}).items():
        write_json(clone / "runs" / run_id / name, value)
    for rel, text in digest_files.items():
        target = clone / "digests" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    with (clone / "index.jsonl").open("a", encoding="utf-8") as index:
        index.write(json.dumps(dict(index_row, run_id=run_id), ensure_ascii=False, sort_keys=True) + "\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", f"chore(deep-latest): {run_id} の取得物と digest を記録する")
    head = git(clone, "rev-parse", "HEAD")
    git(clone, "push", "-q", "origin", "HEAD:main")
    git(clone, "fetch", "-q", "origin", "main")
    if run_git(clone, "merge-base", "--is-ancestor", head, "origin/main").returncode != 0:
        raise StoreError("push した commit が origin/main に無い")
    return head
