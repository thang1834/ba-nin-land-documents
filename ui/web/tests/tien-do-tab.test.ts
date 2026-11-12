// Tab của trang Tiến độ đọc từ ?tab= của địa chỉ — 12/11/2026.
import { describe, expect, it } from 'vitest'
import { tabTuUrl } from '../src/components/tien_do/tab'

const DS = ['quy_chu', 'ocr', 'thoi_gian', 'bao_cao_ngay', 'moi_dia_ban']

describe('tabTuUrl', () => {
  it('mọi tab hợp lệ đều đọc được', () => {
    for (const t of DS) expect(tabTuUrl(t, DS)).toBe(t)
  })

  it('thiếu, lạ, lặp → tab đầu', () => {
    expect(tabTuUrl(undefined, DS)).toBe('quy_chu')
    expect(tabTuUrl(null, DS)).toBe('quy_chu')
    expect(tabTuUrl('', DS)).toBe('quy_chu')
    expect(tabTuUrl('khong_co', DS)).toBe('quy_chu')
    expect(tabTuUrl(['ocr', 'thoi_gian'], DS)).toBe('quy_chu')
  })
})
