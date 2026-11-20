// Cắt ảnh trên trình duyệt trước khi gửi (components/chup/cat_anh — 20/11/2026): bộ tìm tờ giấy / thẻ chuyển 1:1 từ app Android Bá Nin Quét
// nên chạy lại đúng các test Android `PaperFinderTest.kt` (trừ liveVerdictColours — khung trực tiếp trên camera, web không có) và
// `CardFinderTest.kt` trên cảnh giả `CardScenes.kt` (cat-anh-canh.ts); thêm test nắn / quay / bo góc / thu nhỏ của cat_trang.ts.
import { cauDangGui } from '../src/components/chup/chup'
import { CANH_GUI, CARD_PX, catTrang, coVua } from '../src/components/chup/cat_anh/cat_trang'
import { type AnhRgba, rgbaTuRgb } from '../src/components/chup/cat_anh/nan_anh'
import { dist, Geometry, type Pt, pt, Rgb } from '../src/components/chup/cat_anh/raster'
import { findCard, findPaper, maxAreaQuad, trueRatio } from '../src/components/chup/cat_anh/tim_giay'
import * as CardScenes from './cat-anh-canh'

const LAU = { timeout: 600_000 }

// ---------------------------------------------------------------------------------------------------- PaperFinderTest.kt
/** Nền vải / bàn có nhiễu (LCG như bản Kotlin). */
function canvas(w: number, h: number, bg: number, noise = 6): Rgb {
  const px = new Int32Array(w * h)
  let seed = 12345
  for (let i = 0; i < px.length; i++) {
    seed = (Math.imul(seed, 1103515245) + 12345) | 0
    const n = ((seed >>> 16) & 0xff) % (2 * noise + 1) - noise
    const c = (v: number) => Math.min(255, Math.max(0, v + n))
    px[i] = (0xff << 24) | (c((bg >> 16) & 0xff) << 16) | (c((bg >> 8) & 0xff) << 8) | c(bg & 0xff)
  }
  return new Rgb(w, h, px)
}

