// Tìm tờ giấy (GCN) hoặc thẻ căn cước trên ảnh chụp — chuyển 1:1 từ app Android Bá Nin Quét
// `ba-nin-quet/App/Android/app/src/main/java/com/stephhoang/smartdoc/core/image/PaperFinder.kt` (tờ giấy gốc ở `scripts/may_chu/cat_giay.py`).
// Giữ nguyên hằng số, thuật toán, thứ tự xét và tên hàm (dễ đối chiếu khi bản Kotlin đổi). Không chắc thì không cắt (giữ toàn ảnh) và
// trả lý do: cắt sai mất chữ còn tệ hơn để thừa nền. Chú thích chi tiết từng bước xem bản Kotlin.
import { clamp, ColorGradient, type Component, dist, Geometry, Mask, otsu, Plane, percentileOf, type Pt, pt, Rgb, rnd } from './raster'

export const WORK_PX = 1000            // CAT_PX: tìm khung trên ảnh thu về cạnh dài này
export const MIN_AREA = 0.04           // DIEN_TICH_MIN
export const SIMILAR = 0.5             // TUONG_DUONG
export const NEAR_EDGE = 0.005         // SAT_MEP
export const SOLID = 0.85              // DAC
export const EDGE_REAL = 0.6           // NGUONG_MEP
export const EDGE_REAL_SIDE = 0.4      // NGUONG_MEP_CANH
export const COLOR_STEP = 18           // CHENH_MAU
export const POINTS_PER_SIDE = 24      // DIEM_MOI_CANH
export const OUTER_BAND = 0.03         // DAI_NGOAI
export const OUTER_EDGE_RATIO = 0.15   // TI_NGOAI
export const BG_THRESHOLD = 25         // NGUONG_NEN
export const OUTER_OBJECT = 0.15       // VAT_NGOAI
export const OUTER_DENSITY = 0.005     // MAT_DO_NGOAI
export const GROW = 0.015              // NOI

export const MAX_HULL_POINTS = 90      // số điểm bao lồi tối đa khi vét tứ giác thẻ (O(n³))
export const CARD_RATIO = 85.6 / 54
export const CARD_RATIO_LOG = 0.2
export const CARD_MIN_AREA = 0.02
/** Ngưỡng trễ thấp của mặt nạ cạnh thẻ (gradient màu, đơn vị Lab 8 bit / điểm ảnh); ngưỡng cao = 2,5 × thấp. */
export const CARD_EDGE_LOW = [1.5, 2.5, 4, 7, 12]
export const CARD_EDGE_MAG = 1.2
export const CARD_EDGE_NOISE = 3
export const CARD_EDGE_MEAN = 0.85
export const CARD_EDGE_SIDE = 0.65
export const CARD_SOLID = 0.6
export const CARD_CUT = 0.45
export const CARD_TOUCH_MAX = 0.5
export const CARD_TOUCH_SPAN = 0.5
export const CARD_EDGE_RUN = 0.04
export const CARD_GAP = 17
export const CARD_FIX_MIN = 0.045
export const CARD_FIX_STRIP = 0.12
export const CARD_PLAIN_GAP = 0.06
export const CARD_PLAIN_BAND = 0.12
export const CARD_PLAIN_MAX = 0.04
export const CARD_PLAIN_SIDE = 0.5
export const CARD_PLAIN_MEAN = 0.7
export const CARD_PLAIN_RATIO = 0.025
export const CARD_PLAIN_SKEW = 5.0
export const CARD_SKEW = 12.0
export const CARD_HULL_FILL = 0.9
export const CARD_HULL_FILL_CUT = 0.75
export const CARD_INNER = 1.5
export const CARD_RETRY_PX = 360
export const CARD_SEARCH_PX = 500
export const SNAP_SAMPLES = 32
export const SUPPORT_SAMPLES = 40

/** Lý do không cắt được: giá trị là khóa i18n (#1046 đợt 54), hiện qua chu(LY_DO[reason]). */
export const LY_DO = {
  NOT_FOUND: 'chup.ly_do_khong_thay_giay',
  TWO_OBJECTS: 'chup.ly_do_hai_vat',
  NOT_QUAD: 'chup.ly_do_khong_tu_giac',
  TOUCHES_EDGE: 'chup.ly_do_cham_mep',
  WEAK_EDGE: 'chup.ly_do_mep_khong_ro',
  OUTSIDE: 'chup.ly_do_ngoai_khung',
  NO_CARD: 'chup.ly_do_khong_vien_the',
} as const
export type Reason = keyof typeof LY_DO

/** Kết quả: 4 góc trên ảnh vào (trên-trái → dưới-trái), hoặc null + lý do. */
export interface Found { quad: Pt[] | null; reason: Reason | null }

type Line = [Pt, Pt]   // (điểm, hướng đơn vị)

const sumX = (q: Pt[]) => q.reduce((s, p) => s + p.x, 0)
const sumY = (q: Pt[]) => q.reduce((s, p) => s + p.y, 0)
const center = (q: Pt[]) => pt(sumX(q) / 4, sumY(q) / 4)
const minOf = (a: ArrayLike<number>) => { let m = Infinity; for (let i = 0; i < a.length; i++) m = Math.min(m, a[i]!); return m }
const average = (a: ArrayLike<number>) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i]!; return s / a.length }
const minSideOf = (q: Pt[]) => Math.min(...[0, 1, 2, 3].map(i => dist(q[i]!, q[(i + 1) % 4]!)))
const toDegrees = (r: number) => (r * 180) / Math.PI

