// Cảnh chụp thẻ ID-1 dựng giả cho test bộ tìm thẻ (cat-anh.test.ts) — chuyển 1:1 từ test Android Bá Nin Quét
// `ba-nin-quet/App/Android/app/src/test/java/com/stephhoang/smartdoc/core/image/CardScenes.kt`: thẻ "kiểu căn cước" vẽ bằng khối màu (không
// chữ, không ảnh, không số thật), nghiêng phối cảnh trên vải trắng sáng không đều, gỗ, tranh nhiều màu…; bóng đổ, ngón tay, nhòe, nhiễu.
// Số nguyên Int / Long của Kotlin (tràn bit) làm lại bằng Math.imul / BigInt để cảnh ra đúng như bản Kotlin.
import { apDung, homography } from '../src/components/chup/cat_anh/nan_anh'
import { dist, Geometry, type Pt, pt, Rgb } from '../src/components/chup/cat_anh/raster'

export interface Scene { name: string; img: Rgb; card: Pt[] | null }
type Mau = (x: number, y: number) => number

const CARD_W = 85.6
const CARD_H = 54.0
const K1 = [pt(0, 0), pt(1, 0), pt(1, 1), pt(0, 1)]

const sq = (v: number) => v * v
const clampN = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi)
const inR = (v: number, a: number, b: number) => v >= a && v <= b
const smooth = (t: number) => { const c = clampN(t, 0, 1); return c * c * (3 - 2 * c) }
const toInt = (v: number) => Math.trunc(v)
const rgb = (r: number, g: number, b: number) =>
  (0xff << 24) | (clampN(toInt(r), 0, 255) << 16) | (clampN(toInt(g), 0, 255) << 8) | clampN(toInt(b), 0, 255)
const scale = (c: number, k: number) => rgb(((c >> 16) & 0xff) * k, ((c >> 8) & 0xff) * k, (c & 0xff) * k)
const mix = (a: number, b: number, t: number) => rgb(
  ((a >> 16) & 0xff) * (1 - t) + ((b >> 16) & 0xff) * t, ((a >> 8) & 0xff) * (1 - t) + ((b >> 8) & 0xff) * t, (a & 0xff) * (1 - t) + (b & 0xff) * t)
const add = (a: Pt, b: Pt) => pt(a.x + b.x, a.y + b.y)
const sub = (a: Pt, b: Pt) => pt(a.x - b.x, a.y - b.y)
const mul = (a: Pt, k: number) => pt(a.x * k, a.y * k)
const rad = (d: number) => (d * Math.PI) / 180

/** `String.hashCode` của Java (đơn vị UTF-16, tràn 32 bit). */
export function hashCode(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = (Math.imul(31, h) + s.charCodeAt(i)) | 0
  return h
}

/** Nhiễu giá trị trơn trong [-1, 1]. */
function noise(x: number, y: number, seed: number): number {
  const x0 = Math.floor(x), y0 = Math.floor(y)
  const tx = x - x0, ty = y - y0
  const h = (i: number, j: number) => {
    let n = (Math.imul(i, 374761393) + Math.imul(j, 668265263) + Math.imul(seed, 144269504)) | 0
    n = Math.imul(n ^ (n >>> 13), 1274126177)
    return ((n ^ (n >>> 16)) & 0xffff) / 32767.5 - 1
  }
  const sx = tx * tx * (3 - 2 * tx), sy = ty * ty * (3 - 2 * ty)
  const a = h(x0, y0) + (h(x0 + 1, y0) - h(x0, y0)) * sx
  const b = h(x0, y0 + 1) + (h(x0 + 1, y0 + 1) - h(x0, y0 + 1)) * sx
  return a + (b - a) * sy
}

/** Bộ sinh số Long của Kotlin `seed * 6364136223846793005 + 1442695040888963407`, lấy 24 bit. */
function lcg64(seed0: number) {
  let seed = BigInt.asUintN(64, BigInt(seed0))
  return () => {
    seed = BigInt.asUintN(64, seed * 6364136223846793005n + 1442695040888963407n)
    return Number((seed >> 11n) & 0xffffffn) / 0x1000000
  }
}

