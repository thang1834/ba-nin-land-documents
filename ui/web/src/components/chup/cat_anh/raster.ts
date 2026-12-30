// Ảnh màu thuần TypeScript và các phép cơ bản cho tìm tờ giấy / thẻ — chuyển 1:1 từ app Android Bá Nin Quét
// `ba-nin-quet/App/Android/app/src/main/java/com/stephhoang/smartdoc/core/image/Raster.kt` (Rgb, Plane, ColorGradient, Mask, Component,
// Pt, Geometry, otsu). Giữ nguyên hằng số, thuật toán và thứ tự xét để web cắt giống app Android. Không đụng DOM / canvas nên test
// Vitest được. Khác bản Kotlin: số trung gian là double của JS (Kotlin tính Float), chỉ lưu vào Float32Array — lệch phần nghìn
// điểm ảnh, không đổi kết quả tìm.

/** Điểm (tọa độ ảnh, y xuống). */
export interface Pt { x: number; y: number }
export const pt = (x: number, y: number): Pt => ({ x, y })
export const dist = (a: Pt, b: Pt) => Math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y))

/** Như `roundToInt` của Kotlin (nửa làm tròn lên). */
export const rnd = (v: number) => Math.round(v)
export const clamp = (v: number, lo: number, hi: number) => (v < lo ? lo : v > hi ? hi : v)

/** Ảnh màu ARGB (như `Bitmap.getPixels`). */
export class Rgb {
  constructor(readonly width: number, readonly height: number, readonly argb: Int32Array) {
    if (argb.length !== width * height) throw new Error('Rgb: sai cỡ')
  }

  r(i: number) { return (this.argb[i]! >> 16) & 0xff }
  g(i: number) { return (this.argb[i]! >> 8) & 0xff }
  b(i: number) { return this.argb[i]! & 0xff }

  /** Thu nhỏ trung bình vùng (INTER_AREA) cho cạnh dài ≤ `maxSide`. Không phóng to. */
  downscaled(maxSide: number): Rgb {
    const { width, height, argb } = this
    const k = maxSide / Math.max(width, height)
    if (k >= 1) return this
    const w = Math.max(1, rnd(width * k))
    const h = Math.max(1, rnd(height * k))
    const out = new Int32Array(w * h)
    for (let y = 0; y < h; y++) {
      const y0 = Math.floor((y * height) / h)
      const y1 = Math.max(y0 + 1, Math.floor(((y + 1) * height) / h))
      for (let x = 0; x < w; x++) {
        const x0 = Math.floor((x * width) / w)
        const x1 = Math.max(x0 + 1, Math.floor(((x + 1) * width) / w))
        let sr = 0, sg = 0, sb = 0, n = 0
        for (let yy = y0; yy < y1; yy++) {
          let i = yy * width + x0
          for (let xx = x0; xx < x1; xx++) {
            const p = argb[i++]!
            sr += (p >> 16) & 0xff; sg += (p >> 8) & 0xff; sb += p & 0xff; n++
          }
        }
        out[y * w + x] = (0xff << 24) | (Math.floor(sr / n) << 16) | (Math.floor(sg / n) << 8) | Math.floor(sb / n)
      }
    }
    return new Rgb(w, h, out)
  }

  gray(): Plane {
    const out = new Float32Array(this.width * this.height)
    for (let i = 0; i < out.length; i++) out[i] = 0.299 * this.r(i) + 0.587 * this.g(i) + 0.114 * this.b(i)
    return new Plane(this.width, this.height, out)
  }

