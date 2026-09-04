// skill 型のコンパイラ。スキルの実行手順を列で追う図。
//
// **箱の所有者はレンダラー。** ラベルを測って箱の大きさを決め、それから列へ置く。
// architecture とは所有権が逆（あちらは作者が pos/size を持ち、収まらなければ拒否する）。
// 共通にすると、architecture は手置き座標に重なりが生まれ、skill は日本語ラベルが切れる。
//
// 順序は measure → size → place → ports/routes → labels/arrowheads → validate → rough materialize。
import { measure, wrap } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { PAD_X, PAD_Y, LINE_H, NOTE_H, LABEL_PX as EDGE_PX, LABEL_PAD, LABEL_H, FRAME_TITLE, FRAME_PAD } from '../shared/spacing.mjs';
import { roundCorners, arrowhead, placeLabel } from '../shared/geometry.mjs';

export const LIMITS = {
  // これを超えるのは粒度が細かすぎるサイン。図は手順の骨格を運ぶもので、SKILL.md の写しではない。
  nodes: 20,
  cols: 12,
  stages: 5,
  noteChars: 24,
};

export const KINDS = {
  start: { shape: 'pill', legend: '開始' },
  step: { shape: 'rect', legend: '手順' },
  decision: { shape: 'diamond', legend: '判断' },
  reference: { shape: 'rect', legend: '参照ファイル' },
  script: { shape: 'rect', legend: 'スクリプト' },
  agent: { shape: 'rect', legend: 'サブエージェント' },
  gate: { shape: 'rect', legend: '検証・ゲート' },
  end: { shape: 'pill', legend: '完了' },
};

const LABEL_PX = 15;
const NOTE_PX = 12;
const MIN_W = 150;
const MAX_W = 250;
const COL_GAP = 104;
const ROW_GAP = 34;
const STAGE_GAP = 46;
// 左端は帯の番号のぶんだけ広く取る。段の枠と重なると番号が読めない。
const MARGIN = 40;
const BAND_NO_GUTTER = 30;
// 1 本の帯に全部並べると横長になりすぎ、全体表示で文字が読めなくなる。
// 段があるなら段の境目で折る（段が帯をまたぐと枠が割れて見出しが二重に出る）。
//
// 5 は実測値。6 だと日本語ラベルの 6 列で 8.6px になり、**作者が列を削っても
// ラベルを縮めても layout/unreadable-at-fit を通せなくなる**。4 まで減らすと今度は
// 縦に伸びて 7.4px。折る位置はレンダラーの責任なので、ここで吸収する。
const MAX_COLS_PER_BAND = 5;
const BAND_GAP = 120;

// 縦に走る x を選ぶ。ノードと、既に通した縦の通り道の両方を避ける。
// **3 種類の経路すべてがこれを通る。**どれか 1 つでも素通しにすると、そこだけ
// 無関係なノードを貫通する（実測: 同じ列に積まれた 3 つ目のノードと、
// 戻り線の立ち上がりが行き先と同じ列にいた別のノードで起きた）。
function freeXFactory(all, claimed) {
  const spans = (a, b, c, d) => Math.min(a, b) < Math.max(c, d) && Math.max(a, b) > Math.min(c, d);
  return (want, lo, hi) => {
    const blocks = (x) => all.some((n) => x > n.x - 16 && x < n.x + n.w + 16 && spans(lo, hi, n.y, n.y + n.h))
      || claimed.some((c) => Math.abs(c.x - x) < 18 && spans(lo, hi, c.lo, c.hi));
    let out = want;
    if (blocks(want)) {
      out = want;
      for (let d = 20; d < 900; d += 20) {
        if (!blocks(want + d)) { out = want + d; break; }
        if (!blocks(want - d)) { out = want - d; break; }
      }
    }
    claimed.push({ x: out, lo: Math.min(lo, hi), hi: Math.max(lo, hi) });
    return out;
  };
}