// ---- mặt thẻ (khối màu, không chữ thật)

function insideRounded(u: number, v: number): boolean {
  const ru = 3.18 / CARD_W, rv = 3.18 / CARD_H
  const du = Math.max(0, Math.max(ru - u, u - (1 - ru))) / ru, dv = Math.max(0, Math.max(rv - v, v - (1 - rv))) / rv
  return du * du + dv * dv <= 1
}

const glyph = (u: number, n: number) => toInt(u * n) % 3 !== 2

export function frontFace(u: number, v: number): number {
  const wave = 3 * Math.sin(40 * u + 22 * v) + 2 * Math.sin(70 * v - 15 * u)
  let r = 208 + 14 * u + wave, g = 224 + 10 * u + wave, b = 236 + 6 * u + wave
  const uy = (v * CARD_H) / CARD_W
  if (sq(u - 0.12) + sq(uy - 0.11) < sq(0.065)) { r = 196; g = 46; b = 42 }
  if (sq(u - 0.12) + sq(uy - 0.11) < sq(0.025)) { r = 236; g = 200; b = 60 }
  if (inR(v, 0.07, 0.12) && inR(u, 0.28, 0.88) && glyph(u, 60)) { r = 160; g = 40; b = 44 }
  if (inR(v, 0.16, 0.2) && inR(u, 0.34, 0.8) && glyph(u, 70)) { r = 40; g = 60; b = 120 }
  if (inR(u, 0.04, 0.29) && inR(v, 0.34, 0.88)) {
    r = 150; g = 160; b = 170
    if (sq((u - 0.165) / 0.08) + sq((v - 0.55) / 0.14) < 1) { r = 205; g = 175; b = 150 }
    if (sq((u - 0.165) / 0.12) + sq((v - 0.92) / 0.2) < 1) { r = 60; g = 70; b = 90 }
  }
  for (let row = 0; row < 6; row++) {
    const v0 = 0.32 + row * 0.095
    const len = 0.28 + 0.06 * ((row * 7) % 5)
    if (inR(v, v0, v0 + 0.04) && inR(u, 0.34, 0.34 + len) && glyph(u, 90)) { r = 35; g = 38; b = 48 }
  }
  return rgb(r, g, b)
}

export function backFace(u: number, v: number): number {
  let r = 230 + 6 * v, g = 234 + 4 * v, b = 236
  if (inR(u, 0.7, 0.94) && inR(v, 0.08, 0.46)) {
    const cell = toInt(((u - 0.7) / 0.24) * 21) * 31 + toInt(((v - 0.08) / 0.38) * 21) * 17
    if (Math.imul(cell, 2654435761) >>> 29 >= 4) { r = 20; g = 20; b = 20 } else { r = 250; g = 250; b = 250 }
  }
  for (let i = 0; i < 2; i++) if (inR(u, 0.06 + 0.2 * i, 0.22 + 0.2 * i) && inR(v, 0.1, 0.5)) {
    const ring = Math.sin(90 * Math.sqrt(sq(u - 0.14 - 0.2 * i) + sq(v - 0.3)))
    if (ring > 0.3) { r = 120; g = 120; b = 130 }
  }
  for (let row = 0; row < 3; row++) {
    const v0 = 0.66 + row * 0.1
    if (inR(v, v0, v0 + 0.05) && inR(u, 0.05, 0.95) && glyph(u, 110)) { r = 30; g = 30; b = 30 }
  }
  return rgb(r, g, b)
}

// ---- nền

function cloth(fx: number, fy: number): number {
  const light = 1.0 - 0.28 * (sq(fx - 0.35) + sq(fy - 0.3) * 1.3) - 0.08 * fx
  const fold = 0.035 * Math.sin(9 * fx + 4 * fy + 2 * Math.sin(5 * fy)) + 0.02 * noise(fx * 18, fy * 18, 3)
  let c = scale(rgb(240, 238, 232), light + fold)
  const floor = smooth((fy - 0.92) / 0.02)
  if (floor > 0) c = mix(c, rgb(78 + 10 * noise(fx * 40, fy * 40, 5), 62, 52), floor)
  return c
}

