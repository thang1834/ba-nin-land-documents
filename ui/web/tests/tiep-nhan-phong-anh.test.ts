import { describe, expect, it } from 'vitest'
import { diAnh, heSoLan, kepPhong, kieuPhong, PHONG_MAX, phongQuanh, VUA_KHUNG } from '../src/components/tiep_nhan/phong-anh'

// ảnh lúc vừa khung: 400 × 600 px
const R = 400
const C = 600

describe('Tiếp nhận — phóng ảnh trang (lăn chuột, kéo, nhấp đúp)', () => {
  it('hệ số lăn: lên phóng to, xuống thu nhỏ, mỗi nấc chuột ×1,2; bàn rê theo độ vuốt', () => {
    expect(heSoLan(-100)).toBeCloseTo(1.2)
    expect(heSoLan(100)).toBeCloseTo(1 / 1.2)
    expect(heSoLan(-1000)).toBeCloseTo(1.2)                       // một lần lăn không quá một nấc
    expect(heSoLan(-3, 1)).toBeCloseTo(Math.exp(Math.log(1.2) * 0.48))   // độ lăn theo dòng: 16 px mỗi dòng
    expect(heSoLan(-1, 2, false, 500)).toBeCloseTo(1.2)           // độ lăn theo trang
    expect(heSoLan(-10)).toBeGreaterThan(1)
    expect(heSoLan(-10)).toBeLessThan(heSoLan(-50))
    expect(heSoLan(-10, 0, true)).toBeCloseTo(Math.exp(0.1))      // chụm hai ngón (Ctrl + lăn)
    expect(heSoLan(0)).toBe(1)
  })

  it('phóng quanh con trỏ: điểm ảnh dưới con trỏ đứng yên', () => {
    const p = phongQuanh(VUA_KHUNG, 2, 100, 150, R, C)
    expect(p).toEqual({ z: 2, x: -100, y: -150 })                 // điểm (100, 150) của ảnh vẫn ở (100, 150): -100 + 100 × 2
    // phóng tiếp ×1,5 khi con trỏ ở (300, 450) của ảnh đang hiện = điểm ảnh (150, 225)
    const q = phongQuanh(p, 1.5, 300, 450, R, C)
    expect(q.z).toBeCloseTo(3)
    expect(q.x + 150 * q.z).toBeCloseTo(p.x + 150 * p.z)
    expect(q.y + 225 * q.z).toBeCloseTo(p.y + 225 * p.z)
  })

  it('thu nhỏ về tới 1 là vừa khung; không nhỏ hơn 1, không lớn hơn mức tối đa', () => {
    const p = phongQuanh(VUA_KHUNG, 1.2, 390, 590, R, C)
    expect(phongQuanh(p, 1 / 1.2, 10, 10, R, C)).toEqual(VUA_KHUNG)        // lăn lên một nấc rồi xuống một nấc
    expect(phongQuanh(VUA_KHUNG, 0.5, 200, 300, R, C)).toEqual(VUA_KHUNG)
    expect(phongQuanh({ z: PHONG_MAX, x: -100, y: -100 }, 2, 50, 50, R, C)).toEqual({ z: PHONG_MAX, x: -100, y: -100 })
    expect(kepPhong({ z: 20, x: 0, y: 0 }, R, C).z).toBe(PHONG_MAX)
    expect(kepPhong({ z: NaN, x: 5, y: 5 }, R, C)).toEqual(VUA_KHUNG)
    expect(kepPhong({ z: 2, x: NaN, y: 0 }, R, C)).toEqual(VUA_KHUNG)
  })

  it('kéo ảnh đang phóng: không kéo ảnh rời khỏi chỗ của nó lúc vừa khung', () => {
    const p = { z: 2, x: -100, y: -150 }
    expect(diAnh(p, 30, -40, R, C)).toEqual({ z: 2, x: -70, y: -190 })
    expect(diAnh(p, 500, 500, R, C)).toEqual({ z: 2, x: 0, y: 0 })                 // mép trái / trên của ảnh dừng ở mép khung ảnh
    expect(diAnh(p, -5000, -5000, R, C)).toEqual({ z: 2, x: -R, y: -C })           // mép phải / dưới cũng vậy
    expect(diAnh(VUA_KHUNG, 30, 30, R, C)).toEqual(VUA_KHUNG)                      // vừa khung thì không di
  })

  it('kiểu transform: vừa khung không đặt gì', () => {
    expect(kieuPhong(VUA_KHUNG)).toBeUndefined()
    expect(kieuPhong({ z: 2, x: -100, y: -150 })).toBe('translate(-100px, -150px) scale(2)')
  })
})