/** Dữ liệu dùng chung cho các phép kiểm, tính một lần trên ảnh nhỏ. */
class Work {
  readonly w: number
  readonly h: number
  private _lab: Plane[] | null = null
  private _bg: Plane | null = null
  private _edges: Mask | null = null
  private _grad: ColorGradient | null = null
  constructor(private readonly small: Rgb, readonly s: number) { this.w = small.width; this.h = small.height }
  get lab() { return (this._lab ??= this.small.blurred(2 * this.s).lab()) }
  get bgDist() { return (this._bg ??= backgroundDistance(this.small, 4 * this.s, Math.max(2, rnd(12 * this.s)))) }
  get edges() { return (this._edges ??= edgeMask(this.small.gray().gaussian(1.1 * this.s), 50, 150)) }
  get grad() { return (this._grad ??= ColorGradient.of(this.small.blurred(Math.max(0.7, this.s)).lab())) }
  k(size: number) { const v = Math.max(1, rnd(size * this.s)); return v % 2 === 0 ? v + 1 : v }
  /** Ảnh xám làm mờ theo tỉ lệ thu nhỏ — thay cho truy cập thẳng ảnh nhỏ (#1672 field-leak). */
  grayBlurred() { return this.small.gray().gaussian(1.4 * this.s) }
}

function work(img: Rgb, side: number): [Work, number] {
  const k = Math.min(1, side / Math.max(img.width, img.height))
  const small = img.downscaled(side)
  return [new Work(small, Math.max(small.width, small.height) / WORK_PX), k]
}

/** Tìm tờ giấy. `side` nhỏ hơn 1000 dùng cho khung trực tiếp trên camera (nhanh hơn, cùng quy tắc). */
export function findPaper(img: Rgb, side = WORK_PX): Found {
  const [wk, k] = work(img, side)
  let reason: Reason | null = null
  for (const mask of paperMasks(wk)) {
    const [q, r] = examine(mask, wk)
    if (q) return { quad: q.map(p => pt(p.x / k, p.y / k)), reason: null }
    if (reason === null || reason === 'NOT_FOUND') reason = r
  }
  return { quad: null, reason: reason ?? 'NOT_FOUND' }
}

/** Tìm thẻ ID-1 (85,6 × 54 mm) theo cạnh màu — chi tiết ở `PaperFinder.findCard` bản Kotlin. */
export function findCard(img: Rgb, side = WORK_PX): Found {
  const r = findCardAt(img, side, Math.min(side, CARD_SEARCH_PX))
  if (r.reason !== 'NO_CARD' || side <= CARD_SEARCH_PX) return r
  // Mép thẻ mờ có khi liền nét ở ảnh nhỏ hơn mà đứt ở 500 px → tìm lại cỡ khung trực tiếp.
  return findCardAt(img, side, CARD_RETRY_PX)
}

interface Candidate { q: Pt[]; support: number; strength: number; clean: boolean }

function findCardAt(img: Rgb, side: number, search: number): Found {
  const [wk, k] = work(img, search)
  const minArea = CARD_MIN_AREA * wk.w * wk.h
  const passed: Candidate[] = []
  const outside = (q: Pt[]) => q.some(p => p.x < 0 || p.y < 0 || p.x > wk.w || p.y > wk.h)
  const fits = (q: Pt[]) => Math.abs(Math.log(trueRatio(q) / CARD_RATIO)) <= CARD_RATIO_LOG && Geometry.area(q) >= minArea && !outside(q)
  for (const [mask, ring] of cardMasks(wk)) {
    for (const [c, cut] of regions(mask, Math.trunc(minArea), ring === true)) {
      let q0 = cardQuadOf(c, false, ring === null)
      if (!q0) { const cc = cut(); q0 = cc ? cardQuadOf(cc, true) : null }
      if (!q0) continue
      const q1 = snapToEdges(wk.grad, q0)
      if (!q1) continue
      if (Math.abs(Math.log(trueRatio(q1) / CARD_RATIO)) > CARD_RATIO_LOG || Geometry.area(q1) < minArea) continue
      if (outside(q1) || skew(q1) > CARD_SKEW) continue
      let [q, moved] = fixRatio(wk.grad, q1, CARD_FIX_MIN)
      if (!fits(q)) continue
      let sup = cardEdgeSupport(wk.grad, q)
      if (minOf(sup) < CARD_EDGE_SIDE || average(sup) < CARD_EDGE_MEAN) {
        // Thẻ nằm riêng trên nền trơn (mép mờ đứt quãng): ngưỡng đỡ thấp hơn, không tính cạnh đã bù tỉ lệ.
        if (moved < 0) {
          const [q2, m2] = fixRatio(wk.grad, q1, CARD_PLAIN_RATIO)
          if (m2 >= 0 && fits(q2)) { q = q2; moved = m2; sup = cardEdgeSupport(wk.grad, q) }
        }
        const rest = sup.filter((_, i) => i !== moved)
        if (Math.abs(Math.log(trueRatio(q) / CARD_RATIO)) > CARD_PLAIN_RATIO || minOf(rest) < CARD_PLAIN_SIDE ||
          average(rest) < CARD_PLAIN_MEAN || skew(q) > CARD_PLAIN_SKEW || !plainAround(wk.grad, q, sup)) continue
      }
      const keptSup = sup.filter((_, i) => i !== moved)
      const band = plainSides(wk.grad, q)
      let clean = true
      for (let i = 0; i < band.length; i++) if (band[i]! > CARD_PLAIN_MAX && sup[i]! < CARD_EDGE_MEAN) clean = false
      passed.push({ q, support: average(keptSup), strength: edgeStrength(wk.grad, q), clean })
    }
  }
  // Ứng viên gần trùng → giữ cái cạnh sắc nhất.
  const near: Candidate[] = []
  for (const c of [...passed].sort((a, b) => b.strength - a.strength)) if (!near.some(n => same(n.q, c.q))) near.push(c)
  // Khung bao một khung khác to gần bằng mà hai đầu dải chênh không có cạnh thật → bỏ khung bao.
  const kept = near.filter(o => !near.some(i =>
    i !== o && Geometry.area(i.q) < Geometry.area(o.q) && Geometry.area(o.q) < CARD_INNER * Geometry.area(i.q) &&
    contains(o.q, i.q) && !stripEndsAreEdges(wk.grad, i.q, o.q)))
  const rank = (a: Candidate, b: Candidate) =>
    (Number(a.clean) - Number(b.clean)) || (rnd(a.support * 20) - rnd(b.support * 20)) || (a.strength - b.strength)
  const maxWith = (xs: Candidate[]) => xs.reduce<Candidate | null>((m, e) => (m === null || rank(m, e) < 0 ? e : m), null)
  let best = maxWith(kept)
  if (!best) return { quad: null, reason: 'NO_CARD' }
  for (;;) {
    const b: Candidate = best
    const up = maxWith(kept.filter(it => it !== b && Geometry.area(it.q) >= CARD_INNER * Geometry.area(b.q) && contains(it.q, b.q)))
    if (!up) break
    best = up
  }
  // Khung bao trọn, to hơn ít mà dải chênh cùng màu phía trong thẻ: khung nhỏ đã bám nhầm dòng chữ → lên khung lớn.
  const b0: Candidate = best
  let lon: Candidate | null = null
  for (const it of kept) {
    if (it !== b0 && Geometry.area(it.q) > Geometry.area(b0.q) && contains(it.q, b0.q) && stripIsCard(wk, b0.q, it.q) &&
      (lon === null || Geometry.area(it.q) > Geometry.area(lon.q))) lon = it
  }
  if (lon) best = lon
  const bestQ = best.q
  const bestArea = Geometry.area(bestQ)
  const other = kept.some(c => !Geometry.pointInConvex(center(c.q), bestQ) && Geometry.area(c.q) >= SIMILAR * bestArea)
  if (other) return { quad: null, reason: 'TWO_OBJECTS' }
  if (side <= search) return { quad: bestQ.map(p => pt(p.x / k, p.y / k)), reason: null }
  // Bám lại trên ảnh `side` cho góc chính xác.
  const [wf, kf] = work(img, side)
  const up = bestQ.map(p => pt((p.x * kf) / k, (p.y * kf) / k))
  const fine = snapToEdges(wf.grad, up, Math.max(3, (2 * kf) / k)) ?? up
  return { quad: fine.map(p => pt(p.x / kf, p.y / kf)), reason: null }
}

