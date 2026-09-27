// sequence 型のコンパイラ。参加者の縦線に沿って、やりとりを上から下へ並べる。
//
// 他の型と違い、**位置は作者が決めない**。x は参加者の並び順、y はメッセージの順序で決まる。
// 作者が書くのは順序だけで、幾何はここが全部決める。
//
// この型に固有の問題は「ラベルが参加者の間隔に収まらない」こと。
// 収まらなければ列を広げる。ラベルを削るのは意味を落とすので最後の手段。
import { measure, wrap, widestLine, SAFETY } from '../shared/text.mjs';
import * as scene from '../shared/scene.mjs';
import { attachLegend } from '../shared/legend.mjs';
import { suggest as suggestIcon } from '../shared/icons.mjs';
import { arrowhead } from '../shared/geometry.mjs';

export const LIMITS = {
  participants: 8,
  // 高さは通数でそのまま決まる（1 通 54px）ので、これを超えると全体表示で文字が読めなくなり
  // どのみち layout/unreadable-at-fit で落ちる。数える段階で早く伝えるためにここへ置く
  messages: 14,
  labelChars: 40,
};

export const KINDS = {
  call: { legend: '呼び出し', dashed: false },
  return: { legend: '戻り', dashed: true },
  async: { legend: '非同期', dashed: true },
  self: { legend: '自分への処理', dashed: false },
};

const HEAD_PX = 14.5;
const MSG_PX = 12.5;
const NOTE_PX = 12;
const HEAD_PAD = 20;
const HEAD_H = 70;
const HEAD_MIN_W = 130;
const HEAD_MAX_W = 210;
const ICON = 26;
const ROW_H = 54;
const SELF_H = 34;
const MARGIN = 40;
const GAP_MIN = 56;

