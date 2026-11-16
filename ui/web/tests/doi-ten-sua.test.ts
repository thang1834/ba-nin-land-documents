import { describe, expect, it } from 'vitest'
import { cauConSua, cauXacNhanDoi, chiGiuMa, daSua, dongGap, ganSua, nhanViecDoi, type SuaDong } from '../src/components/doi_ten/sua'

describe('sua của bảng Đổi tên (DT-03, B30)', () => {
  it('chỉ dòng đã chạm; khóa ma chỉ có khi gõ mã', () => {
    const sua: Record<string, SuaDong> = {}
    ganSua(sua, '1.pdf', { doi: false })
    expect(sua).toEqual({ '1.pdf': { doi: false } })
    expect('ma' in sua['1.pdf']!).toBe(false)
    ganSua(sua, '1.pdf', { ma: 'CI 540241' })
    expect(sua['1.pdf']).toEqual({ doi: false, ma: 'CI 540241' })
    expect(daSua(sua)).toBe(1)
  })

  it('chiGiuMa (đổi Nối -GCN): bỏ dấu tick, giữ mã đã gõ', () => {
    const sua: Record<string, SuaDong> = { '1.pdf': { doi: false }, '2.pdf': { doi: true, ma: 'CI 540241' }, '3.pdf': { ma: '' } }
    chiGiuMa(sua)
    expect(sua).toEqual({ '2.pdf': { ma: 'CI 540241' }, '3.pdf': { ma: '' } })
  })

  it('dongGap: gập dòng Đã đúng tên chưa chạm, giữ thứ tự bảng; dòng đã chạm ở lại', () => {
    const bang = [{ ten: '1.pdf', khoa_tt: 'can_kiem' }, { ten: 'CI540241.pdf', khoa_tt: 'da_dung' }, { ten: 'CI540242.pdf', khoa_tt: 'da_dung' },
      { ten: 'CI540243.pdf', khoa_tt: 'sua_tay' }, { ten: 'CI540244.pdf', khoa_tt: 'da_dung' }]
    expect(dongGap(bang, {})).toEqual(['CI540241.pdf', 'CI540242.pdf', 'CI540244.pdf'])
    // gõ lại đúng mã cũ ở một dòng: vẫn Đã đúng tên nhưng đã chạm → không gập
    expect(dongGap(bang, { 'CI540242.pdf': { ma: 'CI 540242' }, '1.pdf': { doi: true } })).toEqual(['CI540241.pdf', 'CI540244.pdf'])
    expect(dongGap([], {})).toEqual([])
  })

  it('chữ nút / hộp xác nhận / hỏi rời trang dùng chung cho trang trên máy và bản qua máy thợ', () => {
    expect([nhanViecDoi(3, 0), nhanViecDoi(5, 2), nhanViecDoi(2, 2), nhanViecDoi(0, 0)])
      .toEqual(['Đổi tên 3 file', 'Đổi tên 3 file, tách 2 GCN', 'Tách 2 GCN ra file riêng', 'Đổi tên 0 file'])
    expect(cauXacNhanDoi('Đổi tên 3 file', 0))
      .toBe('Đổi tên 3 file trong thư mục này theo bảng trên. Không có nút hoàn tác — tên cũ của từng file ghi trong file nhật ký của lần đổi này.')
    expect(cauXacNhanDoi('Tách 2 GCN ra file riêng', 2)).toContain('tách đủ mọi GCN thì được chuyển vào thư mục con _goc.')
    expect(cauConSua({})).toBe('')
    expect(cauConSua({ '1.pdf': { ma: 'CI 540241' }, '2.pdf': { doi: false } })).toBe('Còn 2 dòng đã sửa trên bảng chưa đổi tên — rời trang thì các ô này mất.')
  })
})
