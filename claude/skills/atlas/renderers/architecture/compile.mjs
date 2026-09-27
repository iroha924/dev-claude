// architecture 型のコンパイラ。
//
// **箱の所有者は作者。** `pos` と `size` を先に固定し、文字とアイコンが収まらなければ拒否する。
// 自動で広げると、作者が置いた座標に後から重なりが生まれる。skill 型は逆（測ってから置く）。
//
// 順序は measure → size → place → ports/routes → labels/arrowheads → validate → rough materialize。
// route を決めた後に箱の大きさを変えない。
import { measure, wrap, widestLine, SAFETY } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { PAD_X, PAD_Y, LINE_H, NOTE_H, ICON_GAP, LABEL_PX as EDGE_PX, LABEL_PAD, LABEL_H, FRAME_TITLE, FRAME_PAD } from '../shared/spacing.mjs';
import { suggest as suggestIcon } from '../shared/icons.mjs';
import { roundCorners, arrowhead, placeLabel, rectsOverlap, segmentHitsRect } from '../shared/geometry.mjs';

export const LIMITS = {
  // archify が通常生成で使っている上限と同じ。これを超えると LLM が全体構造を見失い、
  // 局所的な衝突診断では直せない過密になる。
  nodes: 12,
  groups: 4,
  edgeLabelChars: 28,
};

// 凡例に出す名前。色が意味を運ぶので、色と名前の対応を読者へ示す
export const KIND_LABELS = {
  frontend: 'フロントエンド', backend: 'バックエンド', database: '永続層 / キャッシュ',
  cloud: 'マネージド', security: '認証 / 認可', queue: 'キュー / ストリーム', external: '外部',
};

const DEFAULT_SIZE = [168, 88];
// この型ではアイコンが主役なので、他の型（26px）より大きく取る
const ICON = 44;
const LABEL_PX = 15.5;
const SUB_PX = 12.5;

const sideOf = (from, to) => {
  const dx = (to.cx - from.cx), dy = (to.cy - from.cy);
  if (Math.abs(dx) >= Math.abs(dy)) return dx >= 0 ? 'right' : 'left';
  return dy >= 0 ? 'bottom' : 'top';
};
const portOf = (n, side) => ({
  left: [n.x, n.cy], right: [n.x + n.w, n.cy],
  top: [n.cx, n.y], bottom: [n.cx, n.y + n.h],
}[side]);
const opposite = { left: 'right', right: 'left', top: 'bottom', bottom: 'top' };