  /** Ba kênh Lab theo thang 8 bit của OpenCV (L·2,55; a+128; b+128). */
  lab(): Plane[] {
    const n = this.width * this.height
    const l = new Float32Array(n), a = new Float32Array(n), bb = new Float32Array(n)
    for (let i = 0; i < n; i++) {
      const rl = LIN[this.r(i)]!, gl = LIN[this.g(i)]!, bl = LIN[this.b(i)]!
      const x = (0.412453 * rl + 0.35758 * gl + 0.180423 * bl) / 0.950456
      const y = 0.212671 * rl + 0.71516 * gl + 0.072169 * bl
      const z = (0.019334 * rl + 0.119193 * gl + 0.950227 * bl) / 1.088754
      const fx = f(x), fy = f(y), fz = f(z)
      l[i] = (y > 0.008856 ? 116 * fy - 16 : 903.3 * y) * 2.55
      a[i] = 500 * (fx - fy) + 128
      bb[i] = 200 * (fy - fz) + 128
    }
    return [new Plane(this.width, this.height, l), new Plane(this.width, this.height, a), new Plane(this.width, this.height, bb)]
  }

  channels(): Plane[] {
    const n = this.width * this.height
    const rr = new Float32Array(n), gg = new Float32Array(n), bb = new Float32Array(n)
    for (let i = 0; i < n; i++) { rr[i] = this.r(i); gg[i] = this.g(i); bb[i] = this.b(i) }
    return [new Plane(this.width, this.height, rr), new Plane(this.width, this.height, gg), new Plane(this.width, this.height, bb)]
  }

  blurred(sigma: number): Rgb {
    const c = this.channels().map(p => p.gaussian(sigma))
    const out = new Int32Array(this.width * this.height)
    for (let i = 0; i < out.length; i++) {
      out[i] = (0xff << 24) | (clamp8(c[0]!.v[i]!) << 16) | (clamp8(c[1]!.v[i]!) << 8) | clamp8(c[2]!.v[i]!)
    }
    return new Rgb(this.width, this.height, out)
  }
}

const LIN = Float32Array.from({ length: 256 }, (_, v) => {
  const c = v / 255
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)
})
const f = (t: number) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116)
export const clamp8 = (v: number) => clamp(rnd(v), 0, 255)

/** Một kênh số thực. */
export class Plane {
  constructor(readonly width: number, readonly height: number, readonly v: Float32Array) {}

  at(x: number, y: number) { return this.v[y * this.width + x]! }

  /** Làm mờ Gauss tách hai chiều, mép lặp điểm biên (BORDER_REPLICATE gần đúng). */
  gaussian(sigma: number): Plane {
    if (sigma <= 0) return this
    const { width, height, v } = this
    const radius = Math.max(1, rnd(sigma * 3))
    const k = Float32Array.from({ length: 2 * radius + 1 }, (_, i) => Math.exp(-((i - radius) * (i - radius)) / (2 * sigma * sigma)))
    let s = 0
    for (const x of k) s += x
    for (let i = 0; i < k.length; i++) k[i]! /= s
    const tmp = new Float32Array(v.length)
    for (let y = 0; y < height; y++) {
      const row = y * width
      for (let x = 0; x < width; x++) {
        let acc = 0
        for (let j = 0; j < k.length; j++) acc += k[j]! * v[row + clamp(x + j - radius, 0, width - 1)]!
        tmp[row + x] = acc
      }
    }
    const out = new Float32Array(v.length)
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        let acc = 0
        for (let j = 0; j < k.length; j++) acc += k[j]! * tmp[clamp(y + j - radius, 0, height - 1) * width + x]!
        out[y * width + x] = acc
      }
    }
    return new Plane(width, height, out)
  }

  percentile(p: number) { return percentileOf(this.v, p) }
}

export function percentileOf(values: Float32Array, p: number): number {
  if (values.length === 0) return 0
  const s = Float32Array.from(values).sort()
  const pos = (p / 100) * (s.length - 1)
  const lo = Math.trunc(pos), hi = Math.min(lo + 1, s.length - 1)
  return Math.fround(s[lo]! + (s[hi]! - s[lo]!) * (pos - lo))
}

/**
 * Gradient màu Di Zenzo trên ba kênh Lab: độ lớn (đơn vị Lab 8 bit / điểm ảnh, như Sobel ÷ 8) và hướng pháp tuyến cạnh (nx, ny).
 */
export class ColorGradient {
  /** Cạnh ô vuông đo mức vân tại chỗ: ~1/24 cạnh ngắn của ảnh. */
  readonly block: number
  private readonly cols: number
  private _local: Float32Array | null = null
  private _median: number | null = null

