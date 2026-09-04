// dev は zellij を 3 ペイン（claude / codex-talk / shell）で開く開発ランチャ。
//
//	dev                       新しい session を立てる。名前は <project>-<id> で自動採番
//	dev list [--all]          session 一覧。既定は今の workspace だけ
//	dev rename [old] <new>    表示名を変える。old を省くと選択
//	dev resume [name]         再開。name を省くと選択
//	dev rm [name] [--keep-log] [--force]
//	dev log [name]            会話ログを読む
//	dev prune [--all] [--logs]  動いていない dev session を片付ける
//
// session を抜けるだけ（zellij の detach、Alt e）なら session は残る。
// 普段の開発はそれでよく、rm は本当に捨てるときだけ使う。
//
// broker は触らない。Codex の常駐プロセスは companion plugin の持ち物で、job state にも
// broker 生成にもプロセス間 lock が無い。ここから殺すと他 session の実行中 turn を壊す。
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

const usage = `dev                         start a new session
dev list [--all]            list sessions
dev rename [old] <new>      change the display name
dev resume [name]           reattach
dev rm [name] [--keep-log] [--force]
dev log [name]              read the conversation log
dev prune [--all] [--logs]  clean up dead sessions`

var (
	cwd string
	ws  string
)

func fail(format string, a ...any) int {
	fmt.Fprintf(os.Stderr, format+"\n", a...)
	return 1
}

func notFound(name string) string {
	if name != "" {
		return fmt.Sprintf("no session named %q\n"+
			"  dev list        sessions in this workspace\n"+
			"  dev list --all  every workspace", name)
	}
	return "no sessions in this workspace\n" +
		"  dev             create one\n" +
		"  dev list --all  look at other workspaces"
}

// pick は名前があれば引き、無ければ選ばせる。直近を黙って掴むと、
// 意図と違う session を resume/rm したことに気付けない。
func pick(rows []Session, name, title string) *Session {
	if name != "" {
		return find(rows, name)
	}
	return choose(mine(rows, ws), ws, title)
}

func cmdList(all bool) int {
	rows := loadAll()
	if !all {
		rows = mine(rows, ws)
	}
	if len(rows) == 0 {
		if all {
			fmt.Println("no sessions. run dev to create one")
		} else {
			fmt.Println("no sessions in this workspace\n  dev             create one here\n  dev list --all  look at other workspaces")
		}
		return 0
	}
	fmt.Println(styHint.Render(ws))
	for _, s := range rows {
		fmt.Println("  " + rowText(s, ws, false))
	}
	return 0
}

func cmdResume(name string) int {
	rows := loadAll()
	t := pick(rows, name, "Resume which session?")
	if t == nil {
		return fail("%s", notFound(name))
	}
	if !t.Alive {
		return fail("%s is not running\n  dev list   show state\n  dev prune  clean up", t.ZellijName)
	}
	t.touch()
	return execZellij("attach", t.ZellijName)
}

func cmdRename(old, name string) int {
	rows := loadAll()
	t := pick(rows, old, "Rename which session?")
	if t == nil {
		return fail("%s", notFound(old))
	}
	if !t.Alive {
		return fail("only a running session can be renamed. open it first:\n  dev resume %s", t.ZellijName)
	}
	// 表示名だけ変える。ログは動かさない。running な pane の CODEX_TALK_LOG は
	// 旧パスのままなので、ファイルを動かすと次の書き込みが旧パスを再生成する。
	newName := fmt.Sprintf("%s-%s-%s", sanitize(filepath.Base(t.WorkspaceRoot)), sanitize(name), t.ID)
	if out, err := zellij("--session", t.ZellijName, "action", "rename-session", newName); err != nil {
		return fail("rename failed: %s", strings.TrimSpace(out))
	}
	t.ZellijName = newName
	_ = t.save()
	fmt.Println("renamed to " + newName)
	return 0
}

func cmdRm(name string, keepLog, force bool) int {
	rows := loadAll()
	t := pick(rows, name, "Delete which session?")
	if t == nil {
		return fail("%s", notFound(name))
	}
	if t.Alive && !force {
		// 作業中の session を1打鍵で消せると危ないので、明示を要求する。
		return fail("%s is running. to delete it:\n  dev rm %s --force\n"+
			"to just leave it, detach with Alt e", t.ZellijName, t.ZellijName)
	}
	_, _ = zellij("kill-session", t.ZellijName)
	_, _ = zellij("delete-session", t.ZellijName)
	fmt.Println("deleted " + t.ZellijName)
	if keepLog {
		fmt.Println("kept " + filepath.Join(t.Dir, "conversation.log"))
		_ = os.Remove(filepath.Join(t.Dir, "meta.json"))
		_ = os.Remove(filepath.Join(t.Dir, "thread.json"))
	} else {
		_ = os.RemoveAll(t.Dir)
	}
	return 0
}

func cmdLog(name string) int {
	t := pick(loadAll(), name, "Show log for which session?")
	if t == nil {
		return fail("%s", notFound(name))
	}
	body, err := os.ReadFile(filepath.Join(t.Dir, "conversation.log"))
	if err != nil || len(body) == 0 {
		fmt.Printf("%s has no conversation yet\n", t.ZellijName)
		return 0
	}
	// パイプへ流すときはページャを出さない（dev log | grep が壊れる）。
	if fi, err := os.Stdout.Stat(); err == nil && fi.Mode()&os.ModeCharDevice == 0 {
		os.Stdout.Write(body)
		return 0
	}
	pageLog(t.ZellijName, string(body))
	return 0
}

