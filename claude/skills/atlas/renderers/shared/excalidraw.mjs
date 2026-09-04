// 解決済みシーンを .excalidraw へ落とす。
//
// **rough のパスをそのまま線として吐かない。** それでは見た目は一致しても、開いた先で
// 図形として掴めず編集できない。図形として出せば excalidraw 自身が rough.js で描き直すので、
// 見た目は揃い、しかも動かせる。
//
// 要素の必須項目は excalidraw の型定義から取った:
// packages/element/src/types.ts の _ExcalidrawElementBase と、
// packages/common/src/constants.ts の FONT_FAMILY / ROUNDNESS / TEXT_ALIGN。
import { light } from './palette.mjs';
import { measure } from './text.mjs';

const ROUNDNESS_LEGACY = 1;
const FONT_HELVETICA = 2; // 手書き書体は Latin しか持たず、日本語が別書体へ落ちて字種が割れる
const NOW = 0; // 決定的な出力にするため固定する。excalidraw は開いた時点で更新する

// 角の丸めで入れた細分点をそのまま渡すと、excalidraw 側の丸めと二重になり、
// 編集するときも掴む点が多すぎる。ほぼ一直線に並ぶ点を落として折れ点だけにする。
function simplify(points, tolerance = 1.2) {
  if (points.length <= 2) return points;
  const out = [points[0]];
  for (let i = 1; i < points.length - 1; i += 1) {
    const [ax, ay] = out[out.length - 1];
    const [bx, by] = points[i];
    const [cx, cy] = points[i + 1];
    const len = Math.hypot(cx - ax, cy - ay);
    const dist = len < 1e-6 ? Math.hypot(bx - ax, by - ay)
      : Math.abs((cx - ax) * (ay - by) - (ax - bx) * (cy - ay)) / len;
    if (dist > tolerance) out.push(points[i]);
  }
  out.push(points[points.length - 1]);
  return out;
}

let counter = 0;
const nextId = (owner, role) => `${owner}-${role}-${counter++}`.replace(/[^A-Za-z0-9_-]/g, '_');

function base(id, x, y, w, h, seed) {
  return {
    id, x, y, width: w, height: h, angle: 0, seed,
    strokeColor: light('line'), backgroundColor: 'transparent',
    fillStyle: 'solid', strokeWidth: 1.5, strokeStyle: 'solid',
    roundness: null, roughness: 1, opacity: 100,
    version: 1, versionNonce: seed, index: null, isDeleted: false,
    groupIds: [], frameId: null, boundElements: null, updated: NOW, link: null, locked: false,
  };
}

// cls から色を引く。パレットが正本なので、ここには色を書かない。
function colorsFor(cls) {
  const has = (t) => cls.split(/\s+/).includes(t);
  const kind = (cls.match(/node-([a-z-]+)/) || [])[1];
  const ARCHITECTURE = ['frontend', 'backend', 'database', 'cloud', 'security', 'queue', 'external'];
  const SKILL_FILL = { step: 'f-step', decision: 'f-decision', reference: 'f-reference', script: 'f-script', agent: 'f-agent', gate: 'f-gate', start: 'f-terminal', end: 'f-terminal' };

  if (has('group') || has('stage')) return { stroke: light('ink-faint'), background: light('group-fill'), width: 1 };
  if (has('icon-pad')) return { stroke: 'transparent', background: light('pad-fill'), width: 1 };
  if (has('arrow')) return { stroke: light('ink-soft'), background: light('ink-soft'), width: 1 };
  if (has('edge')) return { stroke: has('edge-emphasis') ? light('ink') : light('ink-soft'), width: has('edge-emphasis') ? 2 : 1.5 };
  if (kind && ARCHITECTURE.includes(kind)) return { stroke: light(kind), background: light('node-fill'), width: 1.5 };
  if (kind && SKILL_FILL[kind]) return { stroke: light('line'), background: light(SKILL_FILL[kind]), width: 1.5 };
  return { stroke: light('line'), background: light('node-fill'), width: 1.5 };
}

const textColor = (cls) => (cls.includes('on-terminal') ? light('on-terminal')
  : cls.includes('node-label') || cls.includes('band-no') ? light('ink') : light('ink-soft'));

