// Nắn / thu nhỏ / bo góc ảnh trên mảng điểm ảnh RGBA (như ImageData) — thay phần `Images.warp`, `Images.fit`, `Images.roundCardCorners`
// của app Android Bá Nin Quét (`ba-nin-quet/App/Android/app/src/main/java/com/stephhoang/smartdoc/media/Images.kt`) vì canvas 2D không nắn
// phối cảnh được. Tự nội suy: ma trận chiếu ngược (điểm ảnh ra → ảnh vào) + song tuyến; ngoài ảnh vào tô trắng như `drawColor(WHITE)`.
// Không đụng DOM nên test Vitest được.
import { type Pt, pt, Rgb } from './raster'

/** Ảnh RGBA 8 bit (cùng dạng ImageData). */
export interface AnhRgba { width: number; height: number; data: Uint8ClampedArray }

/** Ma trận chiếu 3×3 (h33 = 1) đưa 4 điểm `src` về `dst` (như `homography` của test Android CardScenes). */
export function homography(src: Pt[], dst: Pt[]): number[] {
  const a: number[][] = []
  for (let i = 0; i < 4; i++) {
    const { x, y } = src[i]!, { x: u, y: v } = dst[i]!
    a.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
    a.push([0, 0, 0, x, y, 1, -v * x, -v * y, v])
  }
  for (let c = 0; c < 8; c++) {
    let p = c
    for (let r = c + 1; r < 8; r++) if (Math.abs(a[r]![c]!) > Math.abs(a[p]![c]!)) p = r
    const t = a[c]!; a[c] = a[p]!; a[p] = t
    for (let r = 0; r < 8; r++) if (r !== c) {
      const f = a[r]![c]! / a[c]![c]!
      for (let k = c; k <= 8; k++) a[r]![k]! -= f * a[c]![k]!
    }
  }
  return Array.from({ length: 9 }, (_, i) => (i === 8 ? 1 : a[i]![8]! / a[i]![i]!))
}

export function apDung(m: number[], x: number, y: number): Pt {
  const z = m[6]! * x + m[7]! * y + m[8]!
  return pt((m[0]! * x + m[1]! * y + m[2]!) / z, (m[3]! * x + m[4]! * y + m[5]!) / z)
}

/** Bốn góc khung chữ nhật [0, w] × [0, h] (trên-trái → dưới-trái). */
export const khung = (w: number, h: number): Pt[] => [pt(0, 0), pt(w, 0), pt(w, h), pt(0, h)]

/**
 * Nắn ảnh: góc trên-trái → dưới-trái của ảnh ra `w × h` ứng với 4 điểm `goc` trên ảnh vào. Mỗi điểm ảnh ra lấy `mau × mau` mẫu song
 * tuyến (thu nhỏ nhiều thì lấy 2 × 2 cho đỡ răng cưa chữ). Phần rơi ra ngoài ảnh vào tô trắng.
 */
export function nan(src: AnhRgba, goc: Pt[], w: number, h: number, mau = 1): AnhRgba {
  const m = homography(khung(w, h), goc)
  const out = new Uint8ClampedArray(w * h * 4)
  const W = src.width, H = src.height, d = src.data
  const acc = [0, 0, 0]
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    acc[0] = 0; acc[1] = 0; acc[2] = 0
    for (let sy = 0; sy < mau; sy++) for (let sx = 0; sx < mau; sx++) {
      const ox = x + (sx + 0.5) / mau, oy = y + (sy + 0.5) / mau
      const z = m[6]! * ox + m[7]! * oy + m[8]!
      const fx = (m[0]! * ox + m[1]! * oy + m[2]!) / z - 0.5
      const fy = (m[3]! * ox + m[4]! * oy + m[5]!) / z - 0.5
      if (!(fx >= -0.5 && fy >= -0.5 && fx <= W - 0.5 && fy <= H - 0.5)) { acc[0] += 255; acc[1] += 255; acc[2] += 255; continue }
      const cx = Math.min(Math.max(fx, 0), W - 1), cy = Math.min(Math.max(fy, 0), H - 1)
      const x0 = Math.floor(cx), y0 = Math.floor(cy)
      const x1 = Math.min(x0 + 1, W - 1), y1 = Math.min(y0 + 1, H - 1)
      const tx = cx - x0, ty = cy - y0
      const i00 = (y0 * W + x0) * 4, i10 = (y0 * W + x1) * 4, i01 = (y1 * W + x0) * 4, i11 = (y1 * W + x1) * 4
      for (let c = 0; c < 3; c++) {
        const top = d[i00 + c]! + (d[i10 + c]! - d[i00 + c]!) * tx
        const bot = d[i01 + c]! + (d[i11 + c]! - d[i01 + c]!) * tx
        acc[c]! += top + (bot - top) * ty
      }
    }
    const o = (y * w + x) * 4, n = mau * mau
    out[o] = acc[0]! / n; out[o + 1] = acc[1]! / n; out[o + 2] = acc[2]! / n; out[o + 3] = 255
  }
  return { width: w, height: h, data: out }
}

