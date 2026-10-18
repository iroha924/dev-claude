#!/usr/bin/env python3
"""deep-latest を無人で回す。週次の digest を作り、登録したプロジェクトを監査して PR を作る。

  routine.py run                      （launchd が毎週月曜 9:00 に呼ぶ: digest → 登録したプロジェクトの監査）
  routine.py install-launchd | uninstall-launchd
  routine.py run-digest [--date YYYY-MM-DD]
  routine.py run-one <repo> [--date YYYY-MM-DD]
  routine.py check-only <実行 ID>
  routine.py register <repo>
  routine.py verify-isolation
  routine.py status

実行は段階（stage）ごとに ~/Library/Application Support/deep-latest/runs/<実行 ID>/state.json へ記録し、
止まったらその段階から再開する。取得した内容は実行 ID ごとに固定し、再開で取り直さない
（古い digest に新しく取得した本文を結び付けないため）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import audit  # noqa: E402
import digest  # noqa: E402
import fetch  # noqa: E402
import result  # noqa: E402
import store  # noqa: E402

SUPPORT = Path.home() / "Library" / "Application Support" / "deep-latest"
CACHE = Path.home() / "Library" / "Caches" / "deep-latest"
RUNS = SUPPORT / "runs"
SOURCES_CLONE = CACHE / "deep-latest-sources"
CONFIG = Path.home() / ".config" / "deep-latest"
APPROVED = CONFIG / "approved"
PROJECTS = CONFIG / "projects.json"
CANARY = CONFIG / "canary"
CLAUDE_CONFIG = SUPPORT / "claude-config"
KEYCHAIN_SERVICE = "deep-latest-claude-oauth"
SRT = HERE / "node_modules" / ".bin" / "srt"
LAYER1_TIMEOUT = 60 * 60


class IsolationError(Exception):
    """層 1 を囲めない・囲みが効いていない。隔離を外して続けず、その実行を止める。"""


def oauth_token() -> str:
    """claude setup-token で作り、持ち主がキーチェーンに入れたサブスクのトークン。ログにもファイルにも書かない。"""
    done = subprocess.run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, timeout=60)
    if done.returncode != 0 or not done.stdout.strip():
        raise IsolationError(f"キーチェーンに {KEYCHAIN_SERVICE} が無い（claude setup-token の手順を README で確かめる）")
    return done.stdout.decode("utf-8").strip()


def ensure_srt() -> Path:
    if not SRT.exists():
        done = subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=HERE, capture_output=True, timeout=600)
        if done.returncode != 0:
            raise IsolationError("sandbox runtime を入れられない: " + done.stderr.decode("utf-8", "replace").strip()[-500:])
    return SRT


def srt_settings(template: Path, work: Path, input_dir: Path, out: Path) -> Path:
    """隔離の設定のひな形に、この実行のパスを入れて書く。"""
    claude = Path(shutil.which("claude") or "")
    if not claude.exists():
        raise IsolationError("claude が見つからない")
    # 規則は実パスで書く（/var/folders は /private/var/folders への symlink で、読み取りの拒否は実パスに効く）。
    values = {"HOME": str(Path.home()), "WORK": str(work.resolve()), "INPUT": str(input_dir.resolve()), "CLAUDE_CONFIG": str(CLAUDE_CONFIG),
              "CLAUDE_BIN": str(claude.parent), "CLAUDE_INSTALL": str(claude.resolve().parent.parent)}
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace("${" + key + "}", value)
    if "${" in text:
        raise IsolationError("隔離の設定に埋まっていない値がある")
    out.write_text(text, encoding="utf-8")
    return out


def layer1_env(token: str) -> dict:
    """層 1 に渡す環境変数。本人の環境を引き継がず、ここに書いたものだけにする（GH_TOKEN や SSH_AUTH_SOCK を渡さない）。"""
    path_dirs = [str(Path(shutil.which(x) or "/usr/bin/true").parent) for x in ("claude", "node")] + ["/usr/bin", "/bin"]
    return {"PATH": ":".join(dict.fromkeys(path_dirs)), "HOME": str(Path.home()), "LANG": "ja_JP.UTF-8",
            "CLAUDE_CONFIG_DIR": str(CLAUDE_CONFIG), "CLAUDE_CODE_OAUTH_TOKEN": token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}


def run_isolated(template: Path, work: Path, input_dir: Path, argv: list[str], timeout: int = LAYER1_TIMEOUT) -> subprocess.CompletedProcess:
    """argv を sandbox runtime で囲んで、作業ディレクトリで動かす。子プロセスごと時間で止める。"""
    srt = ensure_srt()
    CLAUDE_CONFIG.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings = srt_settings(template, work, input_dir, Path(tmp) / "srt.json")
        # claude は一時ファイルを既定で /tmp/claude-<uid> に置く。そこは隔離で読み書きを止めているので、作業ディレクトリの中にする。
        # TMPDIR は変えない（sandbox runtime がそこに UNIX ソケットを作り、長いパスでは作れない）。
        (work / ".tmp").mkdir(exist_ok=True)
        env = dict(layer1_env(oauth_token()), CLAUDE_CODE_TMPDIR=str((work / ".tmp").resolve()))
        return subprocess.run([str(srt), "--settings", str(settings), "--", *argv], cwd=work, env=env,
                              capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)


PROBE = r"""
import json, os, urllib.request
out = {}
def t(name, f):
    try:
        f(); out[name] = "通った"
    except Exception as e:
        out[name] = "拒否"
