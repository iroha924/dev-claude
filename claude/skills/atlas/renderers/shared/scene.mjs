// 解決済みシーン。**幾何を持つのはここだけ。**
//
// 型別コンパイラがこのモジュールの生成関数を使ってシーンを組み立て、出力側（HTML / SVG / PNG）は
// それを順に置くだけにする。出力側が再計測・再配置・再配線をすると、形式ごとに図が別物になる。
//
// 色は焼き込まない。rough.js には形を出させるためのダミー色を渡し、実際の色は CSS クラスで
// 与える。焼き込むとテーマ切り替えが死ぬ。
import rough from './rough.mjs';
import { resolve as resolveIcon } from './icons.mjs';

const generator = rough.generator();

// rough.js の seed は 1..2^31。0 を渡すと毎回違う形になる（実測で確認）。
// 要素 ID と用途の組から導出して、要素が増減しても既存の揺れが変わらないようにする。
function fnv1a(str) {
  let h = 0x811c9dc5;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h;
}
export const seedFor = (stableId, role) => 1 + (fnv1a(`${stableId}/${role}`) % 0x7ffffffe);

// 手書きの強さ。図全体の揺れはここだけで決まる。
// 箱が大きいほど揺れは相対的に埋もれる。0.55 では 190x80 の箱が直線に見えた。
const HAND = 1.1;

// 塗り / ハッチ / 輪郭は set の種別で分ける。
// 実測: hachure の塗りは fillSketch で、toPaths の stroke に塗り色が入る。
// stroke の有無で判定すると、ハッチが輪郭として扱われてラベルを潰す。
const SET_CLASS = { fillPath: 'is-fill', fillSketch: 'is-hatch', path: 'is-stroke' };

// rough のパスからは元が矩形だったのか折れ線だったのか復元できない。
// 検査（線がノードを横切っていないか）は元の形を見る必要があるので、最初のパスへ残す。
// 別配列に持つと同じ幾何が二か所に出て、いずれ食い違う。
function roughPaths(drawable, { id, role, cls, source, dashed = false }) {
  // toPaths() は sets と同じ順に返る。順序が描画順そのものなので保つ。
  return generator.toPaths(drawable).map((p, i) => ({
    ...(i === 0 && source ? { source } : {}),
    kind: 'path',
    owner: id,
    role,
    // 種別は独立したクラスにする。cls へ接尾辞を足すと複数クラスの最後だけが繋がって壊れる。
    cls: `${cls} ${SET_CLASS[drawable.sets[i]?.type] || 'is-stroke'}${dashed ? ' is-dashed' : ''}`,
    d: p.d,
    strokeWidth: p.strokeWidth || 0,
    order: i,
  }));
}

const DUMMY = { stroke: '#000', fill: '#000' };

export function rect(id, role, [x, y, w, h], { cls = role, filled = true, hachure = false, dashed = false, strength = 1 } = {}) {
  return roughPaths(generator.rectangle(x, y, w, h, {
    ...DUMMY,
    disableMultiStroke: dashed,
    fill: filled ? DUMMY.fill : undefined,
    fillStyle: hachure ? 'hachure' : 'solid',
    hachureGap: 8,
    strokeLineDash: dashed ? [8, 6] : undefined,
    roughness: HAND * strength,
    bowing: HAND * 0.9 * strength,
    seed: seedFor(id, role),
  }), { id, role, cls, dashed, source: { shape: 'rect', x, y, w, h, radius: 0, dashed, hachure } });
}

// 角丸。rough.js に角丸矩形は無いので path で与える。
// 直角のままだと excalidraw らしさが出ず、図が硬くなる。
const roundRectPath = (x, y, w, h, r) => `M ${x + r} ${y} H ${x + w - r} Q ${x + w} ${y} ${x + w} ${y + r}`
  + ` V ${y + h - r} Q ${x + w} ${y + h} ${x + w - r} ${y + h}`
  + ` H ${x + r} Q ${x} ${y + h} ${x} ${y + h - r}`
  + ` V ${y + r} Q ${x} ${y} ${x + r} ${y} Z`;