export function compile(ir) {
  const problems = [];
  const fail = (code, message, subject, fixes) => problems.push({ code, message, subject, supportedFixes: fixes });

  const participants = ir.participants || [];
  if (participants.length < 2) {
    fail('input/shape', `参加者が ${participants.length} 人。sequence は 2 人以上のやりとりを描く型。`,
      { count: participants.length }, ['参加者を 2 人以上書く', '手順を描くなら skill か workflow を使う']);
    return { ok: false, problems };
  }
  if (participants.length > LIMITS.participants) {
    fail('limit/participants', `参加者が ${participants.length} 人いる。上限は ${LIMITS.participants} 人。`,
      { count: participants.length, limit: LIMITS.participants }, ['関心の外にいる参加者を外す', '図を分割する']);
  }
  if ((ir.messages || []).length > LIMITS.messages) {
    fail('limit/messages', `やりとりが ${ir.messages.length} 本ある。上限は ${LIMITS.messages} 本。`,
      { count: ir.messages.length, limit: LIMITS.messages }, ['往復をまとめる', '図を分割する']);
  }

  const index = new Map();
  const heads = participants.map((p, i) => {
    if (index.has(p.id)) fail('input/duplicate-id', `参加者 id "${p.id}" が重複している。`, { id: p.id }, ['一意な id を付ける']);
    index.set(p.id, i);
    if (p.icon) {
      const near = suggestIcon(p.icon);
      if (near) {
        fail('input/unknown-icon', `参加者 "${p.id}" のアイコン "${p.icon}" が同梱の索引にない。`,
          { id: p.id, icon: p.icon, near },
          near.length ? near.map((c) => `icon を "${c}" にする`) : ['atlas icons <ワード> で引き直す', 'icon を外す']);
      }
    }
    const hasIcon = Boolean(p.icon);
    const inner = HEAD_MAX_W - HEAD_PAD * 2 - (hasIcon ? ICON + 8 : 0);
    const lines = wrap(p.label, HEAD_PX, inner, { weight: 600, maxLines: 2 });
    const w = Math.min(HEAD_MAX_W, Math.max(HEAD_MIN_W,
      Math.ceil(widestLine(lines, HEAD_PX, 600) * SAFETY) + HEAD_PAD * 2 + (hasIcon ? ICON + 8 : 0)));
    return { ...p, i, lines, w, hasIcon };
  });

  const messages = (ir.messages || []).map((m, i) => {
    const from = index.get(m.from); const to = index.get(m.to);
    if (from === undefined || to === undefined) {
      fail('input/unknown-ref', `やりとり ${m.from} -> ${m.to} が participants にない相手を指している。`,
        { from: m.from, to: m.to, missing: [from === undefined && m.from, to === undefined && m.to].filter(Boolean) },
        ['from / to を participants の id にする']);
      return null;
    }
    const kind = m.kind || (from === to ? 'self' : 'call');
    if (!KINDS[kind]) {
      fail('input/unknown-kind', `やりとり ${i} の kind "${kind}" は未定義。`,
        { index: i, kind, known: Object.keys(KINDS) }, [`kind を ${Object.keys(KINDS).join(' / ')} のどれかにする`]);
    }
    if (m.label && m.label.length > LIMITS.labelChars) {
      fail('limit/label', `やりとり ${i} のラベルが ${m.label.length} 文字ある。上限は ${LIMITS.labelChars} 文字。`,
        { index: i, length: m.label.length, limit: LIMITS.labelChars }, ['意味を保ったまま短くする']);
    }
    return { ...m, id: m.id || `msg-${i}`, from, to, kind, order: i };
  }).filter(Boolean);

  if (problems.length) return { ok: false, problems };

  // 参加者の間隔。ラベルが収まらなければ広げる。
  // ここで諦めてラベルを削ると、プロトコルや方向といった意味が落ちる。
  const gaps = new Array(Math.max(0, heads.length - 1)).fill(GAP_MIN);
  for (const m of messages) {
    if (m.from === m.to || !m.label) continue;
    const lo = Math.min(m.from, m.to); const hi = Math.max(m.from, m.to);
    const need = measure(m.label, MSG_PX) * SAFETY + 24;
    // 間にある参加者の幅は既に確保されている。足りないぶんを間隔へ均等に配る
    let span = 0;
    for (let i = lo; i < hi; i += 1) span += gaps[i] + (i > lo ? heads[i].w : 0);
    span += heads[lo].w / 2 + heads[hi].w / 2;
    if (need > span) {
      const add = (need - span) / (hi - lo);
      for (let i = lo; i < hi; i += 1) gaps[i] += add;
    }
  }

  let x = MARGIN;
  for (const h of heads) { h.x = x; h.cx = x + h.w / 2; x += h.w + (gaps[h.i] ?? 0); }
  const width = Math.ceil(x - (gaps[gaps.length - 1] ?? 0) + MARGIN);

  const top = MARGIN;
  const lifelineTop = top + HEAD_H;
  let y = lifelineTop + 34;
  for (const m of messages) {
    m.y = y;
    y += m.from === m.to ? SELF_H + ROW_H * 0.5 : ROW_H;
  }
  const bottom = y + 10;
  const viewBox = [width, Math.ceil(bottom + MARGIN)];

  const primitives = [];
  const labels = [];

  for (const h of heads) {
    // 縦線。参加者が図の最後まで生きていることを示す
    primitives.push(...scene.polyline(`life-${h.id}`, 'lifeline', [[h.cx, lifelineTop], [h.cx, bottom]], { cls: 'lifeline', dashed: true }));
  }
  for (const h of heads) {
    primitives.push(...scene.roundedRect(h.id, 'participant', [h.x, top, h.w, HEAD_H], { cls: `node node-${h.kind || 'backend'}`, radius: 8 }));
    const textLeft = h.x + HEAD_PAD + (h.hasIcon ? ICON + 8 : 0);
    if (h.hasIcon) {
      const iy = top + (HEAD_H - ICON) / 2;
      const icon = scene.icon(h.id, h.icon, { x: h.x + HEAD_PAD, y: iy, size: ICON });
      if (!icon[0].opaque) primitives.push(...scene.rect(`${h.id}-pad`, 'icon-pad', [h.x + HEAD_PAD - 4, iy - 4, ICON + 8, ICON + 8], { cls: 'icon-pad', strength: 1.3 }));
      primitives.push(...icon);
    }
    primitives.push(...scene.text(h.id, 'node-label', {
      x: textLeft, y: top + HEAD_H / 2 - (h.lines.length - 1) * 9,
      lines: h.lines, size: HEAD_PX, weight: 600, lineHeight: 18, cls: 'node-label',
    }));
  }

  for (const m of messages) {
    const a = heads[m.from]; const b = heads[m.to];
    const cls = `edge msg msg-${m.kind}${KINDS[m.kind].dashed ? ' edge-dashed' : ''}`;
    if (m.from === m.to) {
      // 自分への処理。右へ出して戻す
      const pts = [[a.cx, m.y], [a.cx + 46, m.y], [a.cx + 46, m.y + SELF_H], [a.cx, m.y + SELF_H]];
      primitives.push(...scene.polyline(m.id, 'edge', pts, { cls, dashed: KINDS[m.kind].dashed }));
      primitives.push(...scene.polygon(`${m.id}-arrow`, 'arrow', arrowhead(pts), { cls: 'arrow' }));
      if (m.label) {
        labels.push(...scene.text(m.id, 'msg-label', { x: a.cx + 56, y: m.y + SELF_H / 2, lines: [m.label], size: MSG_PX, cls: 'msg-label' }));
      }
      continue;
    }
    const pts = [[a.cx, m.y], [b.cx, m.y]];
    primitives.push(...scene.polyline(m.id, 'edge', pts, { cls, dashed: KINDS[m.kind].dashed }));
    primitives.push(...scene.polygon(`${m.id}-arrow`, 'arrow', arrowhead(pts), { cls: 'arrow' }));
    if (m.label) {
      const mid = (a.cx + b.cx) / 2;
      const w = measure(m.label, MSG_PX) + 12;
      labels.push(...scene.plainRect(m.id, 'msg-label-bg', [mid - w / 2, m.y - 22, w, 17], { cls: 'edge-label-bg' }));
      labels.push(...scene.text(m.id, 'msg-label', { x: mid, y: m.y - 13, lines: [m.label], size: MSG_PX, anchor: 'middle', cls: 'msg-label' }));
    }
  }
  primitives.push(...labels);

  const built = {
    ok: true,
    scene: {
      meta: { ...ir.meta, type: 'sequence', viewBox },
      semantics: {
        // 順序が中身なので、ホバーで周りを沈めると読めなくなる。メッセージは y 順に並び交差しない
        focus: 'none',
        nodes: heads.map((h) => ({ id: h.id, label: h.label, kind: h.kind || 'backend', bbox: [h.x, top, h.w, HEAD_H] })),
        edges: messages.map((m) => ({ id: m.id, from: heads[m.from].id, to: heads[m.to].id, label: m.label || null })),
        groups: [],
        views: ir.meta.views || [],
        source: ir.meta.source || null,
        legend: [...new Set(messages.map((m) => m.kind))]
          .map((kind) => ({ kind: `msg-${kind}`, label: KINDS[kind].legend, dashed: KINDS[kind].dashed })),
      },
      primitives,
    },
  };
  // 凡例は型ごとの配置に関わらないので、図が固まってから下へ足す
  attachLegend(built.scene);
  return built;
}