/** Góc lệch lớn nhất (độ) giữa hai cạnh đối. */
export function skew(q: Pt[]): number {
  let m = -Infinity
  for (let i = 0; i <= 1; i++) {
    const ax = q[i + 1]!.x - q[i]!.x, ay = q[i + 1]!.y - q[i]!.y
    const bx = q[(i + 3) % 4]!.x - q[i + 2]!.x, by = q[(i + 3) % 4]!.y - q[i + 2]!.y
    const d = toDegrees(Math.atan2(ay, ax) - Math.atan2(-by, -bx))
    m = Math.max(m, Math.abs(((d + 540) % 360) - 180))
  }
  return m
}

/** Dải trong `outer` ngoài `inner` có màu gần dải sát mép trong `inner` hơn dải sát mép ngoài `outer`. */
function stripIsCard(wk: Work, inner: Pt[], outer: Pt[]): boolean {
  const band = Math.max(3, 0.04 * minSideOf(inner))
  const strip = [0, 0, 0], inn = [0, 0, 0], out = [0, 0, 0]
  let ns = 0, ni = 0, no = 0
  const g = grown(outer, wk.w, wk.h, 0.15)
  const x0 = Math.max(0, Math.trunc(Math.min(...g.map(p => p.x)))), x1 = Math.min(wk.w - 1, Math.trunc(Math.max(...g.map(p => p.x))))
  const y0 = Math.max(0, Math.trunc(Math.min(...g.map(p => p.y)))), y1 = Math.min(wk.h - 1, Math.trunc(Math.max(...g.map(p => p.y))))
  const lab = wk.lab
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
    const p = pt(x + 0.5, y + 0.5)
    const inO = Geometry.pointInConvex(p, outer), inI = Geometry.pointInConvex(p, inner)
    let acc: number[] | null = null
    if (inO && !inI) { ns++; acc = strip }
    else if (inI && Geometry.distanceToEdges(p, inner) <= band) { ni++; acc = inn }
    else if (!inO && Geometry.distanceToEdges(p, outer) <= band) { no++; acc = out }
    if (!acc) continue
    for (let c = 0; c <= 2; c++) acc[c]! += lab[c]!.at(x, y)
  }
  if (ns === 0 || ni === 0 || no === 0) return false
  const d = (a: number[], na: number, b: number[], nb: number) =>
    Math.sqrt([0, 1, 2].reduce((s, i) => { const v = a[i]! / na - b[i]! / nb; return s + v * v }, 0))
  return d(strip, ns, inn, ni) < d(strip, ns, out, no)
}

/** Mỗi cạnh của `outer` có đoạn nằm ngoài `inner` đủ dài thì đoạn đó phải có cạnh thật. */
function stripEndsAreEdges(g: ColorGradient, inner: Pt[], outer: Pt[]): boolean {
  const gi = grown(inner, Infinity, Infinity, 0.04)
  for (let i = 0; i < 4; i++) {
    const a = outer[i]!, b = outer[(i + 1) % 4]!
    const len = Math.max(dist(a, b), 1e-9)
    const nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len
    let n = 0, hits = 0
    for (let j = 0; j < 100; j++) {
      const t = 0.06 + (0.88 * j) / 99
      const px = a.x + (b.x - a.x) * t, py = a.y + (b.y - a.y) * t
      if (Geometry.pointInConvex(pt(px, py), gi)) continue
      n++
      if (edgeAt(g, px, py, nx, ny)) hits++
    }
    if (!(n < 4 || hits >= CARD_EDGE_SIDE * n)) return false
  }
  return true
}

/** Có đỉnh gradient cùng hướng pháp tuyến (nx, ny), đủ mạnh, trong ±2 px quanh (px, py). */
function edgeAt(g: ColorGradient, px: number, py: number, nx: number, ny: number): boolean {
  const m = new Float64Array(7)
  for (let s = 0; s < 7; s++) m[s] = g.along(px + nx * (s - 3), py + ny * (s - 3), nx, ny)
  const lim = edgeMinAt(g, px, py)
  for (let s = 1; s <= 5; s++) if (m[s]! >= lim && m[s]! >= m[s - 1]! && m[s]! >= m[s + 1]!) return true
  return false
}