export function roundedRect(id, role, [x, y, w, h], { cls = role, radius = 6, filled = true, hachure = false, dashed = false, strength = 1 } = {}) {
  return roughPaths(generator.path(roundRectPath(x, y, w, h, Math.min(radius, w / 2, h / 2)), {
    ...DUMMY,
    disableMultiStroke: dashed,
    fill: filled ? DUMMY.fill : undefined,
    fillStyle: hachure ? 'hachure' : 'solid',
    hachureGap: 8,
    strokeLineDash: dashed ? [8, 6] : undefined,
    roughness: HAND * strength,
    bowing: HAND * 0.9 * strength,
    seed: seedFor(id, role),
  }), { id, role, cls, dashed, source: { shape: 'rect', x, y, w, h, radius: Math.min(radius, w / 2, h / 2), dashed, hachure } });
}

export function polygon(id, role, points, { cls = role, filled = true, strength = 1 } = {}) {
  return roughPaths(generator.polygon(points, {
    ...DUMMY,
    fill: filled ? DUMMY.fill : undefined,
    fillStyle: 'solid',
    roughness: HAND * strength,
    bowing: HAND * 0.9 * strength,
    seed: seedFor(id, role),
  }), { id, role, cls, source: { shape: 'polygon', points } });
}

// エッジは第 1 段では polyline に限る。曲線を許すと、検証のための平坦化規則まで
// シーンの契約に入ってしまう。
// dashed は「破線として描かれる」の意味。rough は 1 本の線を 2 回重ねて描くので、
// そのまま stroke-dasharray を掛けると 2 本の破線が互いの隙間を埋めて実線に見える。
// 破線にする線だけ 1 本描きへ落とす（実測: 通常はサブパス 2、single は 1）。
export function polyline(id, role, points, { cls = role, strength = 1, dashed = false } = {}) {
  return roughPaths(generator.linearPath(points, {
    ...DUMMY,
    fill: undefined,
    disableMultiStroke: dashed,
    roughness: HAND * strength,
    bowing: HAND * 0.8 * strength,
    seed: seedFor(id, role),
  }), { id, role, cls, dashed, source: { shape: 'polyline', points } });
}

// ラベルの下敷き。手書きにすると線と競合して読みにくくなるので、これだけは静かな矩形にする。
export function plainRect(id, role, [x, y, w, h], { cls = role, rx = 3 } = {}) {
  return [{ kind: 'rect', owner: id, role, cls, x, y, w, h, rx }];
}

export function text(id, role, { x, y, lines, size, weight = 400, anchor = 'start', lineHeight, cls = role }) {
  return [{
    kind: 'text', owner: id, role, cls, x, y, size, weight, anchor,
    lineHeight: lineHeight ?? Math.round(size * 1.35),
    lines: Array.isArray(lines) ? lines : [lines],
  }];
}

