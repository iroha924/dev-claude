// lifecycle 型のコンパイラ。ものが取りうる状態と、状態を移す出来事を描く。
//
// 他の型と違い、**ノードは「いる場所」であって「する仕事」ではない**。
// ラベルは名詞（`承認待ち`）で、動詞は遷移の側に置く（`承認された`）。
//
// この型に固有の検証は 2 つ。どちらも「図は通るが嘘になる」種類のもの:
//   - failure から活性状態へ戻る遷移が無ければ、復帰できるつもりの状態が終端になっている
//   - terminal から出ていく遷移があれば、終端ではない
import { measure, wrap } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { PAD_X, PAD_Y, LINE_H, NOTE_H, LABEL_PX as EDGE_PX, LABEL_PAD, LABEL_H } from '../shared/spacing.mjs';
import { roundCorners, arrowhead, placeLabel } from '../shared/geometry.mjs';

export const LIMITS = {
  states: 14,
  cols: 6,
  rows: 4,
  noteChars: 24,
};

export const KINDS = {
  initial: { legend: '始まり', shape: 'pill' },
  active: { legend: '進行中', shape: 'rect' },
  waiting: { legend: '待ち', shape: 'rect' },
  failure: { legend: '失敗（復帰しうる）', shape: 'rect' },
  terminal: { legend: '終端', shape: 'pill' },
};

