"""受け渡し用リポジトリ（deep-latest-exchange）の入出力。クラウドが書いたものは全部データとして扱い、ここで検査してから使う。

- 入力: 制御が `in/<run_id>/<段階>/<プロジェクト>/<attempt_id>` のブランチに置く。中身の hash を manifest に記録し、検査は制御が持つ写しに対して行う
- 出力: クラウドが `out/<run_id>/<段階>/<プロジェクト>/<attempt_id>` のブランチに置く。commit SHA で固定してから読み、meta の照合とパスの検査を通ったものだけを使う
"""

from __future__ import annotations

import hashlib
import json
import posixpath
import subprocess
import unicodedata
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
        # 大文字と小文字、Unicode の正規化の違いだけのものは、macOS などで同じファイルになる。
        key = unicodedata.normalize("NFC", rel).casefold()
        if key in seen:
            errors.append(f"{rel}: 重なっている（大文字と小文字や Unicode の正規化の違いだけのものを含む）")
            continue
        seen.add(key)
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


class LocalRemote:
    """テストと手元の確かめ用: ローカルの git リポジトリを、GitHubRemote と同じ口で読む。"""

    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def head(self, ref: str) -> str | None:
        done = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "-q", f"refs/heads/{ref}^{{commit}}"], capture_output=True)
        return done.stdout.decode("utf-8").strip() if done.returncode == 0 else None

    def tree(self, sha: str) -> list[dict]:
        out = []
        for line in filter(None, git(self.repo, "ls-tree", "-r", "-t", "-z", "--long", sha).decode("utf-8").split("\0")):
            info, path = line.split("\t", 1)
            mode, kind, obj, size = info.split()
            out.append({"path": path, "type": kind, "mode": mode, "sha": obj, "size": None if size == "-" else int(size)})
        return out

    def blob(self, sha: str) -> bytes:
        return git(self.repo, "cat-file", "blob", sha)


class GitHubRemote:
    """受け渡し用リポジトリを GitHub の REST で読む（制御用 App のトークンは gh の環境変数で渡し、引数に書かない）。"""

    def __init__(self, repo: str, api) -> None:
        self.repo, self.api = repo, api

    def head(self, ref: str) -> str | None:
        got = self.api(f"repos/{self.repo}/git/ref/heads/{ref}", missing_ok=True)
        return got["object"]["sha"] if got else None

    def tree(self, sha: str) -> list[dict]:
        got = self.api(f"repos/{self.repo}/git/trees/{sha}?recursive=1")
        if got.get("truncated"):
            raise ExchangeError("木の一覧が大きすぎて切り詰められた")
        return [{"path": e["path"], "type": e["type"], "mode": e["mode"], "sha": e["sha"], "size": e.get("size")} for e in got["tree"]]

    def blob(self, sha: str) -> bytes:
        import base64
        got = self.api(f"repos/{self.repo}/git/blobs/{sha}")
        if got.get("encoding") != "base64":
            raise ExchangeError("blob の形が違う")
        return base64.b64decode(got["content"])


def git(clone: Path, *args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(clone), *args], capture_output=True, timeout=600)
    if done.returncode != 0:
        raise ExchangeError(f"git {args[0]} が失敗した: " + done.stderr.decode("utf-8", "replace").strip()[-300:])
    return done.stdout


def fix_output(remote, ref: str) -> tuple[str, list[dict]]:
    """出力のブランチを今の commit SHA で固定し、その SHA の output/ の一覧を返す。以後はこの SHA と一覧の blob だけを読む。

    remote は受け渡し用リポジトリを読む口（GitHubRemote か LocalRemote）。ブランチを取得せず、一覧（git/trees）で件数と大きさを
    確かめてから、決めたファイルの blob だけを 1 つずつ読む。クラウドが output の外や履歴に大きなものを置いても、制御は取らない。"""
    sha = remote.head(ref)
    if not sha:
        raise ExchangeError(f"{ref} が無い")
    entries = [e for e in remote.tree(sha) if e["path"] == OUTPUT_DIR or e["path"].startswith(f"{OUTPUT_DIR}/")]
    blobs = [e for e in entries if e["type"] == "blob"]
    if len(entries) > MAX_FILES * 2 + 2 or len(blobs) > MAX_FILES + 2:
        raise ExchangeError(f"output/ の下が多すぎる（{len(entries)} 件）")
    if sum(int(e.get("size") or 0) for e in blobs) > MAX_TOTAL_BYTES:
        raise ExchangeError("出力の合計が大きすぎる")
    return sha, entries


def read_output(remote, sha: str, kind: str, listing: list[dict]) -> dict:
    """固定した SHA の output/ を、fix_output の一覧に沿って読む。kind は digest（digest.json）か audit（decision.json と files/）。"""
    # 出力のブランチは入力のブランチから作るので、in/ などの入力も含む。見るのは output/ の下だけ（ディレクトリも含めて）。
    allowed_dirs = {OUTPUT_DIR} if kind == "digest" else {OUTPUT_DIR, f"{OUTPUT_DIR}/files"}
    entries, blob_of = {}, {}
    for e in listing:
        path = e["path"]
        if e["type"] == "tree":
            # 決めたディレクトリ（監査の files/ の下は任意の深さ）以外は、空のものも拒む。
            if not (path in allowed_dirs or (kind == "audit" and path.startswith(f"{OUTPUT_DIR}/files/"))):
                raise ExchangeError(f"{path}/: 決めていないディレクトリ")
            continue
        if e.get("mode") not in ("100644", "100755") or e["type"] != "blob":
            raise ExchangeError(f"{path}: 通常のファイルでない（{e.get('mode')}）")
        entries[path] = int(e.get("size") or 0)
        blob_of[path] = e["sha"]
    if len(entries) > MAX_FILES + 2:
        raise ExchangeError(f"ファイルが多すぎる（{len(entries)} 件）")
    if sum(entries.values()) > MAX_TOTAL_BYTES:
        raise ExchangeError("出力の合計が大きすぎる")

    def show(path: str) -> bytes:
        data = remote.blob(blob_of[path])
        if len(data) != entries[path]:
            raise ExchangeError(f"{path}: 一覧と中身の大きさが違う")
        return data

    meta_path = f"{OUTPUT_DIR}/meta.json"
    if meta_path not in entries:
        raise ExchangeError("output/meta.json が無い")
    out = {"meta": json.loads(show(meta_path))}
    if kind == "digest":
        path = f"{OUTPUT_DIR}/digest.json"
        if path not in entries or entries[path] > MAX_DIGEST_BYTES:
            raise ExchangeError("output/digest.json が無いか大きすぎる")
        out["digest"] = json.loads(show(path))
        extra = set(entries) - {meta_path, path}
    else:
        path = f"{OUTPUT_DIR}/decision.json"
        if path not in entries:
            raise ExchangeError("output/decision.json が無い")
        out["decision"] = json.loads(show(path))
        prefix = f"{OUTPUT_DIR}/files/"
        files = {p[len(prefix):]: p for p in entries if p.startswith(prefix)}
        big = [p for p in files.values() if entries[p] > MAX_FILE_BYTES]
        if big:
            raise ExchangeError(f"{big[0]}: 大きすぎる")
        out["files"] = {rel: show(p) for rel, p in files.items()}
        extra = set(entries) - {meta_path, path} - set(files.values())
    if extra:
        raise ExchangeError(f"決めていないファイルがある: {sorted(extra)[:3]}")
    return out
