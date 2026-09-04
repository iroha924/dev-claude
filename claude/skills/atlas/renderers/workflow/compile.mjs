// workflow 型のコンパイラ。**誰が / 何が** やるかを横帯（レーン）で分け、工程を列で進める。
//
// skill 型の「段」とは別物。段は工程のまとまりを縦の枠で囲うが、レーンは担い手を横に分ける。
// 同じ列でもレーンが違えば別の担い手の仕事であり、レーンをまたぐ線が受け渡しを表す。
//
// 箱の所有者はレンダラー（measure → size → place）。architecture とは逆。
import { measure, wrap } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { PAD_X, PAD_Y, LINE_H, NOTE_H, LABEL_PX as EDGE_PX, LABEL_PAD, LABEL_H } from '../shared/spacing.mjs';
import { roundCorners, arrowhead, placeLabel } from '../shared/geometry.mjs';

export const LIMITS = {
  nodes: 18,
  lanes: 5,
  // 列は時間。レーンは横へ伸びるので、列が多いと全体表示で文字が読めなくなる。
  // 帯へ折り返す手もあるが、レーンごと繰り返すことになって受け渡しが追えない。
  // 8 列は最短のラベルでも 8.2px にしかならず描けないので、届く値をここへ置く。
  // 実際にはラベルの長さで先に当たるので、最終的な判定は layout/unreadable-at-fit が行う
  cols: 7,
  noteChars: 24,
};

export const KINDS = {
  start: { shape: 'pill', legend: '開始' },
  step: { shape: 'rect', legend: '手順' },
  decision: { shape: 'diamond', legend: '判断' },
  gate: { shape: 'rect', legend: '承認・ゲート' },
  wait: { shape: 'rect', legend: '待ち' },
  error: { shape: 'rect', legend: '失敗' },
  end: { shape: 'pill', legend: '完了' },
};