  constructor(readonly width: number, readonly height: number, private readonly mag: Float32Array, readonly nx: Float32Array,
    readonly ny: Float32Array) {
    this.block = Math.max(8, Math.floor(Math.min(width, height) / 24))
    this.cols = Math.floor((width + this.block - 1) / this.block)
  }

  /** Độ lớn gradient tại điểm nguyên (x, y) trong ảnh — giao diện hẹp thay cho mảng mag công khai (#1672 field-leak). */
  magAt(x: number, y: number): number {
    return this.mag[y * this.width + x]!
  }

  /** Độ lớn tại điểm gần (x, y) nhất nếu hướng gradient lệch hướng (ux, uy) không quá ~32°, ngoài ra 0. */
  along(x: number, y: number, ux: number, uy: number): number {
    const ix = rnd(x), iy = rnd(y)
    if (ix < 0 || iy < 0 || ix >= this.width || iy >= this.height) return 0
    const i = iy * this.width + ix
    return Math.abs(this.nx[i]! * ux + this.ny[i]! * uy) >= 0.85 ? this.mag[i]! : 0
  }

  /** Trung vị độ lớn trong từng ô [block] × [block] — mức "vân" tại chỗ. */
  private get localMedian(): Float32Array {
    if (this._local) return this._local
    const { width, height, block, cols, mag } = this
    const rows = Math.floor((height + block - 1) / block)
    const out = new Float32Array(cols * rows)
    for (let b = 0; b < out.length; b++) {
      const x0 = (b % cols) * block, y0 = Math.floor(b / cols) * block
      const x1 = Math.min(width, x0 + block), y1 = Math.min(height, y0 + block)
      const v = new Float32Array((x1 - x0) * (y1 - y0))
      let k = 0
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) v[k++] = mag[y * width + x]!
      out[b] = percentileOf(v, 50)
    }
    return (this._local = out)
  }

  /** Trung vị độ lớn cả ảnh — mức "vân" chung, lấy trên lưới thưa cho nhanh. */
  get median(): number {
    if (this._median !== null) return this._median
    const step = Math.max(1, rnd(this.mag.length / 20000))
    const v = Float32Array.from({ length: Math.floor(this.mag.length / step) }, (_, i) => this.mag[i * step]!)
    return (this._median = percentileOf(v, 50))
  }

  /** Mức vân tại điểm (x, y): trung vị của ô chứa điểm, không quá [median]. */
  noiseAt(x: number, y: number): number {
    return Math.min(this.median,
      this.localMedian[Math.floor(clamp(y, 0, this.height - 1) / this.block) * this.cols + Math.floor(clamp(x, 0, this.width - 1) / this.block)]!)
  }

  /**
   * Cạnh kiểu Canny trên gradient màu (cực đại dọc pháp tuyến, ngưỡng trễ). `noise` > 0: hai ngưỡng tại mỗi điểm nâng lên ít nhất
   * `noise` × [noiseAt]. `minRun` > 0: chuỗi điểm yếu không nối tới điểm mạnh vẫn giữ khi trải dài ≥ `minRun` px.
   */
  edges(low: number, high: number, noise = 0, minRun = 0): Mask {
    const w = this.width, h = this.height, mag = this.mag, nx = this.nx, ny = this.ny
    const strong = new Uint8Array(w * h), weak = new Uint8Array(w * h)
    const ratio = high / low
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = y * w + x
      const m = mag[i]!
      if (m < low) continue
      const lo = noise > 0 ? Math.max(low, noise * this.noiseAt(x, y)) : low
      if (m < lo) continue
      const hi = lo * ratio
      const ax = Math.abs(nx[i]!), ay = Math.abs(ny[i]!)
      let n1: number, n2: number
      if (ay <= ax * 0.4142) { n1 = mag[i - 1]!; n2 = mag[i + 1]! }
      else if (ay >= ax * 2.4142) { n1 = mag[i - w]!; n2 = mag[i + w]! }
      else if ((nx[i]! > 0) === (ny[i]! > 0)) { n1 = mag[i - w - 1]!; n2 = mag[i + w + 1]! }
      else { n1 = mag[i - w + 1]!; n2 = mag[i + w - 1]! }
      if (m < n1 || m < n2) continue
      if (m >= hi) strong[i] = 1; else weak[i] = 1
    }
    const stack = new Int32Array(w * h)
    let top = 0
    for (let i = 0; i < strong.length; i++) if (strong[i]) stack[top++] = i
    while (top > 0) {
      const i = stack[--top]!
      const x = i % w, y = Math.floor(i / w)
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
        const qx = x + dx, qy = y + dy
        if (qx < 0 || qy < 0 || qx >= w || qy >= h) continue
        const j = qy * w + qx
        if (weak[j]) { weak[j] = 0; strong[j] = 1; stack[top++] = j }
      }
    }
    if (minRun > 0) {
      const chain: number[] = []
      for (let start = 0; start < weak.length; start++) {
        if (!weak[start]) continue
        chain.length = 0
        weak[start] = 0; stack[top++] = start
        let x0 = w, y0 = h, x1 = -1, y1 = -1
        while (top > 0) {
          const i = stack[--top]!
          chain.push(i)
          const x = i % w, y = Math.floor(i / w)
          if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y
          for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
            const qx = x + dx, qy = y + dy
            if (qx < 0 || qy < 0 || qx >= w || qy >= h) continue
            const j = qy * w + qx
            if (weak[j]) { weak[j] = 0; stack[top++] = j }
          }
        }
        if (Math.max(x1 - x0, y1 - y0) + 1 >= minRun) for (const i of chain) strong[i] = 1
      }
    }
    return new Mask(w, h, strong)
  }

  static of(lab: Plane[]): ColorGradient {
    const w = lab[0]!.width, h = lab[0]!.height
    const mag = new Float32Array(w * h), nx = new Float32Array(w * h), ny = new Float32Array(w * h)
    const L = lab[0]!.v, A = lab[1]!.v, B = lab[2]!.v
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = y * w + x
      let gxx = 0, gyy = 0, gxy = 0
      for (const v of [L, A, B]) {
        const gx = (v[i - w + 1]! + 2 * v[i + 1]! + v[i + w + 1]! - v[i - w - 1]! - 2 * v[i - 1]! - v[i + w - 1]!) / 8
        const gy = (v[i + w - 1]! + 2 * v[i + w]! + v[i + w + 1]! - v[i - w - 1]! - 2 * v[i - w]! - v[i - w + 1]!) / 8
        gxx += gx * gx; gyy += gy * gy; gxy += gx * gy
      }
      const d = Math.sqrt((gxx - gyy) * (gxx - gyy) + 4 * gxy * gxy)
      mag[i] = Math.sqrt(0.5 * (gxx + gyy + d))
      const a = 0.5 * Math.atan2(2 * gxy, gxx - gyy)
      nx[i] = Math.cos(a); ny[i] = Math.sin(a)
    }
    return new ColorGradient(w, h, mag, nx, ny)
  }
}