function woodAt(x: number, y: number): number {
  const grain = Math.sin(y * 0.11 + 2.5 * Math.sin(x * 0.004) + 1.8 * noise(x * 0.01, y * 0.03, 7))
  const ring = 0.5 + 0.5 * grain
  const streak = 0.12 * noise(x * 0.002, y * 0.15, 9)
  const k = 0.78 + 0.28 * ring + streak
  const plank = toInt((y + 40 * Math.sin(x * 0.001)) / 260) % 2 === 0 ? 1.0 : 0.9
  const seam = Math.abs(((y + 40 * Math.sin(x * 0.001)) % 260) - 0) < 2 ? 0.55 : 1.0
  return scale(rgb(156, 108, 66), k * plank * seam)
}

function carpet(x: number, y: number): number {
  const n = noise(x * 0.35, y * 0.35, 11) * 0.1 + noise(x * 0.05, y * 0.05, 13) * 0.08
  return scale(rgb(150, 140, 124), 1 + n - 0.1 * (y / 750))
}

interface Shape { kind: number; cx: number; cy: number; a: number; b: number; ang: number; color: number }

function paintingShapes(w: number, h: number, n: number, seed0: number): Shape[] {
  const rnd = lcg64(seed0)
  const palette = [0xd8402f, 0x2f6fd8, 0xf2c230, 0x2e9e5b, 0x8a3fb8, 0xf08a24, 0x1b1b1b, 0xf5f1e6, 0x5bc8d8, 0xb8d86e]
  return Array.from({ length: n }, () => {
    const kind = toInt(rnd() * 3)
    let a = 30 + rnd() * 160, b = 20 + rnd() * 120
    if (kind === 1) {
      const ratio = Math.max(a, b) / Math.min(a, b)
      if (inR(ratio, 1.25, 2.0)) b = a * (rnd() < 0.5 ? 1.0 : 0.35)
    }
    if (kind === 2) { a = 120 + rnd() * 300; b = 4 + rnd() * 10 }
    // Thứ tự gọi rnd() như hàm dựng Shape(kind, cx, cy, a, b, ang, color) của Kotlin.
    const cx = rnd() * w, cy = rnd() * h, ang = rnd() * Math.PI, color = palette[toInt(rnd() * palette.length)]!
    return { kind, cx, cy, a, b, ang, color }
  })
}

function paintingAt(shapes: Shape[], x: number, y: number): number {
  let c = rgb(226, 214, 190)
  for (const s of shapes) {
    const dx = x - s.cx, dy = y - s.cy
    if (Math.abs(dx) > s.a + s.b || Math.abs(dy) > s.a + s.b) continue
    const u = dx * Math.cos(s.ang) + dy * Math.sin(s.ang), v = -dx * Math.sin(s.ang) + dy * Math.cos(s.ang)
    const inside = s.kind === 0 ? sq(u / s.a) + sq(v / s.b) <= 1 : Math.abs(u) <= s.a / 2 && Math.abs(v) <= s.b / 2
    if (inside) c = scale(s.color | (0xff << 24), 0.92 + 0.08 * Math.sin(u * 0.05))
  }
  return c
}

function storybookShapes(w: number, h: number, seed0: number): Shape[] {
  const rnd = lcg64(seed0)
  const out: Shape[] = []
  for (let i = 0; i < 60; i++) {
    const cx = rnd() * w, cy = rnd() * h, r = 10 + rnd() * 22
    const col = rnd() < 0.5 ? 0xf07ab0 : 0xfaf6f0
    out.push({ kind: 0, cx, cy, a: r + 2, b: r + 2, ang: 0, color: 0x203018 })
    out.push({ kind: 0, cx, cy, a: r, b: r, ang: 0, color: col })
    out.push({ kind: 0, cx, cy, a: r * 0.3, b: r * 0.3, ang: 0, color: 0xf2c230 })
  }
  for (let i = 0; i < 8; i++) {
    const cx = rnd() * w, cy = rnd() * h, a = 40 + rnd() * 90, b = 30 + rnd() * 70, ang = rnd() * Math.PI
    out.push({ kind: 0, cx, cy, a: a + 5, b: b + 5, ang, color: 0x141414 })
    out.push({ kind: 0, cx, cy, a, b, ang, color: 0x2f6fd8 })
  }
  return out
}