// 同じ列に積まれたノードは上下でつなぐ。左右の辺から出すと、隣り合っているのに
// 図の下まで潜って回り込む。ただし**間に 3 つ目が積まれていたら列の外を回す** —
// まっすぐ落とすとその 3 つ目を貫通し、経由していると読まれる。
function verticalRoute(s, t, all, free) {
  const down = t.y > s.y;
  const sx = s.x + s.w / 2, tx = t.x + t.w / 2;
  const sy = down ? s.y + s.h : s.y;
  const ty = down ? t.y : t.y + t.h;
  const between = all.filter((n) => n.id !== s.id && n.id !== t.id && n.band === s.band && n.col === s.col
    && Math.min(sy, ty) < n.y + n.h && Math.max(sy, ty) > n.y);
  if (!between.length) {
    const mid = (sy + ty) / 2;
    return sx === tx ? [[sx, sy], [tx, ty]] : [[sx, sy], [sx, mid], [tx, mid], [tx, ty]];
  }
  const step = down ? 18 : -18;
  const x = free(Math.max(...between.map((n) => n.x + n.w), s.x + s.w, t.x + t.w) + 26, sy + step, ty - step);
  return [[sx, sy], [sx, sy + step], [x, sy + step], [x, ty - step], [tx, ty - step], [tx, ty]];
}

// 列をまたぐ関係。前進は右→左、戻りは左→左で下を回す。
// 間の列にノードがいるときは、その下を回す。まっすぐ引くと関係のないノードを横切り、
// ラベルもその上に乗って両方読めなくなる。
function lateralRoute(s, t, forward, lane, blockers = [], free = null) {
  const sy = s.port ?? s.y + s.h / 2;
  const ty = t.port ?? t.y + t.h / 2;
  const sx = forward ? s.x + s.w : s.x;
  const tx = forward ? t.x : t.x + t.w;
  if (forward) {
    if (blockers.length) {
      const dip = Math.max(...blockers.map((n) => n.y + n.h), s.y + s.h, t.y + t.h) + 30;
      return [[sx, sy], [sx + 24, sy], [sx + 24, dip], [tx - 24, dip], [tx - 24, ty], [tx, ty]];
    }
    if (Math.abs(sy - ty) < 0.5) return [[sx, sy], [tx, ty]];
    const mx = (sx + tx) / 2;
    return [[sx, sy], [mx, sy], [mx, ty], [tx, ty]];
  }
  const dip = Math.max(s.y + s.h, t.y + t.h) + 40 + lane * 22;
  // 立ち上がりは行き先の列の外。同じ列に別のノードが積まれていると、
  // ここが素通しだとそれを貫通する
  const down = free ? free(sx - 28, sy, dip) : sx - 28;
  const up = free ? free(tx + 28, dip, ty) : tx + 28;
  return [[sx, sy], [down, sy], [down, dip], [up, dip], [up, ty], [tx, ty]];
}