/** Mặt nạ nhị phân (1 = bật). */
export class Mask {
  readonly on: Uint8Array
  constructor(readonly width: number, readonly height: number, on?: Uint8Array) {
    this.on = on ?? new Uint8Array(width * height)
  }

  at(x: number, y: number) { return this.on[y * this.width + x] === 1 }
  count() { let n = 0; for (const v of this.on) n += v; return n }

  /** Co / giãn theo ô vuông cạnh `size` (tách hai chiều, ngoài ảnh coi như tắt khi giãn, bật khi co — như OpenCV). */
  dilate(size: number) { return this.morph(size, true) }
  erode(size: number) { return this.morph(size, false) }
  close(size: number) { return this.dilate(size).erode(size) }
  open(size: number) { return this.erode(size).dilate(size) }

  private morph(size: number, grow: boolean): Mask {
    if (size <= 1) return this
    const { width, height, on } = this
    const r = Math.floor(size / 2)
    const tmp = new Uint8Array(on.length)
    const pre = new Int32Array(Math.max(width, height) + 1)
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) pre[x + 1] = pre[x]! + on[y * width + x]!
      for (let x = 0; x < width; x++) {
        const a = Math.max(0, x - r), b = Math.min(width - 1, x + r)
        const n = pre[b + 1]! - pre[a]!
        tmp[y * width + x] = (grow ? n > 0 : n === b - a + 1) ? 1 : 0
      }
    }
    const out = new Uint8Array(on.length)
    for (let x = 0; x < width; x++) {
      for (let y = 0; y < height; y++) pre[y + 1] = pre[y]! + tmp[y * width + x]!
      for (let y = 0; y < height; y++) {
        const a = Math.max(0, y - r), b = Math.min(height - 1, y + r)
        const n = pre[b + 1]! - pre[a]!
        out[y * width + x] = (grow ? n > 0 : n === b - a + 1) ? 1 : 0
      }
    }
    return new Mask(width, height, out)
  }

  /** Các vùng liên thông 8 hướng, lớn nhất trước. */
  components(): Component[] {
    const { width, height, on } = this
    const label = new Int32Array(on.length).fill(-1)
    const result: Component[] = []
    const stack = new Int32Array(on.length)
    for (let start = 0; start < on.length; start++) {
      if (!on[start] || label[start]! >= 0) continue
      const id = result.length
      let top = 0
      stack[top++] = start; label[start] = id
      let area = 0, minX = width, minY = height, maxX = -1, maxY = -1
      const boundary: Pt[] = []
      while (top > 0) {
        const p = stack[--top]!
        area++
        const x = p % width, y = Math.floor(p / width)
        if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y
        let edge = false
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          if (dx === 0 && dy === 0) continue
          const nx = x + dx, ny = y + dy
          if (nx < 0 || ny < 0 || nx >= width || ny >= height) { edge = true; continue }
          const q = ny * width + nx
          if (!on[q]) { edge = true; continue }
          if (label[q]! < 0) { label[q] = id; stack[top++] = q }
        }
        if (edge) boundary.push(pt(x + 0.5, y + 0.5))
      }
      result.push({ area, minX, minY, maxX, maxY, boundary })
    }
    return result.sort((a, b) => b.area - a.area)
  }
}