function storybookAt(shapes: Shape[], x: number, y: number, dense: number): number {
  const blade = 0.5 + 0.5 * Math.sin(x * 0.9 + 3 * noise(x * 0.05, y * 0.02, 31))
  let c = scale(rgb(46, 112, 40), 0.8 + 0.3 * (1 + dense) * blade + 0.1 * (1 + dense) * noise(x * 0.1, y * 0.1, 32))
  for (const s of shapes) {
    const dx = x - s.cx, dy = y - s.cy
    if (Math.abs(dx) > s.a + s.b || Math.abs(dy) > s.a + s.b) continue
    const u = dx * Math.cos(s.ang) + dy * Math.sin(s.ang), v = -dx * Math.sin(s.ang) + dy * Math.cos(s.ang)
    if (sq(u / s.a) + sq(v / s.b) <= 1) c = s.color | (0xff << 24)
  }
  return c
}

function fingerAt(x: number, y: number, tip: Pt, base: Pt, r: number): number {
  const d = sub(base, tip)
  const len2 = d.x * d.x + d.y * d.y
  const t = clampN(((x - tip.x) * d.x + (y - tip.y) * d.y) / len2, 0, 1)
  const dd = dist(pt(x, y), add(tip, mul(d, t)))
  if (dd > r) return -1
  const shade = 0.75 + 0.25 * Math.sqrt(1 - sq(dd / r))
  return scale(rgb(224, 172, 142), shade)
}

/** Thẻ chiếm `frac` diện tích ảnh, tâm (cx, cy) theo tỉ lệ, xoay `deg`, méo phối cảnh `persp`. */
export function cardAt(w: number, h: number, cx: number, cy: number, frac: number, deg: number, persp: number): Pt[] {
  const area = frac * w * h
  const cw = Math.sqrt((area * CARD_W) / CARD_H), ch = area / cw
  const a = rad(deg), c = Math.cos(a), s = Math.sin(a)
  const k = [pt(-1 + persp, -1), pt(1 - persp, -1), pt(1, 1), pt(-1, 1)]
  return k.map(p => {
    const x = (p.x * cw) / 2, y = (p.y * ch) / 2
    return pt(cx * w + x * c - y * s, cy * h + x * s + y * c)
  })
}

function scene(name: string, w: number, h: number, card: Pt[] | null, face: Mau, shadow: boolean, bg: Mau, over: Mau | null = null): Scene {
  const toCard = card ? homography(card, K1) : null
  const shadowQ = card ? card.map(p => pt(p.x + 5, p.y + 6)) : null
  const px = new Int32Array(w * h)
  const ss = [0.25, 0.75]
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    let r = 0, g = 0, b = 0
    for (const sy of ss) for (const sx of ss) {
      const fx = x + sx, fy = y + sy
      let c = over ? over(fx, fy) : -1
      if (c === -1 && toCard) {
        const { x: u, y: v } = apDung(toCard, fx, fy)
        if (inR(u, 0, 1) && inR(v, 0, 1) && insideRounded(u, v)) c = face(u, v)
      }
      if (c === -1) {
        c = bg(fx, fy)
        if (shadow && shadowQ) {
          const p = pt(fx, fy)
          const inS = Geometry.pointInConvex(p, shadowQ)
          const d = Geometry.distanceToEdges(p, shadowQ)
          const k = inS ? 0.78 + 0.22 * (1 - Math.min(1, d / 6)) * 0.5 : 1 - 0.22 * Math.exp(-d / 3) * 0.5
          c = scale(c, k)
        }
      }
      r += (c >> 16) & 0xff; g += (c >> 8) & 0xff; b += c & 0xff
    }
    px[y * w + x] = rgb(r / 4, g / 4, b / 4)
  }
  const blurred = new Rgb(w, h, px).blurred(0.7)
  let seed = hashCode(name)
  for (let i = 0; i < blurred.argb.length; i++) {
    seed = (Math.imul(seed, 1103515245) + 12345) | 0
    const n = ((seed >>> 16) & 0xff) % 7 - 3
    const p = blurred.argb[i]!
    blurred.argb[i] = rgb(((p >> 16) & 0xff) + n, ((p >> 8) & 0xff) + n, (p & 0xff) + n)
  }
  return { name, img: blurred, card }
}

