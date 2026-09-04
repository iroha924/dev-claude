package main

// session registry。zellij の session 名は rename で変わり、ディレクトリ名は別 clone や
// worktree で衝突するので、不変の id を主キーにして ~/.claude/codex-talk/sessions/<id>/ へ持つ。

import (
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
)

type Session struct {
	ID             string `json:"-"`
	ZellijName     string `json:"zellij_name"`
	WorkspaceRoot  string `json:"workspace_root"`
	Cwd            string `json:"cwd"`
	CreatedAt      int64  `json:"created_at"`
	LastSelectedAt int64  `json:"last_selected_at"`

	Dir   string `json:"-"`
	Alive bool   `json:"-"`
	Known bool   `json:"-"` // zellij が名前を知っているか（EXITED も含む）
}

var nonName = regexp.MustCompile(`[^A-Za-z0-9_-]`)

func sanitize(s string) string {
	out := strings.Trim(nonName.ReplaceAllString(s, "-"), "-")
	if out == "" {
		return "dev"
	}
	return out
}

func root() string {
	home, _ := os.UserHomeDir()
	return filepath.Join(home, ".claude", "codex-talk", "sessions")
}

// workspaceRoot は運用単位。git の toplevel を realpath で取る。
// git-common-dir は使わない。同じ repository の worktree でもシェルも変更中のファイルも
// 別物で、worktree A から B の session を掴む方が危険。
func workspaceRoot(cwd string) string {
	out, err := exec.Command("git", "-C", cwd, "rev-parse", "--show-toplevel").Output()
	top := strings.TrimSpace(string(out))
	if err != nil || top == "" {
		top = cwd
	}
	if resolved, err := filepath.EvalSymlinks(top); err == nil {
		return resolved
	}
	return top
}

func zellij(args ...string) (string, error) {
	out, err := exec.Command("zellij", args...).CombinedOutput()
	return string(out), err
}

// liveSessions は zellij が知っている session 名 -> 生きているか。
func liveSessions() map[string]bool {
	out, _ := exec.Command("zellij", "list-sessions", "--no-formatting").Output()
	found := map[string]bool{}
	for _, line := range strings.Split(string(out), "\n") {
		fields := strings.Fields(line)
		if len(fields) == 0 {
			continue
		}
		found[fields[0]] = !strings.Contains(line, "EXITED")
	}
	return found
}

// loadAll は registry の全 session を、最後に選んだ順で返す。
func loadAll() []Session {
	live := liveSessions()
	entries, _ := os.ReadDir(root())
	var rows []Session
	for _, e := range entries {
		if !e.IsDir() {
			continue
		}
		dir := filepath.Join(root(), e.Name())
		raw, err := os.ReadFile(filepath.Join(dir, "meta.json"))
		if err != nil {
			continue
		}
		var s Session
		if json.Unmarshal(raw, &s) != nil {
			continue
		}
		s.ID = e.Name()
		s.Dir = dir
		s.Alive, s.Known = live[s.ZellijName], false
		if _, ok := live[s.ZellijName]; ok {
			s.Known = true
		}
		rows = append(rows, s)
	}
	sort.Slice(rows, func(i, j int) bool {
		return rows[i].LastSelectedAt > rows[j].LastSelectedAt
	})
	return rows
}

func mine(rows []Session, ws string) []Session {
	var out []Session
	for _, s := range rows {
		if s.WorkspaceRoot == ws {
			out = append(out, s)
		}
	}
	return out
}

func (s Session) save() error {
	if err := os.MkdirAll(s.Dir, 0o755); err != nil {
		return err
	}
	body, err := json.MarshalIndent(s, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(filepath.Join(s.Dir, "meta.json"), append(body, '\n'), 0o644)
}

// touch は最後に選んだ時刻を記録する。作成順だと、古い session を resume して使い続けても
// 「直近」が新しい方を指したままになる。
func (s *Session) touch() {
	s.LastSelectedAt = time.Now().Unix()
	_ = s.save()
}

// newID は短い id。長さで衝突を避けず、既存と照合して引き直す。
func newID(taken map[string]bool) string {
	buf := make([]byte, 3)
	for {
		_, _ = rand.Read(buf)
		id := hex.EncodeToString(buf)
		if !taken[id] {
			return id
		}
	}
}

// find は zellij 名でも id でも引ける。
func find(rows []Session, name string) *Session {
	for i := range rows {
		if rows[i].ZellijName == name || rows[i].ID == name {
			return &rows[i]
		}
	}
	for i := range rows {
		if strings.HasSuffix(rows[i].ZellijName, "-"+name) {
			return &rows[i]
		}
	}
	return nil
}