/** `outer` chứa trọn `inner` (cho lố 3 % quanh tâm `outer`). */
function contains(outer: Pt[], inner: Pt[]): boolean {
  const g = grown(outer, Infinity, Infinity, 0.03)
  return inner.every(p => Geometry.pointInConvex(p, g))
}

/** Vùng → tứ giác cho thẻ (tứ giác diện tích lớn nhất có đỉnh trên bao lồi), rồi khớp lại cạnh. */
function cardQuadOf(c: Component, cut = false, loose = false): Pt[] | null {
  let hull = Geometry.hull(c.boundary)
  if (hull.length < 4) return null
  if (hull.length > MAX_HULL_POINTS) { const h0 = hull; hull = Array.from({ length: MAX_HULL_POINTS }, (_, i) => h0[Math.floor((i * h0.length) / MAX_HULL_POINTS)]!) }
  const g = maxAreaQuad(hull)
  const area = Geometry.area(g)
  if (area < (cut || loose ? CARD_HULL_FILL_CUT : CARD_HULL_FILL) * Geometry.area(hull) || c.area < CARD_SOLID * area) return null
  return refine(Geometry.ordered(g), c.boundary, cut ? 0.3 : 0.12)
}

/** Tứ giác diện tích lớn nhất có đỉnh là đỉnh của đa giác lồi `h` (vét O(n³), n ≤ MAX_HULL_POINTS). */
export function maxAreaQuad(h: Pt[]): Pt[] {
  const n = h.length
  if (n <= 4) return h
  let best = -1, bi = 0, bj = 1, bk = 2, bl = 3
  for (let i = 0; i < n; i++) for (let k = i + 2; k < n; k++) {
    if (i === 0 && k === n - 1) continue
    let a1 = -1, j1 = -1
    for (let j = i + 1; j < k; j++) { const a = Math.abs(Geometry.cross(h[i]!, h[k]!, h[j]!)); if (a > a1) { a1 = a; j1 = j } }
    let a2 = -1, l2 = -1
    for (let t = k + 1; t < i + n; t++) { const l = t % n; const a = Math.abs(Geometry.cross(h[i]!, h[k]!, h[l]!)); if (a > a2) { a2 = a; l2 = l } }
    if (j1 < 0 || l2 < 0) continue
    if (a1 + a2 > best) { best = a1 + a2; bi = i; bj = j1; bk = k; bl = l2 }
  }
  return [h[bi]!, h[bj]!, h[bk]!, h[bl]!]
}

/** Hai tứ giác (đã xếp góc) coi là một khi mọi góc lệch không quá 6 % cạnh ngắn. */
function same(a: Pt[], b: Pt[]): boolean {
  const lim = 0.06 * minSideOf(a)
  return [0, 1, 2, 3].every(i => dist(a[i]!, b[i]!) <= lim)
}

/** Độ lớn gradient cùng hướng trung bình dọc bốn cạnh (lấy cực đại trong ±2 px). */
function edgeStrength(g: ColorGradient, q: Pt[]): number {
  let sum = 0, n = 0
  for (let i = 0; i < 4; i++) {
    const a = q[i]!, b = q[(i + 1) % 4]!
    const len = Math.max(dist(a, b), 1e-9)
    const nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len
    for (let j = 0; j < SUPPORT_SAMPLES; j++) {
      const t = 0.06 + (0.88 * j) / (SUPPORT_SAMPLES - 1)
      const px = a.x + (b.x - a.x) * t, py = a.y + (b.y - a.y) * t
      let m = -Infinity
      for (let s = -2; s <= 2; s++) m = Math.max(m, g.along(px + nx * s, py + ny * s, nx, ny))
      sum += m; n++
    }
  }
  return sum / n
}

/** Gradient tối thiểu của một điểm cạnh thẻ tại (x, y): không dưới [CARD_EDGE_NOISE] × mức vân tại chỗ. */
const edgeMinAt = (g: ColorGradient, x: number, y: number) => Math.max(CARD_EDGE_MAG, Math.fround(CARD_EDGE_NOISE * g.noiseAt(rnd(x), rnd(y))))

/** Mặt nạ ứng viên thẻ: (mặt nạ, true = viền cạnh khép kín / null = viền đóng khe / false = vùng kín giữa các cạnh). */
function* cardMasks(wk: Work): Generator<[Mask, boolean | null]> {
  const floor = CARD_EDGE_NOISE * wk.grad.median
  const first = CARD_EDGE_LOW.find(v => v <= floor)
  const levels = [...(first !== undefined ? [first] : []), ...CARD_EDGE_LOW.filter(v => v > floor)]
  for (const low of levels) {
    const run = low === levels[0] ? rnd(CARD_EDGE_RUN * Math.min(wk.w, wk.h)) : 0
    const edges = wk.grad.edges(low, 2.5 * low, CARD_EDGE_NOISE, run).dilate(Math.max(3, wk.k(3)))
    yield [edges, true]
    if (low === levels[0]) yield [edges.close(wk.k(CARD_GAP)), null]
    const inv = new Uint8Array(edges.on.length)
    for (let i = 0; i < inv.length; i++) inv[i] = edges.on[i] ? 0 : 1
    yield [new Mask(wk.w, wk.h, inv), false]
  }
}

