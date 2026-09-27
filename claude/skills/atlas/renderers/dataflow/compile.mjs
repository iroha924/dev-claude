// dataflow 型のコンパイラ。データがどこから来て、何に変えられ、どこへ溜まり、誰が使うか。
//
// workflow のレーンは「誰が」だが、こちらの段階は「パイプラインのどの段か」。
// 段階は左から右へ並び、行は段階をまたいで水平に揃う。同じ行に並んだものは
// 同じ系統のデータとして読める。
//
// 関係のラベルは**形式と量**を運ぶ（`Avro 1.2M/日`）。ここが他の型と違う。
import { measure, wrap } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { PAD_X, PAD_Y, LINE_H, NOTE_H, ICON, ICON_INSET, LABEL_PX as EDGE_PX, LABEL_PAD, LABEL_H, FRAME_TITLE, FRAME_PAD } from '../shared/spacing.mjs';
import { suggest as suggestIcon } from '../shared/icons.mjs';
import { roundCorners, arrowhead, placeLabel } from '../shared/geometry.mjs';

export const LIMITS = {
  nodes: 16,
  stages: 5,
  rows: 5,
  noteChars: 26,
};

export const KINDS = {
  source: { legend: '取り込み元' },
  transform: { legend: '変換' },
  store: { legend: '蓄積' },
  consumer: { legend: '利用' },
  governance: { legend: '統制' },
};

