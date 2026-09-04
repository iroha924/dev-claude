// 経路の幾何。**検証と描画は同じ点列を見る。**
//
// 直角の折れ線は硬く、excalidraw らしくない。かといって曲線を別表現で持つと、
// 検証する幾何（点列）と描く幾何（制御点）が分かれ、平坦化の規則まで契約に入る。
// 角を丸めた結果を点列そのものへ畳み込めば、表現は 1 つで済む。

// 角を円弧で置き換える。半径は隣り合う線分の短い方の半分までに抑えるので、
// 線分をまたいで食い込むことはない。
export function roundCorners(points, radius = 14, steps = 5) {
  if (points.length < 3) return points;
  const out = [points[0]];
  for (let i = 1; i < points.length - 1; i += 1) {
    const [px, py] = points[i - 1];
    const [cx, cy] = points[i];
    const [nx, ny] = points[i + 1];
    const inLen = Math.hypot(cx - px, cy - py);
    const outLen = Math.hypot(nx - cx, ny - cy);
    const r = Math.min(radius, inLen / 2, outLen / 2);
    if (r < 1) { out.push(points[i]); continue; }
    const a = [cx + (px - cx) / inLen * r, cy + (py - cy) / inLen * r];
    const b = [cx + (nx - cx) / outLen * r, cy + (ny - cy) / outLen * r];
    out.push(a);
    // 制御点を角に置いた二次ベジェを、そのまま点列へ落とす
    for (let s = 1; s < steps; s += 1) {
      const t = s / steps;
      const u = 1 - t;
      out.push([
        u * u * a[0] + 2 * u * t * cx + t * t * b[0],
        u * u * a[1] + 2 * u * t * cy + t * t * b[1],
      ]);
    }
    out.push(b);
  }
  out.push(points[points.length - 1]);
  return out;
}

// 矢頭。経路の最後の向きを使う。
export function arrowhead(points, size = 9) {
  const [px, py] = points[points.length - 2];
  const [x, y] = points[points.length - 1];
  const len = Math.hypot(x - px, y - py) || 1;
  const ux = (x - px) / len, uy = (y - py) / len;
  return [[x, y],
    [x - ux * size - uy * size * 0.55, y - uy * size + ux * size * 0.55],
    [x - ux * size + uy * size * 0.55, y - uy * size - ux * size * 0.55]];
}

// 一番長い線分の中点。ラベルはそこへ置き、線分と直交する向きへ逃がす。
export function labelSpot(points, offset = 14) {
  let best = 0, bestLen = -1;
  for (let i = 0; i < points.length - 1; i += 1) {
    const len = Math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]);
    // 同じ長さなら行き先に近いほうを採る。分岐した 2 本は根元の区間を共有するので、
    // 最初に見つけた最長を採ると両方の見出しが同じ場所を基準にし、衝突をよけた先で
    // 左右が入れ替わる（実測: 「安定」が切り戻す側、「異常」が完了側に付いた）
    if (len >= bestLen) { bestLen = len; best = i; }
  }
  const [ax, ay] = points[best]; const [bx, by] = points[best + 1];
  const len = Math.hypot(bx - ax, by - ay) || 1;
  return [(ax + bx) / 2 - (by - ay) / len * offset, (ay + by) / 2 + (bx - ax) / len * offset];
}

// 置いたラベルの矩形を覚えておき、重なるなら直交方向へずらす。
// 重なったラベルは両方読めなくなるので、線から少し離れる方がまし。
export function placeLabel(points, w, h, placed, bounds = null, offset = 13) {
  const [ax, ay] = points[0];
  const [bx, by] = points[points.length - 1];
  const len = Math.hypot(bx - ax, by - ay) || 1;
  const nx = -(by - ay) / len, ny = (bx - ax) / len;
  const base = labelSpot(points, offset);
  // 枠の外は黙って切れる。よけた先が外なら、重なってでも中に置くほうがまし
  const inside = (box) => !bounds
    || (box.x >= 0 && box.y >= 0 && box.x + box.w <= bounds[0] && box.y + box.h <= bounds[1]);
  for (const step of [0, 1, -1, 2, -2, 3, -3]) {
    const x = base[0] + nx * step * (h + 4);
    const y = base[1] + ny * step * (h + 4);
    const box = { x: x - w / 2, y: y - h / 2, w, h };
    if (!inside(box)) continue;
    if (!placed.some((q) => rectsOverlap(box, q, 2))) { placed.push(box); return [x, y]; }
  }
  const cx = bounds ? Math.min(Math.max(base[0], w / 2), bounds[0] - w / 2) : base[0];
  const cy = bounds ? Math.min(Math.max(base[1], h / 2), bounds[1] - h / 2) : base[1];
  placed.push({ x: cx - w / 2, y: cy - h / 2, w, h });
  return [cx, cy];
}

const rectsOverlap = (a, b, gap = 0) => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap
  && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
export { rectsOverlap };

// 線分が矩形を横切るか（Liang-Barsky）。辺に接するだけの端点は通す。
export function segmentHitsRect(p, q, r, inset = 2) {
  const box = { x: r.x + inset, y: r.y + inset, w: r.w - inset * 2, h: r.h - inset * 2 };
  if (box.w <= 0 || box.h <= 0) return false;
  const [x0, y0] = p; const [x1, y1] = q;
  const dx = x1 - x0, dy = y1 - y0;
  let t0 = 0, t1 = 1;
  const edge = [-dx, dx, -dy, dy];
  const dist = [x0 - box.x, box.x + box.w - x0, y0 - box.y, box.y + box.h - y0];
  for (let i = 0; i < 4; i += 1) {
    if (edge[i] === 0) { if (dist[i] < 0) return false; continue; }
    const t = dist[i] / edge[i];
    if (edge[i] < 0) { if (t > t1) return false; if (t > t0) t0 = t; }
    else if (t < t0) return false;
    else if (t < t1) t1 = t;
  }
  return t0 < t1;
}
