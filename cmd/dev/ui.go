package main

// TUI。配色は statusline と同じ gruvbox に揃える。
// 選択は bubbles/list（フィルタとページングが標準で付く）、ログは viewport、
// 名前入力は textinput を使う。自前で書くと必ずどれかが欠ける。

import (
	"fmt"
	"io"
	"path/filepath"
	"time"

	"github.com/charmbracelet/bubbles/key"
	"github.com/charmbracelet/bubbles/list"
	"github.com/charmbracelet/bubbles/textinput"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

var (
	cAqua   = lipgloss.Color("#8ec07c")
	cGreen  = lipgloss.Color("#b8bb26")
	cGray   = lipgloss.Color("#928374")
	cDim    = lipgloss.Color("#7c6f64")
	cOrange = lipgloss.Color("#fe8019")
	cFg     = lipgloss.Color("#ebdbb2")
	cRed    = lipgloss.Color("#fb4934")

	styHint   = lipgloss.NewStyle().Foreground(cDim)
	styTitle  = lipgloss.NewStyle().Foreground(cFg).Bold(true).Padding(0, 1)
	styHere   = lipgloss.NewStyle().Foreground(cAqua)
	styOther  = lipgloss.NewStyle().Foreground(cDim)
	styAlive  = lipgloss.NewStyle().Foreground(cGreen)
	styDead   = lipgloss.NewStyle().Foreground(cGray)
	stySelOn  = lipgloss.NewStyle().Foreground(cOrange).Bold(true)
	styNormal = lipgloss.NewStyle().Foreground(cFg)
	styWarn   = lipgloss.NewStyle().Foreground(cRed)
)

// ago は最終利用からの経過。一覧で「どれが今の作業か」を一目で分かるようにする。
func ago(ts int64) string {
	if ts == 0 {
		return "-"
	}
	d := time.Since(time.Unix(ts, 0))
	switch {
	case d < time.Minute:
		return fmt.Sprintf("%ds", int(d.Seconds()))
	case d < time.Hour:
		return fmt.Sprintf("%dm", int(d.Minutes()))
	case d < 24*time.Hour:
		return fmt.Sprintf("%dh", int(d.Hours()))
	default:
		return fmt.Sprintf("%dd", int(d.Hours())/24)
	}
}

func badge(s Session) string {
	if s.Alive {
		return styAlive.Render("●")
	}
	if s.Known {
		return styDead.Render("○")
	}
	return styOther.Render("·")
}

func place(s Session, ws string) string {
	base := filepath.Base(s.WorkspaceRoot)
	if s.WorkspaceRoot == ws {
		return styHere.Render(base)
	}
	return styOther.Render(base)
}

// rowText は非 TUI（dev list）でも使う 1 行表現。
func rowText(s Session, ws string, _ bool) string {
	return fmt.Sprintf("%s %s %s  %s",
		badge(s), styNormal.Render(fmt.Sprintf("%-30s", s.ZellijName)),
		place(s, ws), styHint.Render(ago(s.LastSelectedAt)))
}

// item は bubbles/list へ session を載せるための薄い包み。
type item struct {
	s  Session
	ws string
}

// FilterValue は `/` で絞るときの対象。名前と workspace の両方で引きたい。
func (i item) FilterValue() string {
	return i.s.ZellijName + " " + filepath.Base(i.s.WorkspaceRoot)
}

type delegate struct{ ws string }

func (d delegate) Height() int                         { return 1 }
func (d delegate) Spacing() int                        { return 0 }
func (d delegate) Update(tea.Msg, *list.Model) tea.Cmd { return nil }
func (d delegate) Render(w io.Writer, m list.Model, index int, li list.Item) {
	it, ok := li.(item)
	if !ok {
		return
	}
	name := fmt.Sprintf("%-30s", it.s.ZellijName)
	cursor := "  "
	if index == m.Index() {
		cursor = stySelOn.Render("❯ ")
		name = stySelOn.Render(name)
	} else {
		name = styNormal.Render(name)
	}
	fmt.Fprintf(w, "%s%s %s %s  %s", cursor, badge(it.s), name,
		place(it.s, d.ws), styHint.Render(ago(it.s.LastSelectedAt)))
}

type pickerModel struct {
	list   list.Model
	chosen *Session
	quit   bool
}

func (m pickerModel) Init() tea.Cmd { return nil }

func (m pickerModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.list.SetSize(msg.Width, min(msg.Height-2, len(m.list.Items())+4))
		return m, nil
	case tea.KeyMsg:
		// フィルタ入力中は list に任せる。ここで q を拾うと絞り込めなくなる。
		if m.list.FilterState() == list.Filtering {
			break
		}
		switch msg.String() {
		case "ctrl+c", "q", "esc":
			m.quit = true
			return m, tea.Quit
		case "enter":
			if it, ok := m.list.SelectedItem().(item); ok {
				s := it.s
				m.chosen = &s
			}
			return m, tea.Quit
		}
	}
	var cmd tea.Cmd
	m.list, cmd = m.list.Update(msg)
	return m, cmd
}