// ---- dựng cảnh

export const whiteCloth = (w = 1000, h = 750) => scene('vải trắng sáng không đều', w, h, cardAt(w, h, 0.47, 0.44, 0.09, 7, 0.05), frontFace, true,
  (x, y) => cloth(x / w, y / h))

export const whiteClothBack = (w = 1000, h = 750) => scene('mặt sau thẻ trên vải trắng', w, h, cardAt(w, h, 0.55, 0.5, 0.1, -4, 0.04), backFace,
  true, (x, y) => cloth(x / w, y / h))

export const wood = (w = 1000, h = 750) => scene('nền gỗ', w, h, cardAt(w, h, 0.52, 0.48, 0.1, -12, 0.06), frontFace, true, woodAt)

export function painting(w = 1000, h = 750): Scene {
  const shapes = paintingShapes(w, h, 70, 31)
  return scene('tranh nhiều màu', w, h, cardAt(w, h, 0.45, 0.52, 0.12, 15, 0.05), frontFace, true, (x, y) => paintingAt(shapes, x, y))
}

export const smallCard = (w = 1000, h = 750) => scene('thẻ nhỏ 5 % trên thảm', w, h, cardAt(w, h, 0.62, 0.4, 0.05, 24, 0.03), frontFace, true, carpet)

export function finger(w = 1000, h = 750): Scene {
  const q = cardAt(w, h, 0.5, 0.47, 0.1, -6, 0.04)
  const bl = q[3]!, br = q[2]!, tl = q[0]!
  const along = sub(br, bl), up = sub(tl, bl)
  const tip = add(add(bl, mul(along, 0.42)), mul(up, 0.2))
  const base = add(tip, pt(-0.15 * along.x - 1.6 * up.x, -0.15 * along.y - 1.6 * up.y))
  const r = 0.09 * dist(q[0]!, q[1]!)
  return scene('ngón tay che mép', w, h, q, frontFace, true, (x, y) => cloth(x / w, y / h), (x, y) => fingerAt(x, y, tip, base, r))
}

export function hand(w = 1000, h = 750): Scene {
  const q = cardAt(w, h, 0.5, 0.42, 0.12, 9, 0.03)
  const bl = q[3]!, br = q[2]!, tl = q[0]!
  const along = sub(br, bl), up = sub(tl, bl)
  const tip = add(add(bl, mul(along, 0.35)), mul(up, 0.3))
  const base = pt(tip.x - 40, h + 60)
  const r = 0.1 * dist(q[0]!, q[1]!)
  return scene('tay cầm thẻ từ ngoài khung', w, h, q, backFace, true, (x, y) => cloth(x / w, y / h), (x, y) => fingerAt(x, y, tip, base, r))
}

