import { describe, expect, it } from 'vitest'
import { chiGiuMa, daSua, ganSua, type SuaDong } from '../src/components/doi_ten/sua'

describe('sua của bảng Đổi tên (DT-03, B30)', () => {
  it('chỉ dòng đã chạm; khóa ma chỉ có khi gõ mã', () => {
    const sua: Record<string, SuaDong> = {}
    ganSua(sua, '1.pdf', { doi: false })
    expect(sua).toEqual({ '1.pdf': { doi: false } })
    expect('ma' in sua['1.pdf']!).toBe(false)
    ganSua(sua, '1.pdf', { ma: 'CI 116241' })
    expect(sua['1.pdf']).toEqual({ doi: false, ma: 'CI 116241' })
    expect(daSua(sua)).toBe(1)
  })

  it('chiGiuMa (đổi Nối -GCN): bỏ dấu tick, giữ mã đã gõ', () => {
    const sua: Record<string, SuaDong> = { '1.pdf': { doi: false }, '2.pdf': { doi: true, ma: 'CI 116241' }, '3.pdf': { ma: '' } }
    chiGiuMa(sua)
    expect(sua).toEqual({ '2.pdf': { ma: 'CI 116241' }, '3.pdf': { ma: '' } })
  })
})
