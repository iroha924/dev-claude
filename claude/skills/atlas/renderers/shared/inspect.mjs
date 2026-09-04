// 出来上がったシーンの幾何を見る。**目視では見落とす種類の欠陥だけ**を扱う。
//
// 同梱の例だけを見ていると、例が踏まない経路の欠陥が残る（実測: 評価用に書かせた
// 18 件の IR で、同梱例では出ない貫通と重なりが 5 件見つかった）。だから
// test/run.mjs と evals/run.mjs の両方からここを通す。
import { segmentHitsRect } from './geometry.mjs';
import { measure } from './text.mjs';

/** 平行かつ同一直線上にある区間の重なりの長さ。無ければ 0 */
function overlapLength(u, v) {
  const cross = (ax, ay, bx, by) => ax * by - ay * bx;
  const du = [u.b[0] - u.a[0], u.b[1] - u.a[1]];
  const dv = [v.b[0] - v.a[0], v.b[1] - v.a[1]];
  const len = Math.hypot(...du);
  if (len < 1) return 0;
  if (Math.abs(cross(du[0], du[1], dv[0], dv[1])) > 1) return 0;
  if (Math.abs(cross(du[0], du[1], v.a[0] - u.a[0], v.a[1] - u.a[1])) > len) return 0;
  const t = (q) => ((q[0] - u.a[0]) * du[0] + (q[1] - u.a[1]) * du[1]) / (len * len);
  const lo = Math.max(0, Math.min(t(v.a), t(v.b)));
  const hi = Math.min(1, Math.max(t(v.a), t(v.b)));
  return Math.max(0, (hi - lo) * len);
}

/**
 * 見つけた問題を文字列で返す。空なら問題なし。
 *
 * 見るのは 3 つだけ。どれも「図として嘘になる」もので、好みの問題は入れない。
 */
export function inspect(scene) {
  const found = [];
  const { nodes, edges } = scene.semantics;
  const [vw, vh] = scene.meta.viewBox;
  const boxes = nodes.map((n) => ({ id: n.id, x: n.bbox[0], y: n.bbox[1], w: n.bbox[2], h: n.bbox[3] }));

  // 1. 線が無関係なノードを横切ると「経由している」と読まれる
  for (const p of scene.primitives) {
    if (p.kind !== 'path' || p.source?.shape !== 'polyline') continue;
    const edge = edges.find((x) => x.id === p.owner);
    for (let i = 0; i < p.source.points.length - 1; i += 1) {
      for (const box of boxes) {
        if (edge && (edge.from === box.id || edge.to === box.id)) continue;
        if (segmentHitsRect(p.source.points[i], p.source.points[i + 1], box, 3)) {
          found.push(`${p.owner} が ${box.id} を横切る`);
          break;
        }
      }
    }
  }

  // 2. 枠の外に出たものは黙って切れる
  const outside = (owner, x, y, w = 0, h = 0) => {
    if (x < -4 || y < -4 || x + w > vw + 4 || y + h > vh + 4) found.push(`${owner} が枠からはみ出す`);
  };
  for (const p of scene.primitives) {
    if (p.source?.points) for (const [x, y] of p.source.points) outside(p.owner, x, y);
    else if (p.kind === 'rect') outside(p.owner, p.x, p.y, p.w, p.h);
    else if (p.kind === 'icon') outside(p.owner, p.x, p.y, p.size, p.size);
    else if (p.kind === 'text') {
      const w = Math.max(...p.lines.map((l) => measure(l, p.size, p.weight)));
      const left = p.anchor === 'middle' ? p.x - w / 2 : p.anchor === 'end' ? p.x - w : p.x;
      outside(p.owner, left, p.y - p.size, w, p.size * p.lines.length * 1.4);
    }
  }

  // 3. 別々の関係が長さを持って重なると、2 本あること自体が消える。
  //    片端だけを共有する合流は、矢の手前で少し並走するのが普通の書き方なので許す
  const runs = [];
  for (const p of scene.primitives) {
    if (p.kind !== 'path' || p.source?.shape !== 'polyline') continue;
    if (!edges.some((x) => x.id === p.owner)) continue;
    const pts = p.source.points;
    for (let i = 0; i < pts.length - 1; i += 1) runs.push({ owner: p.owner, a: pts[i], b: pts[i + 1] });
  }
  for (let i = 0; i < runs.length; i += 1) {
    for (let j = i + 1; j < runs.length; j += 1) {
      if (runs[i].owner === runs[j].owner) continue;
      const len = overlapLength(runs[i], runs[j]);
      if (!len) continue;
      const eu = edges.find((x) => x.id === runs[i].owner);
      const ev = edges.find((x) => x.id === runs[j].owner);
      const shared = [eu.from, eu.to].filter((z) => z === ev.from || z === ev.to).length;
      if (len > (shared === 1 ? 80 : 6)) found.push(`${runs[i].owner} と ${runs[j].owner} が ${Math.round(len)}px 重なる`);
    }
  }

  return [...new Set(found)];
}