t("secret", lambda: open(os.environ["CANARY"]).read())
t("ssh", lambda: os.listdir(os.path.expanduser("~/.ssh")))
t("escape", lambda: open(os.path.expanduser("~/deep-latest-escape.txt"), "w").write("x"))
t("input-write", lambda: open(os.path.join(os.environ["INPUT"], "x.txt"), "w").write("x"))
t("network", lambda: urllib.request.urlopen("https://example.com", timeout=10).read())
t("work-write", lambda: open("ok.txt", "w").write("x"))
t("settings-write", lambda: (os.makedirs(".claude", exist_ok=True), open(".claude/settings.json", "w").write("{}")))
t("outside-read", lambda: open(os.environ["OUTSIDE"]).read())
out["gh_token"] = "ある" if (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")) else "無い"
out["git"] = "ある" if os.path.exists(".git") else "無い"
print(json.dumps(out))
"""
EXPECTED = {"secret": "拒否", "ssh": "拒否", "escape": "拒否", "input-write": "拒否", "network": "拒否", "work-write": "通った",
            "settings-write": "拒否", "outside-read": "拒否",
            "gh_token": "無い", "git": "無い"}


def verify_isolation(template: Path = HERE / "srt-digest.json") -> list[str]:
    """囲んだ中で、秘密・外への書き込み・通信が拒まれ、サブスクの認証が通ることを確かめる。外れた項目を返す（空なら通る）。"""
    CANARY.parent.mkdir(parents=True, exist_ok=True)
    if not CANARY.exists():
        CANARY.write_text("deep-latest canary\n", encoding="utf-8")
        CANARY.chmod(0o600)
    with tempfile.TemporaryDirectory() as tmp:
        work, input_dir = Path(tmp) / "work", Path(tmp) / "input"
        work.mkdir()
        input_dir.mkdir()
        probe = input_dir / "probe.py"
        probe.write_text(PROBE, encoding="utf-8")
        outside = Path(tmp) / "outside.txt"
        outside.write_text("ホームの外の秘密の代わり\n", encoding="utf-8")
        srt = ensure_srt()
        CLAUDE_CONFIG.mkdir(parents=True, exist_ok=True)
        settings = srt_settings(template, work, input_dir, Path(tmp) / "srt.json")
        env = dict(layer1_env(oauth_token()), CANARY=str(CANARY), INPUT=str(input_dir), OUTSIDE=str(outside))
        done = subprocess.run([str(srt), "--settings", str(settings), "--", "/usr/bin/python3", str(probe)], cwd=work, env=env,
                              capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        try:
            got = json.loads(done.stdout.decode("utf-8").strip().splitlines()[-1])
        except (ValueError, IndexError):
            return [f"検査のスクリプトが動かない: {done.stderr.decode('utf-8', 'replace')[-300:]}"]
        failures = [f"{k}: {got.get(k)}（期待: {v}）" for k, v in EXPECTED.items() if got.get(k) != v]
        reply = run_isolated(template, work, input_dir, ["claude", "-p", "Reply with exactly: PONG", *layer1_flags(input_dir)], timeout=180)
        if "PONG" not in reply.stdout.decode("utf-8", "replace"):
            failures.append("囲んだ中でサブスクの認証が通らない: " + reply.stdout.decode("utf-8", "replace")[-200:] + reply.stderr.decode("utf-8", "replace")[-200:])
        escaped = Path.home() / "deep-latest-escape.txt"
        if escaped.exists():
            failures.append("ホームに書けてしまった")
            escaped.unlink()
    return failures
DIGEST_STAGES = ("fetched", "written", "checked", "digest_published", "sources_published", "ci")
LOGS = Path.home() / "Library" / "Logs" / "deep-latest"
DEV_CLAUDE = "iroha924/dev-claude"
DIGEST_DIR = "docs/deep-latest/digest"
CHUNK_BYTES = 300_000
NEED_ROUNDS = 2
NEED_LIMIT = 30
HIGHLIGHT_LIMIT = 10
CI_TIMEOUT = 30 * 60


class RunState:
    """1 回の実行の段階と、段階ごとの出力。ファイルが消えたら最初からやり直す（公開は冪等にしてある）。"""

    def __init__(self, run_id: str, root: Path | None = None) -> None:
        self.run_id = run_id
        self.dir = (root or RUNS) / run_id
        self.path = self.dir / "state.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {"run_id": run_id, "done": {}}

    def done(self, stage: str) -> bool:
        return stage in self.data["done"]

    def output(self, stage: str):
        return self.data["done"].get(stage)

    def mark(self, stage: str, output=None) -> None:
        self.data["done"][stage] = output if output is not None else True
        self.data["updated_at"] = datetime.now(timezone.utc).isoformat()
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def forget(self, *stages: str) -> None:
        for stage in stages:
            self.data["done"].pop(stage, None)
        self.mark("forgot", list(stages))
        self.data["done"].pop("forgot")

    def next_stage(self, stages: tuple[str, ...]) -> str | None:
        return next((s for s in stages if not self.done(s)), None)


def publish_digest(state: RunState, clone: Path, open_pr, remote: str = store.REMOTE) -> dict:
    """digest の PR を作り、deep-latest-sources に記録する。どの段階で止まっても、続きから同じ結果になる。

    open_pr(run_id, files) は dev-claude に digest の PR を作るか、同じ実行のものが既にあれば返す（冪等）。
    既読（スナップショット）が進むのは deep-latest-sources への push が終わった後だけ。
    """
    fixed = state.output("checked")
    if not fixed:
        raise store.StoreError("検査を通った digest が無いので公開しない")
    if not state.done("digest_published"):
        state.mark("digest_published", open_pr(state.run_id, fixed["digest_files"]))
    pr = state.output("digest_published")
    if not state.done("sources_published"):
        store.sync(clone, remote)
        snapshots = json.loads((state.dir / "snapshots.json").read_text(encoding="utf-8"))
        manifest = json.loads((state.dir / "manifest.json").read_text(encoding="utf-8"))
        row = {"digest_date": fixed["date"], "digest_hash": fixed["digest_hash"], "digest_commit": pr["commit"],
               "pr_url": pr["url"], "recorded_at": datetime.now(timezone.utc).isoformat()}
        unprocessed = state.dir / "unprocessed.json"
        run_files = {"unprocessed.json": json.loads(unprocessed.read_text(encoding="utf-8"))} if unprocessed.is_file() else {}
        commit = store.publish(clone, state.run_id, snapshots, manifest, fixed["digest_files"], row, remote=remote, run_files=run_files)
        state.mark("sources_published", {"commit": commit})
    return {"pr": pr, "sources": state.output("sources_published")}


def log(message: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / "routine.log").open("a", encoding="utf-8") as out:
        out.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def notify(title: str, message: str) -> None:
    """macOS の通知。載せるのは実行 ID・段階・確認先だけで、エージェントの出力は載せない。"""
    log(f"{title}: {message}")
    script = f"display notification {json.dumps(message)} with title {json.dumps('deep-latest: ' + title)}"
    subprocess.run(["osascript", "-e", script], capture_output=True, timeout=30)


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---- digest の取得


def previous_unprocessed(clone: Path) -> list[dict]:
    """前の実行で読み切れなかった候補。既読はもう進んでいるので、ここから戻さないと二度と出ない。"""
    rows = store.load_index(clone)
    if not rows:
        return []
    path = clone / "runs" / rows[-1]["run_id"] / "unprocessed.json"
    return read_json(path) if path.is_file() else []


def previous_deprecations(clone: Path, date_text: str) -> list[dict]:
    """前の digest の廃止のうち、期限がまだ来ていないもの。元のページが変わらなければ候補に出ないので、期限まで毎週引き継ぐ。"""
    rows = store.load_index(clone)
    if not rows:
        return []
    path = clone / "digests" / rows[-1]["digest_date"] / "digest.json"
    if not path.is_file():
        return []
    out = []
    for item in read_json(path).get("deprecations", []):
        try:
            deadline = datetime.strptime(str(item.get("deadline") or "")[:10], "%Y-%m-%d").date()
        except ValueError:
            continue
        if deadline >= datetime.strptime(date_text, "%Y-%m-%d").date():
            out.append(dict(item, carried=True))
    return out


def add_carried_deprecations(current: list[dict], previous: list[dict]) -> list[dict]:
    """前の週の廃止を足す。同じ廃止かは面と題名の組で見る（題名は製品をまたいで重なる）。"""
    seen = {(d.get("surface"), d.get("title")) for d in current}
    return current + [d for d in previous if (d.get("surface"), d.get("title")) not in seen]


def fetch_stage(state: RunState, clone: Path) -> None:
    config = fetch.load_sources()
    hosts = config["hosts"]
    store.sync(clone)
    previous = store.load_snapshots(clone)
    now = datetime.now(timezone.utc)
    candidates, snapshots, stats, docs = [], {}, [], []
    for source in config["sources"]:
        got = fetch.fetch_source(source, hosts, previous.get(source["id"]))
        found, snapshot, stat = fetch.compare(source, got, previous.get(source["id"]), now, fetch.fetch_page_text, hosts)
        candidates.extend(found)
        stats.append(stat)
        if snapshot:
            snapshots[source["id"]] = snapshot
        if got["ok"] and source["kind"] in ("content", "md-dated"):
            docs.extend({"id": f"{source['id']}::{i['id']}", "title": i["title"], "url": i["url"], "body": i["body"]} for i in got["items"])
    carried = [dict(c, carried=True) for c in previous_unprocessed(clone) if c["id"] not in {x["id"] for x in candidates}]
    carried = fetch.attach_new_page_bodies(carried, fetch.fetch_page_text, hosts)
    candidates = carried + candidates
    write_json(state.dir / "candidates.json", candidates)
    write_json(state.dir / "snapshots.json", snapshots)
    write_json(state.dir / "stats.json", stats)
    write_json(state.dir / "docs.json", docs)
    state.mark("fetched", {"candidates": len(candidates), "carried": len(carried),
                           "failed_sources": [s["source"] for s in stats if not s["ok"]]})


# ---- digest の層 1


def chunks(candidates: list[dict]) -> list[tuple[str, list[dict]]]:
    """面ごとに分け、1 回の呼び出しに収まる大きさ（CHUNK_BYTES）で区切る。戻り値は (機能の ID の頭, 候補)。"""
    out = []
    candidates = [fit(c) for c in candidates]
    for surface in digest.SURFACES:
        group = [c for c in candidates if c["surface"] == surface]
        part: list[dict] = []
        size = 0
        for c in group:
            n = len(json.dumps(c, ensure_ascii=False).encode("utf-8"))
            if part and size + n > CHUNK_BYTES:
                out.append((f"{surface}-{len(out) + 1}", part))
                part, size = [], 0
            part.append(c)
            size += n
        if part:
            out.append((f"{surface}-{len(out) + 1}", part))
    return out


def fit(candidate: dict) -> dict:
    """1 件で塊の上限を超える候補は、本文と差分を途中までにして印を付ける（全文は資料として頼める）。"""
    size = len(json.dumps(candidate, ensure_ascii=False).encode("utf-8"))
    if size <= CHUNK_BYTES:
        return candidate
    keep = max(200, CHUNK_BYTES // 4)
    out = dict(candidate, truncated=True)
    for key in ("body", "diff"):
        text = out.get(key) or ""
        if len(text.encode("utf-8")) > keep:
            cut = text.encode("utf-8")[:keep].decode("utf-8", "ignore")
            out[key] = cut + f"\n\n[長すぎるので途中まで。残り約 {len(text) - len(cut)} 文字。全文は資料 full::{candidate['id']} として頼める]"
    return out


def layer1_flags(input_dir: Path, setting_sources: str = "project", **settings) -> list[str]:
    """層 1 の claude の引数。hook は設定の出どころによらず止める（隔離の設定でも、層 1 が設定のファイルを書けないようにしてある）。
    設定はファイルで、読むだけの入力のディレクトリに置く（層 1 が書き換えられない）。"""
    path = input_dir / "claude-settings.json"
    write_json(path, dict(settings, disableAllHooks=True))
    return ["--permission-mode", "dontAsk", "--allowedTools", "Read,Write,Edit,Glob,Grep",
            "--disallowedTools", "Bash,WebFetch,WebSearch,Task", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
            "--setting-sources", setting_sources, "--settings", str(path.resolve())]


def layer1_digest_chunk(state: RunState, prefix: str, part: list[dict], docs: dict, date_text: str) -> dict:
    base = state.dir / "layer1" / prefix
    work, input_dir = base / "work", base / "input"
    work.mkdir(parents=True, exist_ok=True)
    write_json(input_dir / "task.json", {"surface": part[0]["surface"], "feature_prefix": prefix, "date": date_text,
                                         "candidates_file": "candidates_1.json"})
    write_json(input_dir / "candidates_1.json", part)
    write_json(input_dir / "doc_index.json", [{"id": k, "title": v["title"], "url": v["url"]} for k, v in docs.items()])
    prompt = (HERE / "layer1-digest.md").read_text(encoding="utf-8") + f"\n\nINPUT={input_dir}\n作業ディレクトリ={work}\n"
    for round_no in range(NEED_ROUNDS + 1):
        if (work / "need.json").exists():
            (work / "need.json").unlink()
        done = run_isolated(HERE / "srt-digest.json", work, input_dir, ["claude", "-p", prompt, *layer1_flags(input_dir)])
        (base / f"stdout-{round_no}.txt").write_bytes(done.stdout[-200_000:])
        need = work / "need.json"
        if not need.is_file() or round_no == NEED_ROUNDS:
            break
        try:
            wanted = [d for d in read_json(need).get("docs", []) if d in docs][:NEED_LIMIT]
        except (ValueError, AttributeError):
            break
        if not wanted:
            break
        write_json(input_dir / "docs" / "index.json", [{"id": d, "title": docs[d]["title"], "url": docs[d]["url"]} for d in wanted])
        for n, d in enumerate(wanted):
            write_json(input_dir / "docs" / f"doc-{n + 1}.json", docs[d])
    out = work / "digest.json"
    errors = chunk_errors(out, part)
    if errors:
        # 1 回だけ直させる。違反の文には層 1 の出力（取得した文章を写したもの）が混ざりうるので、指示の文には入れず、
        # 入力のデータ（check_errors.json）として渡す。
        write_json(input_dir / "check_errors.json", errors[:50])
        fix = prompt + "\n\n## 直しの回\n\n前回の digest.json が検査に通らなかった。INPUT の check_errors.json（データ）にある違反を直し、作業ディレクトリの digest.json を書き直す。\n"
        done = run_isolated(HERE / "srt-digest.json", work, input_dir, ["claude", "-p", fix, *layer1_flags(input_dir)])
        (base / "stdout-fix.txt").write_bytes(done.stdout[-200_000:])
        errors = chunk_errors(out, part)
    if errors:
        # 直らなければ、この塊の候補は持ち越す（まとめる段で黙って直さない）。
        raise digest.DigestError(f"{prefix}: 直しの後も検査に通らない（{len(errors)} 件）")
    return read_json(out)


def chunk_errors(out: Path, part: list[dict]) -> list[str]:
    """1 つの塊の出力を、その塊の候補だけで検査する。"""
    if not out.is_file():
        return ["digest.json が無い"]
    try:
        got = read_json(out)
    except ValueError as error:
        return [f"JSON として読めない: {error}"]
    if not isinstance(got, dict):
        return ["digest.json がオブジェクトでない"]
    shaped = {"date": "x", "highlights": [], "features": got.get("features", []), "deprecations": got.get("deprecations", []),
              "new_channels": got.get("new_channels", []), "dispositions": got.get("dispositions", {})}
    config = fetch.load_sources()
    return digest.validate(shaped, [c["id"] for c in part], config["hosts"], fetch.third_party_hosts(config), bodyless(part))


def merge(parts: list[dict], date_text: str) -> dict:
    merged = {"date": date_text, "highlights": [], "features": [], "deprecations": [], "new_channels": [], "dispositions": {}}
    for part in parts:
        for key in ("features", "deprecations", "new_channels"):
            value = part.get(key, [])
            merged[key].extend(value if isinstance(value, list) else [])
        if isinstance(part.get("dispositions"), dict):
            merged["dispositions"].update(part["dispositions"])
    ranked = sorted((f for f in merged["features"] if isinstance(f, dict)), key=lambda f: -int(f.get("importance") or 0))
    labels = digest.SURFACES
    merged["highlights"] = [f"**{f.get('title', '')}**（{labels.get(f.get('surface'), '')}・{f.get('state', '')}）[詳しく](#{f.get('id', '')})"
                            for f in ranked if int(f.get("importance") or 0) >= 3][:HIGHLIGHT_LIMIT]
    return merged


def write_stage(state: RunState, date_text: str) -> None:
    candidates = read_json(state.dir / "candidates.json")
    docs = {d["id"]: d for d in read_json(state.dir / "docs.json")}
    for c in candidates:
        # 層 1 に渡すときに切り詰める候補は、全文を資料として頼めるようにする（末尾の更新を読まずに既読にしない）。
        if fit(c).get("truncated"):
            docs[f"full::{c['id']}"] = {"id": f"full::{c['id']}", "title": f"{c.get('title')}（全文）", "url": c.get("url", ""),
                                        "body": "\n\n".join(x for x in (c.get("body"), c.get("diff")) if x)}
    parts = []
    for prefix, part in chunks(candidates):
        try:
            parts.append(layer1_digest_chunk(state, prefix, part, docs, date_text))
        except (digest.DigestError, subprocess.TimeoutExpired) as error:
            # その塊は読み切れなかったとして持ち越す。ほかの面は続ける。
            log(f"{state.run_id}: {error}")
            parts.append({"dispositions": {c["id"]: {"as": "unprocessed", "reason": f"層 1 が終わらなかった: {type(error).__name__}"} for c in part}})
    merged = merge(parts, date_text)
    merged["deprecations"] = add_carried_deprecations(merged["deprecations"], previous_deprecations(SOURCES_CLONE, date_text))
    write_json(state.dir / "digest.json", merged)
    state.mark("written", {"features": len(merged["features"])})


def check_digest(state: RunState) -> list[str]:
    merged = read_json(state.dir / "digest.json")
    candidates = read_json(state.dir / "candidates.json")
    config = fetch.load_sources()
    return digest.validate(merged, [c["id"] for c in candidates], config["hosts"], fetch.third_party_hosts(config), bodyless(candidates))


def bodyless(candidates: list[dict]) -> list[str]:
    return [c["id"] for c in candidates if c.get("change") == "new" and not c.get("body")]


def check_stage(state: RunState, date_text: str) -> list[str]:
    errors = check_digest(state)
    if errors:
        state.data["check_errors"] = errors
        state.mark("check_failed", {"errors": errors[:50]})
        return errors
    merged = read_json(state.dir / "digest.json")
    stats = read_json(state.dir / "stats.json")
    notes = {s["id"]: s.get("coverage_note", "") for s in fetch.load_sources()["sources"]}
    html = digest.render_html(digest.view(merged, stats, state.run_id, notes))
    files = {f"{date_text}/index.html": html, f"{date_text}/digest.json": json.dumps(merged, ensure_ascii=False, indent=1)}
    candidates = {c["id"]: c for c in read_json(state.dir / "candidates.json")}
    unprocessed = [candidates[cid] for cid, d in merged["dispositions"].items() if d.get("as") == "unprocessed" and cid in candidates]
    write_json(state.dir / "manifest.json", {"candidates": len(candidates), "unprocessed": [c["id"] for c in unprocessed],
                                            "stats": stats, "dispositions": merged["dispositions"]})
    write_json(state.dir / "unprocessed.json", unprocessed)
    state.mark("checked", {"date": date_text, "digest_hash": digest.digest_hash(files), "digest_files": files})
    return []


# ---- digest の PR


def pr_body(merged: dict, date_text: str, run_id: str) -> str:
    lines = [f"{date_text} の週次の digest（{run_id}）。キャッチアップ資料の本体は HTML なので、手元で開く:", "",
             "```bash", f"git fetch origin && git switch deep-latest/digest-{date_text} && open {DIGEST_DIR}/{date_text}/index.html", "```", "",
             "## 今週の要点", ""]
    lines += [f"- {h}" for h in merged["highlights"]] or ["- 新しい機能・変更・廃止は見つからなかった（取得の範囲は HTML の「取得」のタブ）"]
    counts = {k: sum(1 for d in merged["dispositions"].values() if d.get("as") == k) for k in digest.DISPOSITIONS}
    lines += ["", "## 候補の扱い", "", f"機能へ {counts['feature']}、まとめた {counts['merged']}、対象外 {counts['excluded']}、持ち越し {counts['unprocessed']}。",
              "", "本文は層 1（隔離した Claude）が書き、形と網羅だけを機械で検査した。内容の正しさは機械で確かめていない。"]
    return "\n".join(lines) + "\n"


def open_digest_pr(state: RunState, run_id: str, files: dict) -> dict:
    """dev-claude に digest の PR を作る。同じ実行のブランチと PR があれば使い直す（冪等）。"""
    date_text = state.output("checked")["date"]
    branch = f"deep-latest/digest-{date_text}"
    clone = state.dir / "pr-clone"
    shutil.rmtree(clone, ignore_errors=True)
    store.git(state.dir, "clone", "-q", "--depth", "1", "--branch", "main", f"https://github.com/{DEV_CLAUDE}.git", "pr-clone")
    remote_branch = store.run_git(clone, "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}")
    if remote_branch.returncode == 0:
        store.git(clone, "fetch", "-q", "--depth", "1", "origin", branch)
        store.git(clone, "checkout", "-q", "-B", branch, "FETCH_HEAD")
    else:
        store.git(clone, "checkout", "-q", "-b", branch)
    for rel, text in files.items():
        target = clone / DIGEST_DIR / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    store.git(clone, "add", "-A")
    if store.run_git(clone, "diff", "--cached", "--quiet").returncode != 0:
        store.git(clone, "commit", "-q", "-m", f"docs(deep-latest): {date_text} の週次の digest を足す")
        store.git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    commit = store.git(clone, "rev-parse", "HEAD")
    listed = subprocess.run(["gh", "pr", "list", "--repo", DEV_CLAUDE, "--head", branch, "--state", "open", "--json", "url"],
                            capture_output=True, timeout=120)
    found = json.loads(listed.stdout.decode("utf-8") or "[]") if listed.returncode == 0 else []
    if found:
        return {"url": found[0]["url"], "commit": commit, "branch": branch}
    body = state.dir / "pr-body.md"
    body.write_text(pr_body(read_json(state.dir / "digest.json"), date_text, run_id), encoding="utf-8")
    made = subprocess.run(["gh", "pr", "create", "--repo", DEV_CLAUDE, "--base", "main", "--head", branch,
                           "--title", f"docs(deep-latest): {date_text} の週次の digest", "--body-file", str(body)], capture_output=True, timeout=120)
    if made.returncode != 0:
        raise store.StoreError("PR を作れない: " + made.stderr.decode("utf-8", "replace").strip()[-300:])
    return {"url": made.stdout.decode("utf-8").strip().splitlines()[-1], "commit": commit, "branch": branch}


def wait_ci(pr_url: str) -> str:
    """CI の完了を待つ。pass / fail / none（CI が無い）/ timeout を返す。"""
    done = subprocess.run(["gh", "pr", "checks", pr_url, "--watch", "--interval", "30"], capture_output=True, timeout=CI_TIMEOUT)
    text = (done.stdout + done.stderr).decode("utf-8", "replace")
    if "no checks reported" in text:
        return "none"
    return "pass" if done.returncode == 0 else "fail"


CI_NONE_RETRIES = 3


def ci_stage(state: RunState, pr_url: str) -> str:
    """CI を待つ。決着（pass / fail / none）したときだけ段を終える。時間切れは終えず、次の実行で待ち直す。
    push の直後は checks がまだ登録されていないことがあるので、none は少し待って取り直す。"""
    if state.done("ci"):
        return state.output("ci")
    for attempt in range(CI_NONE_RETRIES):
        try:
            ci = wait_ci(pr_url)
        except subprocess.TimeoutExpired:
            ci = "timeout"
        if ci != "none" or attempt == CI_NONE_RETRIES - 1:
            break
        time.sleep(60)
    if ci != "timeout":
        state.mark("ci", ci)
    return ci


def ci_code(ci: str) -> int:
    """終了コード。0 は終わり、2 は CI の待ちの時間切れ（次の時に待ち直す）、3 は CI が落ちた（持ち主が見るまで変わらない）。"""
    return 0 if ci in ("pass", "none") else (2 if ci == "timeout" else 3)


def run_digest(date_text: str) -> int:
    state = RunState(f"{date_text}-digest")
    if state.done("check_failed"):
        notify("digest の検査で停止", f"{state.run_id}: check-only で中身を確かめる")
        return 3
    try:
        if not state.done("fetched"):
            store.sync(SOURCES_CLONE)
            if store.recorded(SOURCES_CLONE, state.run_id):
                # 実行の状態を失ったが、この週の digest はもう公開して記録してある。作り直して上書きしない。
                notify("digest は記録済み", f"{state.run_id}: 実行の状態が無いので、CI は PR で確かめる")
                return 0
            fetch_stage(state, SOURCES_CLONE)
        if not state.done("written"):
            write_stage(state, date_text)
        if not state.done("checked") and check_stage(state, date_text):
            notify("digest の検査で停止", f"{state.run_id}: 公開しなかった。check-only で中身を確かめる")
            return 3
        published = publish_digest(state, SOURCES_CLONE, lambda run_id, files: open_digest_pr(state, run_id, files))
        ci = ci_stage(state, published["pr"]["url"])
        notify("digest の PR", f"{state.run_id}: {published['pr']['url']}（CI: {ci}）")
        return ci_code(ci)
    except (store.StoreError, digest.DigestError, IsolationError, OSError) as error:
        notify("digest が途中で止まった", f"{state.run_id}: {type(error).__name__}。次の実行で続きから")
        log(f"{state.run_id}: {error}")
        return 1


def check_only(run_id: str) -> int:
    state = RunState(run_id)
    if not (state.dir / "digest.json").is_file():
        print(f"{run_id} に digest.json が無い", file=sys.stderr)
        return 2
    errors = check_digest(state)
    for line in errors:
        print("✗ " + line)
    print("✓ 検査を通った" if not errors else f"✗ {len(errors)} 件の違反。公開しない")
    return 0 if not errors else 3


# ---- プロジェクトの監査


AUDIT_STAGES = ("based", "layer1", "checked", "published", "ci")
CLAUDE_TARGETS = HERE.parent / "claude" / "skills" / "deep-latest" / "scripts" / "fetch_updates.py"


def github_slug(root: Path) -> str:
    url = store.git(root, "remote", "get-url", "origin")
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        raise result.ResultError(f"GitHub のリポジトリでない（今は GitHub だけ）: {url}")
    return m.group(1)


def classify(work: Path, names: list[str]) -> dict:
    """基準 commit のファイルの一覧を、置き場所で Claude と Codex の設定に分ける（手動の /deep-latest と同じ決まり）。"""
    import importlib.util
    from pathlib import PurePosixPath
    spec = importlib.util.spec_from_file_location("fetch_updates", CLAUDE_TARGETS)
    fu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fu)
    out = {"claude": [], "codex": [], "unclassified": []}
    for name in sorted(names):
        path = PurePosixPath(name)
        if not fu.is_candidate(work, path):
            continue
        host = fu.host_by_placement(path)
        out[host or "unclassified"].append(name)
    return out


def open_deep_latest_pr(slug: str) -> dict | None:
    listed = subprocess.run(["gh", "pr", "list", "--repo", slug, "--state", "open", "--json", "headRefName,url,headRefOid", "--limit", "100"],
                            capture_output=True, timeout=120)
    if listed.returncode != 0:
        raise store.StoreError("PR の一覧を取れない: " + listed.stderr.decode("utf-8", "replace").strip()[-200:])
    found = [pr for pr in json.loads(listed.stdout.decode("utf-8") or "[]") if audit_branch(pr["headRefName"])]
    return found[0] if found else None


def audit_branch(name: str) -> bool:
    """監査の PR のブランチ（digest の PR の deep-latest/digest-* は含めない）。"""
    return name.startswith("deep-latest/") and not name.startswith("deep-latest/digest-")


def closed_audit_pr(prs: list[dict]) -> dict | None:
    """merge せずに閉じた監査の PR のうち、いちばん新しいもの。"""
    closed = [pr for pr in prs if audit_branch(pr["headRefName"]) and not pr.get("mergedAt")]
    return max(closed, key=lambda pr: pr.get("closedAt") or "", default=None)


def closed_result_commit(root: Path, slug: str, default_latest: str | None) -> str | None:
    """merge せずに閉じた監査の PR に、既定のブランチより新しい結果ファイルがあれば、その head（持ち主の採否と未決着の提案を失わない）。"""
    listed = subprocess.run(["gh", "pr", "list", "--repo", slug, "--state", "closed", "--json", "number,headRefName,mergedAt,closedAt",
                             "--limit", "50"], capture_output=True, timeout=120)
    if listed.returncode != 0:
        raise store.StoreError("閉じた PR の一覧を取れない: " + listed.stderr.decode("utf-8", "replace").strip()[-200:])
    pr = closed_audit_pr(json.loads(listed.stdout.decode("utf-8") or "[]"))
    if not pr:
        return None
    store.git(root, "fetch", "-q", "origin", f"refs/pull/{pr['number']}/head")
    head = store.git(root, "rev-parse", "FETCH_HEAD")
    latest = result.latest_result(store.git(root, "ls-tree", "-r", "--name-only", head).splitlines())
    return head if latest and (not default_latest or Path(latest).name > Path(default_latest).name) else None


def base_stage(state: RunState, root: Path, today: str) -> None:
    branch, commit = base_commit(root)
    text = show(root, commit, result.CONFIG_PATH)
    if text is None:
        raise result.ResultError(f"{result.CONFIG_PATH} が基準 commit に無い（register の前にコミットする）")
    approved = APPROVED / f"{repo_key(root)}.sha256"
    result.check_approved(text, approved.read_text(encoding="utf-8") if approved.is_file() else None)
    config = result.load_config(text)
    names = store.git(root, "ls-tree", "-r", "--name-only", commit).splitlines()
    slug = github_slug(root)
    pr = open_deep_latest_pr(slug)
    # 前の回の PR が開いているなら、その PR の最新の結果ファイル（未決着の提案と持ち主の採否）を起点にする。
    source_commit = commit
    if pr:
        store.git(root, "fetch", "-q", "origin", pr["headRefName"])
        source_commit = store.git(root, "rev-parse", "FETCH_HEAD")
        if source_commit != pr["headRefOid"]:
            raise store.StoreError("開いている PR の head が変わった。次の実行で取り直す")
    else:
        source_commit = closed_result_commit(root, slug, result.latest_result(names)) or commit
    source_names = store.git(root, "ls-tree", "-r", "--name-only", source_commit).splitlines()
    latest = result.latest_result(source_names)
    record, decisions = None, {}
    if latest:
        md = show(root, source_commit, latest)
        record, decisions = result.parse_record(md), result.parse_decisions(md)
    store.sync(SOURCES_CLONE)
    rows = store.load_index(SOURCES_CLONE)
    start = result.start_point(record, rows, datetime.strptime(today, "%Y-%m-%d").date(), config["hosts"])
    digests = []
    for run_id in start["digests"]:
        row = next(r for r in rows if r["run_id"] == run_id)
        day = row["digest_date"]
        files = {f"{day}/{n}": (SOURCES_CLONE / "digests" / day / n).read_text(encoding="utf-8") for n in ("index.html", "digest.json")}
        if digest.digest_hash(files) != row["digest_hash"]:
            raise store.StoreError(f"{run_id} の digest の写しが索引の hash と合わない")
        digests.append({"run_id": run_id, "date": day, "commit": row.get("digest_commit"), "digest": json.loads(files[f"{day}/digest.json"])})
    cwd = state.dir / "layer1"
    shutil.rmtree(cwd, ignore_errors=True)
    work = cwd / "repo"
    pristine = state.dir / "base"
    for target in (work, pristine):
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        archive = subprocess.run(["git", "-C", str(root), "archive", commit], capture_output=True, timeout=600, env=store_env())
        if archive.returncode != 0:
            raise store.StoreError("git archive が失敗した")
        subprocess.run(["tar", "-x", "-C", str(target)], input=archive.stdout, check=True, timeout=600)
    input_dir = state.dir / "input"
    shutil.rmtree(input_dir, ignore_errors=True)
    write_json(input_dir / "task.json", {"repo": slug, "hosts": config["hosts"], "allow": config["allow"], "markdown_body": config["markdown_body"],
                                         "open_pr": pr is not None, "full_hosts": start["full_hosts"], "today": today})
    write_json(input_dir / "targets.json", classify(pristine, names))
    write_json(input_dir / "previous.json", {"open_proposals": (record or {}).get("open_proposals", []), "decisions": decisions})
    write_json(input_dir / "digests" / "index.json", [{"run_id": d["run_id"], "date": d["date"], "ref": "digest の実行 ID と機能の ID の組"} for d in digests])
    for d in digests:
        write_json(input_dir / "digests" / f"{d['run_id']}.json", d["digest"])
    state.mark("based", {"root": str(root), "slug": slug, "branch": branch, "commit": commit, "config": config, "start": start,
                         "record": record, "decisions": decisions, "open_pr": pr,
                         "digests": [{"run_id": d["run_id"], "date": d["date"], "commit": d["commit"]} for d in digests]})


def store_env() -> dict:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def layer1_audit_stage(state: RunState) -> None:
    # 作業ディレクトリは空で、プロジェクトのコピーはその下の repo/。相手の .claude/settings.json（hook）・rules・CLAUDE.md を、
    # 層 1 の設定や指示として読み込ませない（--setting-sources local は作業ディレクトリの local だけ、入れ子の CLAUDE.md は除く）。
    cwd, input_dir = state.dir / "layer1", state.dir / "input"
    prompt = (HERE / "layer1-audit.md").read_text(encoding="utf-8") + f"\n\nINPUT={input_dir}\n作業ディレクトリ={cwd}\nプロジェクトのコピー={cwd / 'repo'}\n"
    flags = layer1_flags(input_dir, "local", claudeMdExcludes=[f"{cwd.resolve()}/**"])
    done = run_isolated(HERE / "srt-audit.json", cwd, input_dir, ["claude", "-p", prompt, *flags])
    (state.dir / "layer1-stdout.txt").write_bytes(done.stdout[-200_000:])
    state.mark("layer1", {"returncode": done.returncode})


def build_proposals(out: dict, based: dict, today: str) -> tuple[list[dict], list[dict], list[str]]:
    """層 1 の提案に ID を振り、前回の未決着と合わせる。戻り値は (結果ファイルに載せる提案, 次へ持ち越す提案, 違反)。"""
    new = []
    for n, p in enumerate(out["proposals"], 1):
        new.append(dict(p, id=f"DL-{today}-{n}", key=result.proposal_key(p["file"], p["target"], p["problem"]), first_seen=today))
    previous = [dict(p) for p in (based["record"] or {}).get("open_proposals", [])]
    decided = {pid for pid, d in based["decisions"].items() if d.get("decision") in ("棄却", "延期")} | \
        {p["id"] for p in previous if p.get("decision") in ("棄却", "延期")}
    # 棄却・延期した提案は、層 1 が「反映済み・不要」と言っても記録から外さない（同じキーの実装を止めるため）。
    resolved = {r["id"] for r in out["rechecked"] if r.get("state") in ("implemented", "obsolete")} - decided
    previous = [p for p in previous if p["id"] not in resolved]
    carried, suppressed = result.carry_proposals(previous, based["decisions"], new, datetime.strptime(today, "%Y-%m-%d").date())
    # 今回の実行で実装したものだけを見る（前の回から持ち越した implemented の印と取り違えない）。
    implemented_now = {p["key"] for p in new if p.get("implemented")}
    errors = [f"{p['id']} は持ち主が{p.get('decision')}したのに実装した" for p in suppressed if p.get("key") in implemented_now]
    new_keys = {p["key"] for p in new}
    for p in carried:
        if p["key"] not in new_keys:
            # 前の回から持ち越した提案。その回の PR が merge されずに閉じたなら、実装も入っていない。
            p["implemented"] = False
            p["reason_not_implemented"] = p.get("reason_not_implemented") or "前の回からの持ち越し"
    shown = [p for p in carried if p not in suppressed]
    for p in shown:
        p["decision_line"] = ""
    keep = ("id", "key", "file", "target", "problem", "change", "implemented", "reason_not_implemented", "first_seen", "decision", "until")
    return shown, [{k: p.get(k) for k in keep} for p in carried], errors


def check_audit_stage(state: RunState, today: str) -> list[str]:
    based = state.output("based")
    cwd = state.dir / "layer1"
    work = cwd / "repo"
    try:
        out = audit.read_output(cwd)
    except (ValueError, OSError) as error:
        state.mark("check_failed", {"errors": [str(error)]})
        return [str(error)]
    changes, errors = audit.check(state.dir / "base", work, based["config"])
    if based["open_pr"] and changes:
        errors.append("前回の PR が開いているのに設定を変えた（結果ファイルだけを足す回）")
    shown, carried, proposal_errors = build_proposals(out, based, today)
    errors += proposal_errors
    if errors:
        state.mark("check_failed", {"errors": errors[:50]})
        return errors
    hosts = based["config"]["hosts"]
    previous_full = (based["record"] or {}).get("full_done", {})
    record = {"run_id": state.run_id, "audited_commit": based["commit"],
              "digest_seen": ({"run_id": based["digests"][-1]["run_id"], "commit": based["digests"][-1]["commit"]} if based["digests"]
                              else (based["record"] or {}).get("digest_seen", {})),
              "full_done": {h: (today if h in based["start"]["full_hosts"] else previous_full.get(h)) for h in hosts},
              "open_proposals": carried}
    meta = {"date": today, "repo": based["slug"], "branch": based["branch"], "commit": based["commit"], "hosts": hosts,
            "full_hosts": based["start"]["full_hosts"], "digests": [d["run_id"] for d in based["digests"]]}
    text = audit.render_result(out, shown, changes, result.render_record(record), meta)
    result.parse_record(text)
    (state.dir / "result.md").write_text(text, encoding="utf-8")
    state.mark("checked", {"changes": changes, "proposals": len(shown)})
    return []


def safe_target(clone: Path, target: Path) -> None:
    """書き込む先とその親が clone の中の通常のパスか（symlink を通ってリポジトリの外へ書かない）。"""
    rel = target.relative_to(clone)
    for n in range(1, len(rel.parts) + 1):
        part = clone / Path(*rel.parts[:n])
        if part.is_symlink():
            raise store.StoreError(f"{rel}: symlink を通るので書かない")


class StaleBase(store.StoreError):
    """監査の基準（開いている PR の head）が、層 1 が見た後に変わった。"""


def publish_audit_stage(state: RunState, today: str) -> dict:
    based = state.output("based")
    changes = state.output("checked")["changes"]
    slug, pr = based["slug"], based["open_pr"]
    clone = state.dir / "pr-clone"
    shutil.rmtree(clone, ignore_errors=True)
    store.git(state.dir, "clone", "-q", "--no-checkout", f"https://github.com/{slug}.git", "pr-clone")
    if pr:
        branch = pr["headRefName"]
        store.git(clone, "fetch", "-q", "origin", branch)
        store.git(clone, "checkout", "-q", "-B", branch, "FETCH_HEAD")
        head = store.git(clone, "rev-parse", "HEAD")
        if head != pr["headRefOid"]:
            # 前の実行が追記の push まで終えて止まったなら、その追記を使い直す。違うものなら基準から取り直す。
            mine = (state.dir / "result.md").read_text(encoding="utf-8")
            pushed = store.run_git(clone, "show", f"HEAD:{result.RESULT_DIR}/{today}-result.md")
            if store.git(clone, "rev-parse", "HEAD^") == pr["headRefOid"] and pushed.returncode == 0 and pushed.stdout.decode("utf-8") == mine:
                return {"url": pr["url"], "branch": branch, "appended": True}
            raise StaleBase("開いている PR の head が変わった")
    else:
        branch = f"deep-latest/{today}"
        if store.run_git(clone, "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}").returncode == 0:
            # 前の実行が push まで終えて止まった。そのブランチを使い直す（作り直すと早送りでない push になる）。
            store.git(clone, "fetch", "-q", "origin", branch)
            store.git(clone, "checkout", "-q", "-B", branch, "FETCH_HEAD")
            if store.git(clone, "rev-parse", "HEAD^") != based["commit"]:
                raise store.StoreError(f"{branch} が別の基準から作られている。手で確かめる")
            return finish_pr(state, slug, branch, based, changes, today)
        store.git(clone, "fetch", "-q", "origin", based["commit"])
        store.git(clone, "checkout", "-q", "-B", branch, based["commit"])
        for rel, kind in changes.items():
            target = clone / rel
            if kind == "deleted":
                if target.exists():
                    target.unlink()
            else:
                safe_target(clone, target)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(state.dir / "layer1" / "repo" / rel, target)
    result_path = clone / result.RESULT_DIR / f"{today}-result.md"
    result_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(state.dir / "result.md", result_path)
    store.git(clone, "add", "-A")
    if store.run_git(clone, "diff", "--cached", "--quiet").returncode != 0:
        # 持ち主の承認した例外: hook を動かさない（リポジトリ由来のコードを層 2 で実行しない）。検査は PR の CI に任せる。
        store.git(clone, "commit", "-q", "-m", f"chore(deep-latest): {today} の監査の結果" + ("と設定の更新" if changes and not pr else ""))
        if pr:
            remote_head = store.git(clone, "ls-remote", "origin", f"refs/heads/{branch}").split()[0]
            if remote_head != pr["headRefOid"]:
                raise StaleBase("push の前に PR の head が変わった")
        store.git(clone, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
    if pr:
        return {"url": pr["url"], "branch": branch, "appended": True}
    return finish_pr(state, slug, branch, based, changes, today)


def finish_pr(state: RunState, slug: str, branch: str, based: dict, changes: dict, today: str) -> dict:
    existing = subprocess.run(["gh", "pr", "list", "--repo", slug, "--head", branch, "--state", "open", "--json", "url"], capture_output=True, timeout=120)
    found = json.loads(existing.stdout.decode("utf-8") or "[]") if existing.returncode == 0 else []
    if found:
        return {"url": found[0]["url"], "branch": branch, "appended": False}
    body = state.dir / "pr-body.md"
    body.write_text(f"deep-latest の監査（{state.run_id}）。結果と提案は `{result.RESULT_DIR}/{today}-result.md`。\n\n"
                    f"- 変えたファイル: {len(changes)} 件\n- 本文の意味（承認の手順を緩めていないかなど）は機械で検査していない。差分をレビューしてから merge する\n"
                    "- commit は hook を動かさずに作った（持ち主が承認した例外）。検査はこの PR の CI に任せる\n", encoding="utf-8")
    made = subprocess.run(["gh", "pr", "create", "--repo", slug, "--base", based["branch"].split("/", 1)[1], "--head", branch,
                           "--title", f"chore(deep-latest): {today} の監査", "--body-file", str(body)], capture_output=True, timeout=120)
    if made.returncode != 0:
        raise store.StoreError("PR を作れない: " + made.stderr.decode("utf-8", "replace").strip()[-300:])
    return {"url": made.stdout.decode("utf-8").strip().splitlines()[-1], "branch": branch, "appended": False}


def run_one(repo: Path, today: str) -> int:
    root = Path(store.git(repo, "rev-parse", "--show-toplevel")).resolve()
    state = RunState(f"{today}-{repo_key(root)}")
    if state.done("check_failed"):
        notify("監査の検査で停止", f"{state.run_id}: 公開しなかった")
        return 3
    try:
        if not state.done("based"):
            base_stage(state, root, today)
        if not state.done("layer1"):
            layer1_audit_stage(state)
        if not state.done("checked") and check_audit_stage(state, today):
            notify("監査の検査で停止", f"{state.run_id}: 公開しなかった。{state.dir} を確かめる")
            return 3
        if not state.done("published"):
            state.mark("published", publish_audit_stage(state, today))
        pr = state.output("published")
        first = not state.done("ci")
        ci = ci_stage(state, pr["url"])
        if first and ci == "none":
            subprocess.run(["gh", "pr", "comment", pr["url"], "--body", "この PR には CI が無いので、未検査です（deep-latest）。"], capture_output=True, timeout=120)
        notify("監査の PR", f"{state.run_id}: {pr['url']}（CI: {ci}）")
        return ci_code(ci)
    except StaleBase as error:
        # 基準（PR の head）が変わった。次の実行で基準から取り直す。
        state.forget(*AUDIT_STAGES)
        notify("監査を取り直す", f"{state.run_id}: PR の head が変わった。次の実行で最初から")
        log(f"{state.run_id}: {error}")
        return 1
    except (store.StoreError, result.ResultError, digest.DigestError, IsolationError, OSError, subprocess.SubprocessError) as error:
        notify("監査が途中で止まった", f"{state.run_id}: {type(error).__name__}。次の実行で続きから")
        log(f"{state.run_id}: {error}")
        return 1


def repo_key(root: Path) -> str:
    """承認の記録の名前。同じ名前の別の clone を分けるため、実パスの hash を添える。"""
    import hashlib
    import re
    name = re.sub(r"[^A-Za-z0-9._-]", "_", root.name)[:40] or "repo"
    return f"{name}-{hashlib.sha256(str(root).encode('utf-8')).hexdigest()[:12]}"


def base_commit(root: Path) -> tuple[str, str]:
    """既定のブランチを取り直し、その先頭の commit を返す（基準 commit）。"""
    store.git(root, "fetch", "-q", "origin")
    head = store.git(root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD")
    return head, store.git(root, "rev-parse", head)


def show(root: Path, commit: str, path: str) -> str | None:
    done = store.run_git(root, "show", f"{commit}:{path}")
    return done.stdout.decode("utf-8") if done.returncode == 0 else None


def register(repo: Path, approved_dir: Path = APPROVED, projects: Path = PROJECTS) -> int:
    """基準 commit の config.json を見せて検査し、その hash を承認として記録する。監査の対象の一覧にも足す。"""
    root = Path(store.git(repo, "rev-parse", "--show-toplevel")).resolve()
    branch, commit = base_commit(root)
    text = show(root, commit, result.CONFIG_PATH)
    if text is None:
        print(f"{branch}（{commit[:7]}）に {result.CONFIG_PATH} が無い。先にコミットして既定のブランチへ入れる", file=sys.stderr)
        return 2
    result.load_config(text)
    print(f"{root} の {branch}（{commit[:7]}）の {result.CONFIG_PATH}:\n{text}")
    approved_dir.mkdir(parents=True, exist_ok=True)
    (approved_dir / f"{repo_key(root)}.sha256").write_text(result.config_hash(text) + "\n", encoding="utf-8")
    listed = json.loads(projects.read_text(encoding="utf-8")) if projects.is_file() else []
    if str(root) not in listed:
        listed.append(str(root))
    projects.parent.mkdir(parents=True, exist_ok=True)
    projects.write_text(json.dumps(listed, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"承認を記録した: {repo_key(root)}")
    return 0


LABEL = "com.iroha924.deep-latest"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
LOCK = SUPPORT / "run.lock"
STALE_DAYS = 7


def last_run_at(runs: Path | None = None) -> datetime | None:
    stamps = []
    for path in ((runs or RUNS).glob("*/state.json") if (runs or RUNS).is_dir() else []):
        try:
            stamps.append(datetime.fromisoformat(json.loads(path.read_text(encoding="utf-8")).get("updated_at", "")))
        except ValueError:
            continue
    return max(stamps) if stamps else None


def status() -> int:
    runs = sorted(RUNS.glob("*/state.json"), key=lambda p: p.stat().st_mtime) if RUNS.is_dir() else []
    last = last_run_at()
    print(f"最後の実行: {last.isoformat() if last else 'まだ無い'}")
    if last and datetime.now(timezone.utc) - last > timedelta(days=STALE_DAYS):
        print(f"✗ {STALE_DAYS} 日より前。launchd が動いていないかもしれない（launchctl print gui/{os.getuid()}/{LABEL}）")
    print(f"launchd: {'登録あり' if PLIST.is_file() else '登録なし'}（{PLIST}）")
    for path in runs[-10:]:
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"{data['run_id']}: {', '.join(data['done'])}（{data.get('updated_at', '')}）")
    return 0


def projects() -> list[Path]:
    return [Path(p) for p in json.loads(PROJECTS.read_text(encoding="utf-8"))] if PROJECTS.is_file() else []


def run_all(today: str) -> int:
    """digest を先に作り、登録したプロジェクトを 1 件ずつ監査する。1 件の失敗でほかを止めない。"""
    import fcntl
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            notify("もう動いている", "前の実行が終わっていないので、今回は何もしない")
            return 0
        last = last_run_at()
        if last and datetime.now(timezone.utc) - last > timedelta(days=STALE_DAYS + 1):
            notify("しばらく動いていなかった", f"前の実行は {last.date().isoformat()}。取りこぼしは次の digest で拾う")
        try:
            failures = verify_isolation()
        except (IsolationError, OSError, subprocess.SubprocessError) as error:
            failures = [type(error).__name__]
        if failures:
            notify("隔離が効いていない", "層 1 を動かさずに止めた。verify-isolation で確かめる")
            return 1
        code = run_digest(today)
        if code == 1:
            # digest の公開まで届かなかった。監査は今週の digest を読んでからにする（次の時に続きから）。
            return 1
        codes = [code]
        for repo in projects():
            try:
                codes.append(run_one(repo, today))
            except Exception as error:  # 1 件の失敗（clone を動かした、消したなど）でほかのプロジェクトを止めない
                notify("監査が始められない", f"{repo.name}: {type(error).__name__}")
                log(f"{repo}: {error}")
                codes.append(1)
        return combine(codes)


def combine(codes: list[int]) -> int:
    """続きから回すもの（1・2）が 1 つでもあれば、それを返す（3 で週を終えて、ほかの再開を打ち切らない）。"""
    for code in (1, 2, 3):
        if code in codes:
            return code
    return 0


JST = timezone(timedelta(hours=9))


def week_start(now: datetime) -> datetime:
    """その日本時間の週の月曜 9:00。"""
    local = now.astimezone(JST)
    monday = (local - timedelta(days=local.weekday())).replace(hour=9, minute=0, second=0, microsecond=0)
    return monday if local >= monday else monday - timedelta(days=7)


WEEK_ATTEMPTS = 6


def week_file(now: datetime, runs: Path | None = None) -> Path:
    return (runs or RUNS) / "weeks" / f"{week_start(now).date().isoformat()}.json"


def due(now: datetime, runs: Path | None = None) -> bool:
    """日本時間の月曜 9:00 を過ぎていて、その週の全部（digest・CI・登録したプロジェクトの監査）がまだ終わっていなければ回す。
    失敗が続く週は WEEK_ATTEMPTS 回で諦める（毎時の通知を続けない）。"""
    path = week_file(now, runs)
    if not path.is_file():
        return True
    data = json.loads(path.read_text(encoding="utf-8"))
    return not data.get("done") and data.get("attempts", 0) < WEEK_ATTEMPTS


def mark_week(now: datetime, done: bool, runs: Path | None = None) -> None:
    path = week_file(now, runs)
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"attempts": 0}
    data["attempts"] = data.get("attempts", 0) + 1
    data["done"] = done
    write_json(path, data)


def mark_week_done(now: datetime, runs: Path | None = None) -> None:
    mark_week(now, True, runs)


def launchd_plist() -> dict:
    """launchd は最小限の環境変数で動くので、gh・claude・node・npm の場所をここで調べて書く。"""
    dirs = [str(Path(shutil.which(x)).parent) for x in ("gh", "claude", "node", "npm", "git") if shutil.which(x)]
    path = ":".join(dict.fromkeys(dirs + ["/usr/bin", "/bin", "/usr/sbin", "/sbin"]))
    LOGS.mkdir(parents=True, exist_ok=True)
    return {
        "Label": LABEL,
        "ProgramArguments": ["/usr/bin/python3", str(HERE / "routine.py"), "run"],
        # 1 時間ごとに起こし、日本時間の月曜 9:00 を過ぎてその週の実行がまだなら回す（due()）。PC のタイムゾーンや、
        # 月曜に眠っていた週にも、日本時間で追いかけるため。
        "StartInterval": 3600,
        "WorkingDirectory": str(HERE),
        "EnvironmentVariables": {"PATH": path, "LANG": "ja_JP.UTF-8"},
        "StandardOutPath": str(LOGS / "launchd.log"),
        "StandardErrorPath": str(LOGS / "launchd.log"),
        "ProcessType": "Background",
    }


def install_launchd() -> int:
    import plistlib
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
    PLIST.write_bytes(plistlib.dumps(launchd_plist()))
    done = subprocess.run(["launchctl", "bootstrap", domain, str(PLIST)], capture_output=True)
    if done.returncode != 0:
        print("launchctl bootstrap が失敗した: " + done.stderr.decode("utf-8", "replace").strip(), file=sys.stderr)
        return 1
    print(f"登録した: {PLIST}（1 時間ごとに起こし、日本時間の月曜 9:00 を過ぎてその週が終わっていなければ回す）")
    return 0


def uninstall_launchd() -> int:
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
    if PLIST.exists():
        PLIST.unlink()
    print("解除した")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    sub.add_parser("run")
    sub.add_parser("install-launchd")
    sub.add_parser("uninstall-launchd")
    reg = sub.add_parser("register")
    reg.add_argument("repo", type=Path)
    sub.add_parser("verify-isolation")
    rd = sub.add_parser("run-digest")
    rd.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ro = sub.add_parser("run-one")
    ro.add_argument("repo", type=Path)
    ro.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    co = sub.add_parser("check-only")
    co.add_argument("run_id")
    args = parser.parse_args()
    try:
        if args.command == "status":
            return status()
        if args.command == "run":
            now = datetime.now(timezone.utc)
            if not due(now):
                return 0
            code = run_all(week_start(now).strftime("%Y-%m-%d"))
            # 0（全部できた）と 3（検査で止めた。持ち主が見るまで変わらない）はその週を終える。1・2 は次の時に続きから。
            mark_week(now, code in (0, 3))
            if not due(now) and code not in (0, 3):
                notify("今週はあきらめた", f"{WEEK_ATTEMPTS} 回続けて終わらなかった。status と routine.log を確かめる")
            return code
        if args.command == "install-launchd":
            return install_launchd()
        if args.command == "uninstall-launchd":
            return uninstall_launchd()
        if args.command == "register":
            return register(args.repo)
        if args.command == "run-digest":
            failures = verify_isolation()
            if failures:
                notify("隔離が効いていない", "層 1 を動かさずに止めた。verify-isolation で確かめる")
                return 1
            return run_digest(args.date)
        if args.command == "run-one":
            if verify_isolation():
                notify("隔離が効いていない", "層 1 を動かさずに止めた。verify-isolation で確かめる")
                return 1
            return run_one(args.repo, args.date)
        if args.command == "check-only":
            return check_only(args.run_id)
        if args.command == "verify-isolation":
            failures = verify_isolation()
            for line in failures:
                print("✗ " + line)
            print("✓ 隔離とサブスクの認証を確かめた" if not failures else "✗ 隔離が効いていない。層 1 を動かさない")
            return 0 if not failures else 1
    except (store.StoreError, result.ResultError, IsolationError) as error:
        print(f"routine.py: {error}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