func (m pickerModel) View() string { return m.list.View() }

// choose は矢印キーで選ばせる。1件なら即決。
func choose(rows []Session, ws, title string) *Session {
	if len(rows) == 0 {
		return nil
	}
	if len(rows) == 1 {
		return &rows[0]
	}
	items := make([]list.Item, 0, len(rows))
	for _, s := range rows {
		items = append(items, item{s: s, ws: ws})
	}
	l := list.New(items, delegate{ws: ws}, 0, 0)
	l.Title = title
	l.Styles.Title = styTitle
	l.SetShowStatusBar(false)
	l.SetFilteringEnabled(true)
	l.KeyMap.Quit = key.NewBinding(key.WithKeys("q", "esc"), key.WithHelp("q", "cancel"))
	l.AdditionalShortHelpKeys = func() []key.Binding {
		return []key.Binding{key.NewBinding(key.WithKeys("enter"), key.WithHelp("enter", "select"))}
	}

	out, err := tea.NewProgram(pickerModel{list: l}, tea.WithAltScreen()).Run()
	if err != nil {
		return nil
	}
	final, ok := out.(pickerModel)
	if !ok || final.quit {
		return nil
	}
	return final.chosen
}

// pagerModel は会話ログを viewport で読む。cat だと長い議論を追えない。
type pagerModel struct {
	vp    viewport.Model
	title string
	ready bool
	body  string
}

func (m pagerModel) Init() tea.Cmd { return nil }

func (m pagerModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		h := msg.Height - 2
		if !m.ready {
			m.vp = viewport.New(msg.Width, h)
			m.vp.SetContent(m.body)
			m.vp.GotoBottom() // 会話は末尾が最新
			m.ready = true
		} else {
			m.vp.Width, m.vp.Height = msg.Width, h
		}
	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "q", "esc":
			return m, tea.Quit
		case "g":
			m.vp.GotoTop()
		case "G":
			m.vp.GotoBottom()
		}
	}
	var cmd tea.Cmd
	m.vp, cmd = m.vp.Update(msg)
	return m, cmd
}

func (m pagerModel) View() string {
	if !m.ready {
		return "..."
	}
	head := styTitle.Render(m.title)
	foot := styHint.Render(fmt.Sprintf(" %3.f%%  ↑↓ scroll  g/G top/bottom  q close", m.vp.ScrollPercent()*100))
	return head + "\n" + m.vp.View() + "\n" + foot
}

func pageLog(title, body string) {
	_, _ = tea.NewProgram(pagerModel{title: title, body: body}, tea.WithAltScreen(), tea.WithMouseCellMotion()).Run()
}

// askModel は rename の新しい名前を対話で受け取る。
type askModel struct {
	in     textinput.Model
	prompt string
	value  string
	quit   bool
}

func (m askModel) Init() tea.Cmd { return textinput.Blink }

func (m askModel) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	if k, ok := msg.(tea.KeyMsg); ok {
		switch k.String() {
		case "ctrl+c", "esc":
			m.quit = true
			return m, tea.Quit
		case "enter":
			m.value = m.in.Value()
			return m, tea.Quit
		}
	}
	var cmd tea.Cmd
	m.in, cmd = m.in.Update(msg)
	return m, cmd
}

func (m askModel) View() string {
	return fmt.Sprintf("%s\n\n%s\n\n%s", styTitle.Render(m.prompt), m.in.View(),
		styHint.Render("enter confirm  esc cancel"))
}

func ask(prompt, placeholder string) string {
	in := textinput.New()
	in.Placeholder = placeholder
	in.Focus()
	in.CharLimit = 40
	in.Width = 40
	out, err := tea.NewProgram(askModel{in: in, prompt: prompt}).Run()
	if err != nil {
		return ""
	}
	final, ok := out.(askModel)
	if !ok || final.quit {
		return ""
	}
	return final.value
}