function rect(cx: number, cy: number, w: number, h: number, deg: number): Pt[] {
  const a = (deg * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
  return [pt(-w / 2, -h / 2), pt(w / 2, -h / 2), pt(w / 2, h / 2), pt(-w / 2, h / 2)].map(p => pt(cx + p.x * c - p.y * s, cy + p.x * s + p.y * c))
}

/** Tô tứ giác; `lines` vẽ thêm các dòng tối bên trong (như chữ). */
function fill(img: Rgb, q: Pt[], color: number, lines = true) {
  const minX = Math.trunc(Math.min(...q.map(p => p.x))), maxX = Math.trunc(Math.max(...q.map(p => p.x)))
  const minY = Math.trunc(Math.min(...q.map(p => p.y))), maxY = Math.trunc(Math.max(...q.map(p => p.y)))
  for (let y = Math.max(0, minY); y <= Math.min(img.height - 1, maxY); y++) for (let x = Math.max(0, minX); x <= Math.min(img.width - 1, maxX); x++) {
    const p = pt(x + 0.5, y + 0.5)
    if (!Geometry.pointInConvex(p, q)) continue
    const inner = Geometry.distanceToEdges(p, q)
    const text = lines && inner > 40 && Math.trunc(y / 9) % 3 === 0 && Math.trunc(x / 5) % 4 !== 0
    img.argb[y * img.width + x] = text ? 0xff333333 | 0 : color | 0
  }
}

function near(expected: Pt[], got: Pt[], tol: number) {
  const e = Geometry.ordered(expected)
  for (let i = 0; i < 4; i++) expect(dist(e[i]!, got[i]!), `góc ${i}`).toBeLessThanOrEqual(tol)
}

const BAN = 0xff3c3a38, GIAY = 0xfff4f1ea

describe('PaperFinder (tờ giấy, thẻ đơn giản)', () => {
  it('tờ giấy nghiêng trên bàn tối', () => {
    const img = canvas(1000, 750, BAN)
    const q = rect(500, 380, 520, 600, 8)
    fill(img, q, GIAY)
    const found = findPaper(img)
    expect(found.quad, found.reason ?? '').not.toBeNull()
    near(q, found.quad!, 12)
  })

  it('cùng quy tắc trên khung trực tiếp nhỏ', () => {
    const img = canvas(1000, 750, BAN)
    fill(img, rect(500, 380, 520, 600, -5), GIAY)
    expect(findPaper(img.downscaled(360), 360).quad).not.toBeNull()
  })

  it('tờ giấy chạm mép khung → giữ toàn ảnh', () => {
    const img = canvas(1000, 750, BAN)
    fill(img, rect(500, 375, 700, 900, 0), GIAY)
    const found = findPaper(img)
    expect(found.quad).toBeNull()
    expect(found.reason).toBe('TOUCHES_EDGE')
  })

  it('hai tờ cỡ tương đương thì không đoán', () => {
    const img = canvas(1000, 750, BAN)
    fill(img, rect(270, 375, 380, 520, 0), GIAY)
    fill(img, rect(730, 375, 380, 520, 0), GIAY)
    expect(findPaper(img).quad).toBeNull()
  })

  it('bàn trống không có tờ giấy', () => {
    const found = findPaper(canvas(800, 600, BAN))
    expect(found.quad).toBeNull()
    expect(found.reason).not.toBeNull()
  })

  it('thẻ căn cước trên vải sáng', () => {
    const img = canvas(1200, 900, 0xffd9d4cc)
    const q = rect(600, 450, 856, 540, 6)
    fill(img, q, 0xff6e8fb8)
    const found = findCard(img)
    expect(found.quad).not.toBeNull()
    near(q, found.quad!, 15)
    const r = trueRatio(found.quad!)
    expect(r).toBeGreaterThanOrEqual(1.45)
    expect(r).toBeLessThanOrEqual(1.72)
  })

  it('góc bo của thẻ là góc nhọn ảo (giao hai cạnh)', () => {
    const img = canvas(1200, 900, 0xffe2ded6)
    const w = 760, h = 480, r = (3.18 / 85.6) * w, deg = -9
    const a = (deg * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a)
    for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
      const dx = x + 0.5 - 600, dy = y + 0.5 - 450
      const u = Math.abs(dx * c + dy * s), v = Math.abs(-dx * s + dy * c)
      if (u > w / 2 || v > h / 2) continue
      const cu = u - (w / 2 - r), cv = v - (h / 2 - r)
      if (cu > 0 && cv > 0 && cu * cu + cv * cv > r * r) continue
      img.argb[y * img.width + x] = 0xff7fa6cc | 0
    }
    const found = findCard(img)
    expect(found.quad).not.toBeNull()
    near(rect(600, 450, w, h, deg), found.quad!, 4)
  })

  it('hình vuông không phải thẻ', () => {
    const img = canvas(1000, 800, 0xffd9d4cc)
    fill(img, rect(500, 400, 400, 400, 0), 0xff6e8fb8)
    expect(findCard(img).quad).toBeNull()
  })
})