const LABEL_PX = 15;
const NOTE_PX = 12;
const MIN_W = 148;
const MAX_W = 240;
const COL_GAP = 88;
const ROW_GAP = 28;
const LANE_PAD = 22;
// レーンどうしの隙間。接していると、レーンをまたぐ線を通す高さが 1 本しか取れず、
// 同じ行き先へ戻る 2 本が同じ線の上に乗る（実測: 上長からと経理からの差し戻しが
// 190px 重なった）。枠が離れて見えるぶん、担い手の区切りも読みやすくなる。
const LANE_GAP = 16;
const LANE_GUTTER = 128; // 左のレーン名の幅
const MARGIN = 36;

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  const lanes = ir.lanes || [];
  if (!lanes.length) {
    fail('input/shape', 'lanes が空。workflow は担い手ごとの横帯で分ける型。', { lanes: 0 },
      ['lanes に担い手を並べる', '担い手で分けないなら skill 型を使う']);
    return { ok: false, problems };
  }
  if (lanes.length > LIMITS.lanes) {
    fail('limit/lanes', `レーンが ${lanes.length} 本ある。上限は ${LIMITS.lanes} 本。`,
      { count: lanes.length, limit: LIMITS.lanes }, ['担い手をまとめる', '図を分割する']);
  }
  if (ir.nodes.length > LIMITS.nodes) {
    fail('limit/nodes', `ノードが ${ir.nodes.length} 個ある。workflow の上限は ${LIMITS.nodes} 個。`,
      { count: ir.nodes.length, limit: LIMITS.nodes }, ['細かい手順をまとめる', '図を分割する']);
  }

  const laneIndex = new Map(lanes.map((l, i) => [l.id, i]));
  const nodes = [];
  const byId = new Map();
  for (const raw of ir.nodes) {
    if (byId.has(raw.id)) fail('input/duplicate-id', `ノード id "${raw.id}" が重複している。`, { id: raw.id }, ['一意な id を付ける']);
    if (!KINDS[raw.kind]) {
      fail('input/unknown-kind', `"${raw.id}" の kind "${raw.kind}" は未定義。`,
        { id: raw.id, kind: raw.kind, known: Object.keys(KINDS) }, [`kind を ${Object.keys(KINDS).join(' / ')} のどれかにする`]);
    }
    if (!laneIndex.has(raw.lane)) {
      fail('input/unknown-ref', `"${raw.id}" のレーン "${raw.lane}" が lanes にない。`,
        { id: raw.id, lane: raw.lane, known: lanes.map((l) => l.id) }, ['lane を lanes の id にする']);
      continue;
    }
    if (!Number.isInteger(raw.col) || raw.col < 0) {
      fail('input/shape', `"${raw.id}" の col が 0 以上の整数でない。`, { id: raw.id, col: raw.col }, ['col に工程の順序を 0 から振る']);
      continue;
    }
    if (raw.note && raw.note.length > LIMITS.noteChars) {
      fail('limit/note', `"${raw.id}" の note が ${raw.note.length} 文字ある。上限は ${LIMITS.noteChars} 文字。`,
        { id: raw.id, length: raw.note.length, limit: LIMITS.noteChars }, ['note は対象と条件だけにする']);
    }
    // note も見る。ラベルだけで決めると注記だけが折り返される
    const natural = Math.max(measure(raw.label, LABEL_PX, 600), raw.note ? measure(raw.note, NOTE_PX) : 0) + PAD_X * 2;
    const w = Math.min(MAX_W, Math.max(MIN_W, Math.ceil(natural)));
    const inner = w - PAD_X * 2;
    const lines = wrap(raw.label, LABEL_PX, inner, { weight: 600, maxLines: 3 });
    const noteLines = raw.note ? wrap(raw.note, NOTE_PX, inner, { maxLines: 2 }) : [];
    const shape = KINDS[raw.kind]?.shape || 'rect';
    const n = { ...raw, w, lines, noteLines, shape, laneIdx: laneIndex.get(raw.lane), h: PAD_Y * 2 + lines.length * LINE_H + noteLines.length * NOTE_H };
    if (shape === 'diamond') { n.w += 40; n.h += 20; }
    nodes.push(n);
    byId.set(raw.id, n);
  }

  const cols = [...new Set(nodes.map((n) => n.col))].sort((a, b) => a - b);
  if (cols.length > LIMITS.cols) {
    fail('limit/cols', `列が ${cols.length} 本ある。上限は ${LIMITS.cols} 本。`,
      { count: cols.length, limit: LIMITS.cols }, ['同じ列へ縦に積んで列を節約する']);
  }

  // レーンの高さは、そのレーンで最も詰まっている列で決まる
  const stackHeight = (lane, col) => {
    const cell = nodes.filter((n) => n.laneIdx === lane && n.col === col);
    return cell.reduce((t, n) => t + n.h, 0) + ROW_GAP * Math.max(0, cell.length - 1);
  };
  const laneHeights = lanes.map((_, i) => Math.max(LANE_PAD * 2 + 40, ...cols.map((c) => stackHeight(i, c) + LANE_PAD * 2)));
  const colWidths = new Map(cols.map((c) => [c, Math.max(...nodes.filter((n) => n.col === c).map((n) => n.w))]));

  const laneTop = [];
  let y = MARGIN;
  for (const h of laneHeights) { laneTop.push(y); y += h + LANE_GAP; }
  const totalH = y - MARGIN - LANE_GAP;

  let x = MARGIN + LANE_GUTTER;
  const colX = new Map();
  for (const c of cols) { colX.set(c, x); x += colWidths.get(c) + COL_GAP; }
  // レーンの右端が最後のノードにぴったり付かないよう、列の余白ぶんを足す
  const viewBox = [Math.ceil(x - COL_GAP + LANE_PAD + MARGIN), Math.ceil(MARGIN * 2 + totalH)];

  for (const c of cols) {
    for (let li = 0; li < lanes.length; li += 1) {
      const cell = nodes.filter((n) => n.laneIdx === li && n.col === c);
      if (!cell.length) continue;
      let cy = laneTop[li] + (laneHeights[li] - stackHeight(li, c)) / 2;
      for (const n of cell) {
        n.x = colX.get(c) + (colWidths.get(c) - n.w) / 2;
        n.y = cy;
        cy += n.h + ROW_GAP;
      }
    }
  }

  const edges = (ir.edges || []).map((e, i) => {
    const s = byId.get(e.from); const t = byId.get(e.to);
    if (!s || !t) {
      fail('input/unknown-ref', `関係 ${e.from} -> ${e.to} が存在しないノードを指している。`,
        { from: e.from, to: e.to, missing: [!s && e.from, !t && e.to].filter(Boolean) }, ['from / to を実在する id に直す']);
      return null;
    }
    return { ...e, id: e.id || `edge-${i}`, s, t };
  }).filter(Boolean);

  const reached = new Set(edges.flatMap((e) => [e.from, e.to]));
  for (const n of nodes) {
    if (nodes.length > 1 && !reached.has(n.id)) {
      fail('layout/orphan', `"${n.id}" がどの関係にも繋がっていない。`, { id: n.id }, ['前後の手順と線で繋ぐ', 'ノードを外す']);
    }
  }

  // 縦に走る x は、途中のレーンにいるノードと、既に通した縦の通り道の両方を避ける。
  // レーンを 2 つ以上またぐと、送り先と同じ列にいる別の担い手の仕事を貫通する
  // （実測: 経理の「確認」から申請者の「修正」へ戻る線が、間の上長の「承認」を突き抜けた）。
  // 同じノードへ同じ側から入る線は、辺の別々の場所へ入れる。中心へ揃えると
  // 手前で合流したまま 1 本になり、どちらの担い手から戻ってきたのか読めない
  const entry = new Map();
  {
    const groups = new Map();
    for (const e of edges) {
      if (e.s.laneIdx === e.t.laneIdx) continue;
      const key = `${e.to}:${e.t.laneIdx > e.s.laneIdx ? 'top' : 'bottom'}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(e);
    }
    for (const list of groups.values()) {
      list.sort((a, b) => a.s.x - b.s.x);
      list.forEach((e, i) => {
        const f = list.length === 1 ? 0.5 : (i + 1) / (list.length + 1);
        entry.set(e.id, e.t.x + 18 + (e.t.w - 36) * f);
      });
    }
  }

  // 同じ境目を同じ向きに走る線に順番を振る。隙間は LANE_GAP しかないので 2 本まで
  const corridorSlot = new Map();
  {
    const groups = new Map();
    for (const e of edges) {
      if (e.s.laneIdx === e.t.laneIdx) continue;
      const key = `${e.t.laneIdx}:${e.t.laneIdx > e.s.laneIdx ? 'd' : 'u'}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(e);
    }
    for (const list of groups.values()) list.forEach((e, i) => corridorSlot.set(e.id, i % 2));
  }

  const claimed = [];
  const spanY = (a, b) => [Math.min(a, b), Math.max(a, b)];
  const freeX = (want, lo, hi) => {
    const blocks = (x) => nodes.some((n) => x > n.x - 16 && x < n.x + n.w + 16 && lo < n.y + n.h && hi > n.y)
      || claimed.some((c) => Math.abs(c.x - x) < 20 && lo < c.hi && hi > c.lo);
    if (!blocks(want)) return want;
    for (let d = 22; d < 900; d += 22) {
      if (!blocks(want + d)) return want + d;
      if (!blocks(want - d)) return want - d;
    }
    return want;
  };

  for (const e of edges) {
    const { s, t } = e;
    const sameLane = s.laneIdx === t.laneIdx;
    const forward = t.col > s.col;
    let raw;
    if (sameLane && forward) {
      raw = [[s.x + s.w, s.y + s.h / 2], [t.x, t.y + t.h / 2]];
      if (Math.abs(s.y + s.h / 2 - (t.y + t.h / 2)) > 1) {
        const mx = (s.x + s.w + t.x) / 2;
        raw = [[s.x + s.w, s.y + s.h / 2], [mx, s.y + s.h / 2], [mx, t.y + t.h / 2], [t.x, t.y + t.h / 2]];
      }
    } else if (sameLane) {
      // 同じレーンの戻り。レーンの下端を回す
      const dip = laneTop[s.laneIdx] + laneHeights[s.laneIdx] - 14;
      raw = [[s.x, s.y + s.h / 2], [s.x - 22, s.y + s.h / 2], [s.x - 22, dip], [t.x + t.w + 22, dip], [t.x + t.w + 22, t.y + t.h / 2], [t.x + t.w, t.y + t.h / 2]];
    } else {
      // レーンをまたぐ受け渡し。**横に走るのはレーンの境目**で、送り先には上下から入る。
      // 送り先の中心の高さで横に走ると、間にいる別の担い手の仕事を横切って
      // 「そこを経由している」と読まれる（実測: 直して push → テストとビルド が
      // 全部通ったか を貫通した）。
      // 横に走るのは**送り先のレーンのすぐ外側**。そこまで降りる（登る）縦の線が長いので、
      // その x は空いているところを選ぶ。送り先へは短い縦線で入るだけなので安全
      const down = t.laneIdx > s.laneIdx;
      // 同じ境目を走る線は高さを分ける。隙間に収まる本数を超えたら折り返す
      const slot = lanes.length > 1 ? (corridorSlot.get(e.id) ?? 0) : 0;
      const boundary = down
        ? laneTop[t.laneIdx] - 6 - slot * 10
        : laneTop[t.laneIdx] + laneHeights[t.laneIdx] + 6 + slot * 10;
      const leave = down ? s.y + s.h : s.y;
      const sx = freeX(s.x + s.w / 2, ...spanY(leave, boundary));
      claimed.push({ x: sx, lo: Math.min(leave, boundary), hi: Math.max(leave, boundary) });
      const tx = entry.get(e.id) ?? t.x + t.w / 2;
      raw = [[sx, leave], [sx, boundary], [tx, boundary], [tx, down ? t.y : t.y + t.h]];
    }
    e.points = roundCorners(raw);
  }

  if (problems.length) return { ok: false, problems };

  const primitives = [];
  const labels = [];
  // ラベルはノードも避ける。箱の縁に重なれば同じく読めない
  const placed = nodes.map((n) => ({ x: n.x, y: n.y, w: n.w, h: n.h }));
  lanes.forEach((lane, i) => {
    primitives.push(...scene.roundedRect(`lane-${i}`, 'lane', [MARGIN, laneTop[i], viewBox[0] - MARGIN * 2, laneHeights[i]], { cls: 'lane', radius: 10, strength: 0.5 }));
    primitives.push(...scene.text(`lane-${i}`, 'lane-label', {
      x: MARGIN + LANE_GUTTER / 2, y: laneTop[i] + laneHeights[i] / 2,
      lines: wrap(lane.label, 13, LANE_GUTTER - 24, { weight: 600, maxLines: 2 }),
      size: 13, weight: 600, anchor: 'middle', lineHeight: 18, cls: 'lane-label',
    }));
  });
  for (const e of edges) {
    primitives.push(...scene.polyline(e.id, 'edge', e.points, { cls: `edge${e.style === 'dashed' ? ' edge-dashed' : ''}`, dashed: e.style === 'dashed' }));
    primitives.push(...scene.polygon(`${e.id}-arrow`, 'arrow', arrowhead(e.points), { cls: 'arrow' }));
    if (e.label) {
      const w = measure(e.label, EDGE_PX) + LABEL_PAD;
      const [lx, ly] = placeLabel(e.points, w, LABEL_H, placed, viewBox);
      labels.push(...scene.plainRect(e.id, 'edge-label-bg', [lx - w / 2, ly - LABEL_H / 2, w, LABEL_H], { cls: 'edge-label-bg' }));
      labels.push(...scene.text(e.id, 'edge-label', { x: lx, y: ly, lines: [e.label], size: EDGE_PX, anchor: 'middle', cls: 'edge-label' }));
    }
  }
  for (const n of nodes) {
    const cls = `node node-${n.kind}`;
    if (n.shape === 'diamond') {
      const cx = n.x + n.w / 2, cy = n.y + n.h / 2;
      primitives.push(...scene.polygon(n.id, 'node', [[cx, n.y], [n.x + n.w, cy], [cx, n.y + n.h], [n.x, cy]], { cls }));
    } else {
      primitives.push(...scene.roundedRect(n.id, 'node', [n.x, n.y, n.w, n.h], { cls, radius: n.shape === 'pill' ? Math.min(n.h / 2, 22) : 6 }));
    }
    const onDark = n.kind === 'start' || n.kind === 'end' ? ' on-terminal' : '';
    const blockH = n.lines.length * LINE_H + n.noteLines.length * NOTE_H;
    let ty = n.y + n.h / 2 - blockH / 2 + LINE_H / 2;
    primitives.push(...scene.text(n.id, 'node-label', { x: n.x + n.w / 2, y: ty, lines: n.lines, size: LABEL_PX, weight: 600, anchor: 'middle', lineHeight: LINE_H, cls: `node-label${onDark}` }));
    ty += n.lines.length * LINE_H;
    if (n.noteLines.length) {
      primitives.push(...scene.text(n.id, 'node-note', { x: n.x + n.w / 2, y: ty, lines: n.noteLines, size: NOTE_PX, anchor: 'middle', lineHeight: NOTE_H, cls: `node-note${onDark}` }));
    }
  }
  primitives.push(...labels);

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'workflow', viewBox },
      semantics: {
        // レーンをまたぐ受け渡しは目で追いにくい。関わる線を流して行き先を示す
        focus: 'flow',
        nodes: nodes.map((n) => ({ id: n.id, label: n.label, kind: n.kind, bbox: [n.x, n.y, n.w, n.h] })),
        edges: edges.map((e) => ({ id: e.id, from: e.from, to: e.to, label: e.label || null })),
        groups: lanes.map((l, i) => ({ id: `lane-${i}`, label: l.label, wraps: nodes.filter((n) => n.laneIdx === i).map((n) => n.id) })),
        views: ir.meta.views || [],
        source: ir.meta.source || null,
        legend: [...new Set(nodes.map((n) => n.kind))].map((kind) => ({ kind, label: KINDS[kind].legend })),
      },
      primitives,
    },
  };
  // 凡例は型ごとの配置に関わらないので、図が固まってから下へ足す
  attachLegend(built.scene);
  return built;
}