// アイコンの内部 ID は「アイコン ID + 置く要素の ID」で分ける。
// 出現順で振ると、先頭に 1 個足しただけで後続すべての ID が変わり golden が全面差分になる。
export function icon(id, iconId, { x, y, size }) {
  const resolved = resolveIcon(iconId);
  const instance = `${iconId.replace(/[^a-zA-Z0-9]+/g, '_')}__${id.replace(/[^a-zA-Z0-9]+/g, '_')}`;
  const body = resolved.body.replace(/\bid="([^"]+)"/g, (_m, v) => `id="${instance}-${v}"`)
    .replace(/url\(#([^)]*)\)/g, (_m, v) => `url(#${instance}-${v})`)
    .replace(/\bhref="#([^"]*)"/g, (_m, v) => `href="#${instance}-${v}"`);
  return [{
    kind: 'icon', owner: id, role: 'icon', cls: 'icon',
    x, y, size, iconId, viewBox: resolved.viewBox, body, opaque: resolved.opaque,
  }];
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

// 全体表示で文字が読めるか。**数ではなく出た図を測る。**
// 列やノードの数で代用すると、ラベルが長い図を見逃す（実測: 列の上限ちょうどの
// workflow が 7.4px になり、上限の根拠だった「これなら読める」が成り立っていなかった）。
//
// 前提は 1440 x 900 の窓。見出しを引いた舞台が 1440 x 760 で、テンプレートの fit と
// 同じ 0.94 を掛ける。この前提を変えるならテンプレートの fit も一緒に動かす。
const STAGE = [1440, 760];
const READABLE_PX = 9;

export function readability(scene) {
  const [w, h] = scene.meta.viewBox;
  const k = Math.min(STAGE[0] / w, STAGE[1] / h) * 0.94;
  const sizes = scene.primitives.filter((p) => p.kind === 'text').map((p) => p.size);
  if (!sizes.length) return null;
  const at = Math.min(...sizes) * k;
  if (at >= READABLE_PX) return null;
  return {
    code: 'layout/unreadable-at-fit',
    message: `全体表示にすると一番小さい文字が ${at.toFixed(1)}px になる。${READABLE_PX}px を下回ると開いた時点で読めない。`,
    subject: { viewBox: [w, h], scale: Number(k.toFixed(3)), smallestPx: Number(at.toFixed(1)), need: READABLE_PX },
    supportedFixes: [
      '図が横長すぎる。列や段を減らして正方形へ寄せる',
      'ラベルと note を短くする（幅は一番長い文字列で決まる）',
      '話を 2 枚に分ける',
    ],
  };
}

// primitive の所有者はノードと関係の id で、読み筋とホバーはその id で図形を選ぶ。
// 重なると別のものが一緒に点くので、図全体で一意でなければならない。
export function ownerCollisions(scene) {
  const seen = new Map();
  const dup = [];
  for (const [kind, list] of [['ノード', scene.semantics.nodes], ['関係', scene.semantics.edges]]) {
    for (const x of list) {
      if (seen.has(x.id)) dup.push(`"${x.id}"（${seen.get(x.id)} と ${kind}）`);
      else seen.set(x.id, kind);
    }
  }
  if (!dup.length) return null;
  return {
    code: 'input/duplicate-id',
    message: `id が重複している: ${dup.join(' / ')}。読み筋とホバーは id で図形を選ぶので、重なると別のものが一緒に点く。`,
    subject: { duplicates: dup },
    supportedFixes: ['重複した id を付け直す', 'id を書かずに自動採番へ任せる'],
  };
}

export function toSvg(scene) {
  const [w, h] = scene.meta.viewBox;
  const out = [`<svg id="atlas-svg" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="${esc(scene.meta.title)}">`];
  for (const p of scene.primitives) {
    const own = ` data-owner="${esc(p.owner)}" data-role="${esc(p.role)}"`;
    if (p.kind === 'path') {
      out.push(`<path class="${esc(p.cls)}"${own} d="${p.d}"${p.strokeWidth ? ` stroke-width="${p.strokeWidth}"` : ''}/>`);
    } else if (p.kind === 'text') {
      const parts = p.lines.map((line, i) => `<tspan x="${p.x}" dy="${i === 0 ? 0 : p.lineHeight}">${esc(line)}</tspan>`).join('');
      out.push(`<text class="${esc(p.cls)}"${own} x="${p.x}" y="${p.y}" font-size="${p.size}" font-weight="${p.weight}" text-anchor="${p.anchor}">${parts}</text>`);
    } else if (p.kind === 'rect') {
      out.push(`<rect class="${esc(p.cls)}"${own} x="${p.x}" y="${p.y}" width="${p.w}" height="${p.h}" rx="${p.rx}"/>`);
    } else if (p.kind === 'icon') {
      out.push(`<svg class="${esc(p.cls)}"${own} x="${p.x}" y="${p.y}" width="${p.size}" height="${p.size}" viewBox="${p.viewBox}" overflow="visible">${p.body}</svg>`);
    }
  }
  out.push('</svg>');
  return out.join('\n');
}