/** Tô trắng phần ngoài bốn góc bo của thẻ ID-1 (bán kính 3,18 mm), như `roundCardCorners` / `_bo_goc`; mép cung khử răng cưa. */
export function boGocThe(a: AnhRgba): AnhRgba {
  const { width: w, height: h, data } = a
  const r = (3.18 / 85.6) * Math.max(w, h)
  const n = Math.ceil(r)
  for (let y = 0; y < Math.min(n, h); y++) for (let x = 0; x < Math.min(n, w); x++) {
    const dx = r - (x + 0.5), dy = r - (y + 0.5)
    if (dx <= 0 || dy <= 0) continue
    const ngoai = Math.min(1, Math.max(0, Math.sqrt(dx * dx + dy * dy) - r + 0.5))   // phần điểm ảnh nằm ngoài cung
    if (ngoai <= 0) continue
    for (const [px, py] of [[x, y], [w - 1 - x, y], [x, h - 1 - y], [w - 1 - x, h - 1 - y]] as const) {
      const o = (py * w + px) * 4
      for (let c = 0; c < 3; c++) data[o + c] = data[o + c]! + (255 - data[o + c]!) * ngoai
    }
  }
  return a
}

/** Thu nhỏ trung bình vùng (như `Rgb.downscaled`) từ ảnh RGBA về đúng `w × h`, ra ảnh ARGB cho bộ tìm. */
export function rgbThuNho(a: AnhRgba, w: number, h: number): Rgb {
  const { width, height, data } = a
  const out = new Int32Array(w * h)
  for (let y = 0; y < h; y++) {
    const y0 = Math.floor((y * height) / h)
    const y1 = Math.max(y0 + 1, Math.floor(((y + 1) * height) / h))
    for (let x = 0; x < w; x++) {
      const x0 = Math.floor((x * width) / w)
      const x1 = Math.max(x0 + 1, Math.floor(((x + 1) * width) / w))
      let sr = 0, sg = 0, sb = 0, n = 0
      for (let yy = y0; yy < y1; yy++) {
        let i = (yy * width + x0) * 4
        for (let xx = x0; xx < x1; xx++, i += 4) { sr += data[i]!; sg += data[i + 1]!; sb += data[i + 2]!; n++ }
      }
      out[y * w + x] = (0xff << 24) | (Math.floor(sr / n) << 16) | (Math.floor(sg / n) << 8) | Math.floor(sb / n)
    }
  }
  return new Rgb(w, h, out)
}

/** Ảnh ARGB → RGBA (dùng trong test). */
export function rgbaTuRgb(img: Rgb): AnhRgba {
  const data = new Uint8ClampedArray(img.width * img.height * 4)
  for (let i = 0; i < img.argb.length; i++) {
    data[i * 4] = img.r(i); data[i * 4 + 1] = img.g(i); data[i * 4 + 2] = img.b(i); data[i * 4 + 3] = 255
  }
  return { width: img.width, height: img.height, data }
}
