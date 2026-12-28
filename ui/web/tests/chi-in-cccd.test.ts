import { describe, expect, it } from 'vitest'
import {
  chuanChinh, DAY_KHUNG_PHAN_TRAM, hopCat, inDuoc, KHOANG_HAI_MAT_MM, LE_TRANG_IN, matChupTiep, nguoiMoi,
  thanPdf, THE_CAO_MM, THE_RONG_MM, TO_A4_CAO_MM, TO_A4_RONG_MM,
} from '../src/components/nhap_don/chi-in-cccd'

describe('Chỉ in CCCD — một nút Chụp CCCD chụp liên tiếp', () => {
  it('hình học trang in: thẻ đúng cỡ thật, tờ A4, khoảng hai mặt, lề 0, ảnh đầy hộp', () => {
    expect([THE_RONG_MM, THE_CAO_MM]).toEqual([85.6, 54])              // cùng số máy chủ THE_RONG_MM/THE_CAO_MM
    expect([TO_A4_RONG_MM, TO_A4_CAO_MM, KHOANG_HAI_MAT_MM]).toEqual([210, 297, 12])
    expect([LE_TRANG_IN, DAY_KHUNG_PHAN_TRAM]).toEqual([0, 100])
  })

  it('mặt chụp tiếp theo: thiếu mặt nào chụp mặt đó, đủ hai mặt chụp lại từ mặt trước', () => {
    expect(matChupTiep(null)).toBe('truoc')
    expect(matChupTiep({})).toBe('truoc')
    expect(matChupTiep({ truoc: { cat: true } })).toBe('sau')
    expect(matChupTiep({ sau: { cat: true } })).toBe('truoc')          // xóa mặt trước → chụp lại mặt trước
    expect(matChupTiep({ truoc: { cat: true }, sau: { cat: false } })).toBe('truoc')
  })

  it('chuẩn hóa chỉnh mặt: xoay bước 90, phóng và lệch tâm bị kẹp', () => {
    expect(chuanChinh(null)).toEqual({ xoay: 0, phong: 1, dx: 0, dy: 0 })
    expect(chuanChinh({ xoay: -90, phong: 9, dx: 2, dy: -2 })).toEqual({ xoay: 270, phong: 3, dx: 0.5, dy: -0.5 })
    expect(chuanChinh({ xoay: 450, phong: 0.5 })).toEqual({ xoay: 90, phong: 1, dx: 0, dy: 0 })
  })

  it('hộp cắt theo phóng/kéo luôn nằm trong ảnh, giữ tỉ lệ', () => {
    expect(hopCat(1000, 600, { phong: 1, dx: 0, dy: 0 })).toEqual([0, 0, 1000, 600])
    expect(hopCat(1000, 600, { phong: 2, dx: 0, dy: 0 })).toEqual([250, 150, 750, 450])
    expect(hopCat(1000, 600, { phong: 2, dx: 0.5, dy: -0.5 })).toEqual([500, 0, 1000, 300])
    expect(hopCat(1000, 600, { phong: 2, dx: -9, dy: 9 })).toEqual([0, 300, 500, 600])
  })

  it('thân PDF chỉ gồm người có ít nhất một mặt, mỗi người một trang', () => {
    const a = nguoiMoi('11')
    a.anh.truoc = { cat: true }
    a.chinh.truoc = { xoay: 90, phong: 1.5, dx: 0.1, dy: 0 }
    const b = nguoiMoi('12')                                            // chưa chụp mặt nào → không in trang trống
    const c = nguoiMoi('13')
    c.anh.sau = { cat: true }
    expect(inDuoc(a)).toBe(true)
    expect(inDuoc(b)).toBe(false)
    expect(thanPdf([a, b, c])).toEqual({
      trang: [
        { don_id: '11', truoc: { xoay: 90, phong: 1.5, dx: 0.1, dy: 0 }, sau: { xoay: 0, phong: 1, dx: 0, dy: 0 } },
        { don_id: '13', truoc: { xoay: 0, phong: 1, dx: 0, dy: 0 }, sau: { xoay: 0, phong: 1, dx: 0, dy: 0 } },
      ],
    })
  })
})