/** Các vùng liên thông 8 hướng của `mask` đủ `minArea`, mỗi vùng lấp lỗ riêng; kèm bản "mở" cắt phần lồi (tính khi cần). */
function regions(mask: Mask, minArea: number, ring: boolean): [Component, () => Component | null][] {
  const w = mask.width, h = mask.height
  const label = new Int32Array(w * h).fill(-1)
  const stack = new Int32Array(w * h)
  const le = NEAR_EDGE * Math.max(w, h)
  const out: [Component, () => Component | null][] = []
  let id = 0
  for (let start = 0; start < w * h; start++) {
    if (!mask.on[start] || label[start]! >= 0) continue
    let top = 0
    stack[top++] = start; label[start] = id
    let area = 0, minX = w, minY = h, maxX = -1, maxY = -1, span = 0
    while (top > 0) {
      const p = stack[--top]!
      area++
      const x = p % w, y = Math.floor(p / w)
      if (x === 0 || y === 0 || x === w - 1 || y === h - 1) span++
      if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const nx = x + dx, ny = y + dy
        if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue
        const q = ny * w + nx
        if (mask.on[q] && label[q]! < 0) { label[q] = id; stack[top++] = q }
      }
    }
    const touches = minX <= le || minY <= le || maxX + 1 >= w - 1 - le || maxY + 1 >= h - 1 - le
    const tryTouching = area <= CARD_TOUCH_MAX * w * h && (ring || span <= CARD_TOUCH_SPAN * Math.sqrt(area))
    if ((!touches || tryTouching) && (maxX - minX + 1) * (maxY - minY + 1) >= minArea) {
      const bw = maxX - minX + 3, bh = maxY - minY + 3
      const sub = new Mask(bw, bh)
      for (let y = minY; y <= maxY; y++) for (let x = minX; x <= maxX; x++) {
        if (label[y * w + x] === id) sub.on[(y - minY + 1) * bw + x - minX + 1] = 1
      }
      const filled = fillHoles(sub)
      const ox = minX - 1, oy = minY - 1
      const shift = (x: Component): Component => ({ area: x.area, minX: x.minX + ox, minY: x.minY + oy, maxX: x.maxX + ox, maxY: x.maxY + oy,
        boundary: x.boundary.map(p => pt(p.x + ox, p.y + oy)) })
      const c = filled.components()[0]
      if (c && c.area >= minArea) {
        let done = false, cutVal: Component | null = null
        const cut = () => {
          if (done) return cutVal
          done = true
          const k = rnd(CARD_CUT * Math.sqrt(c.area / CARD_RATIO)) | 1
          const o = filled.open(k).components()[0]
          if (o && o.area >= minArea) {
            const s = shift(o)
            if (s.minX > le && s.minY > le && s.maxX + 1 < w - 1 - le && s.maxY + 1 < h - 1 - le) cutVal = s
          }
          return cutVal
        }
        if (!touches) out.push([shift(c), cut])
        else { const v = cut(); if (v) out.push([v, () => v]) }
      }
    }
    id++
  }
  return out
}

/** Bám từng cạnh tứ giác vào cạnh thật (chi tiết ở bản Kotlin). Trả null khi tứ giác vỡ. */
export function snapToEdges(g: ColorGradient, q: Pt[], reach = 0): Pt[] | null {
  const minSide = minSideOf(q)
  const inward = rnd(2 * (reach > 0 ? reach : Math.max(3, 0.05 * minSide)))
  const outward = rnd(2 * (reach > 0 ? reach : Math.max(3, 0.12 * minSide)))
  const c = center(q)
  const lines: Line[] = []
  for (let i = 0; i < 4; i++) {
    const a = q[i]!, b = q[(i + 1) % 4]!
    const len = dist(a, b)
    let nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len
    if (((a.x + b.x) / 2 - c.x) * nx + ((a.y + b.y) / 2 - c.y) * ny < 0) { nx = -nx; ny = -ny }   // pháp tuyến hướng ra ngoài
    const side = inward + outward + 1
    const counts = new Int32Array(side * side), sums = new Float64Array(side * side)
    for (let ia = -inward; ia <= outward; ia++) for (let ib = -inward; ib <= outward; ib++) {
      const pa = pt(a.x + nx * ia * 0.5, a.y + ny * ia * 0.5), pb = pt(b.x + nx * ib * 0.5, b.y + ny * ib * 0.5)
      const l = dist(pa, pb)
      const ux = -(pb.y - pa.y) / l, uy = (pb.x - pa.x) / l
      let sum = 0, n = 0
      for (let j = 0; j < SNAP_SAMPLES; j++) {
        const t = 0.06 + (0.88 * j) / (SNAP_SAMPLES - 1)
        const px = pa.x + (pb.x - pa.x) * t, py = pa.y + (pb.y - pa.y) * t
        const m = g.along(px, py, ux, uy)
        sum += m
        if (m >= edgeMinAt(g, px, py) && m >= g.along(px + ux, py + uy, ux, uy) && m >= g.along(px - ux, py - uy, ux, uy)) n++
      }
      counts[(ia + inward) * side + ib + inward] = n
      sums[(ia + inward) * side + ib + inward] = sum
    }
    let cmax = 0
    for (const v of counts) cmax = Math.max(cmax, v)
    const enough = 0.9 * cmax
    let pick = -1
    for (let p = 0; p < counts.length; p++) if (counts[p]! >= enough && (pick < 0 || sums[p]! > sums[pick]!)) pick = p
    const ia = Math.floor(pick / side) - inward, ib = (pick % side) - inward
    const bestA = pt(a.x + nx * ia * 0.5, a.y + ny * ia * 0.5), bestB = pt(b.x + nx * ib * 0.5, b.y + ny * ib * 0.5)
    const d = dist(bestA, bestB)
    lines.push([bestA, pt((bestB.x - bestA.x) / d, (bestB.y - bestA.y) / d)])
  }
  const out: Pt[] = []
  for (let i = 0; i < 4; i++) {
    const p = intersect(lines[(i + 3) % 4]!, lines[i]!)
    if (!p) return null
    out.push(p)
  }
  if ([0, 1, 2, 3].some(i => dist(out[i]!, q[i]!) > 0.3 * minSide)) return null
  return Geometry.ordered(out)
}

/** Khung lệch tỉ lệ thẻ `minDev`…: kéo cạnh có nội dung chạm sát phía trong ra cho đủ tỉ lệ. Trả (khung, cạnh đã kéo hoặc -1). */
function fixRatio(g: ColorGradient, q: Pt[], minDev: number): [Pt[], number] {
  const len = [0, 1, 2, 3].map(i => dist(q[i]!, q[(i + 1) % 4]!))
  const longPair = len[0]! + len[2]! >= len[1]! + len[3]! ? 0 : 1
  const r = trueRatio(q) / CARD_RATIO
  const raw = (len[longPair]! + len[longPair + 2]!) / (len[1 - longPair]! + len[3 - longPair]!) / CARD_RATIO
  if (Math.abs(Math.log(r)) < minDev || Math.abs(Math.log(raw)) < minDev || (r > 1) !== (raw > 1)) return [q, -1]
  const pair = r > 1 ? longPair : 1 - longPair
  const short = Math.min(len[1 - longPair]!, len[3 - longPair]!)
  const a = innerDetail(g, q, pair, CARD_FIX_STRIP * short), b = innerDetail(g, q, pair + 2, CARD_FIX_STRIP * short)
  const side = b > a ? pair + 2 : pair
  return [inferSide(q, side, r > 1), side]
}