// 端点は必ずその辺に直交して出入りする。辺の向きが契約なので、最初と最後の線分は
// 必ず垂直に伸ばしてから曲げる。
function route(edge, from, to) {
  const fromSide = edge.fromSide || sideOf(from, to);
  const toSide = edge.toSide || opposite[fromSide];
  const start = portOf(from, fromSide);
  const end = portOf(to, toSide);
  if (edge.via?.length) return { points: [start, ...edge.via, end], fromSide, toSide };

  const stub = 22;
  const out = { left: [-stub, 0], right: [stub, 0], top: [0, -stub], bottom: [0, stub] };
  const a = [start[0] + out[fromSide][0], start[1] + out[fromSide][1]];
  const b = [end[0] + out[toSide][0], end[1] + out[toSide][1]];
  const horizontal = fromSide === 'left' || fromSide === 'right';
  if (a[0] === b[0] || a[1] === b[1]) return { points: [start, a, b, end], fromSide, toSide };
  const mid = horizontal
    ? [[(a[0] + b[0]) / 2, a[1]], [(a[0] + b[0]) / 2, b[1]]]
    : [[a[0], (a[1] + b[1]) / 2], [b[0], (a[1] + b[1]) / 2]];
  return { points: [start, a, ...mid, b, end], fromSide, toSide };
}

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  if (ir.nodes.length > LIMITS.nodes) {
    fail('limit/nodes', `ノードが ${ir.nodes.length} 個ある。architecture の上限は ${LIMITS.nodes} 個。`,
      { count: ir.nodes.length, limit: LIMITS.nodes },
      ['図を分割する', '補助的なノードを 1 つのグループへまとめる']);
  }

  const byId = new Map();
  for (const raw of ir.nodes) {
    if (byId.has(raw.id)) fail('input/duplicate-id', `ノード id "${raw.id}" が重複している。`, { id: raw.id }, ['一意な id を付ける']);
    const [w, h] = raw.size || DEFAULT_SIZE;
    const [x, y] = raw.pos;
    const n = { ...raw, x, y, w, h, cx: x + w / 2, cy: y + h / 2 };
    n.hasIcon = Boolean(raw.icon);
    if (raw.icon) {
      const near = suggestIcon(raw.icon);
      if (near) {
        fail('input/unknown-icon', `"${raw.id}" のアイコン "${raw.icon}" が同梱の索引にない。`,
          { id: raw.id, icon: raw.icon, near },
          near.length ? near.map((c) => `icon を "${c}" にする`) : ['atlas icons <ワード> で引き直す', 'icon を外す']);
      }
    }
    const textLeft = x + PAD_X + (n.hasIcon ? ICON + ICON_GAP : 0);
    const textWidth = x + w - PAD_X - textLeft;
    n.textLeft = textLeft;
    n.textWidth = textWidth;
    n.labelLines = wrap(raw.label, LABEL_PX, textWidth, { weight: 600, maxLines: 2 });
    n.subLines = raw.sublabel ? wrap(raw.sublabel, SUB_PX, textWidth, { maxLines: 1 }) : [];
    byId.set(raw.id, n);

    // 収まらないものは拒否する。ここで自動で広げると作者の座標に重なりが生まれる。
    const need = widestLine(n.labelLines, LABEL_PX, 600) * SAFETY;
    if (textWidth < 40 || need > textWidth) {
      fail('fit/label', `"${raw.id}" のラベルが箱に収まらない。必要 ${Math.ceil(need)}px に対し使える幅は ${Math.max(0, Math.round(textWidth))}px。`,
        { id: raw.id, needed: Math.ceil(need), available: Math.round(textWidth), size: [w, h] },
        [`size を [${Math.ceil(w + need - textWidth) + 4}, ${h}] へ広げる`, 'label を短くする', 'icon を外す']);
    }
    const textHeight = n.labelLines.length * 21 + n.subLines.length * 17;
    if (textHeight + PAD_Y * 2 > h || (n.hasIcon && ICON + PAD_Y * 2 > h + 8)) {
      fail('fit/height', `"${raw.id}" の高さが足りない。必要 ${Math.ceil(textHeight + PAD_Y * 2)}px に対し ${h}px。`,
        { id: raw.id, needed: Math.ceil(textHeight + PAD_Y * 2), available: h },
        [`size を [${w}, ${Math.ceil(textHeight + PAD_Y * 2)}] へ広げる`, 'sublabel を外す']);
    }
  }

  const nodes = [...byId.values()];
  for (let i = 0; i < nodes.length; i += 1) {
    for (let j = i + 1; j < nodes.length; j += 1) {
      if (rectsOverlap(nodes[i], nodes[j], 8)) {
        const a = nodes[i], b = nodes[j];
        fail('layout/overlap', `"${a.id}" と "${b.id}" が 8px 未満まで近い。`,
          { a: a.id, b: b.id, aBox: [a.x, a.y, a.w, a.h], bBox: [b.x, b.y, b.w, b.h] },
          [`"${b.id}" の pos を [${a.x + a.w + 40}, ${b.y}] へ動かす`, `"${b.id}" の pos を [${b.x}, ${a.y + a.h + 40}] へ動かす`]);
      }
    }
  }

  const groups = (ir.groups || []).map((g, gi) => {
    const members = g.wraps.map((id) => byId.get(id)).filter(Boolean);
    const missing = g.wraps.filter((id) => !byId.has(id));
    if (missing.length) fail('input/unknown-ref', `グループ "${g.label}" が存在しないノード ${missing.join(', ')} を含む。`, { group: g.label, missing }, ['wraps の id を実在するノードに直す']);
    if (!members.length) return null;
    const pad = g.pad ?? FRAME_PAD;
    const x = Math.min(...members.map((n) => n.x)) - pad;
    const y = Math.min(...members.map((n) => n.y)) - pad - FRAME_TITLE;
    const w = Math.max(...members.map((n) => n.x + n.w)) + pad - x;
    const h = Math.max(...members.map((n) => n.y + n.h)) + pad - y;
    return { id: `group-${gi}`, ...g, x, y, w, h };
  }).filter(Boolean);

  // グループの外にいるノードが枠に重なると、中にあるものとして読まれる。
  // 見出しを覆えばグループの名前ごと消える。どちらも図が嘘になる。
  for (const g of groups) {
    const members = new Set(g.wraps);
    for (const n of nodes) {
      if (members.has(n.id)) continue;
      if (!rectsOverlap(n, g)) continue;
      fail('layout/outside-node-overlaps-group', `"${n.id}" はグループ "${g.label}" の member ではないのに枠に重なっている。中にあるものとして読まれる。`,
        { id: n.id, group: g.label, node: [n.x, n.y, n.w, n.h], groupBox: [g.x, g.y, g.w, g.h] },
        [`"${n.id}" の pos を [${n.x}, ${Math.max(0, g.y - n.h - 24)}] へ動かして枠の外へ出す`,
          `"${n.id}" の pos を [${Math.max(0, g.x - n.w - 24)}, ${n.y}] へ動かす`,
          `"${g.label}" の wraps へ "${n.id}" を足す`]);
    }
  }

  const edges = (ir.edges || []).map((e, i) => {
    const from = byId.get(e.from); const to = byId.get(e.to);
    if (!from || !to) {
      fail('input/unknown-ref', `関係 ${e.from} -> ${e.to} が存在しないノードを指している。`,
        { from: e.from, to: e.to, missing: [!from && e.from, !to && e.to].filter(Boolean) }, ['from / to を実在する id に直す']);
      return null;
    }
    const id = e.id || `edge-${i}`;
    if (e.label && e.label.length > LIMITS.edgeLabelChars) {
      fail('limit/edge-label', `関係 "${id}" のラベルが ${e.label.length} 文字ある。上限は ${LIMITS.edgeLabelChars} 文字。`,
        { id, length: e.label.length, limit: LIMITS.edgeLabelChars }, ['意味を保ったまま短くする']);
    }
    const routed = route(e, from, to);
    // 丸めた結果を points にする。検証と描画で別の幾何を持たない
    return { ...e, id, from, to, ...routed, points: roundCorners(routed.points) };
  }).filter(Boolean);

  // 無関係なノードを貫通する線は、図を読めなくする最大の要因なので拒否する
  for (const e of edges) {
    for (let i = 0; i < e.points.length - 1; i += 1) {
      for (const n of nodes) {
        if (n.id === e.from.id || n.id === e.to.id) continue;
        if (segmentHitsRect(e.points[i], e.points[i + 1], n)) {
          fail('layout/edge-through-node', `関係 "${e.id}" が無関係なノード "${n.id}" を貫通している（線分 ${i}）。`,
            { id: e.id, node: n.id, segment: i, points: [e.points[i], e.points[i + 1]] },
            [`"${e.id}" に fromSide / toSide を指定して迂回させる`, `"${e.id}" に via で経由点を置く`, `"${n.id}" の pos を動かす`]);
          break;
        }
      }
    }
  }

  const viewBox = ir.meta.viewBox || (() => {
    const boxes = [...nodes, ...groups];
    return [Math.ceil(Math.max(...boxes.map((b) => b.x + b.w)) + 40), Math.ceil(Math.max(...boxes.map((b) => b.y + b.h)) + 40)];
  })();

  for (const n of nodes) {
    if (n.x < 0 || n.y < 0 || n.x + n.w > viewBox[0] || n.y + n.h > viewBox[1]) {
      fail('layout/out-of-bounds', `"${n.id}" が viewBox ${viewBox.join('x')} の外にある。`,
        { id: n.id, box: [n.x, n.y, n.w, n.h], viewBox },
        ['pos を viewBox の内側へ動かす', `meta.viewBox を [${Math.ceil(Math.max(viewBox[0], n.x + n.w + 40))}, ${Math.ceil(Math.max(viewBox[1], n.y + n.h + 40))}] へ広げる`]);
    }
  }

  if (problems.length) return { ok: false, problems };

  // ここから materialize。検証を通ったものだけが幾何を持つ。
  // 描画順は グループ → 関係 → ノード → ラベル。ラベルを最後に置かないと、
  // 短い関係のラベルが後から描かれるノードに覆われる（実測で HTTPS と SQL が消えた）。
  const primitives = [];
  const labels = [];
  // ラベルはノードも避ける。箱の縁に重なれば同じく読めない
  const placed = nodes.map((n) => ({ x: n.x, y: n.y, w: n.w, h: n.h }));
  for (const g of groups) {
    primitives.push(...scene.rect(g.id, `group-${g.kind || 'region'}`, [g.x, g.y, g.w, g.h], { cls: `group group-${g.kind || 'region'}`, filled: true, dashed: g.kind === 'security', strength: 0.7 }));
    primitives.push(...scene.text(g.id, 'group-label', { x: g.x + FRAME_PAD, y: g.y + 19, lines: [g.label], size: 12.5, weight: 600, cls: 'group-label' }));
  }
  for (const e of edges) {
    primitives.push(...scene.polyline(e.id, 'edge', e.points, { cls: `edge edge-${e.style || 'solid'}`, dashed: e.style === 'dashed' }));
    primitives.push(...scene.polygon(`${e.id}-arrow`, 'arrow', arrowhead(e.points), { cls: 'arrow' }));
    if (e.label) {
      const w = measure(e.label, EDGE_PX) + LABEL_PAD;
      const [lx, ly] = placeLabel(e.points, w, LABEL_H, placed, viewBox);
      labels.push(...scene.plainRect(e.id, 'edge-label-bg', [lx - w / 2, ly - LABEL_H / 2, w, LABEL_H], { cls: 'edge-label-bg' }));
      labels.push(...scene.text(e.id, 'edge-label', { x: lx, y: ly, lines: [e.label], size: EDGE_PX, anchor: 'middle', cls: 'edge-label' }));
    }
  }
  for (const n of nodes) {
    primitives.push(...scene.rect(n.id, 'node', [n.x, n.y, n.w, n.h], { cls: `node node-${n.kind || 'backend'}` }));
    if (n.hasIcon) {
      const iy = n.y + (n.h - ICON) / 2;
      const ix = n.x + PAD_X;
      const prim = scene.icon(n.id, n.icon, { x: ix, y: iy, size: ICON });
      // 自前の背景を持たないアイコンは紙色に溶ける。そこにだけ手書きの下敷きを敷く。
      if (!prim[0].opaque) primitives.push(...scene.rect(`${n.id}-pad`, 'icon-pad', [ix - 5, iy - 5, ICON + 10, ICON + 10], { cls: 'icon-pad', strength: 1.3 }));
      primitives.push(...prim);
    }
    const blockH = n.labelLines.length * 21 + n.subLines.length * 17;
    let ty = n.cy - blockH / 2 + 15;
    primitives.push(...scene.text(n.id, 'node-label', { x: n.textLeft, y: ty, lines: n.labelLines, size: LABEL_PX, weight: 600, lineHeight: 21, cls: 'node-label' }));
    ty += n.labelLines.length * 21;
    if (n.subLines.length) primitives.push(...scene.text(n.id, 'node-sublabel', { x: n.textLeft, y: ty, lines: n.subLines, size: SUB_PX, lineHeight: 17, cls: 'node-sublabel' }));
  }

  primitives.push(...labels);

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'architecture', viewBox },
      semantics: {
        // 線が交差するので一点から辿れると助かる。ただし空間と依存に時間軸は無いので動かさない
        focus: 'focus',
        nodes: nodes.map((n) => ({ id: n.id, label: n.label, kind: n.kind || 'backend', bbox: [n.x, n.y, n.w, n.h] })),
        edges: edges.map((e) => ({ id: e.id, from: e.from.id, to: e.to.id, label: e.label || null })),
        groups: groups.map((g) => ({ id: g.id, label: g.label, wraps: g.wraps })),
        views: ir.meta.views || [],
        source: ir.meta.source || null,
        legend: [...new Set(nodes.map((n) => n.kind || 'backend'))]
          .map((kind) => ({ kind, label: KIND_LABELS[kind] || kind })),
      },
      primitives,
    },
  };
  // 凡例は型ごとの配置に関わらないので、図が固まってから下へ足す
  attachLegend(built.scene);
  return built;
}

export { measure };
