import { describe, expect, it } from 'vitest'
import { mucPhien, nhanPhien } from '../src/components/chay_buoc/nhan-phien'

describe('nhãn mục ô chọn phiên (12/11/2026: mã + thôn + bước đã có; giá trị gửi máy chủ vẫn là mã)', () => {
  it('phiên OCR: mã · thôn · các bước đã có', () => {
    expect(nhanPhien('ocr_an_duc', { don_vi: 'An Đức', da_co: [4, 5] })).toBe('ocr_an_duc · An Đức · đã có B4, B5')
  })

  it('thiếu phần nào bỏ phần đó', () => {
    expect(nhanPhien('ocr_x', { don_vi: '', da_co: [4] })).toBe('ocr_x · đã có B4')
    expect(nhanPhien('ocr_x', { don_vi: 'Tổ 3', da_co: [] })).toBe('ocr_x · Tổ 3')
    expect(nhanPhien('ocr_x', { don_vi: '', da_co: [] })).toBe('ocr_x')
    expect(nhanPhien('p1')).toBe('p1')
    expect(nhanPhien('p1', null)).toBe('p1')
  })

  it('mục của ô chọn: nhãn đủ thông tin, giá trị là mã phiên trần', () => {
    expect(mucPhien('ocr_x', { don_vi: 'An Đức', da_co: [4] })).toEqual({ label: 'ocr_x · An Đức · đã có B4', value: 'ocr_x' })
  })
})