/** Trung bình gradient dải rộng `width` nằm trong cạnh `side` (bỏ 10 % hai đầu). */
function innerDetail(g: ColorGradient, q: Pt[], side: number, width: number): number {
  const c = center(q)
  const a = q[side]!, b = q[(side + 1) % 4]!
  const l = Math.max(dist(a, b), 1e-9)
  let nx = -(b.y - a.y) / l, ny = (b.x - a.x) / l
  if ((c.x - a.x) * nx + (c.y - a.y) * ny < 0) { nx = -nx; ny = -ny }
  let sum = 0, n = 0
  const kMax = Math.max(2, rnd(width))
  for (let j = 0; j < 30; j++) for (let k = 1; k <= kMax; k++) {
    const t = 0.1 + (0.8 * j) / 29
    const x = rnd(a.x + (b.x - a.x) * t + nx * (k + 1)), y = rnd(a.y + (b.y - a.y) * t + ny * (k + 1))
    if (x < 0 || y < 0 || x >= g.width || y >= g.height) continue
    sum += g.magAt(x, y); n++
  }
  return n === 0 ? 0 : sum / n
}

/** Dựng lại cạnh `side` từ cạnh đối và hai cạnh kề cho đúng tỉ lệ thẻ. */
function inferSide(q: Pt[], side: number, long: boolean): Pt[] {
  const a = (side + 3) % 4, b = (side + 2) % 4
  const d0 = dist(q[a]!, q[b]!)
  const d = long ? d0 / CARD_RATIO : d0 * CARD_RATIO
  const along = (from: Pt, to: Pt) => {
    const l = Math.max(dist(from, to), 1e-9)
    return pt(from.x + ((to.x - from.x) * d) / l, from.y + ((to.y - from.y) * d) / l)
  }
  const out = [...q]
  out[side] = along(q[a]!, q[side]!)
  out[(side + 1) % 4] = along(q[b]!, q[(side + 1) % 4]!)
  return out
}

/** Dải nền ngay ngoài khung gần như không có cạnh: thẻ nằm riêng trên nền trơn. */
function plainAround(g: ColorGradient, q: Pt[], sup: number[]): boolean {
  return plainSides(g, q).every((f, i) => f <= CARD_PLAIN_MAX || sup[i]! >= CARD_EDGE_MEAN)
}

/** Phần điểm có gradient ≥ mức cạnh trong dải nền ngoài từng cạnh (ra ngoài ảnh: 1). */
function plainSides(g: ColorGradient, q: Pt[]): number[] {
  const c = center(q)
  const short = minSideOf(q)
  return [0, 1, 2, 3].map(i => {
    let hit = 0, n = 0
    const a = q[i]!, b = q[(i + 1) % 4]!
    const l = Math.max(dist(a, b), 1e-9)
    let nx = -(b.y - a.y) / l, ny = (b.x - a.x) / l
    if ((c.x - a.x) * nx + (c.y - a.y) * ny > 0) { nx = -nx; ny = -ny }
    for (let j = 0; j < 40; j++) {
      const t = j / 39
      for (let k = 0; k < 4; k++) {
        const off = short * (CARD_PLAIN_GAP + ((CARD_PLAIN_BAND - CARD_PLAIN_GAP) * k) / 3)
        const x = rnd(a.x + (b.x - a.x) * t + nx * off), y = rnd(a.y + (b.y - a.y) * t + ny * off)
        n++
        if (x < 0 || y < 0 || x >= g.width || y >= g.height || g.magAt(x, y) >= Math.fround(CARD_EDGE_NOISE * g.noiseAt(x, y))) hit++
      }
    }
    return hit / n
  })
}

/** Phần điểm trên từng cạnh có gradient cùng hướng cạnh đủ mạnh. */
export function cardEdgeSupport(g: ColorGradient, q: Pt[]): number[] {
  return [0, 1, 2, 3].map(i => {
    const a = q[i]!, b = q[(i + 1) % 4]!
    const len = Math.max(dist(a, b), 1e-9)
    const nx = -(b.y - a.y) / len, ny = (b.x - a.x) / len
    let hits = 0
    for (let j = 0; j < SUPPORT_SAMPLES; j++) {
      const t = 0.06 + (0.88 * j) / (SUPPORT_SAMPLES - 1)
      if (edgeAt(g, a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, nx, ny)) hits++
    }
    return hits / SUPPORT_SAMPLES
  })
}

/** Tỉ lệ cạnh dài / cạnh ngắn của tứ giác (trung bình hai cặp cạnh đối). */
export function trueRatio(q: Pt[]): number {
  const a = (dist(q[0]!, q[1]!) + dist(q[2]!, q[3]!)) / 2
  const b = (dist(q[1]!, q[2]!) + dist(q[3]!, q[0]!)) / 2
  return Math.max(a, b) / Math.max(1e-9, Math.min(a, b))
}

function* paperMasks(wk: Work): Generator<Mask> {
  const gray = wk.grayBlurred()
  const t = otsu(gray.v)
  yield threshold(gray, t).close(wk.k(15)).open(wk.k(7))
  yield threshold(wk.bgDist, BG_THRESHOLD).close(wk.k(15)).open(wk.k(7))
  yield wk.edges.dilate(3).dilate(3)
}

function touchesEdge(c: Component, wk: Work): boolean {
  const le = NEAR_EDGE * Math.max(wk.w, wk.h)
  return c.minX <= le || c.minY <= le || c.maxX + 1 >= wk.w - 1 - le || c.maxY + 1 >= wk.h - 1 - le
}