export interface Component { area: number; minX: number; minY: number; maxX: number; maxY: number; boundary: Pt[] }

/** Hình học phẳng: bao lồi, Douglas–Peucker, diện tích, xếp góc. */
export const Geometry = {
  cross(o: Pt, a: Pt, b: Pt) { return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x) },

  /** Bao lồi (Andrew), ngược chiều kim đồng hồ trong hệ ảnh y xuống. */
  hull(points: Pt[]): Pt[] {
    const seen = new Set<string>()
    const p: Pt[] = []
    for (const q of points) {
      const k = `${q.x},${q.y}`
      if (!seen.has(k)) { seen.add(k); p.push(q) }
    }
    p.sort((a, b) => a.x - b.x || a.y - b.y)
    if (p.length < 3) return p
    const lower: Pt[] = []
    for (const q of p) {
      while (lower.length >= 2 && Geometry.cross(lower[lower.length - 2]!, lower[lower.length - 1]!, q) <= 0) lower.pop()
      lower.push(q)
    }
    const upper: Pt[] = []
    for (let i = p.length - 1; i >= 0; i--) {
      const q = p[i]!
      while (upper.length >= 2 && Geometry.cross(upper[upper.length - 2]!, upper[upper.length - 1]!, q) <= 0) upper.pop()
      upper.push(q)
    }
    lower.pop(); upper.pop()
    return [...lower, ...upper]
  },

  area(poly: Pt[]): number {
    let s = 0
    for (let i = 0; i < poly.length; i++) { const a = poly[i]!, b = poly[(i + 1) % poly.length]!; s += a.x * b.y - b.x * a.y }
    return Math.abs(s) / 2
  },

  perimeter(poly: Pt[]) {
    let s = 0
    for (let i = 0; i < poly.length; i++) s += dist(poly[i]!, poly[(i + 1) % poly.length]!)
    return s
  },

  segDist(p: Pt, a: Pt, b: Pt): number {
    const dx = b.x - a.x, dy = b.y - a.y
    const len2 = dx * dx + dy * dy
    if (len2 === 0) return dist(p, a)
    const t = clamp(((p.x - a.x) * dx + (p.y - a.y) * dy) / len2, 0, 1)
    return dist(p, pt(a.x + dx * t, a.y + dy * t))
  },

  /** Douglas–Peucker trên đa giác khép (như `approxPolyDP(closed=true)`). */
  approxClosed(poly: Pt[], eps: number): Pt[] {
    if (poly.length <= 4) return poly
    let i1 = 0, far = -Infinity
    for (let i = 0; i < poly.length; i++) { const d = dist(poly[i]!, poly[0]!); if (d > far) { far = d; i1 = i } }
    const a = poly.slice(0, i1 + 1)
    const b = [...poly.slice(i1), poly[0]!]
    const ra = dp(a, eps), rb = dp(b, eps)
    return [...ra.slice(0, -1), ...rb.slice(0, -1)]
  },

  /** 4 góc → (trên-trái, trên-phải, dưới-phải, dưới-trái) theo góc quanh tâm, như `_xep_vong` của Bá Nin. */
  ordered(q: Pt[]): Pt[] {
    let cx = 0, cy = 0
    for (const p of q) { cx += p.x; cy += p.y }
    cx /= q.length; cy /= q.length
    const s = [...q].sort((a, b) => Math.atan2(a.y - cy, a.x - cx) - Math.atan2(b.y - cy, b.x - cx))
    let start = 0
    for (let i = 1; i < s.length; i++) if (s[i]!.x + s[i]!.y < s[start]!.x + s[start]!.y) start = i
    return s.map((_, i) => s[(start + i) % s.length]!)
  },

  pointInConvex(p: Pt, poly: Pt[]): boolean {
    let sign = 0
    for (let i = 0; i < poly.length; i++) {
      const c = Geometry.cross(poly[i]!, poly[(i + 1) % poly.length]!, p)
      const s = c > 0 ? 1 : c < 0 ? -1 : 0
      if (s !== 0) { if (sign === 0) sign = s; else if (s !== sign) return false }
    }
    return true
  },

  /** Khoảng cách tới cạnh gần nhất của đa giác. */
  distanceToEdges(p: Pt, poly: Pt[]) {
    let m = Infinity
    for (let i = 0; i < poly.length; i++) m = Math.min(m, Geometry.segDist(p, poly[i]!, poly[(i + 1) % poly.length]!))
    return m
  },
}

function dp(pts: Pt[], eps: number): Pt[] {
  if (pts.length < 3) return pts
  let idx = -1, best = -1
  const first = pts[0]!, last = pts[pts.length - 1]!
  for (let i = 1; i < pts.length - 1; i++) { const d = Geometry.segDist(pts[i]!, first, last); if (d > best) { best = d; idx = i } }
  if (best <= eps) return [first, last]
  return [...dp(pts.slice(0, idx + 1), eps).slice(0, -1), ...dp(pts.slice(idx), eps)]
}

export function otsu(values: Float32Array): number {
  const hist = new Int32Array(256)
  for (const x of values) hist[clamp(rnd(x), 0, 255)]!++
  const total = values.length
  let sum = 0
  for (let i = 0; i <= 255; i++) sum += i * hist[i]!
  let sumB = 0, wB = 0, best = 0, t = 0
  for (let i = 0; i <= 255; i++) {
    wB += hist[i]!; if (wB === 0) continue
    const wF = total - wB; if (wF === 0) break
    sumB += i * hist[i]!
    const mB = sumB / wB, mF = (sum - sumB) / wF
    const between = wB * wF * (mB - mF) * (mB - mF)
    if (between > best) { best = between; t = i }
  }
  return t
}
