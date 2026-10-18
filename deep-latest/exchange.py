"""受け渡し用リポジトリ（deep-latest-exchange）の入出力。クラウドが書いたものは全部データとして扱い、ここで検査してから使う。

- 入力: 制御が `in/<run_id>/<段階>/<プロジェクト>/<attempt_id>` のブランチに置く。中身の hash を manifest に記録し、検査は制御が持つ写しに対して行う
- 出力: クラウドが `out/<run_id>/<段階>/<プロジェクト>/<attempt_id>` のブランチに置く。commit SHA で固定してから読み、meta の照合とパスの検査を通ったものだけを使う
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import subprocess
from pathlib import Path

OUTPUT_DIR = "output"
MAX_FILES = 50
MAX_FILE_BYTES = 200 * 1024
MAX_DIGEST_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 6 * 1024 * 1024


class ExchangeError(Exception):
    """受け渡し用リポジトリの設定か、クラウドの出力が、決めた形と合わない。"""


def branch(kind: str, run_id: str, stage: str, project: str | None, attempt_id: str) -> str:
    return f"{kind}/{run_id}/{stage}/{project or '-'}/{attempt_id}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def input_manifest(files: dict[str, bytes], run_id: str, stage: str, project: str | None, attempt_id: str,
                   fetch_commit: str, snapshots_tree: str) -> dict:
    """入力を固定した記録。sources の runs/<run_id>/ に保存し、出力の照合と検査の入力に使う。"""
    return {"run_id": run_id, "stage": stage, "project": project, "attempt_id": attempt_id, "fetch_commit": fetch_commit,
            "snapshots_tree": snapshots_tree, "files": {path: sha256(data) for path, data in sorted(files.items())}}


def manifest_hash(manifest: dict) -> str:
    return sha256(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def check_meta(meta, manifest: dict) -> list[str]:
    """出力の meta.json が、この試行の入力に対する答えか。"""
    if not isinstance(meta, dict):
        return ["meta.json がオブジェクトでない"]
    expected = {"run_id": manifest["run_id"], "stage": manifest["stage"], "project": manifest["project"],
                "attempt_id": manifest["attempt_id"], "input_hash": manifest_hash(manifest)}
    return [f"meta の {key} が違う（{meta.get(key)!r}、期待: {value!r}）" for key, value in expected.items() if meta.get(key) != value]


def check_paths(paths: list[str], base: Path | None) -> list[str]:
    """監査の出力（変えたいファイルの全文）のパスを、書く前に検査する。base は .git の無い基準のコピー。"""
    errors = []
    if len(paths) > MAX_FILES:
        errors.append(f"ファイルが {MAX_FILES} 件を超える")
    seen = set()
    for rel in paths:
        norm = posixpath.normpath(rel)
        parts = norm.split("/")
        if not rel or rel.startswith("/") or "\\" in rel or norm != rel or ".." in parts or "." in parts:
            errors.append(f"{rel!r}: 相対で正規化されたパスでない")
            continue
        if any(part.lower() == ".git" for part in parts):
            errors.append(f"{rel}: .git に触れる")
            continue
        if rel.lower() in seen:
            errors.append(f"{rel}: 重なっている（大文字と小文字の違いだけのものを含む）")
            continue
        seen.add(rel.lower())
        if base is not None and any((base / Path(*parts[:n])).is_symlink() for n in range(1, len(parts) + 1)):
            errors.append(f"{rel}: 基準のコピーで symlink を通る")
    return errors


def check_settings(repo: dict, actions: dict) -> list[str]:
    """入力を置く前に、受け渡し用リポジトリが private で Actions が無効かを確かめる（gh api の repos/<r> と actions/permissions）。"""
    errors = []
    if repo.get("private") is not True or repo.get("visibility") not in (None, "private"):
        errors.append("deep-latest-exchange が private でない")
    if actions.get("enabled") is not False:
        errors.append("deep-latest-exchange の Actions が無効でない")
    return errors


def git(clone: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, timeout=600)
    if done.returncode != 0:
        raise ExchangeError(f"git {args[0]} が失敗した: " + done.stderr.decode("utf-8", "replace").strip()[-300:])
    return done.stdout


def fix_output(clone: Path, ref: str) -> str:
    """出力のブランチを今の commit SHA で固定する。以後はこの SHA だけを読む（ブランチが動いても検査と公開の中身は変わらない）。"""
    git(clone, "fetch", "-q", "origin", f"+refs/heads/{ref}:refs/deep-latest/{ref}")
    return git(clone, "rev-parse", f"refs/deep-latest/{ref}^{{commit}}").decode("utf-8").strip()


def read_output(clone: Path, sha: str, kind: str) -> dict:
    """固定した SHA の output/ を読む。kind は digest（digest.json）か audit（decision.json と files/）。"""
    listed = git(clone, "ls-tree", "-r", "-z", "--long", sha, f"{OUTPUT_DIR}/").decode("utf-8").split("\0")
    entries = {}
    for line in filter(None, listed):
        info, path = line.split("\t", 1)
        mode, kind_, _, size = info.split()
        if mode not in ("100644", "100755") or kind_ != "blob":
            raise ExchangeError(f"{path}: 通常のファイルでない（{mode}）")
        entries[path] = int(size)
    total = sum(entries.values())
    if total > MAX_TOTAL_BYTES:
        raise ExchangeError("出力の合計が大きすぎる")
    meta_path = f"{OUTPUT_DIR}/meta.json"
    if meta_path not in entries:
        raise ExchangeError("output/meta.json が無い")
    out = {"meta": json.loads(git(clone, "show", f"{sha}:{meta_path}"))}
    if kind == "digest":
        path = f"{OUTPUT_DIR}/digest.json"
        if path not in entries or entries[path] > MAX_DIGEST_BYTES:
            raise ExchangeError("output/digest.json が無いか大きすぎる")
        out["digest"] = json.loads(git(clone, "show", f"{sha}:{path}"))
        extra = set(entries) - {meta_path, path}
    else:
        path = f"{OUTPUT_DIR}/decision.json"
        if path not in entries:
            raise ExchangeError("output/decision.json が無い")
        out["decision"] = json.loads(git(clone, "show", f"{sha}:{path}"))
        prefix = f"{OUTPUT_DIR}/files/"
        files = {p[len(prefix):]: p for p in entries if p.startswith(prefix)}
        big = [p for p in files.values() if entries[p] > MAX_FILE_BYTES]
        if big:
            raise ExchangeError(f"{big[0]}: 大きすぎる")
        out["files"] = {rel: git(clone, "show", f"{sha}:{p}") for rel, p in files.items()}
        extra = set(entries) - {meta_path, path} - set(files.values())
    if extra:
        raise ExchangeError(f"決めていないファイルがある: {sorted(extra)[:3]}")
    return out