/** Vùng → tứ giác lồi (bao lồi rồi Douglas–Peucker với ε 1–5 % chu vi), đủ đặc. */
function quadOf(c: Component): Pt[] | null {
  const hull = Geometry.hull(c.boundary)
  if (hull.length < 4) return null
  const per = Geometry.perimeter(hull)
  for (const e of [0.01, 0.02, 0.03, 0.04, 0.05]) {
    const g = Geometry.approxClosed(hull, e * per)
    if (g.length === 4) {
      if (c.area < SOLID * Geometry.area(g)) return null
      return refine(Geometry.ordered(g), c.boundary)
    }
  }
  return null
}

/** Khớp lại từng cạnh bằng đường thẳng qua các điểm viền giữa cạnh, lấy giao hai cạnh kề làm góc (góc nhọn ảo của góc bo). */
export function refine(q: Pt[], boundary: Pt[], maxMove = 0.12): Pt[] {
  const lines = [0, 1, 2, 3].map(i => {
    const a = q[i]!, b = q[(i + 1) % 4]!
    const len = dist(a, b)
    const dx = (b.x - a.x) / len, dy = (b.y - a.y) / len
    const band = Math.max(2, 0.03 * len)
    const pts = boundary.filter(p => {
      const t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / len
      const d = Math.abs((p.x - a.x) * dy - (p.y - a.y) * dx)
      return t >= 0.15 && t <= 0.85 && d <= band
    })
    return pts.length < 8 ? null : fitLine(pts)
  })
  const minSide = minSideOf(q)
  return [0, 1, 2, 3].map(i => {
    const l1 = lines[(i + 3) % 4], l2 = lines[i]
    const p = l1 && l2 ? intersect(l1, l2) : null
    return p && dist(p, q[i]!) <= maxMove * minSide ? p : q[i]!
  })
}

/** Đường thẳng tổng bình phương nhỏ nhất: (điểm giữa, hướng). */
function fitLine(pts: Pt[]): Line {
  const mx = sumX(pts) / pts.length, my = sumY(pts) / pts.length
  let sxx = 0, syy = 0, sxy = 0
  for (const p of pts) { const x = p.x - mx, y = p.y - my; sxx += x * x; syy += y * y; sxy += x * y }
  const angle = 0.5 * Math.atan2(2 * sxy, sxx - syy)
  return [pt(mx, my), pt(Math.cos(angle), Math.sin(angle))]
}

function intersect(l1: Line, l2: Line): Pt | null {
  const [p, r] = l1, [s, u] = l2
  const den = r.x * u.y - r.y * u.x
  if (Math.abs(den) < 1e-9) return null
  const t = ((s.x - p.x) * u.y - (s.y - p.y) * u.x) / den
  return pt(p.x + r.x * t, p.y + r.y * t)
}

function examine(mask: Mask, wk: Work): [Pt[] | null, Reason] {
  const filled = fillHoles(mask)
  const comps = filled.components().filter(c => c.area >= MIN_AREA * wk.w * wk.h)
  if (comps.length === 0) return [null, 'NOT_FOUND']
  if (comps.length >= 2 && comps[1]!.area >= SIMILAR * comps[0]!.area) return [null, 'TWO_OBJECTS']
  if (touchesEdge(comps[0]!, wk)) return [null, 'TOUCHES_EDGE']
  const q = quadOf(comps[0]!)
  if (!q) return [null, 'NOT_QUAD']
  const step = edgeContrast(wk.lab, q)
  if (step.reduce((s, v) => s + v, 0) / 4 < EDGE_REAL || minOf(step) < EDGE_REAL_SIDE) return [null, 'WEAK_EDGE']
  if (somethingOutside(wk, q)) return [null, 'OUTSIDE']
  return [q, 'NOT_FOUND']
}

/** Phần điểm trên từng cạnh có màu Lab hai phía chênh ≥ COLOR_STEP (`_ti_le_chenh`). */
export function edgeContrast(lab: Plane[], q: Pt[]): number[] {
  const w = lab[0]!.width, h = lab[0]!.height
  const c = center(q)
  const lens = [0, 1, 2, 3].map(i => dist(q[i]!, q[(i + 1) % 4]!))
  const d = Math.max(4, 0.02 * Math.min(...lens))
  return [0, 1, 2, 3].map(i => {
    const a = q[i]!, b = q[(i + 1) % 4]!
    const dx = (b.x - a.x) / Math.max(lens[i]!, 1e-9), dy = (b.y - a.y) / Math.max(lens[i]!, 1e-9)
    let nx = -dy, ny = dx
    if (((a.x + b.x) / 2 - c.x) * nx + ((a.y + b.y) / 2 - c.y) * ny < 0) { nx = -nx; ny = -ny }
    let hits = 0
    for (let j = 0; j < POINTS_PER_SIDE; j++) {
      const t = 0.1 + (0.8 * j) / (POINTS_PER_SIDE - 1)
      const px = a.x + (b.x - a.x) * t, py = a.y + (b.y - a.y) * t
      const ix = rnd(px - nx * d), iy = rnd(py - ny * d)
      const ox = rnd(px + nx * d), oy = rnd(py + ny * d)
      if (ix < 0 || iy < 0 || ox < 0 || oy < 0 || ix >= w || ox >= w || iy >= h || oy >= h) continue
      let s = 0
      for (let ch = 0; ch <= 2; ch++) { const diff = lab[ch]!.at(ix, iy) - lab[ch]!.at(ox, oy); s += diff * diff }
      if (Math.sqrt(s) >= COLOR_STEP) hits++
    }
    return hits / POINTS_PER_SIDE
  })
}