// ---------------------------------------------------------------------------------------------------- CardFinderTest.kt
describe('PaperFinder.findCard trên cảnh giả', () => {
  const LIVE = 360
  let crop: CardScenes.Scene[] | null = null
  let keep: CardScenes.Scene[] | null = null
  const canhCat = () => (crop ??= CardScenes.all())
  const canhGiu = () => (keep ??= CardScenes.noCrop())
  const err = (card: Pt[], got: Pt[], k = 1) => Math.max(...Geometry.ordered(card).map((a, i) => dist(a, pt(got[i]!.x / k, got[i]!.y / k))))

  it('cắt thẻ trên mọi nền', LAU, () => {
    for (const s of canhCat()) {
      const f = findCard(s.img)
      expect(f.quad, `${s.name}: ${f.reason}`).not.toBeNull()
      expect(err(s.card!, f.quad!), s.name).toBeLessThanOrEqual(4)
    }
  })

  it('khung trực tiếp tìm ra cùng thẻ', LAU, () => {
    const k = LIVE / 1000
    for (const s of canhCat()) {
      const f = findCard(s.img.downscaled(LIVE), LIVE)
      expect(f.quad, `${s.name}: ${f.reason}`).not.toBeNull()
      expect(err(s.card!, f.quad!, k), s.name).toBeLessThanOrEqual(8)
    }
  })

  it('không chắc thì giữ toàn ảnh', LAU, () => {
    for (const s of canhGiu()) {
      expect(findCard(s.img).quad, s.name).toBeNull()
      expect(findCard(s.img.downscaled(LIVE), LIVE).quad, `${s.name} (khung trực tiếp)`).toBeNull()
    }
  })

  it('hai thẻ thì không đoán', LAU, () => {
    expect(findCard(CardScenes.twoCards().img).reason).toBe('TWO_OBJECTS')
  })

  it('cảnh ngẫu nhiên: đã cắt thì phải đúng', LAU, () => {
    const n = 16
    let cropped = 0
    for (let seed = 1; seed <= n; seed++) {
      const s = CardScenes.random(seed)
      const q = findCard(s.img).quad
      if (!q) continue
      expect(err(s.card!, q), s.name).toBeLessThanOrEqual(4)
      cropped++
    }
    expect(cropped, `chỉ cắt ${cropped} / ${n}`).toBeGreaterThanOrEqual(n * 0.85)
  })

  it('tứ giác lớn nhất lấy đúng góc của hình chữ nhật góc bo', () => {
    const pts: Pt[] = []
    const r = 8
    for (const [cx, cy, a0] of [[r, r, 180], [200 - r, r, 270], [200 - r, 126 - r, 0], [r, 126 - r, 90]] as const) {
      for (let d = 0; d <= 90; d += 10) { const a = ((a0 + d) * Math.PI) / 180; pts.push(pt(cx + r * Math.cos(a), cy + r * Math.sin(a))) }
    }
    const q = Geometry.ordered(maxAreaQuad(Geometry.hull(pts)))
    const want = [pt(0, 0), pt(200, 0), pt(200, 126), pt(0, 126)]
    for (let i = 0; i < 4; i++) expect(dist(q[i]!, want[i]!), `góc ${i}`).toBeLessThanOrEqual(r)
  })
})

// ---------------------------------------------------------------------------------------------------- cat_trang.ts
/** Trung bình màu ô (x0, y0)–(x1, y1) của ảnh RGBA. */
function mau(a: AnhRgba, x0: number, y0: number, x1: number, y1: number): [number, number, number] {
  const s = [0, 0, 0]
  let n = 0
  for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
    const o = (y * a.width + x) * 4
    s[0] += a.data[o]!; s[1] += a.data[o + 1]!; s[2] += a.data[o + 2]!; n++
  }
  return [s[0]! / n, s[1]! / n, s[2]! / n]
}

/** Quay ảnh 90° theo chiều kim đồng hồ (thẻ nằm dọc). */
function quayPhai(img: Rgb): Rgb {
  const w = img.width, h = img.height
  const out = new Int32Array(w * h)
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) out[x * h + (h - 1 - y)] = img.argb[y * w + x]!
  return new Rgb(h, w, out)
}