const LABEL_PX = 15;
const NOTE_PX = 12;
const MIN_W = 140;
const MAX_W = 210;
const COL_GAP = 108;
const ROW_GAP = 62;
const MARGIN = 44;

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  const raws = ir.states || [];
  if (raws.length > LIMITS.states) {
    fail('limit/states', `状態が ${raws.length} 個ある。上限は ${LIMITS.states} 個。`,
      { count: raws.length, limit: LIMITS.states }, ['似た状態をまとめる', '図を分割する']);
  }

  const states = [];
  const byId = new Map();
  for (const raw of raws) {
    if (byId.has(raw.id)) fail('input/duplicate-id', `状態 id "${raw.id}" が重複している。`, { id: raw.id }, ['一意な id を付ける']);
    if (!KINDS[raw.kind]) {
      fail('input/unknown-kind', `"${raw.id}" の kind "${raw.kind}" は未定義。`,
        { id: raw.id, kind: raw.kind, known: Object.keys(KINDS) }, [`kind を ${Object.keys(KINDS).join(' / ')} のどれかにする`]);
    }
    for (const [field, v] of [['col', raw.col], ['row', raw.row]]) {
      if (!Number.isInteger(v) || v < 0) {
        fail('input/shape', `"${raw.id}" の ${field} が 0 以上の整数でない。`, { id: raw.id, [field]: v }, [`${field} を 0 から振る`]);
      }
    }
    if (raw.note && raw.note.length > LIMITS.noteChars) {
      fail('limit/note', `"${raw.id}" の note が ${raw.note.length} 文字ある。上限は ${LIMITS.noteChars} 文字。`,
        { id: raw.id, length: raw.note.length, limit: LIMITS.noteChars }, ['note は滞在条件や期限だけにする']);
    }
    // note も見る。ラベルだけで決めると注記だけが折り返される
    const natural = Math.max(measure(raw.label, LABEL_PX, 600), raw.note ? measure(raw.note, NOTE_PX) : 0) + PAD_X * 2;
    const w = Math.min(MAX_W, Math.max(MIN_W, Math.ceil(natural)));
    const lines = wrap(raw.label, LABEL_PX, w - PAD_X * 2, { weight: 600, maxLines: 2 });
    const noteLines = raw.note ? wrap(raw.note, NOTE_PX, w - PAD_X * 2, { maxLines: 1 }) : [];
    const shape = KINDS[raw.kind]?.shape || 'rect';
    const s = { ...raw, w, lines, noteLines, shape, h: PAD_Y * 2 + lines.length * LINE_H + noteLines.length * NOTE_H };
    states.push(s);
    byId.set(raw.id, s);
  }

  const cols = [...new Set(states.map((s) => s.col))].sort((a, b) => a - b);
  const rows = [...new Set(states.map((s) => s.row))].sort((a, b) => a - b);
  if (cols.length > LIMITS.cols) fail('limit/cols', `列が ${cols.length} 本ある。上限は ${LIMITS.cols} 本。`, { count: cols.length, limit: LIMITS.cols }, ['同じ列へ縦に積む']);
  if (rows.length > LIMITS.rows) fail('limit/rows', `行が ${rows.length} 本ある。上限は ${LIMITS.rows} 本。`, { count: rows.length, limit: LIMITS.rows }, ['状態をまとめる']);

  const cell = new Map();
  for (const s of states) {
    const key = `${s.col}:${s.row}`;
    if (cell.has(key)) {
      fail('layout/cell-collision', `列 ${s.col} 行 ${s.row} に "${cell.get(key)}" と "${s.id}" が重なっている。`,
        { col: s.col, row: s.row, ids: [cell.get(key), s.id] }, [`"${s.id}" の row を ${Math.max(...rows) + 1} にする`]);
    }
    cell.set(key, s.id);
  }

  const colW = new Map(cols.map((c) => [c, Math.max(...states.filter((s) => s.col === c).map((s) => s.w))]));
  const rowH = new Map(rows.map((r) => [r, Math.max(...states.filter((s) => s.row === r).map((s) => s.h))]));
  const colX = new Map(); let x = MARGIN;
  for (const c of cols) { colX.set(c, x); x += colW.get(c) + COL_GAP; }
  const rowY = new Map(); let y = MARGIN;
  for (const r of rows) { rowY.set(r, y); y += rowH.get(r) + ROW_GAP; }
  const viewBox = [Math.ceil(x - COL_GAP + MARGIN), Math.ceil(y - ROW_GAP + MARGIN)];

  for (const s of states) {
    s.x = colX.get(s.col) + (colW.get(s.col) - s.w) / 2;
    s.y = rowY.get(s.row) + (rowH.get(s.row) - s.h) / 2;
  }

  const transitions = (ir.transitions || []).map((t, i) => {
    const s = byId.get(t.from); const d = byId.get(t.to);
    if (!s || !d) {
      fail('input/unknown-ref', `遷移 ${t.from} -> ${t.to} が存在しない状態を指している。`,
        { from: t.from, to: t.to, missing: [!s && t.from, !d && t.to].filter(Boolean) }, ['from / to を実在する id に直す']);
      return null;
    }
    if (!t.label) {
      fail('input/missing-event', `遷移 ${t.from} -> ${t.to} に出来事の名前が無い。`,
        { from: t.from, to: t.to }, ['label に状態を移す出来事を書く（承認された / 期限切れ など）']);
    }
    return { ...t, id: t.id || `tr-${i}`, s, d };
  }).filter(Boolean);

  // この型に固有の検証。どちらも図は描けてしまうが、読むと嘘になる
  const outgoing = new Map(states.map((s) => [s.id, []]));
  const incoming = new Map(states.map((s) => [s.id, []]));
  for (const t of transitions) { outgoing.get(t.from).push(t); incoming.get(t.to).push(t); }
  const RECOVERABLE = new Set(['active', 'waiting', 'initial']);
  for (const s of states) {
    if (s.kind === 'failure' && !outgoing.get(s.id).some((t) => RECOVERABLE.has(byId.get(t.to).kind))) {
      fail('semantic/failure-is-terminal', `"${s.id}" は failure だが、進行中の状態へ戻る遷移が無い。復帰できない状態は terminal である。`,
        { id: s.id, outgoing: outgoing.get(s.id).map((t) => t.to) },
        [`"${s.id}" から active か waiting の状態へ戻る遷移を足す`, `"${s.id}" の kind を terminal にする`]);
    }
    if (s.kind === 'terminal' && outgoing.get(s.id).length) {
      fail('semantic/terminal-has-exit', `"${s.id}" は terminal だが、出ていく遷移が ${outgoing.get(s.id).length} 本ある。`,
        { id: s.id, outgoing: outgoing.get(s.id).map((t) => t.to) },
        [`"${s.id}" の kind を active か waiting にする`, '出ていく遷移を外す']);
    }
    if (s.kind === 'initial' && incoming.get(s.id).length) {
      fail('semantic/initial-has-entry', `"${s.id}" は initial だが、入ってくる遷移が ${incoming.get(s.id).length} 本ある。`,
        { id: s.id, incoming: incoming.get(s.id).map((t) => t.from) },
        [`"${s.id}" の kind を active にする`, '入ってくる遷移を外す']);
    }
    if (states.length > 1 && !outgoing.get(s.id).length && !incoming.get(s.id).length) {
      fail('layout/orphan', `"${s.id}" がどの遷移にも繋がっていない。`, { id: s.id }, ['遷移で繋ぐ', '状態を外す']);
    }
  }

  // 同じ 2 状態を行き来する遷移は、そのままだと同じ線の上に乗る。1 本の線の両端に矢が付き、
  // 2 つのラベルがその脇に並ぶので、どちらの向きの出来事なのかが読めなくなる
  // （実測: 支払い待ち ⇄ 支払い失敗 が 62px 完全に重なっていた）。向きごとに横へずらす。
  const pairs = new Map();
  for (const t of transitions) {
    if (t.from === t.to) continue;
    const key = [t.from, t.to].sort().join('\u0000');
    if (!pairs.has(key)) pairs.set(key, []);
    pairs.get(key).push(t);
  }
  // 本数ぶんに割って振り分ける。向きだけで決めると、同じ向きの 2 本が同じ側に乗って
  // また 1 本に見える（実測: a→b を 2 本置くと座標が完全に一致した）
  const offsets = new Map();
  for (const list of pairs.values()) {
    if (list.length < 2) continue;
    list.sort((a, b) => (a.from < a.to ? 0 : 1) - (b.from < b.to ? 0 : 1));
    list.forEach((t, i) => offsets.set(t.id, (i - (list.length - 1) / 2) * 22));
  }
  const lateral = (t) => offsets.get(t.id) || 0;

  for (const t of transitions) {
    const { s, d } = t;
    const off = lateral(t);
    let raw;
    if (s.id === d.id) {
      raw = [[s.x + s.w, s.y + s.h / 2], [s.x + s.w + 34, s.y + s.h / 2], [s.x + s.w + 34, s.y - 22], [s.x + s.w / 2, s.y - 22], [s.x + s.w / 2, s.y]];
    } else if (s.row === d.row) {
      const rightward = d.x > s.x;
      const lo = Math.min(s.col, d.col); const hi = Math.max(s.col, d.col);
      // 間の列に別の状態がいると、線がそこを貫通して「経由している」ように読める
      const blockers = states.filter((o) => o.row === s.row && o.col > lo && o.col < hi);
      if (blockers.length) {
        const above = s.row > 0;
        const edgeY = above
          ? Math.min(s.y, d.y, ...blockers.map((o) => o.y)) - 26
          : Math.max(s.y + s.h, d.y + d.h, ...blockers.map((o) => o.y + o.h)) + 26;
        const sx = s.x + s.w / 2 + off; const dx = d.x + d.w / 2 + off;
        raw = [[sx, above ? s.y : s.y + s.h], [sx, edgeY + off], [dx, edgeY + off], [dx, above ? d.y : d.y + d.h]];
      } else {
        raw = [[rightward ? s.x + s.w : s.x, s.y + s.h / 2 + off], [rightward ? d.x : d.x + d.w, d.y + d.h / 2 + off]];
      }
    } else {
      const down = d.y > s.y;
      const sy = down ? s.y + s.h : s.y;
      const dy = down ? d.y : d.y + d.h;
      const sx = s.x + s.w / 2; const dx = d.x + d.w / 2;
      // 折れ線の場合も端の縦線をずらす。中間の高さだけ動かすと、箱から出る所と
      // 入る所が往復で一致して、そこだけ 1 本に見える
      raw = sx === dx
        ? [[sx + off, sy], [dx + off, dy]]
        : [[sx + off, sy], [sx + off, (sy + dy) / 2 + off], [dx + off, (sy + dy) / 2 + off], [dx + off, dy]];
    }
    t.points = roundCorners(raw);
  }

  if (problems.length) return { ok: false, problems };

  const primitives = [];
  const labels = [];
  const placed = states.map((s) => ({ x: s.x, y: s.y, w: s.w, h: s.h }));
  for (const t of transitions) {
    primitives.push(...scene.polyline(t.id, 'edge', t.points, { cls: 'edge' }));
    primitives.push(...scene.polygon(`${t.id}-arrow`, 'arrow', arrowhead(t.points), { cls: 'arrow' }));
    if (t.label) {
      const w = measure(t.label, EDGE_PX) + LABEL_PAD;
      const [lx, ly] = placeLabel(t.points, w, LABEL_H, placed, viewBox);
      labels.push(...scene.plainRect(t.id, 'edge-label-bg', [lx - w / 2, ly - LABEL_H / 2, w, LABEL_H], { cls: 'edge-label-bg' }));
      labels.push(...scene.text(t.id, 'edge-label', { x: lx, y: ly, lines: [t.label], size: EDGE_PX, anchor: 'middle', cls: 'edge-label' }));
    }
  }
  for (const s of states) {
    const cls = `node node-${s.kind}`;
    primitives.push(...scene.roundedRect(s.id, 'node', [s.x, s.y, s.w, s.h], { cls, radius: s.shape === 'pill' ? Math.min(s.h / 2, 22) : 6 }));
    const onDark = s.kind === 'initial' || s.kind === 'terminal' ? ' on-terminal' : '';
    const blockH = s.lines.length * LINE_H + s.noteLines.length * NOTE_H;
    let ty = s.y + s.h / 2 - blockH / 2 + LINE_H / 2;
    primitives.push(...scene.text(s.id, 'node-label', { x: s.x + s.w / 2, y: ty, lines: s.lines, size: LABEL_PX, weight: 600, anchor: 'middle', lineHeight: LINE_H, cls: `node-label${onDark}` }));
    ty += s.lines.length * LINE_H;
    if (s.noteLines.length) {
      primitives.push(...scene.text(s.id, 'node-note', { x: s.x + s.w / 2, y: ty, lines: s.noteLines, size: NOTE_PX, anchor: 'middle', lineHeight: NOTE_H, cls: `node-note${onDark}` }));
    }
  }
  primitives.push(...labels);

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'lifecycle', viewBox },
      semantics: {
        // 遷移は交差し戻りもある。ここから何が起こりうるかを辿らせる
        focus: 'flow',
        nodes: states.map((s) => ({ id: s.id, label: s.label, kind: s.kind, bbox: [s.x, s.y, s.w, s.h] })),
        edges: transitions.map((t) => ({ id: t.id, from: t.from, to: t.to, label: t.label || null })),
        groups: [],
        views: ir.meta.views || [],
        source: ir.meta.source || null,
        legend: [...new Set(states.map((s) => s.kind))].map((kind) => ({ kind, label: KINDS[kind].legend })),
      },
      primitives,
    },
  };
  // 凡例は型ごとの配置に関わらないので、図が固まってから下へ足す
  attachLegend(built.scene);
  return built;
}
