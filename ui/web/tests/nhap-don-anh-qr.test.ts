// Ảnh thẻ của trang Nhập đơn (02/12/2026, GĐ5 F): vùng mã QR cắt từ ảnh gốc gửi kèm thẻ đã cắt (cat_trang.ts vungQr) và câu nhắc khi
// chưa đọc được họ tên / số CCCD theo có / chưa có máy thợ nhận việc anh_don (don.ts cauChuaDoc); cờ "tuyến nạp ảnh đang chạy bản Rust"
// (api/anh-don.ts) đọc từ header của mọi trả lời máy chủ trung tâm.
import { describe, expect, it } from 'vitest'
import { anhDonRust, HEADER_ANH_DON } from '../src/api/anh-don'
import { _datMoiTruong, trungTam } from '../src/api/trung-tam'
import { CARD_PX, QR_CANH, vungQr } from '../src/components/chup/cat_anh/cat_trang'
import type { AnhRgba } from '../src/components/chup/cat_anh/nan_anh'
import { pt } from '../src/components/chup/cat_anh/raster'
import { CAU_CHO_MAY_THO, CAU_CHUA_CO_MAY_THO, CAU_CHUA_DOC, cauChuaDoc } from '../src/components/nhap_don/don'
import { chu } from '../src/ngon-ngu'

/** Ảnh w × h: nửa trái đen, nửa phải trắng (để biết vùng cắt lấy đúng góc). */
function anh(w: number, h: number): AnhRgba {
  const data = new Uint8ClampedArray(w * h * 4)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4
      const v = x < w / 2 ? 0 : 255
      data[i] = data[i + 1] = data[i + 2] = v
      data[i + 3] = 255
    }
  }
  return { width: w, height: h, data }
}

const trungBinh = (a: AnhRgba) => {
  let s = 0
  for (let i = 0; i < a.data.length; i += 4) s += a.data[i]!
  return s / (a.data.length / 4)
}

describe('vungQr', () => {
  it('thẻ ngang lớn: hai vùng — phải trên rồi trái dưới, cạnh ≤ QR_CANH', () => {
    const a = anh(3200, 2000)
    const q = [pt(0, 0), pt(3200, 0), pt(3200, 2000), pt(0, 2000)]
    const v = vungQr(a, q)
    expect(v).toHaveLength(2)
    for (const x of v) expect(Math.max(x.width, x.height)).toBeLessThanOrEqual(QR_CANH)
    expect(v[0]!.width).toBeGreaterThan(v[0]!.height)
    expect(trungBinh(v[0]!)).toBeGreaterThan(200)              // góc phải: nửa trắng
    expect(trungBinh(v[1]!)).toBeLessThan(60)                  // góc trái: nửa đen
  })

  it('thẻ dọc: trái trên + phải dưới', () => {
    const a = anh(2000, 3200)
    const v = vungQr(a, [pt(0, 0), pt(2000, 0), pt(2000, 3200), pt(0, 3200)])
    expect(v).toHaveLength(2)
    expect(v[0]!.height).toBeGreaterThan(v[0]!.width)
    expect(trungBinh(v[0]!)).toBeLessThan(60)
    expect(trungBinh(v[1]!)).toBeGreaterThan(200)
  })

  it('thẻ trên ảnh gốc nhỏ (không hơn thẻ 1012 px bao nhiêu): không gửi vùng nào', () => {
    const w = CARD_PX[0] + 100
    expect(vungQr(anh(w, 700), [pt(0, 0), pt(w, 0), pt(w, 640), pt(0, 640)])).toEqual([])
  })
})

describe('cauChuaDoc', () => {
  const the = { truoc: { cat: true, cho: true } }
  it('không có mặt nào chờ máy thợ: câu cũ', () => {
    expect(cauChuaDoc({ anh: { truoc: { cat: true } } })).toBe(CAU_CHUA_DOC)
    expect(cauChuaDoc(null)).toBe(CAU_CHUA_DOC)
  })
  it('chờ máy thợ: có / chưa có máy thợ nhận anh_don', () => {
    expect(cauChuaDoc({ anh: the, may_tho: true })).toBe(CAU_CHO_MAY_THO)
    expect(cauChuaDoc({ anh: the, may_tho: false })).toBe(CAU_CHUA_CO_MAY_THO)
    expect(cauChuaDoc({ anh: the })).toBe(CAU_CHUA_CO_MAY_THO)
    expect(chu(CAU_CHUA_CO_MAY_THO)).not.toMatch(/máy thợ đang đọc/)
  })
})

describe('cờ tuyến nạp ảnh chạy bản Rust (header X-BaNin-Anh-Don)', () => {
  const tl = (h: Record<string, string>) => async () => new Response(JSON.stringify({ ok: 1 }), { headers: h })
  const phien = async () => ({ may_chu: 'https://may-chu.example', phien: 'p', ban: '' })
  it('chỉ bật khi trả lời mang header = rust; trả lời sau không có header (bản Python / dòng công tắc tắt) → tắt lại', async () => {
    expect(anhDonRust()).toBe(false)
    _datMoiTruong(tl({ [HEADER_ANH_DON]: 'rust' }), phien)
    await trungTam.get('/api/v1/dia-ban/1/don-mo')
    expect(anhDonRust()).toBe(true)
    _datMoiTruong(tl({}), phien)
    await trungTam.get('/api/v1/dia-ban/1/don-mo')
    expect(anhDonRust()).toBe(false)
    _datMoiTruong(tl({ [HEADER_ANH_DON]: 'python' }), phien)
    await trungTam.get('/api/v1/dia-ban/1/don-mo')
    expect(anhDonRust()).toBe(false)
  })
})
