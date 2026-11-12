import { describe, expect, it } from 'vitest'
import { mucPhien, nhanPhien } from '../src/components/chay_buoc/nhan-phien'

describe('nhãn mục ô chọn phiên (12/11/2026: mã + TDP / thôn + bước đã có; giá trị gửi máy chủ vẫn là mã)', () => {
  it('phiên Bước 1: mã · TDP · các bước đã có', () => {
    expect(nhanPhien('phien_2026-10-28', { tdp: 'Bích Động', da_co: [1, 2] })).toBe('phien_2026-10-28 · TDP Bích Động · đã có B1, B2')
  })

  it('phiên OCR: mã · thôn · các bước đã có', () => {
    expect(nhanPhien('ocr_an_duc', { don_vi: 'An Đức', da_co: [4, 5] })).toBe('ocr_an_duc · An Đức · đã có B4, B5')
  })

  it('thiếu phần nào bỏ phần đó', () => {
    expect(nhanPhien('p1', { tdp: '', da_co: [1] })).toBe('p1 · đã có B1')
    expect(nhanPhien('p1', { tdp: 'Tổ 3', da_co: [] })).toBe('p1 · TDP Tổ 3')
    expect(nhanPhien('ocr_x', { don_vi: '', da_co: [] })).toBe('ocr_x')
    expect(nhanPhien('p1')).toBe('p1')
    expect(nhanPhien('p1', null)).toBe('p1')
  })

  it('mục của ô chọn: nhãn đủ thông tin, giá trị là mã phiên trần', () => {
    expect(mucPhien('p1', { tdp: 'Bích Động', da_co: [1] })).toEqual({ label: 'p1 · TDP Bích Động · đã có B1', value: 'p1' })
  })
})
