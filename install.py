#!/usr/bin/env python3
"""設定を ~/.claude、~/.codex、~/.agents へデプロイする。

~/.claude が無い PC（Codex だけの PC）では Claude 分を飛ばし、Codex 分だけを配る。

新しい PC では clone 後にこれを 1 回叩けばよい。何度実行しても安全。

CLAUDE.md、rules/、Codex の agent 定義を実ファイルとしてデプロイし、残りは symlink にする。
Cowork セッションは working directory の外を指す symlink の ~/.claude/CLAUDE.md と
~/.claude/rules/ をスキップし、Codex は symlink の agent 定義を拒否する。

デプロイした CLAUDE.md と rules/ は生成物であって編集元ではない。~/.claude 側を編集しても
git に入らず、次のデプロイで消える。manifest の hash で検出して停止する。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent
SRC = REPO / "claude"
HOME = Path.home()
DST = HOME / ".claude"
MANIFEST = DST / ".hir4ta-manifest.json"
CODEX_DST = HOME / ".codex"
CODEX_AGENT_SRC = REPO / "codex" / "agents"
CODEX_AGENT_DST = CODEX_DST / "agents"
CODEX_AGENT_MANIFEST = CODEX_DST / ".hir4ta-agents-manifest.json"
CODEX_RULE_SRC = REPO / "codex" / "rules"
CODEX_RULE_DST = CODEX_DST / "rules"
CODEX_RULE_MANIFEST = CODEX_DST / ".hir4ta-rules-manifest.json"
AGENTS_SKILL_DST = HOME / ".agents" / "skills"
MOD_SRC = REPO / "mods"
# settings.json の CLAUDE_CODE_PLUGIN_DIRS がここを指す。clone の場所を設定へ書かないために、ここへ張る。
MOD_DST = DST / "hir4ta-mods"
# 配る先に元からあった、このリポジトリのものでないものの退避先。配る先と同じディレクトリに
# 置くと、スキルのディレクトリとしてホストに読まれうるので分ける。
BACKUP_ROOT = HOME / ".hir4ta-backup"
# 1 回の実行で使う退避先。最初の退避で作る。
backup_run_dir: Path | None = None

# 実ファイルでデプロイするもの。Cowork が symlink を拒否する 2 つだけに絞る。
# skills は公式に live reload を持つので symlink のままにする価値がある。
MATERIALIZED = ("CLAUDE.md", "rules")
SYMLINKED = ("settings.json", "statusline.py")

# 生成物に残った import。`@path` を解決するのはデプロイ先を読む Claude Code で、Cowork は
# user scope から作業ディレクトリ外へ解決する import をスキップする。入口を塞ぐより、
# 出口に 1 つも残っていないことを見るほうが確実である。
#
# 公式の import はスラッシュを含まない名前（`@README`）も、行の途中も受け付ける一方、
# コードスパンとフェンスの中は飛ばす。同じ範囲を見ないと、見逃すか誤検知するかのどちらかになる。
CODE_FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
CODE_SPAN = re.compile(r"`[^`\n]*`")
LEFTOVER_IMPORT = re.compile(r"(?:^|\s)@\S+", re.MULTILINE)


def leftover_imports(text: str) -> list[str]:
    return LEFTOVER_IMPORT.findall(CODE_SPAN.sub("", CODE_FENCE.sub("", text)))


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(HOME))
    except ValueError:
        return str(path)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ours(path: Path) -> bool:
    """symlink の参照先がこのリポジトリの中か。文字列の包含で見ると、名前の始まりが同じ別の clone も当たる。"""
    target = Path(os.readlink(path))
    if not target.is_absolute():
        target = path.parent / target
    target = Path(os.path.normpath(target))
    return target == REPO or REPO in target.parents


def backup(path: Path) -> None:
    """path を BACKUP_ROOT の下へ移す。symlink はリンクそのものを移し、参照先には触らない。"""
    global backup_run_dir
    if backup_run_dir is None:
        stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
        candidate, n = BACKUP_ROOT / stamp, 1
        while True:
            try:
                candidate.mkdir(parents=True)
                break
            except FileExistsError:
                n += 1
                candidate = BACKUP_ROOT / f"{stamp}-{n}"
        backup_run_dir = candidate
    try:
        relative = path.relative_to(HOME)
    except ValueError:
        relative = Path(*path.parts[1:])
    destination, n = backup_run_dir / relative, 1
    while destination.exists() or destination.is_symlink():
        n += 1
        destination = backup_run_dir / f"{relative}-{n}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(destination))
    print(f"  退避 : {rel(path)} -> {destination}")


def link(src: Path, dst: Path) -> None:
    """dst -> src の symlink を張る。このリポジトリを指す既存のリンクは張り直し、それ以外は退避する。"""
    if dst.is_symlink():
        if dst.readlink() == src:
            return
        if ours(dst):
            dst.unlink()
        else:
            backup(dst)
    elif dst.exists():
        backup(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.symlink_to(src)
    print(f"  link : {rel(dst)}")


def render_claude_md() -> str:
    """デプロイする ~/.claude/CLAUDE.md の中身をそのまま返す。

    常時ロード量を測る検査が同じ文字列を数えられるように、生成をここ 1 箇所に置く。
    ヘッダへ絶対パスを埋めないのは、埋めると byte 数が checkout 先のパス長で変わり、
    実測ちょうどに置いた上限がパスの長い PC でだけ全 commit を落とすからである。
    """
    header = (
        "<!-- 生成物。編集元は設定リポジトリの claude/CLAUDE.md。"
        "ここを編集しても git に入らず、次の install.py で消える。 -->\n\n"
    )
    body = header + (SRC / "CLAUDE.md").read_text()
    leftover = leftover_imports(body)
    if leftover:
        raise SystemExit(f"import が生成物に残っている（Cowork は解決しない）: {leftover}")
    return body


def load_manifest() -> dict[str, str]:
    if not MANIFEST.is_file():
        return {}
    try:
        return json.loads(MANIFEST.read_text()).get("deployed", {})
    except (json.JSONDecodeError, OSError):
        return {}


def check_local_edits(manifest: dict[str, str]) -> list[str]:
    """デプロイ後に書き換えられた生成物を挙げる。上書きは黙って消すことになるので止める。"""
    edited = []
    for name, recorded in manifest.items():
        current = DST / name
        if current.is_symlink() or not current.is_file():
            continue
        if digest(current) != recorded:
            edited.append(name)
    return edited


def drift() -> list[str]:
    """デプロイ済みの CLAUDE.md と rules のうち、いま配れば書く内容と違うものの名前。読むだけで、何も書かない。"""
    out: list[str] = []
    claude_md = DST / "CLAUDE.md"
    if not claude_md.is_file() or claude_md.read_bytes() != render_claude_md().encode():
        out.append("CLAUDE.md")
    for rule in sorted((SRC / "rules").glob("*.md")):
        dest = DST / "rules" / rule.name
        if not dest.is_file() or dest.read_bytes() != rule.read_bytes():
            out.append(f"rules/{rule.name}")
    return out


def materialize(force: bool) -> dict[str, str]:
    """CLAUDE.md と rules/ を実ファイルとしてデプロイし、新しい manifest を返す。"""
    manifest = load_manifest()
    edited = check_local_edits(manifest)
    if edited and not force:
        print("デプロイ先が編集されている。上書きすると失われるので中止した:", file=sys.stderr)
        for name in edited:
            print(f"  {rel(DST / name)}", file=sys.stderr)
        print(
            "\n編集元は "
            f"{rel(SRC)} 側にある。編集をそちらへ移してから再実行するか、"
            "捨ててよいなら --force を付ける。",
            file=sys.stderr,
        )
        raise SystemExit(1)

    new_manifest: dict[str, str] = {}

    # 配る先に元からあった、このリポジトリのものでないもの（manifest に記録が無い実ファイル、
    # 外を指す symlink）は、上書きの前に退避し、消さない。
    def clear_for(path: Path, wanted: bytes) -> None:
        if path.is_symlink():
            if ours(path):
                path.unlink()
            else:
                backup(path)
        elif path.exists() and str(path.relative_to(DST)) not in manifest and path.read_bytes() != wanted:
            backup(path)

    # CLAUDE.md: 実ファイルで置く。symlink だと Cowork が丸ごと落とす。
    claude_md = DST / "CLAUDE.md"
    rendered = render_claude_md()
    clear_for(claude_md, rendered.encode())
    claude_md.write_bytes(rendered.encode())
    new_manifest["CLAUDE.md"] = digest(claude_md)
    print(f"  デプロイ : {rel(claude_md)}")

    # rules/: 実ディレクトリで置く。配布元から消えた rule は、自分が置いた（記録がある）実ファイルだけ消す。
    rules_dst = DST / "rules"
    if rules_dst.is_symlink():
        if ours(rules_dst):
            rules_dst.unlink()
        else:
            backup(rules_dst)
    rules_dst.mkdir(parents=True, exist_ok=True)

    sources = {p.name: p for p in (SRC / "rules").glob("*.md")}
    for stale in rules_dst.glob("*.md"):
        if stale.name in sources or stale.is_symlink() or f"rules/{stale.name}" not in manifest:
            continue
        stale.unlink()
        print(f"  削除 : {rel(stale)}（編集元から消えている）")

    for name, rule in sorted(sources.items()):
        dest = rules_dst / name
        clear_for(dest, rule.read_bytes())
        shutil.copyfile(rule, dest)
        new_manifest[f"rules/{name}"] = digest(dest)
    print(f"  デプロイ : {rel(rules_dst)}/ （{len(sources)} 件）")

    MANIFEST.write_text(json.dumps({"deployed": new_manifest}, ensure_ascii=False, indent=2) + "\n")
    return new_manifest


def load_codex_manifest(manifest: Path, suffix: str, label: str) -> dict[str, str]:
    if not manifest.is_file():
        return {}
    try:
        deployed = json.loads(manifest.read_text()).get("deployed", {})
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(deployed, dict):
        raise SystemExit(f"Codex {label} manifest の形式が不正: {manifest}")
    for name, recorded in deployed.items():
        valid_name = (
            isinstance(name, str)
            and Path(name).name == name
            and "/" not in name
            and "\\" not in name
            and name.endswith(suffix)
        )
        valid_digest = isinstance(recorded, str) and re.fullmatch(r"[0-9a-f]{64}", recorded)
        if not valid_name or not valid_digest:
            raise SystemExit(f"Codex {label} manifest の項目が不正: {name!r}")
    return deployed


def materialize_codex_agents(force: bool) -> None:
    """Codex の agent 定義を実ファイルでデプロイする。"""
    materialize_codex(CODEX_AGENT_SRC, CODEX_AGENT_DST, CODEX_AGENT_MANIFEST, ".toml", "agent", force)


def materialize_codex_rules(force: bool) -> None:
    """Codex の rules を実ファイルでデプロイする。symlink の .rules は読まれない。"""
    materialize_codex(CODEX_RULE_SRC, CODEX_RULE_DST, CODEX_RULE_MANIFEST, ".rules", "rule", force)


def materialize_codex(
    source_dir: Path, destination_dir: Path, manifest: Path, suffix: str, label: str, force: bool
) -> None:
    destination_dir.mkdir(parents=True, exist_ok=True)
    previous = load_codex_manifest(manifest, suffix, label)
    sources = {path.name: path for path in source_dir.glob(f"*{suffix}")}

    edited = []
    for name, recorded in previous.items():
        destination = destination_dir / name
        if destination.is_file() and not destination.is_symlink():
            if digest(destination) != recorded:
                edited.append(name)
    if edited and not force:
        print(f"Codex {label} のデプロイ先が編集されている。上書きすると失われるので中止した:", file=sys.stderr)
        for name in edited:
            print(f"  {rel(destination_dir / name)}", file=sys.stderr)
        print(
            "\n編集元は "
            f"{rel(source_dir)} 側にある。編集をそちらへ移してから再実行するか、"
            "捨ててよいなら --force を付ける。",
            file=sys.stderr,
        )
        raise SystemExit(1)

    # 配布元から消えたものは、自分が置いた実ファイルか、このリポジトリを指すリンクだけ消す。
    # 記録の後で外へのリンクに置き換わったものは残し、次の manifest から外す。
    for name in sorted(previous.keys() - sources.keys()):
        destination = destination_dir / name
        if destination.is_symlink() and not ours(destination):
            continue
        if destination.is_symlink() or destination.exists():
            destination.unlink()
            print(f"  削除 : {rel(destination)}（編集元から消えている）")

    deployed: dict[str, str] = {}
    for name, source in sorted(sources.items()):
        destination = destination_dir / name
        if destination.is_symlink():
            if ours(destination):
                destination.unlink()
            else:
                backup(destination)
        elif destination.exists() and name not in previous and digest(destination) != digest(source):
            backup(destination)
        shutil.copyfile(source, destination)
        deployed[name] = digest(destination)

    manifest.write_text(
        json.dumps({"deployed": deployed}, ensure_ascii=False, indent=2) + "\n"
    )
    print(f"  デプロイ : {rel(destination_dir)}/ （{len(deployed)} 件）")


def install_git_hooks() -> None:
    """core.hooksPath をリポジトリ内へ向け、pull/checkout 後に再デプロイさせる。

    .git/hooks は git 管理外なので clone 直後には存在しない。core.hooksPath を
    install.py 自身が設定することで、この 1 回を bootstrap にする。

    pre-commit だけはデプロイではなく検査を走らせる。post-* は commit の後なので、
    不変条件が消えた規範をそのままデプロイしてしまう。止められる位置はここだけである。
    """
    hooks_dir = REPO / "githooks"
    # 会社や他のツールが置いた core.hooksPath（global を含む）は変えない。変えると、その hook が止まる。
    current = subprocess.run(
        ["git", "-C", str(REPO), "config", "--get", "core.hooksPath"], capture_output=True, text=True
    ).stdout.strip()
    if current not in ("", "githooks", str(hooks_dir)):
        print(f"  hooks: core.hooksPath が {current} なので入れない（pull/commit 後の再デプロイと commit 前の検査は走らない）")
        return
    hooks_dir.mkdir(exist_ok=True)

    # post-checkout は第3引数が 1（branch 切替）のときだけ走らせる。
    # ファイル単位の checkout で毎回デプロイすると無駄が多い。
    # linked worktree では配らない。bisect や Claude の worktree で、切り出したコミットの設定が
    # 全体へ配られ、worktree を消すとリンクが壊れる。
    in_main_worktree = (
        '[ "$(git rev-parse --path-format=absolute --git-dir)" = '
        '"$(git rev-parse --path-format=absolute --git-common-dir)" ] || exit 0\n'
    )
    bodies = {
        "post-merge": "",
        "post-rewrite": "",
        "post-commit": "",
        "post-checkout": '[ "${3:-0}" = "1" ] || exit 0\n',
    }
    for name, guard in bodies.items():
        hook = hooks_dir / name
        hook.write_text(
            "#!/usr/bin/env bash\n"
            "# install.py が生成。設定を配り直す（実ファイルの再生成と、symlink の作成と片付け）。\n"
            "set -euo pipefail\n"
            f"{in_main_worktree}{guard}"
            'exec python3 "$(git rev-parse --show-toplevel)/install.py" --deploy-only\n'
        )
        hook.chmod(0o755)

    pre_commit = hooks_dir / "pre-commit"
    pre_commit.write_text(
        "#!/usr/bin/env bash\n"
        "# install.py が生成。規範の不変条件・常時ロード量・参照の実在を commit の前に見る。\n"
        "# 作業ツリーではなく index を書き出して検査する。作業ツリーを見ると、stage だけ壊して\n"
        "# 作業ツリーを戻した commit が通る。\n"
        "set -euo pipefail\n"
        'tmp="$(mktemp -d)"\n'
        'trap \'rm -rf "$tmp"\' EXIT\n'
        'git checkout-index -a --prefix="$tmp/"\n'
        'python3 "$tmp/tests/test_install.py"\n'
    )
    pre_commit.chmod(0o755)

    # 絶対パスにする。相対だと linked worktree では切り出したコミットの githooks/ が走り、
    # 上の判定を持たない過去の hook が配ってしまう。clone を動かしたら --unset して流し直す。
    subprocess.run(
        ["git", "-C", str(REPO), "config", "core.hooksPath", str(hooks_dir)],
        check=True,
    )
    print(f"  hooks: core.hooksPath -> {hooks_dir}（pull/checkout/commit 後に再デプロイ）")


def deploy_claude_links() -> None:
    for name in SYMLINKED:
        link(SRC / name, DST / name)

    # skills はディレクトリ単位ではなくスキル個別に張る。
    # ~/.claude/skills には Skills CLI（npx skills）で入れた外部スキルが同居するため、
    # ディレクトリごと置き換えるとそれを巻き込んでしまう。
    (DST / "skills").mkdir(parents=True, exist_ok=True)
    for skill in sorted(p for p in (SRC / "skills").iterdir() if p.is_dir()):
        link(skill, DST / "skills" / skill.name)

    # agents も個別に張る。mitos プラグインが配るレビュアーと同じ名前をここに置くと、
    # user 定義が同名のプラグイン定義を上書きしてプラグイン側が永久に効かなくなる。
    (DST / "agents").mkdir(parents=True, exist_ok=True)
    for agent in sorted((SRC / "agents").glob("*.md")):
        link(agent, DST / "agents" / agent.name)

    # 両ホスト共有のスキル。Codex 側へは deploy_codex_links が同じ実ファイルを張る。
    shared = REPO / "skills"
    if shared.is_dir():
        for skill in sorted(p for p in shared.iterdir() if p.is_dir()):
            link(skill, DST / "skills" / skill.name)

    # mod も 1 つずつ張る。Claude Code は読んだ mod のディレクトリへ型定義を書き出すので、実体はリポジトリ側に置く。
    if MOD_SRC.is_dir():
        MOD_DST.mkdir(parents=True, exist_ok=True)
        for mod in sorted(p for p in MOD_SRC.iterdir() if p.is_dir()):
            link(mod, MOD_DST / mod.name)

    (SRC / "statusline.py").chmod(0o755)


def deploy_codex_links(force: bool) -> None:
    # Codex が読むのは ~/.agents/skills であって $CODEX_HOME/skills ではない。
    # 公式に「follows the symlink target」と明記されているので symlink で足りる。
    # <https://learn.chatgpt.com/docs/build-skills>
    shared = REPO / "skills"
    if shared.is_dir():
        AGENTS_SKILL_DST.mkdir(parents=True, exist_ok=True)
        for skill in sorted(p for p in shared.iterdir() if p.is_dir()):
            link(skill, AGENTS_SKILL_DST / skill.name)

    # Codex 用の規範の AGENTS.md と、サブエージェントの定義と rules を配る。
    # config.toml は配らない — Codex 自身が marketplaces の last_updated などを
    # 書き換えるので、symlink にすると git が常に汚れる。
    if CODEX_DST.is_dir():
        print(f"リンク先: {REPO / 'AGENTS.md'}")
        link(REPO / "AGENTS.md", CODEX_DST / "AGENTS.md")
        materialize_codex_agents(force)
        materialize_codex_rules(force)
    else:
        print("  skip : ~/.codex が無いので Codex 分は張らない")


def deploy(force: bool) -> None:
    """git hook を除くデプロイの全部。--deploy-only と通常の実行が同じ判定で動く。"""
    if DST.is_dir():
        print(f"リンク先: {SRC}")
        deploy_claude_links()
        materialize(force)
    else:
        print("  skip : ~/.claude が無いので Claude 分は張らない")
    deploy_codex_links(force)
    prune_broken_links()


def prune_broken_links() -> None:
    """リポジトリから消えたものを指す壊れた symlink を掃除する。

    git は ~/.claude を触らないので、リポジトリ側でファイルを消しても矢印だけが残る。
    リンク先が REPO 配下のものだけを対象にする（外部インストールを巻き込まないため）。
    """
    for parent in (
        DST,
        DST / "agents",
        DST / "skills",
        MOD_DST,
        AGENTS_SKILL_DST,
        CODEX_DST,
        CODEX_AGENT_DST,
        HOME / ".local/bin",
    ):
        if not parent.is_dir():
            continue
        for entry in parent.iterdir():
            if not entry.is_symlink() or entry.exists():
                continue
            if ours(entry):
                entry.unlink()
                print(f"  削除 : {rel(entry)} (リンク先が存在しない)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--deploy-only",
        action="store_true",
        help="git hook の導入を除くデプロイを行う（git hook から呼ばれる）",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="デプロイ済みの CLAUDE.md と rules が編集元とずれていれば名前を出し、終了コード 1 で終わる。何も書かない",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="デプロイ先のローカル編集を捨てて上書きする",
    )
    args = parser.parse_args()

    if args.check:
        names = drift() if DST.is_dir() else []
        print("\n".join(names), end="\n" if names else "")
        raise SystemExit(1 if names else 0)

    # symlink の作成と掃除は --deploy-only でもやる。実ファイルのデプロイだけだと、pull で
    # 入ってきた新規スキルのリンクが張られず、改名前の壊れたリンクも残る。
    deploy(args.force)
    if args.deploy_only:
        return
    install_git_hooks()
    print("完了。Claude Code / Codex を再起動すると反映される。")


if __name__ == "__main__":
    main()