describe('cắt trang trước khi gửi', () => {
  // Quốc huy ở góc trên-trái mặt trước thẻ: tâm u = 0,12, v = 0,11 × 85,6 / 54 → điểm (121, 111) của ảnh 1012 × 638; giữa chấm vàng
  // (bán kính 25 px), vành đỏ 196, 46, 42 tới bán kính 66 px → lấy ô trên vành, cách tâm 45 px sang phải.
  const quocHuy = (a: AnhRgba) => mau(a, 163, 108, 169, 114)

  it('GT: thẻ nằm ngang → 1012 × 638, đúng chiều, góc bo trắng', LAU, () => {
    const r = catTrang(rgbaTuRgb(CardScenes.whiteCloth().img), 'GT')
    expect(r.anh).not.toBeNull()
    if (!r.anh) return
    expect([r.anh.width, r.anh.height]).toEqual(CARD_PX)
    expect('chatLuong' in r && r.chatLuong).toBe(0.92)
    const [R, G, B] = quocHuy(r.anh)
    expect(R).toBeGreaterThan(150); expect(G).toBeLessThan(110); expect(B).toBeLessThan(110)
    expect(mau(r.anh, 0, 0, 2, 2).every(v => v > 250)).toBe(true)                 // góc ngoài cung bo tô trắng
    expect(mau(r.anh, 1010, 636, 1012, 638).every(v => v > 250)).toBe(true)
  })

  it('GT: thẻ nằm dọc (ảnh quay phải) → quay −90° về 1012 × 638, quốc huy vẫn ở góc trên-trái', LAU, () => {
    const r = catTrang(rgbaTuRgb(quayPhai(CardScenes.whiteCloth().img)), 'GT')
    expect(r.anh).not.toBeNull()
    if (!r.anh) return
    expect([r.anh.width, r.anh.height]).toEqual(CARD_PX)
    const [R, G] = quocHuy(r.anh)
    expect(R).toBeGreaterThan(150); expect(G).toBeLessThan(110)
  })

  it('GT không thấy thẻ → null (gửi toàn ảnh)', LAU, () => {
    const r = catTrang(rgbaTuRgb(CardScenes.emptyCloth().img), 'GT')
    expect(r.anh).toBeNull()
    expect('lyDo' in r && r.lyDo).toBe('NO_CARD')
  })

  it('GCN: tờ giấy nắn theo khung nới, thu về cạnh dài ≤ 2500', LAU, () => {
    const img = canvas(3600, 3000, BAN, 3)
    const q = rect(1800, 1500, 2000, 2700, 4)
    fill(img, q, GIAY, false)
    const r = catTrang(rgbaTuRgb(img), 'GCN')
    expect(r.anh).not.toBeNull()
    if (!r.anh) return
    expect(Math.max(r.anh.width, r.anh.height)).toBe(CANH_GUI)
    expect(r.anh.height / r.anh.width).toBeCloseTo(2700 / 2000, 1)
    const giua = mau(r.anh, r.anh.width / 2 - 20, r.anh.height / 2 - 20, r.anh.width / 2 + 20, r.anh.height / 2 + 20)
    expect(giua.every(v => v > 230)).toBe(true)
  })

  it('GCN nhỏ: giữ cỡ thật; bàn trống → null', LAU, () => {
    const img = canvas(1000, 750, BAN)
    const q = rect(500, 380, 520, 600, 8)
    fill(img, q, GIAY)
    const r = catTrang(rgbaTuRgb(img), 'GCN')
    expect(r.anh).not.toBeNull()
    expect(Math.max(r.anh!.width, r.anh!.height)).toBeLessThan(700)
    expect(catTrang(rgbaTuRgb(canvas(800, 600, BAN)), 'GCN').anh).toBeNull()
  })

  it('cỡ thu nhỏ như Images.fit và câu đang cắt', () => {
    expect(coVua(4032, 3024, 4000)).toEqual([4000, 3000])
    expect(coVua(3024, 4032, 2500)).toEqual([1875, 2500])
    expect(coVua(800, 600, 2500)).toEqual([800, 600])
    expect(cauDangGui(0, 1, true)).toBe('Đang cắt ảnh…')
    expect(cauDangGui(1, 3, true)).toBe('Đang cắt ảnh 2/3…')
    expect(cauDangGui(1, 3)).toBe('Đang gửi ảnh 2/3…')
  })
})