export function storybook(w = 750, h = 1000, dense = 0, card = true): Scene {
  const cw = 0.85 * w
  const area = (cw * cw * CARD_H) / CARD_W
  const q = cardAt(w, h, 0.5, 0.47, area / (w * h), 2, 0.02)
  const top = Math.min(q[0]!.y, q[1]!.y), low = Math.max(q[0]!.y, q[1]!.y)
  const shapes = storybookShapes(w, h, 17)
  const glare = 0.13 * dist(q[0]!, q[1]!)
  const name = 'trang sách tranh' + (dense > 0 ? ' cỏ rậm' : '') + (card ? ', dải lề trắng sát mép trên, lóa' : ' không thẻ')
  return scene(name, w, h, card ? q : null, (u, v) => {
    const c = frontFace(u, v)
    const d = (Math.sqrt(sq((u - 0.7) * CARD_W) + sq((v - 0.45) * CARD_H)) / CARD_W) * dist(q[0]!, q[1]!) / glare
    return d >= 1 ? c : mix(c, rgb(255, 255, 255), Math.sqrt(clampN(1 - d * d, 0, 1)))
  }, card, (x, y) => {
    if (y < top - 48 && dense === 0) return scale(rgb(118, 98, 84), 1 + 0.06 * noise(x * 0.05, y * 0.05, 21))
    if (inR(y, top - 48, low + 4)) return scale(rgb(244, 242, 236), 1 - 0.02 * noise(x * 0.02, y * 0.02, 22))
    return storybookAt(shapes, x, y, dense)
  })
}

export function whiteWall(w = 750, h = 1000, card = true): Scene {
  const cw = 0.36 * w
  const q = cardAt(w, h, 0.37, 0.43, (cw * cw * CARD_H) / CARD_W / (w * h), -5, 0.03)
  const wall = rgb(234, 232, 226)
  const name = 'tường trắng có vân, ' + (card ? 'thẻ nhạt mép dưới mờ, dải tối phía trên, dây' : 'không thẻ')
  return scene(name, w, h, card ? q : null, (u, v) => {
    let c = frontFace(u, v)
    if (inR(v, 0.84, 0.875) && inR(u, 0.3, 0.9) && glyph(u, 90)) c = rgb(35, 38, 48)
    const edge = Math.min(Math.min(u, 1 - u) * CARD_W, Math.min(v, 1 - v) * CARD_H)
    if (edge < 1.5) c = mix(c, wall, 0.4 * (1 - edge / 1.5))
    if (v > 0.89) c = mix(c, wall, smooth((v - 0.89) / 0.05))
    const d = Math.sqrt(sq((u - 0.16) * CARD_W) + sq((v - 0.52) * CARD_H)) / 7
    return d < 1 ? mix(c, rgb(255, 255, 255), Math.sqrt(1 - d * d)) : c
  }, false, (x, y) => {
    const fx = x / w, fy = y / h
    const grain = 0.035 * noise(x * 0.7, y * 0.7, 31) + 0.02 * noise(x * 0.25, y * 0.25, 32) + 0.02 * noise(x * 0.04, y * 0.04, 33)
    let c = scale(wall, 1.0 - 0.12 * fx - 0.06 * sq(fy - 0.4) + grain)
    const arc = Math.sqrt(sq(x - 0.42 * w) + sq(y - 0.98 * h)) - 0.22 * w
    if (y < 0.98 * h && Math.abs(arc) < 4) c = rgb(250, 250, 248)
    else if (y < 0.98 * h && Math.abs(arc) < 6) c = scale(c, 0.85)
    const stain = smooth((fx - 0.8) / 0.06) * (0.5 + 0.2 * noise(x * 0.05, y * 0.05, 34))
    if (stain > 0) c = mix(c, rgb(70, 66, 62), stain)
    if (fy < 0.1 && inR(fx, 0.18, 0.74)) c = rgb(26, 26, 30)
    return c
  })
}

export const emptyCloth = (w = 1000, h = 750) => scene('vải trắng không thẻ', w, h, null, frontFace, false, (x, y) => cloth(x / w, y / h))

export function emptyPainting(w = 1000, h = 750): Scene {
  const shapes = paintingShapes(w, h, 70, 31)
  return scene('tranh không thẻ', w, h, null, frontFace, false, (x, y) => paintingAt(shapes, x, y))
}

export function blurredScene(w = 1000, h = 750): Scene {
  const s = whiteCloth(w, h)
  return { name: 'vải trắng, ảnh nhòe', img: s.img.blurred(2.5), card: s.card }
}

export const bigCard = (w = 1000, h = 750) => scene('thẻ to 35 %', w, h, cardAt(w, h, 0.5, 0.5, 0.35, 3, 0.04), frontFace, true, woodAt)