/** Ngoài tứ giác còn chữ / trang khác (`_con_ngoai`). */
function somethingOutside(wk: Work, q: Pt[]): boolean {
  const band = OUTER_BAND * Math.max(wk.w, wk.h)
  const edges = wk.edges.on, bg = wk.bgDist.v
  let outN = 0, outBg = 0, outEdge = 0, inN = 0, inEdge = 0
  for (let y = 0; y < wk.h; y++) for (let x = 0; x < wk.w; x++) {
    const p = pt(x + 0.5, y + 0.5)
    const inside = Geometry.pointInConvex(p, q)
    const far = Geometry.distanceToEdges(p, q) > band
    if (!far) continue
    const i = y * wk.w + x
    if (inside) { inN++; if (edges[i]) inEdge++ }
    else { outN++; if (edges[i]) outEdge++; if (bg[i]! > BG_THRESHOLD) outBg++ }
  }
  if (outN < 0.05 * wk.w * wk.h || inN === 0) return false
  if (outBg / outN >= OUTER_OBJECT) return true
  const dOut = outEdge / outN, dIn = inEdge / inN
  return dOut >= OUTER_DENSITY && dOut >= OUTER_EDGE_RATIO * dIn
}

// ---- mặt nạ

export function threshold(p: Plane, t: number): Mask {
  const on = new Uint8Array(p.v.length)
  for (let i = 0; i < on.length; i++) on[i] = p.v[i]! > t ? 1 : 0
  return new Mask(p.width, p.height, on)
}

/** Khoảng cách Lab tới màu nền = trung vị dải mép ảnh (`_kc_nen`). */
export function backgroundDistance(img: Rgb, sigma: number, band: number): Plane {
  const lab = img.blurred(sigma).lab()
  const w = img.width, h = img.height
  const idx: number[] = []
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (y < band || y >= h - band || x < band || x >= w - band) idx.push(y * w + x)
  const med = [0, 1, 2].map(c => percentileOf(Float32Array.from(idx, i => lab[c]!.v[i]!), 50))
  const out = new Float32Array(w * h)
  for (let i = 0; i < out.length; i++) {
    let s = 0
    for (let c = 0; c <= 2; c++) { const d = lab[c]!.v[i]! - med[c]!; s += d * d }
    out[i] = Math.sqrt(s)
  }
  return new Plane(w, h, out)
}

/** Cạnh kiểu Canny gọn: Sobel, bỏ điểm không cực đại theo hướng gradient, ngưỡng trễ thấp / cao. */
export function edgeMask(gray: Plane, low: number, high: number): Mask {
  const w = gray.width, h = gray.height, v = gray.v
  const gx = new Float32Array(w * h), gy = new Float32Array(w * h), mag = new Float32Array(w * h)
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const i = y * w + x
    const a = v[i - w + 1]! + 2 * v[i + 1]! + v[i + w + 1]! - v[i - w - 1]! - 2 * v[i - 1]! - v[i + w - 1]!
    const b = v[i + w - 1]! + 2 * v[i + w]! + v[i + w + 1]! - v[i - w - 1]! - 2 * v[i - w]! - v[i - w + 1]!
    gx[i] = a; gy[i] = b; mag[i] = Math.abs(a) + Math.abs(b)
  }
  const strong = new Uint8Array(w * h), weak = new Uint8Array(w * h)
  for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
    const i = y * w + x
    const m = mag[i]!
    if (m < low) continue
    const ax = Math.abs(gx[i]!), ay = Math.abs(gy[i]!)
    let n1: number, n2: number
    if (ay <= ax * 0.4142) { n1 = mag[i - 1]!; n2 = mag[i + 1]! }
    else if (ay >= ax * 2.4142) { n1 = mag[i - w]!; n2 = mag[i + w]! }
    else if ((gx[i]! > 0) === (gy[i]! > 0)) { n1 = mag[i - w - 1]!; n2 = mag[i + w + 1]! }
    else { n1 = mag[i - w + 1]!; n2 = mag[i + w - 1]! }
    if (m < n1 || m < n2) continue
    if (m >= high) strong[i] = 1; else weak[i] = 1
  }
  // nối điểm yếu chạm điểm mạnh
  const stack = new Int32Array(w * h)
  let top = 0
  for (let i = 0; i < strong.length; i++) if (strong[i]) stack[top++] = i
  while (top > 0) {
    const i = stack[--top]!
    const x = i % w, y = Math.floor(i / w)
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const nx = x + dx, ny = y + dy
      if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue
      const j = ny * w + nx
      if (weak[j]) { weak[j] = 0; strong[j] = 1; stack[top++] = j }
    }
  }
  return new Mask(w, h, strong)
}

/** Lấp lỗ: điểm nền không nối được ra mép ảnh thành điểm bật. */
export function fillHoles(m: Mask): Mask {
  const w = m.width, h = m.height, on = m.on
  const reached = new Uint8Array(w * h)
  const stack = new Int32Array(w * h)
  let top = 0
  const seed = (i: number) => { if (!on[i] && !reached[i]) { reached[i] = 1; stack[top++] = i } }
  for (let x = 0; x < w; x++) { seed(x); seed((h - 1) * w + x) }
  for (let y = 0; y < h; y++) { seed(y * w); seed(y * w + w - 1) }
  while (top > 0) {
    const i = stack[--top]!
    const x = i % w, y = Math.floor(i / w)
    if (x > 0) seed(i - 1); if (x < w - 1) seed(i + 1); if (y > 0) seed(i - w); if (y < h - 1) seed(i + w)
  }
  const out = new Uint8Array(w * h)
  for (let i = 0; i < out.length; i++) out[i] = reached[i] ? 0 : 1
  return new Mask(w, h, out)
}

/** Nới tứ giác `grow` quanh tâm, không quá khung ảnh (`_nan`). */
export function grown(q: Pt[], width: number, height: number, grow = GROW): Pt[] {
  const c = center(q)
  return q.map(p => pt(clamp(c.x + (p.x - c.x) * (1 + grow), 0, width - 1), clamp(c.y + (p.y - c.y) * (1 + grow), 0, height - 1)))
}

/** Cỡ ảnh sau khi nắn: cạnh dài nhất mỗi chiều. */
export function warpSize(q: Pt[]): [number, number] {
  const [tl, tr, br, bl] = q as [Pt, Pt, Pt, Pt]
  const w = rnd(Math.max(dist(tr, tl), dist(br, bl)))
  const h = rnd(Math.max(dist(bl, tl), dist(br, tr)))
  return [Math.max(1, w), Math.max(1, h)]
}