func cmdPrune(all, dropLogs bool) int {
	rows := loadAll()
	if !all {
		rows = mine(rows, ws)
	}
	n := 0
	for _, s := range rows {
		if s.Alive {
			continue
		}
		if s.Known {
			_, _ = zellij("delete-session", s.ZellijName)
		}
		if dropLogs {
			_ = os.RemoveAll(s.Dir)
		} else {
			_ = os.Remove(filepath.Join(s.Dir, "meta.json"))
		}
		fmt.Println("pruned " + s.ZellijName)
		n++
	}
	if n == 0 {
		fmt.Println("nothing to prune")
		return 0
	}
	tail := "logs kept (dev prune --logs to drop them)"
	if dropLogs {
		tail = "logs dropped"
	}
	fmt.Printf("pruned %d, %s\n", n, tail)
	return 0
}

func cmdStart() int {
	// zellij の中から叩くと入れ子の session ができて操作が混乱する。
	if os.Getenv("ZELLIJ") != "" {
		return fail("already inside zellij (session: %s). refusing to nest",
			os.Getenv("ZELLIJ_SESSION_NAME"))
	}
	rows := loadAll()
	taken := map[string]bool{}
	for _, s := range rows {
		taken[s.ID] = true
	}
	for name := range liveSessions() {
		taken[name] = true
	}
	id := newID(taken)
	name := fmt.Sprintf("%s-%s", sanitize(filepath.Base(ws)), id)

	now := time.Now().Unix()
	s := Session{
		ID: id, ZellijName: name, WorkspaceRoot: ws, Cwd: cwd,
		CreatedAt: now, LastSelectedAt: now,
		Dir: filepath.Join(root(), id),
	}
	if err := s.save(); err != nil {
		return fail("cannot write registry: %v", err)
	}

	// dev で立てた開発は必ず Claude + Codex の協働にする。
	// SessionStart hook がこの変数を見て、Claude 側へ協働モードを注入する。
	os.Setenv("CLAUDE_CODEX_PAIR", "1")
	// 会話ログと thread state は id 配下に固定する。rename しても動かない。
	os.Setenv("CODEX_TALK_LOG", filepath.Join(s.Dir, "conversation.log"))
	os.Setenv("CODEX_TALK_STATE", filepath.Join(s.Dir, "thread.json"))
	// companion はこの env があると --resume-last の対象を「この session の job」へ絞る。
	// 無いとリポジトリ全体の直前を拾い、並列 session どうしで継続先が乗り換わる。
	os.Setenv("CODEX_COMPANION_SESSION_ID", id)
	_ = os.WriteFile(filepath.Join(s.Dir, "conversation.log"), nil, 0o644)

	// --session と --layout の併用は「既存 session へタブ追加」の意味になる（--layout のヘルプ）。
	// 名前付きで新規に作るのは options サブコマンドの方。
	return execZellij("--layout", "dev", "options", "--session-name", name, "--attach-to-session", "true")
}

func execZellij(args ...string) int {
	bin, err := exec.LookPath("zellij")
	if err != nil {
		return fail("zellij not found\n  brew install zellij")
	}
	argv := append([]string{"zellij"}, args...)
	if err := syscall.Exec(bin, argv, os.Environ()); err != nil {
		return fail("cannot exec zellij: %v", err)
	}
	return 0
}

func main() {
	cwd, _ = os.Getwd()
	ws = workspaceRoot(cwd)

	if _, err := exec.LookPath("zellij"); err != nil {
		os.Exit(fail("zellij not found\n  brew install zellij"))
	}

	args := os.Args[1:]
	if len(args) == 0 {
		os.Exit(cmdStart())
	}

	sub, rest := args[0], args[1:]
	var flags, pos []string
	for _, a := range rest {
		if strings.HasPrefix(a, "--") {
			flags = append(flags, a)
		} else {
			pos = append(pos, a)
		}
	}
	has := func(f string) bool {
		for _, x := range flags {
			if x == f {
				return true
			}
		}
		return false
	}
	at := func(i int) string {
		if i < len(pos) {
			return pos[i]
		}
		return ""
	}

	switch sub {
	case "list":
		os.Exit(cmdList(has("--all")))
	case "resume":
		os.Exit(cmdResume(at(0)))
	case "log":
		os.Exit(cmdLog(at(0)))
	case "prune":
		os.Exit(cmdPrune(has("--all"), has("--logs")))
	case "rename":
		old, name := "", ""
		switch len(pos) {
		case 0:
			name = ask("New name", "review")
			if name == "" {
				os.Exit(0)
			}
		case 1:
			name = pos[0]
		default:
			old, name = pos[0], pos[1]
		}
		os.Exit(cmdRename(old, name))
	case "rm":
		os.Exit(cmdRm(at(0), has("--keep-log"), has("--force")))
	default:
		os.Exit(fail("unknown subcommand: %s\n\n%s", sub, usage))
	}
}