const LABEL_PX = 15;
const NOTE_PX = 12;
const MIN_W = 150;
const MAX_W = 230;
const STAGE_GAP = 96;
const ROW_GAP = 34;
const MARGIN = 40;

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  const stages = ir.stages || [];
  if (!stages.length) {
    fail('input/shape', 'stages が空。dataflow はパイプラインの段で分ける型。', { stages: 0 },
      ['stages に段を並べる（取り込み / 変換 / 蓄積 / 利用 など）', '段で分けないなら architecture を使う']);
    return { ok: false, problems };
  }
  if (stages.length > LIMITS.stages) {
    fail('limit/stages', `段が ${stages.length} 個ある。上限は ${LIMITS.stages} 個。`,
      { count: stages.length, limit: LIMITS.stages }, ['段をまとめる', '図を分割する']);
  }
  if (ir.nodes.length > LIMITS.nodes) {
    fail('limit/nodes', `ノードが ${ir.nodes.length} 個ある。dataflow の上限は ${LIMITS.nodes} 個。`,
      { count: ir.nodes.length, limit: LIMITS.nodes }, ['同じ系統をまとめる', '図を分割する']);
  }

  const stageIndex = new Map(stages.map((s, i) => [s.id, i]));
  const nodes = [];
  const byId = new Map();
  for (const raw of ir.nodes) {
    if (byId.has(raw.id)) fail('input/duplicate-id', `ノード id "${raw.id}" が重複している。`, { id: raw.id }, ['一意な id を付ける']);
    if (!KINDS[raw.kind]) {
      fail('input/unknown-kind', `"${raw.id}" の kind "${raw.kind}" は未定義。`,
        { id: raw.id, kind: raw.kind, known: Object.keys(KINDS) }, [`kind を ${Object.keys(KINDS).join(' / ')} のどれかにする`]);
    }
    if (!stageIndex.has(raw.stage)) {
      fail('input/unknown-ref', `"${raw.id}" の段 "${raw.stage}" が stages にない。`,
        { id: raw.id, stage: raw.stage, known: stages.map((s) => s.id) }, ['stage を stages の id にする']);
      continue;
    }
    if (!Number.isInteger(raw.row) || raw.row < 0) {
      fail('input/shape', `"${raw.id}" の row が 0 以上の整数でない。`, { id: raw.id, row: raw.row }, ['row を 0 から振る']);
      continue;
    }
    if (raw.note && raw.note.length > LIMITS.noteChars) {
      fail('limit/note', `"${raw.id}" の note が ${raw.note.length} 文字ある。上限は ${LIMITS.noteChars} 文字。`,
        { id: raw.id, length: raw.note.length, limit: LIMITS.noteChars }, ['note は形式・量・保持期間だけにする']);
    }
    // アイコンは右上に置く。その幅ぶん箱を広げる。
    // 幅を据え置いてラベル側を詰めると、収まっていた言葉が 2 行に折れる
    if (raw.icon) {
      const near = suggestIcon(raw.icon);
      if (near) {
        fail('input/unknown-icon', `"${raw.id}" のアイコン "${raw.icon}" が同梱の索引にない。`,
          { id: raw.id, icon: raw.icon, near },
          near.length ? near.map((c) => `icon を "${c}" にする`) : ['atlas icons <ワード> で引き直す', 'icon を外す']);
      }
    }
    const iconRoom = raw.icon ? ICON + ICON_INSET : 0;
    // note も見る。ラベルだけで決めると注記だけが折り返される
    const natural = Math.max(measure(raw.label, LABEL_PX, 600) + iconRoom, raw.note ? measure(raw.note, NOTE_PX) : 0) + PAD_X * 2;
    const w = Math.min(MAX_W, Math.max(MIN_W, Math.ceil(natural)));
    const inner = w - PAD_X * 2 - iconRoom;
    const lines = wrap(raw.label, LABEL_PX, inner, { weight: 600, maxLines: 2 });
    const noteLines = raw.note ? wrap(raw.note, NOTE_PX, w - PAD_X * 2, { maxLines: 2 }) : [];
    const n = { ...raw, w, lines, noteLines, stageIdx: stageIndex.get(raw.stage), h: PAD_Y * 2 + lines.length * LINE_H + noteLines.length * NOTE_H };
    nodes.push(n);
    byId.set(raw.id, n);
  }

  const rows = [...new Set(nodes.map((n) => n.row))].sort((a, b) => a - b);
  if (rows.length > LIMITS.rows) {
    fail('limit/rows', `行が ${rows.length} 本ある。上限は ${LIMITS.rows} 本。`,
      { count: rows.length, limit: LIMITS.rows }, ['同じ系統のデータを 1 行にまとめる']);
  }

  // 同じ段の同じ行に 2 つ置くと、どちらが先か読めない
  const cell = new Map();
  for (const n of nodes) {
    const key = `${n.stageIdx}:${n.row}`;
    if (cell.has(key)) {
      fail('layout/cell-collision', `段 "${n.stage}" の行 ${n.row} に "${cell.get(key)}" と "${n.id}" が重なっている。`,
        { stage: n.stage, row: n.row, ids: [cell.get(key), n.id] },
        [`"${n.id}" の row を ${Math.max(...rows) + 1} にする`, `"${n.id}" を別の段へ移す`]);
    }
    cell.set(key, n.id);
  }

  const rowHeights = rows.map((r) => Math.max(...nodes.filter((n) => n.row === r).map((n) => n.h), 60));
  const rowTop = new Map();
  let y = MARGIN + FRAME_TITLE;
  rows.forEach((r, i) => { rowTop.set(r, y); y += rowHeights[i] + ROW_GAP; });
  const bodyH = y - ROW_GAP - (MARGIN + FRAME_TITLE);

  const stageWidths = stages.map((_, i) => Math.max(160, ...nodes.filter((n) => n.stageIdx === i).map((n) => n.w)));
  const stageX = [];
  let x = MARGIN;
  stages.forEach((_, i) => { stageX.push(x); x += stageWidths[i] + STAGE_GAP; });
  // 枠の下端に余白を取る。取らないと一番背の高いノードが枠の下辺に接し、
  // 行の中で上下中央寄せしているぶん枠を突き破って見える
  const frameH = FRAME_TITLE + bodyH + FRAME_PAD;
  const viewBox = [Math.ceil(x - STAGE_GAP + MARGIN), Math.ceil(MARGIN * 2 + frameH)];

  for (const n of nodes) {
    n.x = stageX[n.stageIdx] + (stageWidths[n.stageIdx] - n.w) / 2;
    n.y = rowTop.get(n.row) + (rowHeights[rows.indexOf(n.row)] - n.h) / 2;
  }

  const edges = (ir.edges || []).map((e, i) => {
    const s = byId.get(e.from); const t = byId.get(e.to);
    if (!s || !t) {
      fail('input/unknown-ref', `関係 ${e.from} -> ${e.to} が存在しないノードを指している。`,
        { from: e.from, to: e.to, missing: [!s && e.from, !t && e.to].filter(Boolean) }, ['from / to を実在する id に直す']);
      return null;
    }
    if (t.stageIdx < s.stageIdx) {
      fail('layout/backwards', `関係 ${e.from} -> ${e.to} が段を遡っている（${s.stage} → ${t.stage}）。`,
        { from: e.from, to: e.to, fromStage: s.stage, toStage: t.stage },
        ['向きを入れ替える', '戻りが本当にあるなら、その相手を後段の kind: governance として置く']);
    }
    return { ...e, id: e.id || `edge-${i}`, s, t };
  }).filter(Boolean);

  const reached = new Set(edges.flatMap((e) => [e.from, e.to]));
  for (const n of nodes) {
    if (nodes.length > 1 && !reached.has(n.id)) {
      fail('layout/orphan', `"${n.id}" がどの関係にも繋がっていない。`, { id: n.id }, ['前後の段と線で繋ぐ', 'ノードを外す']);
    }
  }

  for (const e of edges) {
    const { s, t } = e;
    const sy = s.y + s.h / 2; const ty = t.y + t.h / 2;
    if (s.stageIdx === t.stageIdx) {
      const down = t.y > s.y;
      const cx = s.x + s.w / 2;
      e.points = roundCorners([[cx, down ? s.y + s.h : s.y], [t.x + t.w / 2, down ? t.y : t.y + t.h]]);
      continue;
    }
    const raw = Math.abs(sy - ty) < 1
      ? [[s.x + s.w, sy], [t.x, ty]]
      : [[s.x + s.w, sy], [(s.x + s.w + t.x) / 2, sy], [(s.x + s.w + t.x) / 2, ty], [t.x, ty]];
    e.points = roundCorners(raw);
  }

  if (problems.length) return { ok: false, problems };

  const primitives = [];
  const labels = [];
  // ノードも避ける対象に入れる。ラベル同士だけ見ても、箱の縁に重なれば同じく読めない
  const placedLabels = nodes.map((n) => ({ x: n.x, y: n.y, w: n.w, h: n.h }));
  stages.forEach((st, i) => {
    primitives.push(...scene.roundedRect(`stage-${i}`, 'stage', [stageX[i] - FRAME_PAD, MARGIN, stageWidths[i] + FRAME_PAD * 2, frameH], { cls: 'stage', radius: 12, strength: 0.5 }));
    primitives.push(...scene.text(`stage-${i}`, 'stage-label', {
      x: stageX[i] + stageWidths[i] / 2, y: MARGIN + 19, lines: [st.label], size: 12.5, weight: 600, anchor: 'middle', cls: 'stage-label',
    }));
  });
  for (const e of edges) {
    primitives.push(...scene.polyline(e.id, 'edge', e.points, { cls: `edge${e.style === 'dashed' ? ' edge-dashed' : ''}`, dashed: e.style === 'dashed' }));
    primitives.push(...scene.polygon(`${e.id}-arrow`, 'arrow', arrowhead(e.points), { cls: 'arrow' }));
    if (e.label) {
      const w = measure(e.label, EDGE_PX) + LABEL_PAD;
      const [lx, ly] = placeLabel(e.points, w, LABEL_H, placedLabels, viewBox);
      labels.push(...scene.plainRect(e.id, 'edge-label-bg', [lx - w / 2, ly - LABEL_H / 2, w, LABEL_H], { cls: 'edge-label-bg' }));
      labels.push(...scene.text(e.id, 'edge-label', { x: lx, y: ly, lines: [e.label], size: EDGE_PX, anchor: 'middle', cls: 'edge-label' }));
    }
  }
  for (const n of nodes) {
    primitives.push(...scene.roundedRect(n.id, 'node', [n.x, n.y, n.w, n.h], { cls: `node node-${n.kind}`, radius: 6 }));
    if (n.icon) {
      const iy = n.y + ICON_INSET;
      const ix = n.x + n.w - ICON - ICON_INSET;
      const icon = scene.icon(n.id, n.icon, { x: ix, y: iy, size: ICON });
      if (!icon[0].opaque) primitives.push(...scene.rect(`${n.id}-pad`, 'icon-pad', [ix - 4, iy - 4, ICON + 8, ICON + 8], { cls: 'icon-pad', strength: 1.3 }));
      primitives.push(...icon);
    }
    // アイコンは右上にいるので、その幅を除いた領域の中央へ寄せる。
    // ノードの全幅で中央寄せすると、ラベルがアイコン側へはみ出して重なる
    const textCx = n.x + (n.w - (n.icon ? ICON + ICON_INSET : 0)) / 2;
    const blockH = n.lines.length * LINE_H + n.noteLines.length * NOTE_H;
    let ty = n.y + n.h / 2 - blockH / 2 + LINE_H / 2;
    primitives.push(...scene.text(n.id, 'node-label', { x: textCx, y: ty, lines: n.lines, size: LABEL_PX, weight: 600, anchor: 'middle', lineHeight: LINE_H, cls: 'node-label' }));
    ty += n.lines.length * LINE_H;
    if (n.noteLines.length) {
      primitives.push(...scene.text(n.id, 'node-note', { x: textCx, y: ty, lines: n.noteLines, size: NOTE_PX, anchor: 'middle', lineHeight: NOTE_H, cls: 'node-note' }));
    }
  }
  primitives.push(...labels);

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'dataflow', viewBox },
      semantics: {
        // 段は一方向でも、行をまたぐ線は同じ縦の通り道を逆向きに共有する（実測: 2 行 2 段の
        // 最小の図で、2 本が x も y 区間も完全に一致した）。重なった線は 1 本にしか見えないので、
        // どこから来てどこへ行くかは一点から辿れないと読めない。データは流れるので線も流す。
        focus: 'flow',
        nodes: nodes.map((n) => ({ id: n.id, label: n.label, kind: n.kind, bbox: [n.x, n.y, n.w, n.h] })),
        edges: edges.map((e) => ({ id: e.id, from: e.from, to: e.to, label: e.label || null })),
        groups: stages.map((st, i) => ({ id: `stage-${i}`, label: st.label, wraps: nodes.filter((n) => n.stageIdx === i).map((n) => n.id) })),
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