// 帯をまたぐ関係は帯と帯の間を通す。ここで守るべきことが 3 つある。
//   1. 列の外側へ出てから縦に落ちる。真下へ落とすと、同じ列に積まれたノードを貫通する
//   2. 線ごとに別のレーンへ振る。同じ高さに重ねると何本あるか読めない
//   3. 走る高さは枠と枠の間。枠の縁に重ねると枠の一部に見える
function wrapRoute(s, t, lane, all, free) {
  const colOf = (n) => all.filter((o) => o.band === n.band && o.col === n.col);
  // 同じノードへ戻る線が複数あるなら、辺の別々の場所へ入れる。中心へ揃えると
  // 手前で合流して 1 本になり、何本戻ってきているのか読めない
  const from = s.port ?? s.y + s.h / 2;
  const to = t.port ?? t.y + t.h / 2;
  const top = s.bandTop + FRAME_TITLE + s.bandH + FRAME_PAD;
  const y = top + 22 + lane * 20;

  // 縦に走る x は**両方の帯で**空いていること。帯ごとに x を振り直すので、
  // 片方の帯の列から決めた x が、もう片方の帯の別のノードと重なる
  // （実測: 帯 1 の列から決めた立ち上がりが帯 2 の "HTML を返す" を貫通した）。
  const sx = free(Math.max(...colOf(s).map((n) => n.x + n.w)) + 26, from, y);
  const tx = free(Math.min(...colOf(t).map((n) => n.x)) - 26, y, to);
  // 立ち上がりが行き先の右側に回り込むことがある。そのまま左の縁へ向かわせると
  // 箱の上を横切って反対側から矢が刺さるので、近いほうの縁へ入れる
  const enter = tx < t.x ? t.x : t.x + t.w;
  return [[s.x + s.w, from], [sx, from], [sx, y], [tx, y], [tx, to], [enter, to]];
}

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  if (ir.nodes.length > LIMITS.nodes) {
    fail('limit/nodes', `ノードが ${ir.nodes.length} 個ある。skill の上限は ${LIMITS.nodes} 個。`,
      { count: ir.nodes.length, limit: LIMITS.nodes },
      ['原則や背景をノードにしない。行為と判断だけを取る', '細かい手順をまとめる']);
  }

  const nodes = [];
  const byId = new Map();
  for (const raw of ir.nodes) {
    if (byId.has(raw.id)) fail('input/duplicate-id', `ノード id "${raw.id}" が重複している。`, { id: raw.id }, ['一意な id を付ける']);
    if (!KINDS[raw.kind]) {
      fail('input/unknown-kind', `"${raw.id}" の kind "${raw.kind}" は未定義。`,
        { id: raw.id, kind: raw.kind, known: Object.keys(KINDS) }, [`kind を ${Object.keys(KINDS).join(' / ')} のどれかにする`]);
    }
    if (!Number.isInteger(raw.col) || raw.col < 0) {
      fail('input/shape', `"${raw.id}" の col が 0 以上の整数でない。`, { id: raw.id, col: raw.col }, ['col に工程の順序を 0 から振る']);
      continue;
    }
    if (raw.note && raw.note.length > LIMITS.noteChars) {
      fail('limit/note', `"${raw.id}" の note が ${raw.note.length} 文字ある。上限は ${LIMITS.noteChars} 文字。`,
        { id: raw.id, length: raw.note.length, limit: LIMITS.noteChars }, ['note はコマンド名・対象・条件だけにする', 'label 側を見直す']);
    }
    // measure → size。**note も見る。** ラベルだけで決めると、短いラベルに長い注記が
    // 付いたときに箱が最小幅のままになり、注記だけが折り返される
    const natural = Math.max(measure(raw.label, LABEL_PX, 600), raw.note ? measure(raw.note, NOTE_PX) : 0) + PAD_X * 2;
    const w = Math.min(MAX_W, Math.max(MIN_W, Math.ceil(natural)));
    const inner = w - PAD_X * 2;
    const lines = wrap(raw.label, LABEL_PX, inner, { weight: 600, maxLines: 3 });
    const noteLines = raw.note ? wrap(raw.note, NOTE_PX, inner, { maxLines: 2 }) : [];
    const shape = KINDS[raw.kind]?.shape || 'rect';
    const n = {
      ...raw, w, lines, noteLines, shape,
      h: PAD_Y * 2 + lines.length * LINE_H + noteLines.length * NOTE_H,
    };
    if (shape === 'diamond') { n.w += 46; n.h += 22; }
    nodes.push(n);
    byId.set(raw.id, n);
  }

  const cols = [...new Set(nodes.map((n) => n.col))].sort((a, b) => a - b);
  if (cols.length > LIMITS.cols) {
    fail('limit/cols', `列が ${cols.length} 本ある。上限は ${LIMITS.cols} 本。`,
      { count: cols.length, limit: LIMITS.cols }, ['続きの手順を同じ列へ縦に積んで列を節約する']);
  }

  // 段は全ノードに付けるか、全く付けないかのどちらか。混在は枠が飛び地になって読めない。
  const staged = nodes.filter((n) => n.stage);
  if (staged.length && staged.length !== nodes.length) {
    fail('input/stage-mixed', `stage を持つノードが ${staged.length} 個、持たないノードが ${nodes.length - staged.length} 個ある。`,
      { withStage: staged.length, without: nodes.length - staged.length },
      ['全ノードに stage を付ける', 'stage を全部外す']);
  }
  const stageNames = [...new Set(nodes.map((n) => n.stage).filter(Boolean))];
  if (stageNames.length > LIMITS.stages) {
    fail('limit/stages', `段が ${stageNames.length} 個ある。上限は ${LIMITS.stages} 個。`,
      { count: stageNames.length, limit: LIMITS.stages }, ['段は工程のまとまり。手順を数えているなら段ではない']);
  }
  // 同じ列のノードは同じ段。段は列の連続した範囲でなければ枠が分裂する。
  for (const c of cols) {
    const inCol = nodes.filter((n) => n.col === c);
    const names = [...new Set(inCol.map((n) => n.stage))];
    if (names.length > 1) {
      fail('input/stage-split', `列 ${c} に段 ${names.join(' と ')} が混ざっている。`,
        { col: c, stages: names }, ['同じ列のノードは同じ段にする']);
    }
  }
  if (staged.length === nodes.length) {
    const seen = new Map();
    for (const c of cols) {
      const name = nodes.find((n) => n.col === c).stage;
      if (seen.has(name) && seen.get(name) !== c - 1) {
        fail('input/stage-gap', `段 "${name}" の列が連続していない。`,
          { stage: name, col: c }, ['同じ段のノードを連続した col へ置く']);
      }
      seen.set(name, c);
    }
  }

  const heightOf = (c) => {
    const col = nodes.filter((n) => n.col === c);
    return col.reduce((t, n) => t + n.h, 0) + ROW_GAP * (col.length - 1);
  };

  // 帯へ割る。段があるなら段の切れ目で折り、無いなら本数を揃えて割る。
  const bands = [];
  if (staged.length === nodes.length) {
    const runs = [];
    for (const c of cols) {
      const name = nodes.find((n) => n.col === c).stage;
      const last = runs[runs.length - 1];
      if (last && last.stage === name) last.cols.push(c);
      else runs.push({ stage: name, cols: [c] });
    }
    let cur = [];
    for (const run of runs) {
      if (cur.length && cur.length + run.cols.length > MAX_COLS_PER_BAND) { bands.push(cur); cur = []; }
      for (const c of run.cols) {
        if (cur.length === MAX_COLS_PER_BAND) { bands.push(cur); cur = []; }
        cur.push(c);
      }
    }
    if (cur.length) bands.push(cur);
  } else {
    const count = Math.ceil(cols.length / MAX_COLS_PER_BAND);
    const per = Math.ceil(cols.length / count);
    cols.forEach((c, i) => ((bands[Math.floor(i / per)] ??= []).push(c)));
  }

  // place
  let top = MARGIN;
  let maxX = 0;
  for (const bandCols of bands) {
    const bandH = Math.max(...bandCols.map(heightOf));
    let x = MARGIN + BAND_NO_GUTTER;
    let prevStage;
    for (const c of bandCols) {
      const col = nodes.filter((n) => n.col === c);
      const stage = col[0]?.stage;
      if (prevStage !== undefined && stage !== prevStage) x += STAGE_GAP;
      prevStage = stage;
      const colW = Math.max(...col.map((n) => n.w));
      let y = top + FRAME_TITLE + (bandH - heightOf(c)) / 2;
      for (const n of col) {
        n.x = x + (colW - n.w) / 2;
        n.y = y;
        n.band = bands.indexOf(bandCols);
        n.bandTop = top;
        n.bandH = bandH;
        y += n.h + ROW_GAP;
      }
      x += colW + COL_GAP;
    }
    maxX = Math.max(maxX, x - COL_GAP);
    top += FRAME_TITLE + bandH + FRAME_PAD + BAND_GAP;
  }
  // ノードの範囲。線とラベルは列の外へ回り込むので、経路を決めたあとで広げ直す
  const viewBox = [Math.ceil(maxX + MARGIN), Math.ceil(top - BAND_GAP + MARGIN)];

  // 段の枠は帯ごとに切る。帯をまたぐ 1 枚の枠にすると見出しが二重に出る。
  const stages = [];
  for (const name of stageNames) {
    for (const band of [...new Set(nodes.filter((n) => n.stage === name).map((n) => n.band))]) {
      const members = nodes.filter((n) => n.stage === name && n.band === band);
      const sx = Math.min(...members.map((n) => n.x)) - FRAME_PAD;
      stages.push({
        id: `stage-${stages.length}`, label: name, x: sx, y: members[0].bandTop,
        w: Math.max(...members.map((n) => n.x + n.w)) + FRAME_PAD - sx,
        // 下端の余白。取らないと一番背の高い列のノードが枠の下辺に接する
        h: FRAME_TITLE + members[0].bandH + FRAME_PAD,
      });
    }
  }

  // ports/routes。1 点に線を集めると束になって行き先が追えないので辺の上に振り分ける
  const edges = (ir.edges || []).map((e, i) => {
    const s = byId.get(e.from); const t = byId.get(e.to);
    if (!s || !t) {
      fail('input/unknown-ref', `関係 ${e.from} -> ${e.to} が存在しないノードを指している。`,
        { from: e.from, to: e.to, missing: [!s && e.from, !t && e.to].filter(Boolean) }, ['from / to を実在する id に直す']);
      return null;
    }
    return { ...e, id: e.id || `edge-${i}`, s, t, sameCol: s.col === t.col && s.band === t.band, forward: t.col > s.col, wrapped: s.band !== t.band };
  }).filter(Boolean);

  const reached = new Set(edges.flatMap((e) => [e.from, e.to]));
  for (const n of nodes) {
    if (nodes.length > 1 && !reached.has(n.id)) {
      fail('layout/orphan', `"${n.id}" がどの関係にも繋がっていない。`, { id: n.id }, ['前後の手順と線で繋ぐ', 'ノードを外す']);
    }
  }

  const groups = new Map();
  for (const e of edges) {
    if (e.sameCol) continue;
    const side = e.forward ? 'r' : 'l';
    for (const [node, isOut] of [[e.s, true], [e.t, false]]) {
      const key = `${node.id}|${isOut ? 'out' : 'in'}${side}`;
      if (!groups.has(key)) groups.set(key, { node, isOut, list: [] });
      groups.get(key).list.push(e);
    }
  }
  for (const { node, isOut, list } of groups.values()) {
    list.sort((a, b) => {
      const p = isOut ? a.t : a.s; const q = isOut ? b.t : b.s;
      return (p.y + p.h / 2) - (q.y + q.h / 2);
    });
    list.forEach((e, i) => {
      const f = list.length === 1 ? 0.5 : (i + 1) / (list.length + 1);
      const y = node.y + 12 + (node.h - 24) * f;
      if (isOut) e.sPort = y; else e.tPort = y;
    });
  }
  const back = edges.filter((e) => !e.forward && !e.sameCol && !e.wrapped).sort((a, b) => Math.abs(b.s.x - b.t.x) - Math.abs(a.s.x - a.t.x));
  back.forEach((e, i) => { e.lane = i; });
  // 帯をまたぐ線は本数ぶんのレーンへ。長いものを外側（下）へ置くと交差が減る
  edges.filter((e) => e.wrapped)
    .sort((a, b) => Math.abs(b.s.x - b.t.x) - Math.abs(a.s.x - a.t.x))
    .forEach((e, i) => { e.wrapLane = i; });

  // 間の列にいて、その関係が通る高さに掛かっているノード
  const blockersFor = (e) => {
    if (!e.forward || e.wrapped) return [];
    const lo = Math.min(e.s.col, e.t.col), hi = Math.max(e.s.col, e.t.col);
    const top = Math.min(e.sPort ?? e.s.y, e.tPort ?? e.t.y) - 12;
    const bottom = Math.max(e.sPort ?? e.s.y + e.s.h, e.tPort ?? e.t.y + e.t.h) + 12;
    return nodes.filter((n) => n.band === e.s.band && n.col > lo && n.col < hi
      && n.y < bottom && n.y + n.h > top);
  };

  const claimedX = [];
  const free = freeXFactory(nodes, claimedX);
  for (const e of edges) {
    const raw = e.sameCol ? verticalRoute(e.s, e.t, nodes, free)
      : e.wrapped ? wrapRoute({ ...e.s, port: e.sPort }, { ...e.t, port: e.tPort }, e.wrapLane ?? 0, nodes, free)
        : lateralRoute({ ...e.s, port: e.sPort }, { ...e.t, port: e.tPort }, e.forward, e.lane ?? 0, blockersFor(e), free);
    // 丸めた結果を points にする。検証と描画で別の幾何を持たない
    e.points = roundCorners(raw);
  }

  if (problems.length) return { ok: false, problems };

  const primitives = [];
  const labels = [];
  // ラベルはノードも避ける。箱の縁に重なれば同じく読めない
  const placed = nodes.map((n) => ({ x: n.x, y: n.y, w: n.w, h: n.h }));
  // 帯の番号。俯瞰したとき、どの順で読むかを最初に示す
  if (bands.length > 1) {
    for (let i = 0; i < bands.length; i += 1) {
      const first = nodes.find((n) => n.band === i);
      if (!first) continue;
      primitives.push(...scene.text(`band-${i}`, 'band-no', {
        x: MARGIN / 2, y: first.bandTop + FRAME_TITLE + first.bandH / 2,
        lines: [String(i + 1)], size: 22, weight: 700, anchor: 'middle', cls: 'band-no',
      }));
    }
  }
  for (const s of stages) {
    primitives.push(...scene.roundedRect(s.id, 'stage', [s.x, s.y, s.w, s.h], { cls: 'stage', radius: 12, strength: 0.6 }));
    primitives.push(...scene.text(s.id, 'stage-label', { x: s.x + FRAME_PAD, y: s.y + 19, lines: [s.label], size: 12.5, weight: 600, cls: 'stage-label' }));
  }
  for (const e of edges) {
    primitives.push(...scene.polyline(e.id, 'edge', e.points, { cls: `edge${e.forward || e.sameCol ? '' : ' edge-back'}`, dashed: !e.forward && !e.sameCol }));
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
      primitives.push(...scene.roundedRect(n.id, 'node', [n.x, n.y, n.w, n.h], {
        cls,
        radius: n.shape === 'pill' ? Math.min(n.h / 2, 22) : 6,
        dashed: n.kind === 'reference',
        hachure: n.kind === 'script',
      }));
    }
    const blockH = n.lines.length * LINE_H + n.noteLines.length * NOTE_H;
    let ty = n.y + n.h / 2 - blockH / 2 + LINE_H / 2;
    // 開始と完了は濃い塗りなので、文字を反転させないと読めない
    const onDark = n.kind === 'start' || n.kind === 'end' ? ' on-terminal' : '';
    primitives.push(...scene.text(n.id, 'node-label', { x: n.x + n.w / 2, y: ty, lines: n.lines, size: LABEL_PX, weight: 600, anchor: 'middle', lineHeight: LINE_H, cls: `node-label${onDark}` }));
    ty += n.lines.length * LINE_H;
    if (n.noteLines.length) {
      primitives.push(...scene.text(n.id, 'node-note', { x: n.x + n.w / 2, y: ty, lines: n.noteLines, size: NOTE_PX, anchor: 'middle', lineHeight: NOTE_H, cls: `node-note${onDark}` }));
    }
  }
  primitives.push(...labels);

  // 帯をまたぐ線は列の外側へ立ち上がるので、ノードだけで決めた枠からはみ出す。
  // 枠の外は黙って切れるので、回り込んだ線とその見出しのぶんを足す
  for (const e of edges) {
    for (const [px, py] of e.points) {
      viewBox[0] = Math.max(viewBox[0], Math.ceil(px + MARGIN));
      viewBox[1] = Math.max(viewBox[1], Math.ceil(py + MARGIN));
    }
  }
  for (const r of placed) {
    viewBox[0] = Math.max(viewBox[0], Math.ceil(r.x + r.w + MARGIN));
    viewBox[1] = Math.max(viewBox[1], Math.ceil(r.y + r.h + MARGIN));
  }

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'skill', viewBox },
      semantics: {
        // 戻り線と帯またぎがあり、次にどこへ行くかを辿らせたい
        focus: 'flow',
        nodes: nodes.map((n) => ({ id: n.id, label: n.label, kind: n.kind, bbox: [n.x, n.y, n.w, n.h] })),
        edges: edges.map((e) => ({ id: e.id, from: e.from, to: e.to, label: e.label || null })),
        groups: stages.map((s) => ({ id: s.id, label: s.label, wraps: nodes.filter((n) => n.stage === s.label).map((n) => n.id) })),
        views: ir.meta.views || [],
        source: ir.meta.source || null,
        // 見本は図と同じ描き方にする。線種と塗り方も役割を運ぶので、色だけでは足りない
        legend: [...new Set(nodes.map((n) => n.kind))]
          .map((kind) => ({ kind, label: KINDS[kind].legend, dashed: kind === 'reference', hachure: kind === 'script' })),
      },
      primitives,
    },
  };
  // 凡例は型ごとの配置に関わらないので、図が固まってから下へ足す
  attachLegend(built.scene);
  return built;
}