export function toExcalidraw(scene) {
  counter = 0;
  const elements = [];
  const files = {};

  for (const p of scene.primitives) {
    if (p.kind === 'path' && p.source) {
      const c = colorsFor(p.cls);
      const seed = 1 + (counter * 2654435761) % 0x7ffffffe;
      const s = p.source;

      if (s.shape === 'rect') {
        const el = { ...base(nextId(p.owner, p.role), s.x, s.y, s.w, s.h, seed), type: 'rectangle' };
        Object.assign(el, {
          strokeColor: c.stroke, backgroundColor: c.background ?? 'transparent', strokeWidth: c.width,
          strokeStyle: s.dashed ? 'dashed' : 'solid',
          fillStyle: s.hachure ? 'hachure' : 'solid',
          roundness: s.radius > 0 ? { type: ROUNDNESS_LEGACY } : null,
        });
        elements.push(el);
      } else if (s.shape === 'polygon' && p.role === 'node') {
        // 菱形。多角形として出すより、excalidraw の diamond の方が掴んで動かせる
        const xs = s.points.map((q) => q[0]); const ys = s.points.map((q) => q[1]);
        const x = Math.min(...xs); const y = Math.min(...ys);
        elements.push({
          ...base(nextId(p.owner, p.role), x, y, Math.max(...xs) - x, Math.max(...ys) - y, seed),
          type: 'diamond', strokeColor: c.stroke, backgroundColor: c.background ?? 'transparent', strokeWidth: c.width,
        });
      } else if (s.shape === 'polyline') {
        // 矢頭は arrow 要素が持つので、別に描いた三角形は捨てる
        const pts = simplify(s.points);
        const [ox, oy] = pts[0];
        const xs = pts.map((q) => q[0]); const ys = pts.map((q) => q[1]);
        elements.push({
          ...base(nextId(p.owner, p.role), ox, oy, Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), seed),
          type: 'arrow',
          strokeColor: c.stroke, strokeWidth: c.width,
          strokeStyle: p.cls.includes('edge-dashed') || p.cls.includes('edge-back') ? 'dashed' : 'solid',
          points: pts.map(([qx, qy]) => [qx - ox, qy - oy]),
          startBinding: null, endBinding: null, startArrowhead: null, endArrowhead: 'arrow',
          roundness: { type: 2 },
        });
      }
      continue;
    }

    // ラベルの下敷き。これが無いと文字が線の上に直接乗って読めない
    if (p.kind === 'rect') {
      const seed = 1 + (counter * 2654435761) % 0x7ffffffe;
      elements.push({
        ...base(nextId(p.owner, p.role), p.x, p.y, p.w, p.h, seed),
        type: 'rectangle', strokeColor: 'transparent',
        backgroundColor: light('paper'), fillStyle: 'solid', strokeWidth: 1,
        roundness: p.rx > 0 ? { type: ROUNDNESS_LEGACY } : null, roughness: 0,
      });
      continue;
    }

    if (p.kind === 'text') {
      const lineHeight = p.lineHeight / p.size;
      p.lines.forEach((line, i) => {
        const seed = 1 + (counter * 2654435761) % 0x7ffffffe;
        // 文字数 × サイズ × 係数で見積もると、全角が 1em なぶん日本語が約 6 割の幅へ
        // クリップされる（実測: excalidraw で「キャッシュ」が「キャッ」で切れた）。
        // 校正済みの計測を使い、excalidraw 側のフォントとの差を余白で吸収する。
        // excalidraw のフォントはこちらの校正（-apple-system / Hiragino）より広いことがある。
        // 幅が足りないと文字が切れる。中央寄せは x = p.x - width/2 なので、
        // 広く取っても見た目の中心は動かない。足りない方向へ外すより広い方が安全。
        const width = measure(line, p.size, p.weight) * 1.2;
        const x = p.anchor === 'middle' ? p.x - width / 2 : p.x;
        elements.push({
          ...base(nextId(p.owner, `${p.role}-${i}`), x, p.y + i * p.lineHeight - p.size / 2, width, p.size * lineHeight, seed),
          type: 'text', strokeColor: textColor(p.cls), backgroundColor: 'transparent',
          fontSize: p.size, fontFamily: FONT_HELVETICA, text: line, originalText: line,
          textAlign: p.anchor === 'middle' ? 'center' : 'left', verticalAlign: 'top',
          containerId: null, autoResize: true, lineHeight,
        });
      });
      continue;
    }

    if (p.kind === 'icon') {
      const seed = 1 + (counter * 2654435761) % 0x7ffffffe;
      const fileId = p.iconId.replace(/[^A-Za-z0-9]/g, '_').padEnd(40, '0').slice(0, 40);
      files[fileId] = {
        mimeType: 'image/svg+xml',
        id: fileId,
        dataURL: `data:image/svg+xml;base64,${Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="${p.viewBox}">${p.body}</svg>`).toString('base64')}`,
        created: NOW,
      };
      elements.push({
        ...base(nextId(p.owner, 'icon'), p.x, p.y, p.size, p.size, seed),
        type: 'image', strokeColor: 'transparent', backgroundColor: 'transparent',
        fileId, status: 'saved', scale: [1, 1], crop: null,
      });
    }
  }

  return {
    type: 'excalidraw',
    version: 2,
    source: 'atlas',
    elements,
    appState: { viewBackgroundColor: light('paper'), gridSize: null },
    files,
  };
}