export function twoCards(w = 1000, h = 750): Scene {
  const a = cardAt(w, h, 0.28, 0.5, 0.08, 4, 0.03)
  const b = cardAt(w, h, 0.72, 0.5, 0.08, -3, 0.03)
  const ta = homography(a, K1), tb = homography(b, K1)
  return scene('hai thẻ cạnh nhau', w, h, null, frontFace, false, carpet, (x, y) => {
    const { x: u, y: v } = apDung(ta, x, y), { x: p, y: r } = apDung(tb, x, y)
    if (inR(u, 0, 1) && inR(v, 0, 1) && insideRounded(u, v)) return frontFace(u, v)
    if (inR(p, 0, 1) && inR(r, 0, 1) && insideRounded(p, r)) return backFace(p, r)
    return -1
  })
}

export const cutOff = (w = 1000, h = 750) => scene('thẻ chạm mép khung', w, h, cardAt(w, h, 0.12, 0.5, 0.12, 0, 0), frontFace, true,
  (x, y) => cloth(x / w, y / h))

export const emptyWood = (w = 1000, h = 750) => scene('gỗ không thẻ', w, h, null, frontFace, false, woodAt)
export const emptyCarpet = (w = 1000, h = 750) => scene('thảm không thẻ', w, h, null, frontFace, false, carpet)

/** Cảnh ngẫu nhiên theo `seed` (splitmix64 như bản Kotlin). */
export function random(seed: number, w = 1000, h = 750): Scene {
  let st = BigInt.asUintN(64, BigInt(seed))
  const rnd = () => {
    st = BigInt.asUintN(64, st + 0x9e3779b97f4a7c15n)
    let z = st
    z = BigInt.asUintN(64, (z ^ (z >> 30n)) * 0xbf58476d1ce4e5b9n)
    z = BigInt.asUintN(64, (z ^ (z >> 27n)) * 0x94d049bb133111ebn)
    z = z ^ (z >> 31n)
    return Number(z >> 11n) / 2 ** 53
  }
  const bgKind = toInt(rnd() * 4)
  const fake = rnd() < 0.7 ? frontFace : backFace
  const frac = 0.05 + 0.1 * rnd()
  const deg = -35 + 70 * rnd()
  const persp = 0.08 * rnd()
  const q = cardAt(w, h, 0.32 + 0.36 * rnd(), 0.34 + 0.32 * rnd(), frac, deg, persp)
  const shapes = paintingShapes(w, h, 70, seed)
  const bg: Mau = [(x: number, y: number) => cloth(x / w, y / h), woodAt, carpet, (x: number, y: number) => paintingAt(shapes, x, y)][bgKind]!
  let over: Mau | null = null
  if (rnd() < 0.3) {
    const bl = q[3]!, br = q[2]!, tl = q[0]!
    const along = sub(br, bl), up = sub(tl, bl)
    const tip = add(add(bl, mul(along, 0.2 + 0.6 * rnd())), mul(up, 0.15))
    const base = add(tip, pt(-1.6 * up.x, -1.6 * up.y))
    const r = 0.08 * dist(q[0]!, q[1]!)
    over = (x, y) => fingerAt(x, y, tip, base, r)
  }
  const name = `ngẫu nhiên ${seed}: nền ${['vải', 'gỗ', 'thảm', 'tranh'][bgKind]}, ${(frac * 100).toFixed(0)} %, ${deg.toFixed(0)}°` +
    (over ? ', ngón tay' : '')
  return scene(name, w, h, q, fake, true, bg, over)
}

/** Các cảnh có đúng một thẻ nằm trọn trong khung — phải cắt được. */
export const all = () => [whiteCloth(), whiteClothBack(), wood(), painting(), smallCard(), finger(), hand(), blurredScene(), bigCard(),
  storybook(), storybook(750, 1000, 2.0), whiteWall()]

/** Các cảnh phải giữ toàn ảnh. */
export const noCrop = () => [emptyCloth(), emptyPainting(), emptyWood(), emptyCarpet(), twoCards(), cutOff(),
  storybook(750, 1000, 2.0, false), whiteWall(750, 1000, false)]
